"""首次原件清理的只读具体清单；真实执行须另有清单授权，默认不删除。"""
from __future__ import annotations

import hashlib
from pathlib import Path
import urllib.parse

from pmi.market_data.storage import Database
from pmi.market_data.storage.database import digest, location, fsync_directory
from pmi.market_data.storage.originals import Originals
from .daily_state import State, read_json
from .daily_backup import Protection, fingerprints
from .model import DOMAIN, SourceFile, YieldError
from .parsing import treasury
from .retention import owned, rotate


def inspect_file(path: Path) -> dict:
    """无写入读取普通文件，记录删除前必须重新匹配的长度和指纹。"""
    info = location(path)
    raw = path.read_bytes()
    return {'path': str(path), 'bytes': info.st_size, 'sha256': hashlib.sha256(raw).hexdigest()}


def build(database: Database, downloads: Path) -> dict:
    """只列旧下载账本能证明属于财政部／FRED的文件及工作库美债专用原件。"""
    location(downloads, directory=True)
    if downloads == database.root or database.root in downloads.parents or downloads in database.root.parents:
        raise YieldError('旧下载目录不能与工作库重叠')
    ledger = read_json(downloads / 'requests.json')
    candidates, files, excluded = [], {}, []
    for item in ledger.get('attempts', []):
        if item.get('state') != 'complete' or not item.get('file'):
            continue
        parsed = urllib.parse.urlparse(item['url'])
        query = urllib.parse.parse_qs(parsed.query)
        is_sample = (parsed.path.endswith('/TextView') and query.get('type') == ['daily_treasury_yield_curve'])
        is_treasury = (parsed.hostname == 'home.treasury.gov' and
                       (query.get('data') == ['daily_treasury_yield_curve'] or is_sample or '/par-yield-curve-rates-' in parsed.path))
        is_fred = parsed.hostname in ('fred.stlouisfed.org', 'api.stlouisfed.org') and (
            query.get('id', query.get('series_id')) in (['DGS10'], ['DGS30']))
        name = item['file']
        if Path(name).name != name or not name.endswith('.raw'):
            raise YieldError('旧账本文件名不规范')
        path = downloads / name
        if not is_treasury and not is_fred:
            excluded.append(str(path)); continue
        proof = inspect_file(path)
        if proof['sha256'] != item['sha256'] or proof['bytes'] != item['bytes']:
            raise YieldError('旧下载文件与账本不一致，不能列为可清理')
        files[str(path)] = {**proof, 'action': 'delete_download', 'source': 'Treasury' if is_treasury else 'FRED'}
        if is_treasury and not is_sample:
            period = query.get('field_tdr_date_value_month', query.get('field_tdr_date_value', [None]))[0]
            fmt = 'xml' if period else 'csv'
            period = period or parsed.path.rsplit('par-yield-curve-rates-', 1)[-1].removesuffix('.csv')
            source = SourceFile(path.read_bytes(), item['url'], item['started_at'], item['retrieved_at'], period, fmt)
            if treasury(source):
                candidates.append((source.retrieved_at, source.metadata(), str(path)))
    if not candidates:
        raise YieldError('没有可保留的有效财政部文件')
    _, latest, latest_path = max(candidates, key=lambda c: (c[0], c[1]['object_id']))
    with database.read() as connection:
        store_id = connection.execute('SELECT store_id FROM store_identity').fetchone()[0]
        for identity in sorted(owned(connection)):
            path = database.root / 'objects' / identity
            Originals(database).get(identity)
            facts = connection.execute('''SELECT count(DISTINCT p.row_id) FROM row_provenance p
                JOIN source_observation o ON p.observation_id=o.id WHERE o.domain_id=? AND o.object_id=?''',
                (DOMAIN, identity)).fetchone()[0]
            files[str(path)] = {**inspect_file(path), 'action': 'keep_latest' if identity == latest['object_id'] else 'release_object',
                                 'source': 'Treasury', 'referenced_facts': facts}
    result = {'format': 'treasury-cleanup-inventory-v1', 'store_id': store_id,
              'database': str(database.root), 'downloads': str(downloads),
              'ledger_sha256': inspect_file(downloads / 'requests.json')['sha256'],
              'latest': latest, 'latest_path': latest_path, 'files': sorted(files.values(), key=lambda r: r['path']),
              'keep_target': str(database.root / 'objects' / latest['object_id']),
              'excluded': sorted(set(excluded)), 'executed': False,
              'impact': '事实和来源记录保留；旧原件不可回读；备份、报告、其他品种不删除'}
    return {**result, 'sha256': digest(result)}


def apply(state: State, inventory: dict, confirmation: str, protection: Protection) -> dict:
    """仅显式清单指纹确认后执行；断点使用已落盘的原清单，不扩大删除范围。"""
    payload = {k: v for k, v in inventory.items() if k != 'sha256'}
    if inventory.get('sha256') != confirmation or digest(payload) != confirmation:
        raise YieldError('首次清理须明确确认完整清单指纹')
    if inventory['database'] != str(state.database.root) or inventory['store_id'] != state.value['binding']['store_id']:
        raise YieldError('清理清单不属于当前工作库')
    pending = state.value.get('cleanup_inventory')
    if pending is None:
        if build(state.database, Path(inventory['downloads'])) != inventory:
            raise YieldError('清理清单生成后资料已变化，须重新列清单')
    elif pending != inventory:
        raise YieldError('上次清理未完成，不能更换清单')
    baseline = protection.ensure(changing=True)
    with state.database.writer():
        if fingerprints(state.database) != baseline:
            raise YieldError('备份后工作库改变，首次清理未执行')
        if pending is None:
            if build(state.database, Path(inventory['downloads'])) != inventory:
                raise YieldError('锁内复核发现清理清单已改变')
            state.value['cleanup_inventory'] = inventory; state.save()
        return _apply_locked(state, inventory, confirmation, protection)


def _apply_locked(state: State, inventory: dict, confirmation: str, protection: Protection) -> dict:
    """全程持工作库写租约，只处理同一确认清单中的对象。"""
    completed = set(state.value.get('cleanup_completed', []))
    for item in inventory['files']:
        if item['path'] not in completed:
            path = Path(item['path'])
            if path.exists() and inspect_file(path) != {k: item[k] for k in ('path', 'bytes', 'sha256')}:
                raise YieldError('清理目标改变，已停止')
    meta = inventory['latest']
    original = state.database.root / 'objects' / meta['object_id']
    candidate = Path(inventory['latest_path'])
    raw = original.read_bytes() if original.exists() else candidate.read_bytes()
    source = SourceFile(raw, meta['url'], meta['started_at'], meta['retrieved_at'], meta['period'], meta['format'])
    if source.sha256 != meta['object_id']:
        raise YieldError('最新文件改变，已停止')
    allowed = {r['sha256'] for r in inventory['files'] if r['action'] == 'release_object'}
    rotate(state.database, source, allowed_release=allowed)
    for item in inventory['files']:
        path = Path(item['path'])
        if item['action'] == 'delete_download' and path.exists():
            if inspect_file(path) != {k: item[k] for k in ('path', 'bytes', 'sha256')}:
                raise YieldError('清理目标改变，已停止')
            path.unlink(); fsync_directory(path.parent)
        completed.add(item['path'])
        state.value['cleanup_completed'] = sorted(completed); state.save()
    state.value['cleanup_ready'] = True
    state.value['cleanup_receipt'] = {'inventory': confirmation, 'completed': sorted(completed)}
    protection.remember_own_change()
    return state.value['cleanup_receipt']
