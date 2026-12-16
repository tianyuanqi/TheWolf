"""手动总览使用独立 SQLite 和合成来源，实际经过授权、HTTP、增量解析和发布。"""
from datetime import datetime
from email.message import Message
from io import BytesIO
from threading import Barrier, Event
from urllib.error import HTTPError
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from http_test_support import ReadClient
from periodic_fixture import price_originals, seed, transport
from pmi.api import create_app
from pmi.market_data import ActivityOptions, MarketData, SnapshotError, index_series_fetch as price_fetch
from pmi.market_data.index_catalog import OVERVIEW_IDS, get_index
from pmi.market_data.index_history_calendar import closed_window, trading_range
from pmi.market_data.index_series_contract import canonical, source_url
from pmi.market_data.activity import fetch
from pmi.market_data.activity.model import ActivityError, MARKET, MARKET_MAX_BYTES
from test_index_series_fetch import Process
from pmi.market_data.periodic_budget import Budget, BudgetError, ManualGrant, PeriodicOptions, initialize, MIB
from pmi.service_config import ServiceConfig
from sqlite_fixture import initialize as initialize_sqlite
from test_periodic_budget import Clock
from test_three_market import original


OPTIONS = PeriodicOptions(manual=ManualGrant('2026-12-13', '2026-11-06'))
PATH = '/api/overview-update/run'


class OverviewTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(dir='/private/tmp')
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def test_limits(self):
        initialize_sqlite(self.root)
        initialize(self.root, self.root)
        clock = Clock('2026-12-13T07:00:00')
        budget = Budget(self.root, self.root, OPTIONS, clock)
        plan = [('market', MARKET_MAX_BYTES)] * 81
        with self.assertRaisesRegex(BudgetError, 'periodic_daily_exhausted'):
            budget.begin(plan, target='other', automatic=False)
        lease = budget.begin(plan, target='manual-overview:activity:' + MARKET, automatic=False)
        lease.charge(*plan[0])
        lease.finish('periodic_update_failed')
        clock.set('2026-12-14T07:00:00')
        other = Budget(self.root, self.root, OPTIONS, clock)
        # 原累计上限、日限、月限及累计字节均不能拦截显式手动补缺。
        batch = other.begin(plan * 7, target='manual-overview:activity:' + MARKET, automatic=False)
        first = batch.charge(*plan[0])
        batch.settle(first, 100, True)
        batch.finish()
        batch = other.begin([('test', MIB)] * 40, target='manual-overview:index:2026-12-14', automatic=False)
        attempt = batch.charge('test', MIB)
        batch.settle(attempt, None, False, retry=True)
        self.assertEqual(len(batch.row['remaining']), 40)
        with self.assertRaisesRegex(BudgetError, 'periodic_receipt_invalid'):
            batch.settle(attempt, None, False, retry=True)
        with self.assertRaisesRegex(BudgetError, 'periodic_unplanned_request'):
            batch.charge('other', MIB)
        batch.finish()
        self.assertEqual(other.status()['daily']['requests'], 2)
        for target in ('manual-overview:activity:other', 'manual-overview:index:2026-12-15',
                       'manual-overview:index:2026-11-31', 'manual-overview:index'):
            with self.assertRaisesRegex(BudgetError, 'periodic_plan_invalid'):
                other.begin(plan, target=target, automatic=False)
        with self.assertRaisesRegex(BudgetError, 'periodic_disabled'):
            other.begin(plan, target='manual-overview:activity:' + MARKET, automatic=True)
        old = dict(since='2026-12-13', first_day='2026-11-06', index_requests=16,
                   activity_requests=120, daily_requests=136)
        self.assertEqual(ManualGrant.parse(old), OPTIONS.manual)
        self.assertEqual(OPTIONS.public()['manual'], dict(since=old['since'], first_day=old['first_day']))
        with self.assertRaises(ValueError):
            ManualGrant.parse(dict(old, index_requests=True))

    def test_cancelling_while_a_local_writer_is_busy_leaves_no_attempt_or_lease(self):
        database = initialize_sqlite(self.root)
        initialize(self.root, self.root)
        budget = Budget(self.root, self.root, OPTIONS, Clock('2026-12-14T17:00:00'))
        cancel = Event()
        target = 'manual-overview:activity:' + MARKET
        with database.writer():
            # 未指定等待的入口仍排斥其他写者。
            with self.assertRaisesRegex(BudgetError, 'periodic_busy'):
                budget.begin([], target=target, automatic=False)
            with patch.object(cancel, 'wait', return_value=True) as waited:
                with self.assertRaises(InterruptedError):
                    budget.begin([], target=target, automatic=False, cancel=cancel)
                waited.assert_called_once()
        self.assertEqual(budget.read()['batches'], [])
        self.assertEqual(budget.read()['attempts'], [])
        lease = budget.begin([], target=target, automatic=False, cancel=cancel)
        lease.finish()
        self.assertIsNone(budget.status()['active'])

    def test_transient_index_reply_retries_only_one_source_without_pre_wait(self):
        initialize_sqlite(self.root)
        initialize(self.root, self.root)
        clock = Clock('2026-12-14T17:00:00')
        budget = Budget(self.root, self.root, OPTIONS, clock)
        index = get_index(OVERVIEW_IDS[0])
        dates = trading_range('2026-12-14', '2026-12-14')
        originals = price_originals(index, dates)
        plan = [(source_url(index, source, dates), MIB) for source in index.sources]
        lease = budget.begin(plan, target='manual-overview:index:2026-12-14', automatic=False)
        self.addCleanup(lease.finish)
        sent = []
        def respond(cmd, **kwargs):
            child = Process()
            source = cmd[cmd.index('--source')+1]
            sent.append(source)
            output = Path(cmd[-1])
            child.returncode = 0
            if len(sent) == 2:
                child.returncode = 1
                (output/'failure.json').write_bytes(canonical(dict(code="source_disconnected")))
            else:
                raw = next(x.content for x in originals if x.source == source)
                if len(sent) == 3:
                    import json
                    doc = json.loads(raw)
                    doc["data"]["klines"] = []
                    raw = canonical(doc)
                (output/'original').write_bytes(raw)
                (output/'receipt.json').write_bytes(canonical(dict(bytes=len(raw), complete=True, completed_at=price_fetch._now())))
            return child
        stop = Event()
        with lease.task.use(), patch.object(price_fetch.subprocess, "Popen", respond), patch.object(stop, "wait", return_value=False) as wait:
            for item in originals:
                got = price_fetch.fetch_bounded(self.root, index, item.source, dates, 'synthetic',
                                                budget=price_fetch.NetworkBudget(lease=lease), stop=stop)
                self.assertEqual(got.content, item.content)
            self.assertEqual([call.args[0] for call in wait.call_args_list], [0.5, 1.5])
        lease.finish()
        self.assertEqual(sent, [index.sources[0], *[index.sources[1]]*3])
        self.assertEqual([x["success"] for x in budget.read()["attempts"]], [True, False, False, True])

    def test_manual_index_rejection_does_not_retry(self):
        initialize_sqlite(self.root)
        initialize(self.root, self.root)
        budget = Budget(self.root, self.root, OPTIONS, Clock('2026-12-14T17:00:00'))
        index = get_index(OVERVIEW_IDS[1])
        dates = trading_range('2026-12-14', '2026-12-14')
        source = index.sources[1]
        lease = budget.begin([(source_url(index, source, dates), MIB)], target='manual-overview:index:2026-12-14', automatic=False)
        self.addCleanup(lease.finish)
        def rejected(cmd, **kwargs):
            child = Process()
            child.returncode = 1
            (Path(cmd[-1])/'failure.json').write_bytes(canonical(dict(code="source_http_rejected", status=403)))
            return child
        with lease.task.use(), patch.object(price_fetch.subprocess, "Popen", side_effect=rejected) as popen:
            with self.assertRaisesRegex(SnapshotError, "source_http_rejected") as error:
                price_fetch.fetch_bounded(self.root, index, source, dates, 'synthetic', budget=price_fetch.NetworkBudget(lease=lease))
            self.assertEqual(error.exception.upstream_status, 403)
            popen.assert_called_once()
        self.assertEqual(lease.row["remaining"], [])

    def test_three_exchanges_overlap_resume_without_repeating_completed_days(self):
        initialize_sqlite(self.root)
        initialize(self.root, self.root)
        data = MarketData(self.root, {}, activity_options=ActivityOptions(self.root), periodic_options=OPTIONS)
        self.addCleanup(data.close_updates)
        runtime, budget = data._activity_runtime, data._periodic.budget
        runtime.clock = budget.clock = Clock('2026-12-14T18:00:00')
        window = closed_window(runtime.clock())
        replies = {item.url:item for item in (original(m, window.end) for m in ('sse', 'szse', 'bse'))}
        pending = [(url, item.source, window.end) for url, item in replies.items()]
        plan = [(url, MARKET_MAX_BYTES) for url in replies]
        barrier, sent = Barrier(3), []
        class Response(BytesIO):
            status = 200
            def __init__(self, item):
                super().__init__(item.content)
                self.url = item.url
                self.headers = Message()
                self.headers['Content-Type'] = 'application/json'
            def geturl(self):
                return self.url
        def request(req, timeout):
            item = replies[req.full_url]
            sent.append(item.source)
            if len(sent) <= 3:
                barrier.wait(5)
                if item.source == 'szse':
                    raise HTTPError(req.full_url, 403, '', {}, None)
            elif len(sent) == 4:
                raise TimeoutError()
            return Response(item)
        with patch.object(fetch, "build_opener") as opener, patch.object(runtime.cancel, "wait", return_value=False) as wait:
            opener.return_value.open.side_effect = request
            lease = budget.begin(plan, target='manual-overview:activity:' + MARKET, automatic=False)
            try:
                with self.assertRaisesRegex(ActivityError, "source_http_rejected"):
                    runtime._daily_reports(window, pending, lease, None)
            finally:
                lease.finish('periodic_update_failed')
            self.assertCountEqual(sent, ['sse', 'szse', 'bse'])
            self.assertIsNone(runtime.current(MARKET, window.anchor_date))
            lease = budget.begin(plan, target='manual-overview:activity:' + MARKET, automatic=False)
            try:
                self.assertEqual(runtime._daily_reports(window, pending, lease, None).keys(), replies.keys())
            finally:
                lease.finish()
            self.assertEqual(sent[3:], ['szse', 'szse'])
            self.assertEqual([call.args[0] for call in wait.call_args_list if call.args[0]], [0.5])
            attempts = budget.read()['attempts']
            self.assertEqual((len(attempts), sum(x['success'] for x in attempts)), (5, 3))

    def test_daily_empty_response_recovers_or_preserves_the_missing_day_without_retrying_wrong_dates(self):
        from dataclasses import replace
        initialize_sqlite(self.root)
        initialize(self.root, self.root)
        budget = Budget(self.root, self.root, OPTIONS, Clock('2026-12-14T18:00:00'))
        day = '2026-12-14'
        for market in ('sse', 'szse', 'bse'):
            valid, empty = original(market, day), original(market, day, empty=True)
            wrong = replace(valid, content=original(market, '2026-12-11').content)
            cancel = Event()
            lease = budget.begin([(valid.url, MARKET_MAX_BYTES)]*3, target='manual-overview:activity:' + MARKET,
                                 automatic=False)
            self.addCleanup(lease.finish)
            def answer(target, headers, mime, content, limit, event):
                self.assertEqual(target, valid.url)
                content.extend(next(responses).content)

            def run():
                return fetch.fetch(market+'-a-json', [day], ActivityOptions(self.root), cancel, lease=lease)

            responses = iter([empty, valid, empty, empty, empty, empty, wrong])
            with self.subTest(market=market), patch.object(fetch, "_read", side_effect=answer) as read, \
                    patch.object(cancel, "wait", return_value=False):
                self.assertEqual(run().content, valid.content)
                self.assertEqual(read.call_count, 2)
                self.assertEqual(run().content, empty.content)
                self.assertEqual(read.call_count, 6)
                with self.assertRaises(ActivityError):
                    run()
                self.assertEqual(read.call_count, 7)
            lease.finish()
            self.assertEqual([row["success"] for row in budget.read()["attempts"][-7:]],
                             [False, True, False, False, False, False, False])

    def test_manual_http(self):
        seed(self.root, '2026-12-11', market=MARKET)
        root = self.root/'data'
        config = ServiceConfig(root, 18080, ('http://127.0.0.1:18081',),
                               activity_options=ActivityOptions(root), periodic_options=OPTIONS)
        app = create_app(config)
        self.addCleanup(app.state.updates.close)
        data = config.market_data
        clock = Clock('2026-12-13T07:00:00')
        data._periodic.budget.clock = data._activity_runtime.clock = clock
        client = ReadClient.__new__(ReadClient)
        client.app, client.config = app, config
        client.headers = {'host':config.authority, 'origin':config.allowed_origins[0], 'x-wolf-client':'1',
                          'x-wolf-expected-instance':app.state.boundary.instance, 'x-wolf-expected-config':config.index_config_id}
        app.state.updates.start_startup()
        self.assertIsNone(app.state.updates._startup_thread)
        self.assertEqual(client.request(PATH+'?request_id=first').json()['state'], 'unknown')
        def post(key, body=b'{}'):
            return client.request(PATH, 'POST', headers={'content-type':'application/json','x-wolf-request-id':key},body=body)
        self.assertEqual(post('first', b'{"days":3}').status, 422)
        self.assertEqual(data._periodic.budget.read()['attempts'], [])
        obtain = fetch.fetch
        def simulated(series, days, options, cancel, *, lease):
            if not series.endswith('-a-json'):
                return obtain(series, days, options, cancel, lease=lease)
            item = original(series.split('-')[0], days[0])
            charged = lease.charge(item.url, MARKET_MAX_BYTES)
            lease.settle(charged, len(item.content), True)
            return item
        class SimulatedTime(datetime):
            @classmethod
            def now(cls, tz=None):
                return datetime.fromisoformat('2026-12-15T00:00:00+08:00').astimezone(tz)

        # 任务开始与提交都使用模拟时间，不能让真实日历越过固定的提交时刻。
        with transport(data), patch.object(fetch, 'fetch', simulated), \
                patch('pmi.market_data.after_close.now', lambda: clock().isoformat()), \
                patch('pmi.market_data.storage.index_store.datetime', SimulatedTime):
            for key in ('first', 'repeat', 'close'):
                if key == 'close':
                    clock.set('2026-12-14T15:30:00')
                if key == 'first':
                    # 模拟点击时恰逢本地写入。只在出站前等待，不重提订单。
                    waiting = Event()
                    stop = data._periodic.stop
                    original_wait = stop.wait
                    def wait_for_writer(seconds):
                        waiting.set()
                        return original_wait(seconds)
                    with data._database.writer(), patch.object(stop, 'wait', wait_for_writer):
                        response = post(key)
                        self.assertTrue(waiting.wait(5))
                        self.assertEqual(data._periodic.budget.read()['attempts'], [])
                else:
                    response = post(key)
                self.assertEqual(response.status, 202, response.body)
                self.assertEqual(post(key).json(), response.json())
                app.state.updates._overview_thread.join(120)
                result = client.request(PATH+'?request_id='+key).json()
                self.assertEqual(result['state'], 'completed', result)
                self.assertEqual(len(result['results']), 6)
                self.assertEqual(result['results'][0]['updated_dates'],
                                 {'first':['2026-12-11'], 'repeat':[], 'close':['2026-12-14']}[key])
                self.assertEqual(data._periodic.budget.status()['daily']['requests'], 7)
