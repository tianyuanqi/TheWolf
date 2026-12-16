"""固定量额事实生成与重放；不持久化衍生结果，不混接来源精度。"""
from __future__ import annotations

from decimal import Context, Decimal, ROUND_HALF_UP, localcontext
from .model import ActivityError, BINDING, Fact, INDEX_IDS, MARKET, MARKETS, Original, Rule, Snapshot, VERSION, number, source_number, rule, identifier
from .sources import parse_index, raw_dates
from ..overview_policy import PRICE_POLICY, ACTIVITY_POLICY
from ..history_config import HISTORY_LIMIT
from pmi.market_data.index_history_calendar import from_manifest_window
from pmi.market_data.index_catalog import get_index
from pmi.market_data.index_series_contract import original_range


def missing(series: str, kind: str, reason: str, *, policy: Rule | None = None) -> Fact:
    policy = policy or rule(series)
    return {'value': None, 'unit': '股' if kind == 'volume' else '元', 'reason': reason,
            'raw_value': None, 'raw_unit': policy.volume_unit or 'not_applicable' if kind == 'volume' else policy.amount_unit,
            'source_quantum': '1' if kind == 'volume' else policy.amount_quantum, 'object_id': None, 'locator': None}


def fact(series: str, kind: str, raw: str | None, original: Original, locator: str, *, policy: Rule | None = None) -> Fact:
    """按固定源刻度十进制转换；未准入时永不输出有效值。"""
    policy = policy or rule(series)
    if not policy.admitted:
        return missing(series, kind, 'source_unverified', policy=policy)
    if raw is None:
        return missing(series, kind, 'source_missing', policy=policy)
    with localcontext(Context(prec=48, rounding=ROUND_HALF_UP)):
        value = source_number(raw, integer=kind == 'volume')
        quantum = Decimal('1' if kind == 'volume' else policy.amount_quantum)
        if value % quantum:
            raise ActivityError('source_precision_mismatch')
        scale = 100 if kind == 'volume' and policy.volume_unit == '手' else 1
        normalized = value * (Decimal(10)**8 if kind == 'amount' and policy.amount_unit == '亿元' else scale)
        result = missing(series, kind, 'source_missing', policy=policy)
        result.update(value=format(normalized, '.0f' if kind == 'volume' else '.2f'), reason=None,
                      raw_value=raw, object_id=original.object_id, locator=locator)
        return result


def index_manifest(series: str, price: dict, original: Original | list[Original], *, policy_version: str | None = None) -> Snapshot:
    """按日绑定该根 K 线的真实原件，支持老整段和逐段补齐的价格版本。"""
    if series not in INDEX_IDS or price['instrument']['id'] != series:
        raise ActivityError('price_binding_unverifiable')
    dayk = price.get("source_policy_version") == PRICE_POLICY
    if dayk != (policy_version == ACTIVITY_POLICY):
        raise ActivityError("price_binding_unverifiable")
    policy = rule(series) if policy_version is None else rule(series, policy_version)
    window = from_manifest_window(price)
    identifier(price['snapshot_id'])
    index = get_index(series)
    originals = [original] if isinstance(original, Original) else original
    if dayk:
        from .dayk import bound_rows
        primary, parsed = bound_rows(index, window, price, originals)
    else:
        primary = [s for s in price['evidence'] if s['source'] == index.provider]
        parsed = {}
    prices = {r['trade_date']: (r, s['object_id']) for s in primary for r in s['rows']}
    for item in () if dayk else originals:
        dates = window.dates
        if len(primary) > 1 and index.provider == 'csindex':
            dates = original_range(index, index.provider, item.url).dates
        if index.provider == 'cnindex':
            dates = raw_dates(item.url)
            if dates[-1] > window.end or dates[-1] < window.start:
                raise ActivityError('source_date_mismatch')
        for row in parse_index(series, item, list(dates)):
            day = row['trade_date']
            if window.start <= day <= window.end:
                if day in parsed or (index.provider == 'csindex' and len(originals) > 1 and item.object_id != prices[day][1]):
                    raise ActivityError('price_binding_unverifiable')
                parsed[day] = row, item
    rows, comparisons = [], []
    for day in window.dates:
        raw, item = parsed.get(day, (None, None))
        if raw is not None and any(raw[k] is not None for k in ('volume', 'amount')):
            price_row, price_object = prices[day]
            try:
                same = dayk and item.source == 'eastmoney' or all(
                    number(raw['ohlc'][k]) == number(price_row['raw_values'][k]) for k in ('open', 'high', 'low', 'close'))
            except (KeyError, TypeError, ActivityError) as error:
                raise ActivityError('price_binding_unverifiable') from error
            if not same:
                raise ActivityError('price_values_mismatch')
            comparison = {'trade_date': day, 'price_locator': price_row['locator'], 'activity_locator': raw['locator']}
            if dayk or len(primary) > 1:
                comparison.update(price_object_id=price_object, activity_object_id=item.object_id)
            comparisons.append(comparison)
        rows.append({'trade_date': day, **{kind: fact(series, kind, raw[kind], item, raw['locator'], policy=policy) if raw else
                     missing(series, kind, 'source_missing' if policy.admitted else 'source_unverified', policy=policy) for kind in ('volume', 'amount')}})
    last_price = prices[window.end][1]
    last_activity = parsed.get(window.end, (None, originals[-1]))[1].object_id
    return {'schema_version': VERSION, 'series_id': series, 'price_snapshot_id': price['snapshot_id'],
            'anchor_date': window.anchor_date, 'window': window.as_dict(), 'calendar_version': window.calendar_version,
            'calendar_dates': list(window.dates), 'completion_basis': window.completion_basis, 'source_policy_version': policy.version, 'parser_version': 'activity-parser-v1',
            'pit_grade': 'latest_only', 'currency': 'CNY', 'source_scope': policy.scope,
            'source_revision_relation': 'unknown', 'source_revision_id': None,
            'binding': {'version': BINDING, 'price_object_id': last_price, 'activity_object_id': last_activity,
                        'relation': 'same_source_object' if last_price == last_activity else 'different_source_objects',
                        'comparison': 'instrument_and_date' if dayk else 'exact_available_values_match', 'rows': comparisons},
            'sources': [{'source': item.source, 'object_id': item.object_id, 'url': item.url} for item in originals], 'rows': rows}


