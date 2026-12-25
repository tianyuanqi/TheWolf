"""从空库完整跑一轮三年四指数与三所日报，随后只续缺项。"""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from decimal import Decimal
from http.client import RemoteDisconnected
from threading import Event
from unittest.mock import patch

from pmi.services import Preview, overview
from pmi.services.common import days
from pmi.services.planning import Work
from pmi.sources import Request, https, mairui
from pmi.store import read
from pmi.store.database import BEIJING

from test_services import Isolated, bar, interval


class Market(Isolated):
    def plan(self, count):
        self.at = datetime(2026, 12, 24, 18, tzinfo=BEIJING)
        dates = days(date(2026, 1, 1), self.at.date())[-count:]
        self.assertEqual(len(dates), count)
        with patch.object(self.app, "window", return_value=(dates[0], dates[-1])):
            return self.app.preview_overview()

    def test_szse_threshold_counts_only_same_host(self):
        waits = []
        self.app = self.start(wait=lambda _, delay: waits.append(delay))
        self.assertEqual(self.app.execute(self.plan(45)).status, "succeeded")
        self.assertEqual(self.sources.count("sz.turnover"), 45)
        self.assertFalse(waits)

    def test_batch_shares_host_pacing_but_not_source_pause(self):
        waits = []
        self.app = self.start(wait=lambda _, delay: waits.append(delay))
        targets = ("159123.SZ", "159124.SZ")
        work = tuple(Work("etf", sid, self.at.date(), self.at.date(), nav=False) for sid in targets)
        plan = Preview(targets, 0, (), work, 46)

        def requests(db, item, **kwargs):
            source = "sz.first" if item.target == targets[0] else "sz.other"
            return [Request(source, item.target, "https://www.szse.cn/test", {"page": i},
                            lambda raw, at: (), empty_is_complete=True) for i in range(1, 24)]

        self.responses["sz.first"] = RemoteDisconnected()
        self.responses["sz.other"] = []
        with patch("pmi.services.planning.requests_for", requests), patch("pmi.services.runner.monotonic", return_value=0):
            result = self.app.execute(plan)
        self.assertEqual(self.sources, ["sz.first"] * 3 + ["sz.other"] * 23)
        self.assertEqual(waits, [1.2] * 25)
        self.assertIn("sz.first", result.reason)
        self.assertNotIn("sz.other", result.reason)

    def test_szse_spacing_and_extra_breaks_use_request_start_times(self):
        now = 0.0
        waits = []

        def wait(wake, seconds):
            nonlocal now
            waits.append((self.sources.count("sz.turnover"), round(seconds, 3)))
            now += seconds
            return wake.is_set()

        def daily(req):
            nonlocal now
            now += 0.2
            return self.reply(req)

        self.app = self.start(wait=wait)
        self.responses["sz.turnover"] = daily
        with patch("pmi.services.runner.monotonic", side_effect=lambda: now):
            self.assertEqual(self.app.execute(self.plan(82)).status, "succeeded")
        self.assertEqual(waits, [(n, 9.0 if n in (40, 80) else 1.0) for n in range(1, 82)])

    def _interrupt_pause(self, *, shutdown):
        waiting = Event()

        def wait(wake, delay):
            if delay >= 8:
                waiting.set()
                return wake.wait(delay)
            return False

        self.app = self.start(wait=wait)
        job = self.app.enqueue(self.plan(46)).job_id
        with patch("pmi.services.runner.monotonic", return_value=0), ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(self.app.run_queued, job)
            self.assertTrue(waiting.wait(timeout=5))
            if shutdown:
                self.app.stopping.set()
            else:
                self.assertEqual(self.app.cancel(job).status, "cancelling")
            result = future.result(timeout=1)
        self.assertEqual(result.status, "incomplete" if shutdown else "cancelled")
        self.assertTrue(result.retryable)
        self.assertEqual(self.sources.count("sz.turnover"), 40)
        self.assertEqual(len(self.app.details(job)), len(self.calls))
        self.calls.clear()
        self.assertEqual(self.start().retry(job).status, "succeeded")
        self.assertEqual(self.sources.count("sz.turnover"), 6)

    def test_cancel_immediately_interrupts_szse_pause(self):
        self._interrupt_pause(shutdown=False)

    def test_shutdown_immediately_interrupts_szse_pause(self):
        self._interrupt_pause(shutdown=True)

    def test_three_disconnects_pause_only_affected_source_and_retry_missing_days(self):
        def daily(req):
            if self.sources.count("sz.turnover") > 59:
                raise RemoteDisconnected()
            return self.reply(req)

        self.responses["sz.turnover"] = daily
        plan = self.plan(223)
        result = self.app.execute(plan)
        self.assertEqual((result.status, result.retryable, result.total), ("partial", True, plan.total))
        self.assertIn("sz.turnover", result.reason)
        self.assertIn("稍后重试", result.reason)
        self.assertEqual(self.sources.count("sz.turnover"), 62)
        self.assertEqual(self.sources.count("sh.turnover"), 223)
        self.assertEqual(self.sources.count("bj.turnover"), 223)
        self.assertEqual(result.total - result.completed, 164)
        failures = [r for r in self.app.details(result.job_id) if r["status"] == "failed"]
        self.assertEqual(len(failures), 3)
        self.assertTrue(all("RemoteDisconnected" in r["reason"] for r in failures))
        self.calls.clear()
        self.responses.clear()
        done = self.app.retry(result.job_id)
        self.assertEqual((done.status, done.retryable, done.completed), ("succeeded", False, plan.total))
        self.assertEqual(self.sources, ["sz.turnover"] * 164)
        self.assertEqual(done.sent_requests, result.sent_requests)

    @patch("pmi.sources.core.HTTPSConnection")
    def test_http_throttling_resets_on_success_or_unrelated_failure(self, connection):
        statuses = iter([429, 503, 200, 429, 503, 500, 503, 429, 503])
        response = connection.return_value.getresponse.return_value
        response.getheader.return_value = "60"

        def daily(req):
            response.status = next(statuses)
            return self.reply(req) if response.status == 200 else https(req, None)

        self.responses["sz.turnover"] = daily
        result = self.app.execute(self.plan(12))
        self.assertEqual(self.sources.count("sz.turnover"), 9)
        self.assertEqual(connection.return_value.request.call_count, 8)
        self.assertEqual(self.sources.count("bj.turnover"), 12)
        self.assertTrue(result.retryable)
        self.assertIn("限流", result.reason)
        self.assertIn("Retry-After", next(r["reason"] for r in self.app.details(result.job_id)
                                         if r["status"] == "failed"))
        # 再次熔断时，未轮到的原始失败记录仍须可续办，不得当成已补齐。
        self.calls.clear()
        self.responses["sz.turnover"] = RemoteDisconnected()
        self.assertTrue(self.app.retry(result.job_id).retryable)
        self.assertEqual(self.sources, ["sz.turnover"] * 3)
        self.calls.clear()
        self.responses.clear()
        self.assertEqual(self.app.retry(result.job_id).status, "succeeded")
        self.assertEqual(self.sources, ["sz.turnover"] * 11)

    def reply(self, req):
        if req.source == "mairui.hsindex.history":
            return [bar(d, "10.123456") for d in interval(req)]
        stamp = req.params["date"]
        if req.target == "SH":
            return dict(result=[dict(TRADE_DATE=stamp, PRODUCT_CODE=k, TRADE_AMT="1.23") for k in ("01", "03")])
        if req.target == "SZ":
            meta = dict(catalogid="1803_sczm", tabkey="tab1", subname=stamp,
                        cols=dict(lbmc="证券类别", cjje="成交金额(亿元)"))
            return [dict(metadata=meta, data=[dict(lbmc=k, cjje=2) for k in ("主板A股", "创业板A股")])]
        if req.target == "BJ":
            return ('null([{"rq":"' + stamp + '","xxzrlx":"2","hqcjje":"0"}])').encode()
        return super().reply(req)

    def test_full_window_then_retry_only_one_market_and_cross_holiday(self):
        self.at = datetime(2027, 2, 4, 17, tzinfo=BEIJING)
        def daily(req):
            if req.params["date"] == "2027-02-04":
                raise TimeoutError()
            return self.reply(req)

        self.responses["bj.turnover"] = daily
        self.assertEqual(self.app.preview_overview().estimated_requests, 4)
        self.assertFalse(self.calls)
        result = self.app.update_overview()
        self.assertEqual((result.status, result.sent_requests), ("partial", 4))
        data = self.app.market()
        self.assertEqual(set(data["indices"]), set(mairui.INDICES))
        for chart in data["indices"].values():
            self.assertEqual(set(chart.bars[-1].averages), {5, 10, 20, 30, 60, 120, 180, 250})
            self.assertEqual(set(chart.bars[-1].averages.values()), {Decimal("10.123456")})
        self.assertIsNone(data["turnover"][-1].total_yuan)
        self.assertEqual(data["turnover"][-2].total_yuan, 646000000)
        self.responses.clear()
        self.calls.clear()
        self.assertEqual(self.app.retry(result.job_id).status, "succeeded")
        self.assertEqual(self.sources, ["bj.turnover"])
        self.assertEqual(self.app.market()["turnover"][-1].total_yuan, 646000000)
        self.calls.clear()
        self.at = self.at.replace(day=15, hour=14)
        self.assertEqual(self.app.update_overview().status, "no_change")
        self.assertFalse(self.calls)
        self.at = self.at.replace(hour=15)
        self.assertEqual(self.app.update_overview().status, "succeeded")
        self.assertEqual(len(self.calls), 7)
        for source, _, scope, _ in self.calls:
            if source.startswith("mairui"):
                self.assertEqual(scope, dict(start="2027-02-15", end="2027-02-15"))
            else:
                self.assertEqual(scope, dict(date="2027-02-15"))

    def test_gap_breaks_day_week_month_and_planning_does_not_bridge(self):
        from pmi.sources import run
        from test_services import CERTS
        sid, first, last = "399006.SZ", date(2024, 1, 2), date(2024, 1, 31)
        self.at = self.at.replace(day=31)
        hole = first.replace(day=17)
        for a, b in ((first, hole - timedelta(days=1)), (hole + timedelta(days=1), last)):
            req = mairui.index_history(sid, a, b)
            self.assertEqual(run(self.root, req, self.send, certificates=CERTS).status, "succeeded")
        with read(self.root) as db:
            day = overview.chart(db, sid, first, last)
            week = overview.chart(db, sid, first, last, period="week")
            month = overview.chart(db, sid, first, last, period="month")
        self.assertEqual(day.missing, [hole])
        self.assertIsNone(next(r for r in day.bars if r.date.day == 18).averages[5])
        self.assertEqual([r.date.day for r in week.bars], [5, 12, 26, 31])
        self.assertEqual(month.bars, [])
        self.assertEqual(self.app.preview_overview().estimated_requests, 5)

    def test_ten_year_start_clamps_to_index_base_and_bj_open(self):
        from pmi.services.planning import Work, requests_for
        self.at = self.at.replace(year=2026)
        self.app.set_years(10)
        with read(self.root) as db:
            a, b = self.app.window(db)
            reqs = requests_for(db, Work("overview", "overview", a, b))
        # 1 月 3 日仍在休市，回推十年超出本地日历。窗口从日历首日开始，请求从首个交易日开始。
        self.assertEqual((a, b), (date(2016, 1, 1), date(2025, 12, 31)))
        self.assertEqual(next(r.params["start"] for r in reqs if r.target == "000001.SH"), "2016-01-04")
        self.assertEqual(next(r.params["start"] for r in reqs if r.target == "000688.SH"), "2019-12-31")
        self.assertEqual(min(r.params["date"] for r in reqs if r.target == "BJ"), "2021-11-15")
        self.assertFalse(self.calls)
