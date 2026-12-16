"""手动总览跨日等待。只替换来源、时钟，使用隔离库和实际服务入口。"""
from collections import Counter
from dataclasses import replace
from datetime import datetime, timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from http_test_support import ReadClient
from periodic_fixture import activity_original, price_originals, seed
from pmi.api import create_app
from pmi.market_data import ActivityOptions, MarketData, index_series_fetch, overview_update, periodic_budget, run_log
from pmi.market_data.activity import fetch
from pmi.market_data.activity.model import ActivityError, MARKET
from pmi.market_data.index_catalog import get_index, OVERVIEW_IDS
from pmi.market_data.index_history_calendar import closed_window, trading_range, overview_window
from overview_history_fixture import price_items, price_response
from pmi.market_data.index_series_contract import build_manifest, canonical
from pmi.market_data.storage import Database, index_store
from pmi.market_data.storage.validation import check_activity, check_price
from pmi.service_config import ServiceConfig
from sqlite_fixture import initialize, price_writer
from test_index_series_contract import changed, change_east_price
from test_index_series_runtime import state
from test_overview_manual import OPTIONS, PATH
from test_periodic_budget import Clock
from test_three_market import original


DAY = '2026-12-14'
SPAN = trading_range(DAY, DAY)


def save_response(root, index, job, items):
    """模拟早一单取得原件后，因为同组其他指数未齐而未发布。"""
    with price_writer(root):
        for item in items:
            key = index_store.write_object(root, item.content)
            index_store.record_original(root, index, dict(index_id=index.index_id, job_id=job, source=item.source,
                url=item.url, object_id=key, started_at=item.started_at, completed_at=item.completed_at, published_at=None))


class PendingCloseTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory(dir='/private/tmp')
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def test_reuse_requires_latest_job_matching_both_sources_after_close(self):
        initialize(self.root)
        index = get_index(OVERVIEW_IDS[1])
        pair = price_originals(index, SPAN)

        def retained():
            return index_store.unpublished_pairs(self.root, index, [SPAN])

        with patch.object(index_store, 'datetime', SimulatedTime):
            save_response(self.root, index, 'early', [replace(item, started_at=DAY+'T06:59:00Z') for item in pair])
            self.assertFalse(retained())
            save_response(self.root, index, 'one', pair)
            self.assertEqual(tuple(retained().values()), pair)
            self.assertFalse(index_store.unpublished_pairs(self.root, index, [trading_range('2026-12-11', DAY)]))
            save_response(self.root, index, 'two', pair[:1])
            self.assertFalse(retained())
            wrong = changed(pair, 1, lambda body: change_east_price(body, 0, 2, '107.00'))
            save_response(self.root, index, 'three', wrong)
            self.assertFalse(retained())

    def _pending_index(self, *, missing_volume=0):
        """单独构造最后一个交易日未齐的深市指数，真实写锁和账本都启用。"""
        initialize(self.root)
        index = get_index(OVERVIEW_IDS[1])
        now = Clock('2026-12-14T09:30:00')()
        # 旧原值量额的回放仍用当年的双源快照，其余测试使用新官方单源。
        window = closed_window(now) if missing_volume else overview_window(now, index.index_id)
        items = price_originals(index, window) if missing_volume else price_items(index, window)
        with price_writer(self.root), patch.object(index_store, 'datetime', SimulatedTime):
            index_store.publish(self.root, index, window, build_manifest(index, window, items), items,
                                dict(state(index), target_start=window.start, target_end=window.end))
        if missing_volume:
            self._seed_partial_volume(index.index_id, window, missing_volume)
        periodic_budget.initialize(self.root, self.root)
        data = MarketData(self.root, {}, activity_options=ActivityOptions(self.root), periodic_options=OPTIONS)
        self.addCleanup(data.close_updates)
        clock = data._periodic.budget.clock = Clock('2026-12-15T09:59:58')
        return data, index, clock

    def _seed_partial_volume(self, series, window, missing):
        """沿用旧量额入口生成缺少末尾明细的原件，再启用手动总览。"""
        previous = MarketData(self.root, {}, activity_options=ActivityOptions(self.root, write_series=(series,)))
        try:
            target = previous.read_daily(series)['snapshot']['snapshot_id']
            initial = activity_original(previous, series, list(window.dates))
            doc = json.loads(initial.content)
            doc['total'] = 0
            del doc['data']['data'][-missing:]
            with patch.object(fetch, 'fetch', return_value=replace(initial, content=canonical(doc))):
                result = previous.activity('start', series, 'earlier',
                    dict(price_snapshot_id=target, expected_activity_id=None), 'fixture', 'fixture')
            self.assertEqual(result['state'], 'completed')
        finally:
            previous.close_updates()

    @staticmethod
    def _empty_price(index, source, span, entry, stop):
        item = price_response(index, source, span, DAY+'T08:00:00Z')
        doc = json.loads(item.content)
        doc['data']['picupdata'], doc['data']['picdowndata'] = [], []
        return replace(item, content=canonical(doc))

    def test_cutoff_tries_once_at_deadline_keeps_old_version_and_does_not_duplicate_market(self):
        data, index, clock = self._pending_index()
        records = []
        def advance(seconds):
            self.assertEqual(seconds, 2)
            clock.set('2026-12-15T10:00:00')
            return False

        with (patch.object(overview_update, 'OVERVIEW_IDS', (index.index_id,)),
              patch.object(overview_update, '_activity', return_value=('no_new_data', 'unchanged')) as market,
              patch.object(index_series_fetch, '_transfer', side_effect=self._empty_price) as transfer,
              patch.object(data._periodic.stop, 'wait', side_effect=advance) as wait):
            data.update_overview('fixture', 'fixture', lambda *args: records.append(args))
        self.assertEqual(wait.call_count, 1)
        self.assertEqual(transfer.call_count, 2)
        self.assertEqual(market.call_count, 1)
        self.assertEqual(market.call_args.args[2], MARKET)
        self.assertEqual(records[-1][1], 'failed')
        self.assertIn('深交所尚未返回 ' + DAY, records[-1][2])
        self.assertIsNone(data._periodic.budget.status()['active'])
        self.assertEqual(data.latest_date(index.index_id), '2026-12-11')
        with Database(self.root).read() as conn:
            self.assertEqual([row[0] for row in conn.execute("SELECT result FROM data_update_record")], ['failed'])

    def test_stop_while_pending_releases_lease_and_never_starts_another_request(self):
        data, index, _ = self._pending_index()
        stop = data._periodic.stop
        def cancel(seconds):
            self.assertIsNone(data._periodic.budget.status()['active'])
            with Database(self.root).writer():
                stop.set()
            return True

        with (patch.object(overview_update, 'OVERVIEW_IDS', (index.index_id,)),
              patch.object(overview_update, '_activity', return_value=('no_new_data', 'unchanged')),
              patch.object(index_series_fetch, '_transfer', side_effect=self._empty_price) as transfer,
              patch.object(stop, 'wait', side_effect=cancel),
              self.assertRaisesRegex(periodic_budget.BudgetError, 'periodic_stopped')):
            data.update_overview('fixture', 'fixture', lambda *args: None)
        self.assertEqual(transfer.call_count, 1)
        self.assertEqual(data.latest_date(index.index_id), '2026-12-11')
        self.assertEqual([row['success'] for row in data._periodic.budget.read()['attempts']], [False])

    def test_volume_completion_uses_received_rows_not_url_end_or_total(self):
        data, index, clock = self._pending_index(missing_volume=2)
        clock.set('2026-12-14T09:30:00')
        window = closed_window(clock())
        series = index.index_id
        runtime = data._activity_runtime
        target = data.read_daily(series)['snapshot']['snapshot_id']
        self.assertEqual(runtime.current(series, target)['missing_dates'], list(window.dates[-2:]))
        calls = []
        def read(url, headers, mime, content, limit, event):
            query = parse_qs(urlsplit(url).query)
            days = list(trading_range(query['startDate'][0], query['endDate'][0]).dates)
            calls.append(days)
            doc = json.loads(activity_original(data, series, days).content)
            doc['total'] = 0
            if len(calls) == 1:
                doc['data']['data'].pop()
            content.extend(canonical(doc))

        def update():
            return overview_update._activity(data, data._periodic, series, window, 'fixture', 'fixture', None)

        with patch.object(fetch, '_read', read):
            with self.assertRaisesRegex(ActivityError, 'close_not_ready'):
                update()
            self.assertEqual(runtime.current(series, target)['missing_dates'], [window.end])
            self.assertEqual(update()[0], 'success')
            self.assertEqual(update()[0], 'no_new_data')
        self.assertEqual(calls, [list(window.dates[-2:]), [window.end]])
        db = Database(self.root)
        with db.read() as conn:
            check_activity(db, conn, runtime.current(series, target)['activity_id'])

    def test_one_click_across_midnight_releases_writer_reuses_official_rows_and_finishes_only_the_gaps(self):
        seed(self.root, '2026-12-12', market=MARKET)
        root = self.root/'data'
        first, delayed, other, last = OVERVIEW_IDS
        index = get_index(first)
        save_response(root, index, 'earlier', [price_response(index, 'sse', SPAN, DAY+'T08:00:00Z')])
        config = ServiceConfig(root, 18080, ('http://127.0.0.1:18081',),
                               activity_options=ActivityOptions(root), periodic_options=OPTIONS)
        app = create_app(config)
        self.addCleanup(app.state.updates.close)
        data = config.market_data
        clock = Clock('2026-12-14T23:59:55')
        coordinator = data._periodic
        coordinator.budget.clock = data._activity_runtime.clock = clock
        client = ReadClient.__new__(ReadClient)
        client.app, client.config = app, config
        client.headers = {'host':config.authority, 'origin':config.allowed_origins[0], 'x-wolf-client':'1',
                          'x-wolf-expected-instance':app.state.boundary.instance, 'x-wolf-expected-config':config.index_config_id}
        sent, checks, records = Counter(), [], []
        reports = {item.url: item for item in (original(m, DAY) for m in ('sse', 'szse', 'bse'))}
        waiting, resume = Event(), Event()

        def price(index, source, span, entry, stop):
            self.assertEqual(span.dates, SPAN.dates)
            key = index.index_id, source
            sent[key] += 1
            if key == (delayed, 'szse') and sent[key] == 1:
                return self._empty_price(index, source, span, entry, stop)
            return price_response(index, source, span, DAY+'T08:00:00Z')

        def activity(target, headers, mime, content, limit, cancel):
            self.assertIn(target, reports)
            sent['market'] += 1
            content.extend(reports[target].content)

        def wait(seconds):
            checks.append(seconds)
            if len(checks) == 1:
                waiting.set()
                if not resume.wait(30):
                    raise AssertionError('未能完成中途只读检查')
                clock.set('2026-12-15T00:00:05')
            else:
                raise AssertionError('不应再次等待')
            return False

        def post(key):
            return client.request(PATH, 'POST', headers={'content-type':'application/json','x-wolf-request-id':key}, body=b'{}')

        def status():
            return client.request(PATH+'?request_id=overnight').json()

        with (patch.object(index_series_fetch, '_transfer', price), patch.object(fetch, '_read', activity),
              patch.object(index_store, 'datetime', SimulatedTime), patch('pmi.market_data.after_close.now', lambda: clock().isoformat()),
              patch.object(coordinator.stop, 'wait', wait),
              patch.object(run_log, 'event', side_effect=lambda name, **kw: records.append((name, kw)))):
            receipt = post('overnight')
            self.assertEqual(receipt.status, 202)
            try:
                self.assertTrue(waiting.wait(45), status())
                current = status()
                self.assertEqual(current['state'], 'running')
                self.assertIn('00:00:05', current['stage'])
                self.assertEqual([r['name'] for r in current['results']], ['沪深北三市成交额'])
                self.assertEqual(current['results'][0]['state'], 'success')
                self.assertEqual([data.latest_date(code) for code in OVERVIEW_IDS], ['2026-12-11'] * 4)
                self.assertIsNone(coordinator.budget.status()['active'])
                with Database(root).writer():
                    self.assertEqual(post('overnight').json(), receipt.json())
                    self.assertEqual(post('other').status, 409)
            finally:
                resume.set()
                app.state.updates._overview_thread.join(60)
            completed = status()
            self.assertEqual(completed['state'], 'completed', completed)
            self.assertEqual(len({item['name'] for item in completed['results']}), 6)
            self.assertEqual([x['updated_dates'] for x in completed['results'] if x['name'] == '四指数行情'], [[DAY]])
            self.assertEqual(checks, [10])
            self.assertEqual(sent, Counter({'market': 3, (delayed, 'szse'): 2, (other, 'szse'): 1, (last, 'sse'): 1}))
            self.assertEqual([kw['kind'] for name, kw in records if name == 'overview.wait'], ['prices'])
            ledger = coordinator.budget.read()
            self.assertEqual(len(ledger['attempts']), sum(sent.values()))
            self.assertEqual(sum(row['success'] is False for row in ledger['attempts']), 1)
            self.assertEqual(set(ledger['days']), {DAY, '2026-12-15'})
            self.assertFalse(any(row['state'] == 'running' for row in ledger['batches']))

        db = Database(root)
        with db.read() as conn:
            self.assertEqual([row[0] for row in conn.execute("SELECT result FROM data_update_record WHERE module='index_daily'")],
                             ['success'])
            for code in OVERVIEW_IDS:
                price_id = data.read_daily(code)['snapshot']['snapshot_id']
                self.assertEqual(data.latest_date(code), DAY)
                check_price(db, conn, price_id)
                current = data._activity_runtime.current(code, price_id)
                self.assertEqual(current['missing_dates'], [])
                check_activity(db, conn, current['activity_id'])
            check_activity(db, conn, data._activity_runtime.current(MARKET, DAY)['activity_id'])


class SimulatedTime(datetime):
    @classmethod
    def now(cls, tz=None):
        return datetime(2026, 12, 15, tzinfo=timezone.utc).astimezone(tz)
