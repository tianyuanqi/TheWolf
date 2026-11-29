"""美债指标适配器，复用事实、来源及原子发布；不修改价格领域。"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
import sqlite3

from pmi.market_data.storage.database import Database, digest, now
from pmi.market_data.storage.documents import Documents
from pmi.market_data.storage.facts import Facts
from pmi.market_data.storage.observations import observation, provenance
from pmi.market_data.storage.originals import Originals
from pmi.market_data.storage.publications import Publications, ValidationProof
from .model import CALENDAR, DOMAIN, METRIC, POLICY, SERIES, START, UNIT, SourceFile, YieldError, YieldRow, day, missing, rate
from .parsing import treasury


@dataclass(frozen=True)
class Stored:
    value: str | None
    reason: str | None
    projection: str
    row_id: str


def current(connection: sqlite3.Connection, publication: str | None = None, *, start: str | None = None,
            end: str | None = None, series: str | None = None) -> dict[tuple[str, str], Stored]:
    """读取固定发布，可限新日期及序列；不会初始化、修复或获取新数据。"""
    pubs = Publications(connection)
    if publication is None:
        head = pubs.head(DOMAIN, DOMAIN)
        if head is None:
            return {}
        publication = head[0]
    selected = pubs.selected_rows(publication, start=start, end=end, instrument=series, kind='metric')
    conditions, parameters = ['p.instrument_id IN (?,?)', 'p.metric=?'], [*SERIES, METRIC]
    for column, operator, value in [('p.trade_date', '>=', start), ('p.trade_date', '<=', end),
                                    ('p.instrument_id', '=', series)]:
        if value is not None:
            conditions.append(column + operator + '?'); parameters.append(value)
    rows = connection.execute('''SELECT p.instrument_id,p.trade_date,f.value,f.missing_reason,p.id,p.row_id
        FROM metric_projection p JOIN daily_metric f ON f.id=p.row_id
        WHERE ''' + ' AND '.join(conditions), parameters)
    return {(r[0], r[1]): Stored(*r[2:]) for r in rows
            if selected.get(('metric', r[0], r[1], METRIC)) == r[4]}


def field(source: SourceFile, row: YieldRow, series: str, value: str | None, reason: str | None) -> dict:
    """元数据只描述本条美债事实；四价、成交量不适用，不预建它们。"""
    return {'value': value, 'unit': UNIT, 'reason': reason, 'source': 'US Treasury',
            'object_id': source.sha256, 'locator': row.locator, 'calendar_id': CALENDAR,
            'calendar_version': POLICY, 'time_zone': 'America/New_York', 'time_precision': 'day',
            'policy': POLICY, 'series_id': series}


def _covers(source: SourceFile, observed: str) -> bool:
    p = source.period
    return (p == observed[:4] or p == observed[:7].replace('-', '')
            or len(p) == 9 and p[:4] <= observed[:4] <= p[-4:])


def plan(existing: dict[tuple[str, str], Stored], sources: list[SourceFile], start: str, end: str,
         mode: str, decisions: list[dict] | None = None) -> tuple[dict, list[dict]]:
    """先整批解析；增量旧值差异仅报告，更正须逐条匹配明确决定。"""
    day(start); day(end)
    if not START <= start <= end or mode not in ('backfill', 'incremental', 'append', 'revision'):
        raise YieldError('入库模式或日期范围不正确')
    if mode != 'revision' and decisions:
        raise YieldError('普通回补或增量不能携带修订决定')
    if mode == 'revision' and not decisions:
        raise YieldError('修订入库需要逐条决定，不能自动采纳差异清单')
    candidates = {}
    for source in sorted(sources, key=lambda s: s.retrieved_at):
        for row in treasury(source):
            if start <= row.observed <= end:
                for series, value, reason in row.fields():
                    key = (series, row.observed)
                    old = candidates.get(key)
                    if old and old[2:] != (value, reason):
                        raise YieldError('本批原件之间有同日冲突，未写入数据')
                    candidates[key] = (source, row, value, reason)
    last = {series: max((d for s, d in existing if s == series), default='') for series in SERIES}
    if mode == 'incremental' and not all(last.values()):
        raise YieldError('请先完成两条序列的历史回补')
    selected, differences = {}, []
    for key, item in sorted(candidates.items()):
        if mode == 'append' and key[1] <= last[key[0]]:
            continue
        prior = existing.get(key)
        if prior and (prior.value, prior.reason) == item[2:]:
            continue
        change = {'series': key[0], 'date': key[1], 'old_value': prior.value if prior else None,
                  'old_reason': prior.reason if prior else 'not_stored', 'new_value': item[2], 'new_reason': item[3]}
        if mode == 'incremental' and key[1] <= last[key[0]]:
            differences.append({**change, 'kind': 'old_row_changed' if prior else 'backdated_row'})
        elif mode == 'revision':
            if change in (decisions or []):
                selected[key] = item
        elif prior:
            raise YieldError('已存日期出现修订，请先列明差异并取得决定')
        else:
            selected[key] = item
    if mode == 'revision':
        if len(selected) != len(decisions or []):
            raise YieldError('修订决定与当前旧值或本批新值不一致，未写入数据')
        if any(key not in existing for key in selected):
            raise YieldError('修订命令只能更正已存记录')
    if mode == 'incremental':
        for key, prior in sorted(existing.items()):
            if (start <= key[1] <= end and key not in candidates
                    and any(_covers(source, key[1]) for source in sources)):
                differences.append({'series': key[0], 'date': key[1], 'kind': 'source_row_absent',
                                    'old_value': prior.value, 'old_reason': prior.reason})
    return selected, differences


class TreasuryStore:
    def __init__(self, database: Database):
        self.database = database

    def last_dates(self) -> dict[str, str]:
        with self.database.read() as connection:
            values = current(connection)
        return {series: max(day for candidate, day in values if candidate == series)
                for series in SERIES if any(candidate == series for candidate, _ in values)}

    def preview(self, sources: list[SourceFile], start: str, end: str, *, mode: str = 'backfill',
                decisions: list[dict] | None = None) -> dict:
        """返回待追加数与差异清单，无数据库、原件或维护写入。"""
        with self.database.read() as connection:
            head = Publications(connection).head(DOMAIN, DOMAIN)
            selected, differences = plan(current(connection), sources, start, end, mode, decisions)
        return {'base_publication': head[0] if head else None, 'new_records': len(selected), 'differences': differences}

    def ingest(self, sources: list[SourceFile], start: str, end: str, *, mode: str = 'backfill',
               decisions: list[dict] | None = None, expected: str | None = None) -> dict:
        """整批验证后在单一事务追加；源文件失败或中断不暴露半成品事实。"""
        # 大文件解析在持有写锁之前进行；锁内再次比较当前头防并行变化。
        for source in sources:
            treasury(source)
        with self.database.writer(), self.database.transaction() as connection:
            pubs, docs = Publications(connection), Documents(connection)
            head = pubs.head(DOMAIN, DOMAIN)
            previous = head[0] if head else None
            if previous != expected:
                raise YieldError('美债数据版本已改变，请重新检查差异后再写入')
            before = current(connection)
            selected, differences = plan(before, sources, start, end, mode, decisions)
            if not selected:
                return {'publication': previous, 'new_records': 0, 'differences': differences, 'status': 'no_new_data'}
            pubs.domain(DOMAIN, digest([POLICY, SERIES]))
            for series, tenor in zip(SERIES, (10, 30)):
                wanted = (series, 'indicator', None, f'UST{tenor}Y', f'{tenor}年期美国国债收益率')
                connection.execute('INSERT OR IGNORE INTO instrument VALUES(?,?,?,?,?)', wanted)
                if tuple(connection.execute('SELECT * FROM instrument WHERE id=?', (series,)).fetchone()) != wanted:
                    raise YieldError('美债标的身份发生冲突，未写入数据')
            observations = {}
            for source in sources:
                identity = Originals(self.database).put(source.raw, 'application/xml' if source.format == 'xml' else 'text/csv')
                meta = source.metadata()
                metadata_id = docs.put(meta)
                connection.execute('INSERT OR IGNORE INTO document_original VALUES(?,?)', (metadata_id, identity))
                observed = observation(connection, DOMAIN, metadata_id, meta)
                observations.setdefault(identity, []).append(observed)
            rows = {('metric', s, d, METRIC): value.projection for (s, d), value in before.items()}
            facts = Facts(connection)
            for (series, observed), (source, row, value, reason) in sorted(selected.items()):
                projection = facts.metric(series, observed, METRIC, field(source, row, series, value, reason))
                provenance(connection, 'metric', projection, observations, [{'object_id': source.sha256, 'locator': row.locator}])
                rows[('metric', series, observed, METRIC)] = projection
            manifest = {'policy': POLICY, 'series': list(SERIES), 'rows_sha256': digest(sorted(rows.items())),
                        'count': len(rows), 'base': previous, 'operation': mode,
                        'sources': sorted({digest(source.metadata()) for source in sources}),
                        'decisions': decisions or []}
            publication = docs.put(manifest, 'treasury-publication')
            dates = [key[2] for key in rows]
            proof = ValidationProof(POLICY, publication, now(), {'parsed_sources': len(sources), 'record_count': len(rows)})
            pubs.add(publication, domain=DOMAIN, subject=DOMAIN, rows=rows, proof=proof,
                     base=previous, coverage_start=min(dates), coverage_end=max(dates))
            pubs.select(publication, domain=DOMAIN, subject=DOMAIN, expected=previous)
            validate(self.database, connection, publication,
                     only_objects={s.sha256 for s in sources} if mode == 'append' else None)
            return {'publication': publication, 'new_records': len(selected), 'differences': differences, 'status': 'published'}


def validate(database: Database, connection: sqlite3.Connection, publication: str, *, only_objects: set[str] | None = None) -> None:
    """从固定原件重建每条美债事实，同时核来源、单位、日期与停发。"""
    docs, pubs = Documents(connection), Publications(connection)
    manifest = docs.get(publication)
    rows = pubs.rows(publication)
    if (manifest['policy'] != POLICY or manifest['series'] != list(SERIES)
            or manifest['rows_sha256'] != digest(sorted(rows.items())) or manifest['count'] != len(rows)):
        raise YieldError('美债发布内容与事实引用不一致')
    projections = docs.get_many(list(rows.values()))
    from .retention import read as retention
    released = retention(connection)['released']
    originals: dict[str, tuple[SourceFile, dict[str, YieldRow]]] = {}
    for (kind, series, observed, metric), projection in rows.items():
        if kind != 'metric' or series not in SERIES or metric != METRIC or observed < START:
            raise YieldError('美债发布含未授权的指标或观察日期')
        saved = projections[projection]
        object_id = saved['object_id']
        if (saved.get('unit') != UNIT or saved.get('policy') != POLICY or saved.get('series_id') != series
                or saved.get('time_zone') != 'America/New_York' or saved.get('calendar_id') != CALENDAR
                or rate(saved['value']) != saved['value'] or missing(series, observed, saved['value']) != saved['reason']):
            raise YieldError('美债事实单位、日期口径或缺失标记不一致')
        if object_id in released or only_objects is not None and object_id not in only_objects:
            linked = connection.execute('''SELECT 1 FROM metric_projection p JOIN row_provenance r ON r.row_id=p.row_id AND r.kind='metric'
                JOIN source_observation o ON o.id=r.observation_id
                WHERE p.id=? AND o.object_id=? AND o.domain_id=? AND o.source='US Treasury' AND r.locator=?''',
                (projection, object_id, DOMAIN, saved['locator'])).fetchone()
            if linked is None:
                raise YieldError('美债事实的来源关联不完整')
            continue
        if object_id not in originals:
            reference = connection.execute('''SELECT o.metadata FROM source_observation o
                WHERE o.domain_id=? AND o.object_id=? ORDER BY o.retrieved_at LIMIT 1''', (DOMAIN, object_id)).fetchone()
            if reference is None:
                raise YieldError('美债事实缺少来源记录')
            meta = docs.get(reference[0])
            source = SourceFile(Originals(database).get(object_id), meta['url'], meta['started_at'], meta['retrieved_at'], meta['period'], meta['format'], meta.get('parse_after'))
            originals[object_id] = source, {row.observed: row for row in treasury(source)}
        source, parsed = originals[object_id]
        if observed not in parsed:
            raise YieldError('美债事实的观察日期不在原件内')
        row = parsed[observed]
        matching = [item for item in row.fields() if item[0] == series][0]
        if saved != field(source, row, *matching):
            raise YieldError('美债事实与财政部原件不一致')
        linked = connection.execute('''SELECT 1 FROM metric_projection p JOIN row_provenance r ON r.row_id=p.row_id AND r.kind='metric'
            JOIN source_observation o ON o.id=r.observation_id
            WHERE p.id=? AND o.object_id=? AND o.domain_id=? AND o.source='US Treasury' AND r.locator=?''',
            (projection, object_id, DOMAIN, row.locator)).fetchone()
        if linked is None:
            raise YieldError('美债事实的来源关联不完整')
