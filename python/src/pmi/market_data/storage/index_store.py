"""指数固定版本的SQL读写；原件只在验证、更新及证据用例读取。"""
from __future__ import annotations

from contextlib import nullcontext
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
from typing import Callable

from pmi.market_data import SnapshotError, run_log
from pmi.market_data.index_catalog import IndexDefinition, get_index
from pmi.market_data.index_history_calendar import FrozenWindow, SHANGHAI, TradingRange
from pmi.market_data.index_series_contract import (Original, SeriesManifest, build_manifest, canonical, digest,
                                                   complete_original, extend_manifest, parse_evidence, source_url, verify_pair)
from .database import Database, StorageError, digest as metadata_digest, now
from .documents import Documents
from .observations import observation, provenance
from .originals import Originals
from .publications import Publications, ValidationProof
from .snapshots import Snapshots
from .index_status import (ACTIVE, TERMINAL, UpdateState, SeriesSnapshot, PublicationUncertain,
                           validate_id, load_json, idle_state, _validate_state, _validate_job_state, _instant, _receipt)
from . import state as states


def index_root(parent: Path, index: IndexDefinition) -> Path:
    """已登记指数共享一个物理库，领域身份只进入SQL键。"""
    if get_index(index.index_id) != index:
        raise SnapshotError('unknown_index_definition')
    Database(parent).check()
    return parent


def prepare_directories(parent: Path, index: IndexDefinition) -> Path:
    """更新不再创建指数子库；显式初始化/迁入完成后才能启写。"""
    database = Database(index_root(parent, index))
    with database.read() as connection:
        if connection.execute("SELECT 1 FROM domain WHERE id='price-v2' AND initialized=1").fetchone() is None:
            raise SnapshotError('price_store_not_initialized')
    return parent


def reject_sidecars(parent: Path, index: IndexDefinition) -> None:
    with Database(index_root(parent, index)).read():
        pass


def recover_locked(parent: Path, index: IndexDefinition, *, guard: Callable[[], None] | None = None) -> None:
    """SQLite事务保证原子性；遇到待恢复旁路文件拒绝，不自动修复或替换库。"""
    if guard:
        guard()
    reject_sidecars(parent, index)


def write_object(root: Path, content: bytes) -> str:
    database = Database(root)
    with database.transaction():
        return Originals(database).put(content)


def record_original(parent: Path, index: IndexDefinition, value: dict) -> None:
    """即使随后的金融校验失败，也保留已获取原件的完整观察时间。"""
    if value['index_id'] != index.index_id:
        raise SnapshotError('observation_identity_mismatch')
    database = Database(parent)
    with database.transaction() as connection:
        observation(connection, 'price-v2', value['job_id'], value)


def unpublished_pairs(parent: Path, index: IndexDefinition, gaps: list[TradingRange], *,
                      dayk_plan=None) -> dict[str, Original]:
    """同一区间只复用可重放的官方原件。旧版仍需原始同单双源。"""
    if not gaps:
        return {}
    database = Database(parent)
    pairs = dayk_plan if dayk_plan is not None else [(span, index.sources) for span in gaps]
    needed = {source_url(index, source, gap) for gap, sources in pairs for source in sources}
    names = sorted({source for _, sources in pairs for source in sources})
    placeholders = ",".join("?" for _ in names)
    latest = {}
    with database.read() as connection:
        docs = Documents(connection)
        # 按登记顺序取最后一次观察。不能跳过较新的不一致记录，去找过去一致的两份。
        rows = connection.execute(f"""SELECT id, source, object_id, started_at, retrieved_at, metadata
            FROM source_observation WHERE domain_id='price-v2' AND retrieved_at>=?
            AND source IN ({placeholders}) ORDER BY rowid DESC""", (min(gap.end for gap in gaps), *names))
        for row in rows:
            value = docs.get(row['metadata'])
            url = value.get('url')
            if url not in needed or value.get('index_id') != index.index_id or not value.get('job_id'):
                continue
            if (metadata_digest(['price-v2', value['job_id'], value]) != row['id']
                    or (value['source'], value['object_id'], value['started_at'], value['completed_at'])
                    != (row['source'], row['object_id'], row['started_at'], row['retrieved_at'])):
                raise StorageError('storage_price_observation_invalid')
            published = connection.execute(
                "SELECT 1 FROM operation WHERE domain_id='price-v2' AND request_id=? AND state='completed'",
                (value['job_id'],)).fetchone()
            if published is None:
                latest[url] = value
            needed.remove(url)
            if not needed:
                break

    retained = {}
    observed_before = datetime.now(timezone.utc)
    invalid = set()
    for gap, sources in pairs:
        items = [latest.get(source_url(index, source, gap)) for source in sources]
        if dayk_plan is None and (not all(items) or items[0]['job_id'] != items[1]['job_id']):
            continue
        close = datetime.fromisoformat(gap.end + 'T15:00:00').replace(tzinfo=SHANGHAI)
        valid = [item for item in items if item and _instant(item['started_at']) >= close
                 and _instant(item['completed_at']) <= observed_before]
        invalid.update(item['url'] for item in items if item and item not in valid)
        if not valid or dayk_plan is None and len(valid) != 2:
            continue
        raw = Originals(database).get_many([item['object_id'] for item in valid], limit=1024 * 1024)
        pair = tuple(Original(item['source'], raw[item['object_id']], item['started_at'], item['completed_at'],
                              item['url']) for item in valid)
        try:
            if len(pair) == 2:
                verify_pair(index, gap, pair)
            elif not complete_original(index, gap, pair[0]):
                raise SnapshotError('incomplete_source_calendar')
        except SnapshotError as exc:
            invalid.update(item.url for item in pair)
            run_log.event("prices.reuse_rejected", asset=index.index_id, first=gap.start, last=gap.end, error=exc)
            continue
        retained.update((item.url, item) for item in pair)
        run_log.event("prices.reused", asset=index.index_id, first=gap.start, last=gap.end, count=len(pair))
    return {url: item for url, item in retained.items() if url not in invalid}


