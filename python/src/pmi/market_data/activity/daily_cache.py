"""首轮长历史的未发布日报断点。只追加已校验的原件，不提前切换正式图表。"""
from __future__ import annotations

from datetime import datetime

from .. import run_log
from ..storage import state
from ..storage.documents import Documents
from ..storage.originals import Originals
from .model import ActivityError, MARKET, MARKET_MAX_BYTES, Original
from .three_market import original_parts

_PREFIX = 'overview-daily/'


def remember(store, day: str, item: Original):
    """调用方已通过原始日报校验；原件入池及断点指针同一事务提交。"""
    with store.database.transaction() as conn:
        key = _PREFIX + item.source + '/' + day
        ref = Originals(store.database).put(item.content)
        state.write(conn, 'activity', key, {
            'object_id': ref, 'source': item.source, 'url': item.url, 'day': day,
            'started_at': item.started_at, 'completed_at': item.completed_at})


def resume(store, pending):
    """逐项复核登记和 SHA、站点、原始 URL、日期和分项。损坏数据不作有效断点。"""
    if not pending:
        return {}
    keys = {_PREFIX + market + '/' + day: (url, market, day) for url, market, day in pending}
    with store.database.read() as conn:
        matches = [(key, ref) for key, ref in conn.execute(
            "SELECT key,revision FROM state WHERE domain_id='activity' AND key GLOB ?", (_PREFIX+'*',))
            if key in keys]
        records = Documents(conn).get_many([ref for _, ref in matches])
    raw = Originals(store.database).registered(r['object_id'] for r in records.values())
    verified = {}
    for key, ref in matches:
        row = records[ref]
        url, market, day = keys[key]
        if (row['url'], row['source'], row['day']) != (url, market, day):
            raise ActivityError("activity_observation_invalid")
        start, end = (datetime.fromisoformat(row[k]) for k in ('started_at', 'completed_at'))
        if start.utcoffset() is None or end.utcoffset() is None or start > end:
            raise ActivityError("activity_observation_invalid")
        registered = raw.get(row['object_id'])
        if not registered:
            continue
        item = Original(market, registered.read(limit=MARKET_MAX_BYTES), url, row['started_at'], row['completed_at'])
        if original_parts(item, market, day):
            verified[url] = item
    if verified:
        run_log.event("activity.resumed", asset=MARKET, count=len(verified))
    return verified


def published(conn, manifest):
    """正式发布成功后仅移除相应的断点指针。已发布原件仍由版本引用。"""
    conn.executemany("DELETE FROM state WHERE domain_id='activity' AND key=?",
                     ((_PREFIX + market + '/' + day,) for market, days in manifest['market_calendars'].items()
                      for day in days))
