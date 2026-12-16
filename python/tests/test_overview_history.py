"""行情总览新窗口与断点。用本地原件隔离重放，禁止真实取数。"""
from dataclasses import replace
from datetime import date
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pmi.market_data import SnapshotError, history_config, overview_transport
from pmi.market_data.activity import three_market
from pmi.market_data.activity.model import MARKET
from pmi.market_data.etf_query.history import window as etf_window
from pmi.market_data.index_catalog import OVERVIEW_IDS, get_index
from pmi.market_data.index_history_calendar import overview_window, saved_window
from pmi.market_data.index_series_contract import official_rows
from pmi.market_data.overview_klines import price_plan
from pmi.market_data.overview_policy import PRICE_POLICY
from pmi.market_data.stock_lookup.sources import price_start
from pmi.market_data.storage.validation import check_all
from pmi.market_data.treasury_yields.model import earliest
from overview_history_fixture import Clock, price_response, service, synthetic


class HistoryTest(unittest.TestCase):
    def test_windows_and_replay(self):
        now = Clock('2026-12-15T09:30:00')()
        for years, count, reports in ((3, 725, 2175), (5, 1211, 3633), (10, 2427, 6087)):
            with self.subTest(years=years), patch.object(history_config, "HISTORY_YEARS", years):
                win = overview_window(now)
                self.assertEqual((win.natural_start, win.end, len(win.dates)),
                                 (f'{2026-years}-12-15', '2026-12-14', count))
                calendars = three_market.calendars(win)
                self.assertEqual(sum(map(len, calendars.values())), reports)
                self.assertGreaterEqual(min(calendars['bse']), '2021-11-15')
                star = overview_window(now, 'sse:000688:price')
                self.assertEqual(star.start, max('2019-12-31', win.start))
                self.assertEqual(price_start(date(2026, 12, 14)), date(2026-years, 12, 15))
                self.assertEqual(etf_window(now, None, '2011-10-01'), (f'{2026-years}-12-14', '2026-12-14'))
                self.assertEqual(etf_window(now, '2025-01-03')[0], '2025-01-03')
                self.assertEqual(earliest('2026-12-14'), f'{2026-years}-12-14')
            self.assertEqual(saved_window(star.as_dict(), 'sse:000688:price'), star)
        self.assertEqual(history_config.history_start(date(2024, 2, 29), years=3), date(2021, 2, 28))
        for invalid in (1, True, 3.0, '5', 11):
            with patch.object(history_config, 'HISTORY_YEARS', invalid), self.assertRaises(ValueError):
                overview_window(now)

    def test_gap_plan_and_strict_official_rows(self):
        now = Clock('2026-12-15T10:00:00')()
        for code in OVERVIEW_IDS:
            index, window = get_index(code), overview_window(now, code)
            for missing in (window.dates[-21:], window.dates[-43:], window.dates[-28::9]):
                plan = price_plan(index, window, set(window.dates) - set(missing))
                self.assertEqual(tuple(day for gap, _ in plan for day in gap.dates), missing)
                self.assertEqual({s for _, sources in plan for s in sources}, {code.split(':')[0]})
                self.assertEqual(len(plan), 1 if len(missing) > 4 else len(missing))
            gap, sources = price_plan(index, window, window.dates[:-3])[0]
            item = price_response(index, sources[0], gap, now.isoformat())
            bars, proof = official_rows(index, gap, item)
            self.assertEqual(len(bars), 3)
            self.assertEqual(proof['source'], sources[0])
            for problem in ('identity', 'duplicate', 'short', 'high', 'volume', 'amount'):
                body = json.loads(item.content)
                block = body.get('data', body)
                rows = block.get('picupdata', block.get('kline'))
                if problem == 'identity':
                    block['code'] = '000000'
                elif problem == 'duplicate':
                    rows[1][0] = rows[0][0]
                elif problem == 'short':
                    rows.pop()
                elif problem == 'high':
                    rows[1][4 if item.source == 'szse' else 2] = 1
                elif problem == 'volume':
                    rows[1][-2] = 1.1
                else:
                    rows[1][-1] = -1
                with self.subTest(code=code, problem=problem), self.assertRaises(SnapshotError):
                    official_rows(index, gap, replace(item, content=json.dumps(body).encode()))

    def test_restart_only_fills_interrupted_report_and_earlier_volume(self):
        clock = Clock('2026-12-14T10:00:00')
        request_log = []
        stopped = ('szse', overview_window(clock()).dates[300])
        sz = 'szse:399001:price'

        def temporary_failure(index, item):
            if item.source == 'eastmoney' and index.index_id == sz:
                raise SnapshotError('source_timeout')
            return price_differs(index, item)

        def price_differs(index, item):
            if item.source != 'eastmoney':
                return item
            # 刻意把补量额机构的收盘点位改为不同值，不能把该点位写进价格或阻止入库。
            return replace(item, content=item.content.replace(b'105.12,', b'103.01,'))

        with TemporaryDirectory() as folder:
            root = Path(folder).resolve()

            def update(*, first=False):
                request_log.clear()
                results = {}
                def progress(label, *args):
                    if args:
                        results[label] = args[0]
                with synthetic(clock, request_log, fail=lambda m,d: first and (m,d) == stopped,
                               intervene=temporary_failure if first else price_differs):
                    config = service(root, clock, new=first)
                    market = config.market_data
                    try:
                        market.update_overview(config.index_config_id, 'local', progress)
                        for code in OVERVIEW_IDS:
                            saved = market.read_daily(code)['snapshot']
                            self.assertEqual(saved['source_policy_version'], PRICE_POLICY)
                            self.assertEqual(saved['verification']['mode'], 'official_only')
                            self.assertEqual(saved['calendar_dates'], list(overview_window(clock(), code).dates))
                            self.assertNotIn('eastmoney', {ref['source'] for ref in saved['evidence']})
                        saved = market.read_daily(sz)['snapshot']
                        current = market._activity_runtime.current(sz, saved['snapshot_id'])
                        self.assertEqual(bool(current['missing_dates']), first)
                        turn = market._activity_runtime.current(MARKET, overview_window(clock()).anchor_date)
                        self.assertEqual(turn is None, first)
                        if not first:
                            with market._database.read() as conn:
                                check_all(market._database, conn)
                    finally:
                        self.assertTrue(market.close_updates())
                return results

            with patch.object(overview_transport, "RETRY_DELAYS", (0, 0, 0)):
                first = update(first=True)
            self.assertEqual(first['四指数行情'], 'success')
            self.assertEqual(first['沪深北三市成交额'], 'failed')
            self.assertEqual(first['深证成指量额'], 'failed')
            self.assertEqual(first['创业板指量额'], 'success')
            self.assertEqual(sum(len(r) == 4 and r[1] != 'eastmoney' for r in request_log), 6)
            self.assertEqual(sum(r[:2] == ('399001','eastmoney') for r in request_log), 4)
            # 身份错误会停止该站本轮后续请求。其他站照常完成，重启后只允许取失败或未取的日期。
            received = {r for r in request_log if len(r) == 2 and r != stopped}
            calendars = three_market.calendars(overview_window(clock()))
            expected = {(m, d) for m, days in calendars.items() for d in days} - received
            self.assertEqual(expected, {('szse', d) for d in overview_window(clock()).dates[:301]})
            recovered = update()
            self.assertEqual(recovered['沪深北三市成交额'], 'success')
            self.assertEqual(request_log[0][:2], ('399001','eastmoney'))
            self.assertCountEqual(request_log[1:], expected)
            from pmi.market_data.storage import index_store
            from pmi.market_data.storage.activity_store import Store
            # 版本和逐日量额齐全时，不应再装配 K 线或数千份市场日报。
            with patch.object(index_store, 'read_snapshot', side_effect=AssertionError('重复装配价格')), \
                    patch.object(Store, 'fixed', side_effect=AssertionError('重复装配量额')):
                with synthetic(clock, request_log):
                    request_log.clear()
                    config = service(root, clock, new=False)
                    try:
                        results = []
                        config.market_data.update_overview(config.index_config_id, 'local',
                            lambda *args: results.append(args[1]) if len(args)>1 else None)
                        self.assertEqual(results, ['no_new_data'] * 6)
                    finally:
                        self.assertTrue(config.market_data.close_updates())
            self.assertEqual(request_log, [])
            clock.set('2026-12-15T10:00:00')
            self.assertEqual(set(update().values()), {'success'})
            self.assertEqual(len(request_log), 7)
            self.assertTrue(all(r[-1] == '2026-12-14' for r in request_log))
            self.assertFalse(any(r[1] == 'eastmoney' for r in request_log))


if __name__ == '__main__':
    unittest.main()