def network_entries(parent: Path) -> list[dict]:
    with Database(parent).read() as connection:
        return states.read(connection, 'price-v2', 'legacy:slice-002245-sina/index-v2-network-ledger.jsonl') or []


def record_network(parent: Path, value: dict) -> None:
    """累计网络额度仅追加记录，不通过重启或迁移重置。"""
    database = Database(parent)
    with database.transaction() as connection:
        key = 'legacy:slice-002245-sina/index-v2-network-ledger.jsonl'
        entries = states.read(connection, 'price-v2', key) or []
        entries.append(value)
        from pmi.market_data.index_series_fetch import _totals
        _totals(entries)
        states.write(connection, 'price-v2', key, entries)


def _snapshot(connection: sqlite3.Connection, index: IndexDefinition, snapshot_id: str | None) -> dict | None:
    publications = Publications(connection)
    if snapshot_id is None:
        current = publications.head('price-v2', index.index_id)
        if current is None:
            return None
        snapshot_id = current[0]
        if connection.execute('SELECT 1 FROM publication_observation WHERE publication_id=? AND observation_id=?',
                              (snapshot_id, current[1])).fetchone() is None:
            raise SnapshotError('observation_membership_mismatch')
    validate_id(snapshot_id)
    row = connection.execute("SELECT 1 FROM publication WHERE id=? AND domain_id='price-v2' AND subject=? AND legacy_status='published'",
                             (snapshot_id, index.index_id)).fetchone()
    if row is None:
        return None
    observed = connection.execute('SELECT observation_id FROM publication_observation WHERE publication_id=? AND first_observation=1', (snapshot_id,)).fetchone()
    if observed is None:
        raise SnapshotError('observation_membership_mismatch')
    docs = Documents(connection)
    manifest, receipt = docs.get(snapshot_id), docs.get(observed[0])
    if receipt.get('index_id') != index.index_id or receipt.get('snapshot_id') != snapshot_id:
        raise SnapshotError('observation_identity_mismatch')
    return {**manifest, 'snapshot_id': snapshot_id, 'observation_id': observed[0], 'retrieval': receipt}


def read_snapshot(parent: Path, index: IndexDefinition, snapshot_id: str | None = None, *, connection: sqlite3.Connection | None = None) -> SeriesSnapshot | None:
    """只查询已验证的固定行；不读旧快照，不逐原件重放校验。"""
    database = Database(index_root(parent, index))
    if not database.exists:
        return None
    with nullcontext(connection) if connection is not None else database.read() as active:
        return _snapshot(active, index, snapshot_id)


def read_snapshot_locked(parent: Path, index: IndexDefinition, snapshot_id: str | None = None) -> dict | None:
    return read_snapshot(parent, index, snapshot_id)


