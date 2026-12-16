"""仅用合成响应，仍经过真实出站规划、计数、原件登记、重放和发布。"""
from contextlib import contextmanager, ExitStack
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
from unittest.mock import patch
import json

from pmi.market_data import ActivityOptions, index_series_fetch, history_config
from pmi.market_data.activity import fetch
from pmi.market_data.activity.model import ActivityError
from pmi.market_data.index_history_calendar import overview_window, TradingRange
from pmi.market_data.index_series_contract import Original, source_url, canonical
from pmi.market_data.periodic_budget import PeriodicOptions, ManualGrant, initialize
from pmi.service_config import ServiceConfig
from sqlite_fixture import initialize as initialize_sqlite
from test_index_series_contract import originals
from test_periodic_budget import Clock
from test_three_market import original

OPTIONS = PeriodicOptions(manual=ManualGrant('2026-12-13', '2026-11-06'))


def service(root: Path, clock, *, new=True):
    if new:
        initialize_sqlite(root)
        initialize(root, root)
    config = ServiceConfig(root, 18080, ('http://127.0.0.1:18081',),
                           activity_options=ActivityOptions(root), periodic_options=OPTIONS)
    market = config.market_data
    market._periodic.budget.clock = market._activity_runtime.clock = clock
    return config


def price_response(index, source, span, stamp, recent=None):
    if source == 'sse':
        body = dict(code=index.code, total=len(span.dates), begin=0, end=len(span.dates),
                    kline=[[int(d.replace('-', '')), 100.0049, 110.005, 90, 105.1234, 52, 105.32] for d in span.dates])
    elif source == 'szse':
        days = recent or span.dates
        body = dict(code=0, data=dict(code=index.code, name=index.name,
            picupdata=[[d, 100, 105.12, 90, 110.01, 0, 0, '5.2E+1', 105.32] for d in days],
            picdowndata=[[d, 52, 0] for d in days]))
    elif source in ('cnindex', 'csindex'):
        return replace(originals(index, span)[0], started_at=stamp, completed_at=stamp)
    elif source == 'eastmoney':
        body = dict(rc=0, data=dict(code=index.code, name=index.name, market=index.eastmoney_market, decimal=2,
            klines=[f"{d},100.00,105.12,110.01,90.00,52,105.32,1" for d in span.dates]))
    else:
        raise AssertionError(source)
    return Original(source, json.dumps(body, ensure_ascii=False).encode(), stamp, stamp, source_url(index, source, span))


def price_items(index, window):
    from pmi.market_data.overview_klines import price_plan
    return tuple(price_response(index, source, span, window.end+'T08:00:00Z')
                 for span, sources in price_plan(index, window) for source in sources)


def report(exchange, day):
    item = original(exchange, day)
    if exchange == 'sse' and day <= '2021-12-24':
        labels = ['1', '2'] + (['48'] if day >= '2019-07-22' else [])
        item = replace(item, content=canonical({'result': [
            dict(CAL_DATE=day+' 00:00:00', PRODUCT_TYPE=code, TX_AMOUNT='1' if code != '2' else '999')
            for code in labels]}))
    if exchange == 'szse' and day < '2021-04-06':
        body = json.loads(item.content)
        body[0]['data'][1]['lbmc'] = '创业板'
        body[0]['data'].extend([dict(lbmc='中小板', cjje='2.00'), dict(lbmc='主板B股', cjje='999.00')])
        item = replace(item, content=canonical(body))
    return item


@contextmanager
def synthetic(clock, requests, *, years=3, fail=None, intervene=None):
    def transfer(index, source, span, entry, stop):
        requests.append((index.code, source, span.start, span.end))
        days = overview_window(clock(), index.index_id).dates[-200:] if source == 'szse' else None
        item = price_response(index, source, span, clock().isoformat(), days)
        return intervene(index, item) if intervene else item

    def daily(target, headers, mime, content, limit, cancel):
        query = parse_qs(urlsplit(target).query)
        if 'HQJSRQ' in query:
            exchange, day = 'bse', datetime.strptime(query['HQJSRQ'][0], '%Y%m%d').date().isoformat()
        elif 'txtQueryDate' in query:
            exchange, day = 'szse', query['txtQueryDate'][0]
        else:
            exchange, day = 'sse', (query.get('SEARCH_DATE') or query['searchDate'])[0]
        requests.append((exchange, day))
        if fail and fail(exchange, day):
            raise ActivityError('source_identity_mismatch')
        item = report(exchange, day)
        assert item.url == target
        content.extend(item.content)

    with ExitStack() as stack:
        stack.enter_context(patch.object(history_config, 'HISTORY_YEARS', years))
        stack.enter_context(patch.object(index_series_fetch, '_transfer', transfer))
        stack.enter_context(patch.object(fetch, '_read', daily))
        stack.enter_context(patch.object(fetch, 'monotonic', side_effect=iter(range(0, 5000000, 30))))
        yield
