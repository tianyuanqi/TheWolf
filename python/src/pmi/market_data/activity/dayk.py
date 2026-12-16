"""交易所日 K 量额按原行绑定。深市早期由东方财富独立补量额，不能阻塞官方价格。"""
from __future__ import annotations

from .. import SnapshotError, run_log
from ..index_catalog import get_index
from ..index_history_calendar import missing_ranges
from ..index_series_contract import FIELDS, original_range
from ..overview_klines import candles, exchange, quantity
from ..overview_policy import ACTIVITY_POLICY
from .model import ActivityError, Original, load


def _exchange_originals(store, price: dict) -> list[Original]:
    """交易所原件复用价格回执，不再访问来源。"""
    wanted = [record for record in price['evidence'] if record['source'] in ('sse', 'szse')]
    receipts = {x['object_id']: x for x in price['retrieval']['sources']}
    raw = store.originals([x['object_id'] for x in wanted])
    result = []
    for ref in wanted:
        key = ref['object_id']
        receipt = receipts[key]
        if (receipt['url'], receipt['source']) != (ref['url'], ref['source']):
            raise ActivityError('activity_observation_invalid')
        result.append(Original(ref['source'], raw[key], ref['url'], receipt['started_at'], receipt['completed_at']))
    return result


def _earlier(index, item):
    """只解析日 K 的日期、代码、成交量 F56、成交额 F57。点位不参与官方行情的核对。"""
    try:
        span = original_range(index, 'eastmoney', item.url)
        root = load(item.content, source=True)
        values = root['data']
        if (exchange(index) != 'szse' or root['rc'] != '0' or values['code'] != index.code
                or values['market'] != str(index.eastmoney_market) or values['name'] != index.name
                or values['decimal'] != '2' or not isinstance(values['klines'], list)):
            raise ActivityError('source_identity_mismatch')
        rows = {}
        if len(values['klines']) != len(span.dates):
            raise ActivityError('source_date_mismatch')
        for i, (expected, line) in enumerate(zip(span.dates, values['klines'], strict=True)):
            day, _, _, _, _, lots, amount, _ = line.split(',')
            if day != expected:
                raise ActivityError('source_date_mismatch')
            quantity(lots, amount)
            rows[day] = dict(volume=lots, amount=amount, locator=f'data.klines[{i}]')
        return rows
    except ActivityError:
        raise
    except (SnapshotError, ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
        raise ActivityError('invalid_source_response') from exc


def history_inputs(runtime, series, price, window):
    """补充请求只覆盖原始来源是国证且量额尚缺的连续日期。"""
    store, index = runtime.store, get_index(series)
    required = set()
    if price is None:
        # 周期计划在价格发布前预留。用同一日期规划器，只有预计采用国证的日期需要补量额。
        from ..storage import index_store
        from ..overview_klines import price_plan
        current = index_store.read_snapshot(runtime.options.root, index)
        price, _ = index_store.update_inputs(runtime.options.root, index, window, current)
        for gap, sources in price_plan(index, window, price['calendar_dates'] if price else ()):
            if 'cnindex' in sources:
                required.update(gap.dates)
    if price:
        required.update(r['trade_date'] for ref in price['evidence'] if ref['source'] == 'cnindex' for r in ref['rows'])
    required.intersection_update(window.dates)
    if not required:
        return [], []
    previous = store.latest_index(series)
    saved, covered = [], set(window.dates) - required
    if previous:
        latest = store.fixed(previous)
        if latest['source_policy_version'] != ACTIVITY_POLICY:
            return saved, missing_ranges(window, covered)
        versions = [previous]
        if window.start < latest['calendar_dates'][0]:
            versions.extend(pid for pid, _, _ in store.earlier(series, ACTIVITY_POLICY, window.start, latest['calendar_dates'][0]))
        for pid in versions:
            if required <= covered:
                break
            value = latest if pid == previous else store.fixed(pid)
            receipts = {(r['object_id'], r['url']): r for observation in store.observations(pid, value)
                        for r in observation['sources']}
            for ref in value['sources']:
                if ref['source'] != 'eastmoney':
                    continue
                span = original_range(index, 'eastmoney', ref['url'])
                if not (required - covered).intersection(span.dates):
                    continue
                receipt = receipts.get((ref['object_id'], ref['url']))
                if not receipt:
                    raise ActivityError('activity_observation_invalid')
                item = Original('eastmoney', store.original(ref['object_id']), ref['url'],
                                receipt['started_at'], receipt['completed_at'])
                covered.update(_earlier(index, item))
                saved.append(item)
    return saved, missing_ranges(window, covered)


def obtain(runtime, series, price, window, lease):
    from dataclasses import replace
    from ..index_series_fetch import FetchInterrupted, fetch_bounded
    index = get_index(series)
    obtained = _exchange_originals(runtime.store, price)
    saved, gaps = history_inputs(runtime, series, price, window)
    obtained.extend(saved)
    from . import fetch
    fetch.preflight(runtime.options, len(gaps), len(gaps) * fetch.MAX_BYTES, lease)
    for span in gaps:
        try:
            if lease is None:
                result = fetch.earlier_quantity(index, span, runtime.options, runtime.cancel)
            else:
                result = fetch_bounded(runtime.options.root, index, 'eastmoney', span, lease.row['id'],
                                       budget=replace(runtime.parent._series_budget, lease=lease),
                                       guard=runtime.parent.check_write_paths, stop=runtime.cancel, quantity_only=True)
            item = Original('eastmoney', result.content, result.url, result.started_at, result.completed_at)
            _earlier(index, item)
            obtained.append(item)
        except FetchInterrupted:
            raise ActivityError('activity_cancelled')
        except (ActivityError, SnapshotError, OSError) as exc:
            # 官方价格已独立发布。未取到的量额显式留缺，下次只补这些日期。
            run_log.event('activity.history_failed', asset=series, kind='eastmoney', first=span.start, last=span.end, error=exc)
    return obtained


def bound_rows(index, window, price, items):
    """交易所量额逐行核对价格原件，历史补充量额只按标识和日期绑定。"""
    refs = {x.object_id: x for x in items}
    if len(refs) != len(items):
        raise ActivityError('price_binding_unverifiable')
    rows, earlier, used = {}, set(), set()
    try:
        for record in price['evidence']:
            if record['source'] == 'cnindex' and exchange(index) == 'szse':
                earlier.update(row['trade_date'] for row in record['rows'])
                continue
            key = record['object_id']
            item = refs[key]
            if (item.source, item.url) != (record['source'], record['url']):
                raise ActivityError('source_identity_mismatch')
            used.add(key)
            original = {r.locator: r for r in candles(index, item.source, load(item.content, source=True), window)}
            for expected in record['rows']:
                candle = original[expected['locator']]
                day = candle.day
                if day in rows or expected['trade_date'] != day:
                    raise ActivityError('source_date_mismatch')
                quantity(candle.volume, candle.amount)
                rows[day] = (dict(ohlc=dict(zip(FIELDS, candle.prices)), volume=candle.volume,
                                  amount=candle.amount, locator=candle.locator), item)
        for item in items:
            if item.source != 'eastmoney':
                continue
            for day, raw in _earlier(index, item).items():
                if day not in earlier:
                    continue
                if day in rows:
                    raise ActivityError('source_date_mismatch')
                rows[day] = raw, item
                used.add(item.object_id)
    except ActivityError:
        raise
    except (SnapshotError, ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
        raise ActivityError('price_binding_unverifiable') from exc
    if used != set(refs) or rows.keys() | earlier != set(window.dates) or window.end not in rows:
        raise ActivityError('price_binding_unverifiable')
    return price['evidence'], rows