def published_dates(parent: Path, index: IndexDefinition) -> tuple[str, ...]:
    """只读当前正式版的日期，用于补缺计划，不装配价格或来源原件。"""
    with Database(parent).read() as connection:
        rows = connection.execute("""SELECT trade_date FROM current_row WHERE domain_id='price-v2'
            AND subject=? AND binding='' AND row_kind='price' AND instrument_id=? AND metric='' ORDER BY trade_date""",
                                  (index.index_id, index.index_id))
        return tuple(row[0] for row in rows)


def covered_dates(parent: Path, index: IndexDefinition, window: FrozenWindow, *, current_only=False) -> tuple[str, ...]:
    """只复用新策略的已核准日期。常规更新只读当前头和日期索引。"""
    from ..overview_policy import PRICE_POLICY
    from .history import earlier
    from .ranges import Ranges
    if not window.years:
        return published_dates(parent, index)
    with Database(parent).read() as connection:
        current = Publications(connection).head('price-v2', index.index_id)
        reader = Ranges(connection)
        if not current or reader.header(current[0], 'price-v2', index.index_id)['source_policy_version'] != PRICE_POLICY:
            return ()
        dates = published_dates(parent, index)
        if current_only or not dates or dates[0] <= window.start:
            return dates
        segments = earlier(connection, 'price-v2', index.index_id, PRICE_POLICY, window.start, dates[0])
        extra = [on for pid, start, stop in reversed(segments)
                 for on in reader.dates(pid, 'price', index.index_id) if start <= on < stop]
        return (*extra, *dates)


def update_inputs(parent: Path, index: IndexDefinition, window: FrozenWindow, current: dict | None):
    """在内存拼接已核准的原始行、证据和回执。只保留真实发布标识，不合成一份旧快照。"""
    from ..overview_policy import PRICE_POLICY
    from .history import earlier
    if not current or not window.years:
        return current, []
    if current['source_policy_version'] != PRICE_POLICY:
        return None, []
    first = current['calendar_dates'][0]
    if first <= window.start:
        return current, []
    with Database(parent).read() as connection:
        spans = earlier(connection, 'price-v2', index.index_id, PRICE_POLICY, window.start, first)
        if not spans:
            return current, []
        bars, evidence, receipts = [], [], []
        for pid, start, stop in reversed(spans):
            previous = _snapshot(connection, index, pid)
            bars.extend(r for r in previous['bars'] if start <= r['trade_date'] < stop)
            for ref in previous['evidence']:
                rows = [r for r in ref['rows'] if start <= r['trade_date'] < stop]
                if rows:
                    evidence.append({**ref, 'rows': rows})
            receipts.extend(previous['retrieval']['sources'])
    bars.extend(current['bars'])
    return dict(source_policy_version=PRICE_POLICY, window=current['window'], bars=bars,
                calendar_dates=[r['trade_date'] for r in bars], evidence=evidence + current['evidence'],
                retrieval={'sources': receipts + current['retrieval']['sources']}), spans


def current_update_basis(parent: Path, index: IndexDefinition) -> tuple[str | None, dict | None, str | None]:
    """准备用于更新的现行版本、日期范围和观察时间，无需装配旧价格。"""
    from .ranges import Ranges
    with Database(parent).read() as connection:
        current = Publications(connection).head('price-v2', index.index_id)
        if current is None:
            return None, None, None
        header = Ranges(connection).header(current[0], 'price-v2', index.index_id)
        return current[0], header['window'], Documents(connection).get(current[1])['observed_at']


def raw_status(parent: Path, index: IndexDefinition) -> UpdateState:
    database = Database(parent)
    if not database.exists:
        return idle_state(index)
    with database.read() as connection:
        value = states.read(connection, 'price-v2', 'legacy:slice-002245-sina/' + index.relative_dir + '/update-v2-status.json')
        if value is None:
            return idle_state(index)
        _validate_state(value, index)
        return value


def save_status(parent: Path, index: IndexDefinition, state: dict) -> None:
    _validate_state(state, index)
    with Database(parent).transaction() as connection:
        states.write(connection, 'price-v2', 'legacy:slice-002245-sina/' + index.relative_dir + '/update-v2-status.json', state)


def read_status(parent: Path, index: IndexDefinition) -> dict:
    """SQL提交证明优先；未提交运行态还须精确活动锁，不自动恢复状态。"""
    from pmi.market_data.index_activity import is_active
    with Database(parent).read():
        value = raw_status(parent, index)
        committed = committed_job_locked(parent, index, value.get('job_id'))
        if committed:
            return committed
        if value['stage'] in ACTIVE:
            if is_active(parent, index.index_id, value['job_id']):
                return value
            return {**value, 'stage': 'interrupted', 'result': 'interrupted', 'message': '任务已中断，旧快照保留'}
        if value['stage'] == 'completed' and value['result'] != 'source_not_ready':
            raise SnapshotError('completed_job_proof_missing')
        return value