def market_manifest(anchor: str, window: dict, calendar_version: str, calendars: dict[str, list[str] | None],
                    components: dict[str, dict[str, list[Fact]]]) -> Snapshot:
    """三市固定日历与原分项；未知市场不借沪深日历，合计留给读取计算。"""
    if set(calendars) != set(MARKETS) or set(components) != set(MARKETS):
        raise ActivityError('calendar_unknown')
    dates = sorted(set(day for values in calendars.values() if values is not None for day in values))
    if not dates or len(dates) > HISTORY_LIMIT or dates[0] < window['start'] or dates[-1] > window['end']:
        raise ActivityError('calendar_unknown')
    rows = []
    for day in dates:
        values = {}
        for market in MARKETS:
            if not rule(market).admitted:
                values[market] = [missing(market, 'amount', 'source_unverified')]
            elif calendars[market] is None or day not in calendars[market]:
                values[market] = [missing(market, 'amount', 'calendar_unknown')]
            else:
                values[market] = components[market].get(day, [missing(market, 'amount', 'source_missing')])
        rows.append({'trade_date': day, 'components': values})
    return {'schema_version': VERSION, 'series_id': MARKET, 'price_snapshot_id': None, 'anchor_date': anchor,
            'window': window, 'calendar_version': calendar_version, 'calendar_dates': dates, 'market_calendars': calendars,
            'source_policy_version': 'activity-source-policy-v1', 'parser_version': 'activity-parser-v1',
            'pit_grade': 'latest_only', 'currency': 'CNY', 'source_scope': 'SSE-main-A+STAR;SZSE-main-A+ChiNext;BSE-stocks',
            'source_revision_relation': 'unknown', 'source_revision_id': None, 'binding': None, 'sources': [], 'rows': rows}


def market_from_originals(window, originals: list[Original]) -> Snapshot:
    """重放已核日期的沪市日报；深北证据不足保持未知，不能猜导出日期或单位。"""
    from .sources import market_url, sse_parts
    dates = list(window.dates)
    components = {m: {} for m in MARKETS}
    calendars = {m: dates if m == 'sse' and rule(m).admitted else None for m in MARKETS}
    members = []
    for original in originals:
        if original.source != 'sse' or not rule('sse').admitted:
            raise ActivityError('source_unverified')
        matching = [day for day in dates if original.url == market_url('sse', day)]
        if len(matching) != 1 or matching[0] in components['sse']:
            raise ActivityError('source_date_mismatch')
        day = matching[0]
        parts = sse_parts(original.content, day)
        components['sse'][day] = [fact('sse', 'amount', value, original, 'result[PRODUCT_CODE='+code+']') for code, value in parts]
        members.append({'source': 'sse', 'object_id': original.object_id, 'url': original.url})
    result = market_manifest(window.anchor_date, window.as_dict(), window.calendar_version, calendars, components)
    result['sources'] = sorted(members, key=lambda m: m['url'])
    result['completion_basis'] = window.completion_basis
    return result