def committed_job_locked(parent: Path, index: IndexDefinition, job_id: str | None) -> dict | None:
    if not job_id:
        return None
    with Database(parent).read() as connection:
        row = connection.execute("SELECT revision,publication_id FROM operation WHERE domain_id='price-v2' AND request_id=? AND state='completed'", (job_id,)).fetchone()
        if row is None:
            return None
        docs = Documents(connection)
        state = docs.get(row[0])
        member = connection.execute('SELECT 1 FROM publication_observation WHERE publication_id=? AND observation_id=?', (row[1], state['observation_id'])).fetchone()
        if member is None:
            raise SnapshotError('observation_membership_mismatch')
        _validate_job_state(state, index, job_id, row[1], docs.get(state['observation_id']))
        return state


def publish(parent: Path, index: IndexDefinition, window: FrozenWindow, manifest: SeriesManifest,
            originals: tuple[Original, ...], state: UpdateState, checkpoint: Callable[[str], None] | None = None, *,
            incremental: bool = False, record: bool = False) -> UpdateState:
    """原规则验证后单事务追加变化行、观察与提交任务；旧版本不复制或覆盖。"""
    _validate_state(state, index)
    previous = read_snapshot_locked(parent, index) if incremental else None
    if incremental and (previous['snapshot_id'] if previous else None) != state['previous_snapshot_id']:
        raise SnapshotError('stale_window')
    base, spans = update_inputs(parent, index, window, previous)
    checked = extend_manifest(index, window, base, originals) if incremental else build_manifest(index, window, originals)
    if checked != manifest or state['target_start'] != window.start or state['target_end'] != window.end:
        raise SnapshotError('publish_identity_mismatch')
    snapshot_id = digest(canonical(manifest))
    committed = committed_job_locked(parent, index, state['job_id'])
    if committed:
        if committed['snapshot_id'] != snapshot_id:
            raise SnapshotError('job_content_conflict')
        return committed
    database = Database(parent)
    for original in originals:
        with database.transaction():
            Originals(database).put(original.content)
    if checkpoint:
        checkpoint('objects_written')
    receipt = (_receipt(index, snapshot_id, originals) if originals else
               {"index_id": index.index_id, "snapshot_id": snapshot_id, "sources": []})
    retained = {}
    if base or window.years:
        retained = {s['object_id']: s for s in base['retrieval']['sources']} if base else {}
        all_sources = {**retained, **{s['object_id']: s for s in receipt['sources']}}
        receipt['sources'] = [all_sources[s['object_id']] for s in manifest['evidence']]
        receipt['observed_at'] = max((s['completed_at'] for s in receipt['sources']), key=_instant)
        for fresh in originals:
            retained.pop(digest(fresh.content), None)
    observation_id = digest(canonical(receipt))
    completed = {**state, 'stage': 'completed', 'snapshot_id': snapshot_id, 'observation_id': observation_id,
                 'finished_at': datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z'), 'last_success_at': receipt['observed_at']}
    _validate_job_state(completed, index, state['job_id'], snapshot_id, receipt)
    with database.transaction() as connection:
        if checkpoint:
            checkpoint('candidate_started')
        publications, docs = Publications(connection), Documents(connection)
        current = publications.head('price-v2', index.index_id)
        old_rows = publications.rows(previous['snapshot_id']) if base else {}
        for pid, start, stop in spans:
            old_rows.update((k, v) for k, v in publications.rows(pid, start=start, end=stop).items() if k[2] < stop)
        _, rows = Snapshots(connection).price(manifest, retained_rows=old_rows, retained_objects=frozenset(retained))
        proof = ValidationProof('index-publish-sql-v1', snapshot_id, now(), {'observation': observation_id})
        publications.add(snapshot_id, domain='price-v2', subject=index.index_id, rows=rows, proof=proof,
            base=current[0] if current else None, coverage_start=manifest['calendar_dates'][0], coverage_end=manifest['calendar_dates'][-1])
        docs.put(receipt)
        first = connection.execute('SELECT 1 FROM publication_observation WHERE publication_id=?', (snapshot_id,)).fetchone() is None
        publications.observe(snapshot_id, observation_id, first=first)
        source_ids = {}
        for source in receipt['sources']:
            if source['object_id'] not in retained:
                source_ids.setdefault(source['object_id'], []).append(observation(connection, 'price-v2', observation_id, source))
        for bar in manifest['bars']:
            key = ('price', index.index_id, bar['trade_date'], '')
            if key not in old_rows:
                provenance(connection, 'price', rows[key], source_ids, bar['evidence_refs'])
        old = previous or (docs.get(current[0]) if current else None)
        old_receipt = docs.get(current[1]) if current else None
        # 缩短年限只选取当前窗口的子集。被移出窗口的较早交易日可能恰好是最近补到的，
        # 保留真实的观察时间，不把此次本地裁剪伪装成新的外部观察。
        subset = (window.years and base and not originals
                  and set(window.dates).issubset(base['calendar_dates']))
        if current is None or (window.end >= old['window']['end'] and window.anchor_date >= old['window']['anchor_date']
                               and (subset or _instant(receipt['observed_at']) >= _instant(old_receipt['observed_at']))):
            publications.select(snapshot_id, domain='price-v2', subject=index.index_id, observation=observation_id,
                                expected=current[0] if current else None)
        elif incremental:
            raise SnapshotError('stale_window')
        connection.execute('INSERT INTO operation VALUES(?,?,?,?,?)', ('price-v2', state['job_id'], docs.put(completed), 'completed', snapshot_id))
        if record:
            from ..close_results import record_update, update_result
            record_update(connection, state['job_id'], 'index_daily', [index.index_id], update_result(completed['added_dates']))
        if checkpoint:
            checkpoint('before_commit')
    if checkpoint:
        checkpoint('after_commit')
    return completed


def finish_covered(parent: Path, index: IndexDefinition, state: UpdateState) -> UpdateState:
    """只登记本次手动检查，行情和原件沿用原有的发布时间及版本。"""
    from ..close_results import record_update, update_result
    with Database(parent).transaction() as connection:
        current = Publications(connection).head('price-v2', index.index_id)
        if not current or current[0] != state['previous_snapshot_id']:
            raise SnapshotError('stale_window')
        docs = Documents(connection)
        receipt = docs.get(current[1])
        completed = {**state, 'stage': 'completed', 'result': 'unchanged', 'message': '已到最近收盘日，没有新数据',
                     'snapshot_id': current[0], 'observation_id': current[1],
                     'last_success_at': receipt['observed_at'], 'finished_at': now()}
        _validate_job_state(completed, index, state['job_id'], current[0], receipt)
        record_update(connection, state['job_id'], 'index_daily', [index.index_id], update_result())
        connection.execute('INSERT INTO operation VALUES(?,?,?,?,?)',
                           ('price-v2', state['job_id'], docs.put(completed), 'completed', current[0]))
        save_status(parent, index, completed)
    return completed


def read_original(parent: Path, index: IndexDefinition, snapshot_id: str, object_id: str) -> Original:
    """验证固定版本来源成员后，只读取所请求的一个原件。"""
    snapshot = read_snapshot(parent, index, snapshot_id)
    if snapshot is None:
        raise SnapshotError('index_evidence_not_found')
    validate_id(object_id)
    receipt = next((item for item in snapshot['retrieval']['sources'] if item['object_id'] == object_id), None)
    if receipt is None:
        raise SnapshotError('index_evidence_not_member')
    return Original(receipt['source'], Originals(Database(parent)).get(object_id), receipt['started_at'], receipt['completed_at'], receipt['url'])


def read_evidence(parent: Path, index: IndexDefinition, snapshot_id: str, object_id: str, *, connection: sqlite3.Connection | None = None) -> dict:
    snapshot = read_snapshot(parent, index, snapshot_id, connection=connection)
    if snapshot is None:
        raise SnapshotError('index_evidence_not_found')
    original = read_original(parent, index, snapshot_id, object_id)
    manifest = {key: value for key, value in snapshot.items() if key not in {'snapshot_id', 'observation_id', 'retrieval'}}
    evidence = parse_evidence(index, manifest, original)
    receipt = next(item for item in snapshot['retrieval']['sources'] if item['object_id'] == object_id)
    return {'snapshot_id': snapshot_id, 'observation_id': snapshot['observation_id'], **evidence,
            'retrieval': receipt, 'verification': snapshot['verification'],
            'text_preview': original.content[:4096].decode('utf-8', errors='replace'), 'preview_truncated': len(original.content) > 4096}
