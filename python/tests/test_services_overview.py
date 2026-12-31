"""总览合并更新、四指数与三所日报、锚点和首页观察池。"""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from decimal import Decimal
from http.client import RemoteDisconnected
from threading import Event
from unittest.mock import patch

from pmi.services import Preview, etf, overview
from pmi.services.common import days
from pmi.services.planning import Work
from pmi.sources import Request, https, mairui
from pmi.store import facts, read, write
from pmi.store.database import BEIJING
from pmi.store.originals import save_original

from test_services import CORE_POOL, A, C, ETF, STOCK, Isolated, bar, interval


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
        if req.target not in ("SH", "SZ", "BJ"):
            return super().reply(req)
        stamp = req.params["date"]
        if req.target == "SH":
            return dict(result=[dict(TRADE_DATE=stamp, PRODUCT_CODE=k, TRADE_AMT="1.23") for k in ("01", "03")])
        if req.target == "SZ":
            meta = dict(catalogid="1803_sczm", tabkey="tab1", subname=stamp,
                        cols=dict(lbmc="证券类别", cjje="成交金额(亿元)"))
            return [dict(metadata=meta, data=[dict(lbmc=k, cjje=2) for k in ("主板A股", "创业板A股")])]
        if req.target == "BJ":
            return ('null([{"rq":"' + stamp + '","xxzrlx":"2","hqcjje":"0"}])').encode()

    def _staggered_close(self):
        """1 月 30 日全部到齐，31 日 15:58 只有场内价和沪深日报。"""
        self.at = self.at.replace(day=30)
        prior = self.at.date()
        dates = days(A, prior)
        self.responses["mairui.hsindex.history"] = lambda req: [bar(d, 100 + dates.index(d)) for d in interval(req)]

        def shares(req):
            data = self.reply(req)
            data["result"][0]["TOT_VOL"] = 100 + dates.index(date.fromisoformat(req.params["date"]))
            return data

        self.responses["sse.JJGM_SEARCH_L"] = shares
        with patch.object(self.app, "window", return_value=(A, prior)):
            self.assertEqual(self.app.update_overview().status, "succeeded")
        self.at = self.at.replace(day=31, hour=15, minute=58)
        today = self.at.date()
        with write(self.root) as db:
            price = save_original(db, source="sse.yunhq", fetched_at=self.at, body=b"price")
            for sid in CORE_POOL:
                facts.append(db, facts.FactKey("SH", today, sid[:6], "price"), facts.EtfDaily(close=Decimal(2)),
                             original=price, published_at=today)
            for market in ("SH", "SZ"):
                obj = save_original(db, source=market.lower() + ".turnover", fetched_at=self.at, body=market.encode())
                facts.append(db, facts.FactKey(market, today), facts.MarketTurnover(amount_yuan=Decimal(1)),
                             original=obj, published_at=today)
        return prior, today

    def test_staggered_close_preserves_cards_anchors_and_in_progress_periods(self):
        prior, today = self._staggered_close()
        with read(self.root) as db:
            self.assertEqual(overview.timestamps(db, A, today), (prior, self.at.isoformat()))
            self.assertEqual(overview.index_dates(db, A, today), dict.fromkeys(overview.INDEX_ORDER, prior))
            direct = overview.chart(db, "000001.SH", A, today, period="month")
            self.assertEqual((direct.latest_date, direct.bars[-1].date), (prior, prior))
        save = self.app.save_overview_anchors
        low = save(sync=True, sid="000001.SH", slot="low", date=A)
        saved = save(sync=True, sid="000001.SH", slot="high", date=prior.replace(day=29))
        for sid in overview.INDEX_ORDER:
            self.assertEqual(low.items[sid].low_return_pct, 20)
            self.assertEqual(saved.items[sid].high_return_pct, Decimal(100) / 119)
        for period in ("day", "week", "month"):
            with self.subTest(period=period):
                data = self.app.market(period)
                self.assertEqual((data["as_of"], data["updated_at"]), (prior, self.at.isoformat()))
                self.assertEqual(data["anchors"], saved)
                for chart in data["indices"].values():
                    self.assertEqual((chart.latest_date, chart.bars[-1].date, chart.bars[-1].close), (prior, prior, 120))
                    self.assertEqual(chart.day_change_pct, Decimal(100) / 119)
                self.assertEqual((data["turnover"][-1].date, data["turnover_bars"][-1].date), (prior, prior))
                self.assertIsNotNone(data["turnover_bars"][-1].amount_yuan)
                pct = data["turnover_percentile"]
                self.assertEqual((pct.as_of, pct.percentile, pct.ratio_20d), (prior, 100, 1))
                team = data["national_team"]
                self.assertEqual((team.as_of, team.valid_count, team.day_yuan), (prior, 4, 80000))
                self.assertEqual([m.flow_yuan for m in team.members], [20000] * 4)
                self.assertEqual(team.totals, {n: etf.Total(80000 * n, n, n) for n in (5, 20)})
                self.assertEqual(team.daily[-1].date, prior)

    def test_lagging_index_and_unpublished_tail_use_their_own_closes(self):
        prior, today = self._staggered_close()
        with write(self.root) as db:
            obj = save_original(db, source="mairui.hsindex.history", fetched_at=self.at, body=b"today")
            for sid in overview.INDEX_ORDER:
                code, market = sid.split(".")
                value = Decimal(121)
                row = facts.IndexPrice(open=value, high=value, low=None if code == "000688" else value, close=value)
                facts.append(db, facts.FactKey(market, today, code), row, original=obj, published_at=today)
        saved = self.app.save_overview_anchors(sync=True, sid="000688.SH", slot="low", date=A)
        self.assertEqual([a.low_return_pct for a in saved.items.values()], [21, 21, 21, 20])
        with read(self.root) as db:
            team = overview.national_team(db, A, today, "day")
            self.assertEqual(team.daily[-1], overview.OverviewFlowPoint(today, None))
            focus = self.app.flows()["daily"][-2]
            self.assertEqual((team.valid_count, team.day_yuan), (focus.valid_flow, focus.flow_yuan))
        for period in ("day", "week", "month"):
            with self.subTest(period=period):
                data = self.app.market(period)
                self.assertEqual(data["as_of"], today)
                self.assertEqual(data["anchors"], saved)
                lag = data["indices"]["000688.SH"]
                self.assertEqual((lag.latest_date, lag.bars[-1].date, lag.day_change_pct),
                                 (prior, prior, Decimal(100) / 119))
                self.assertEqual(data["turnover_percentile"].as_of, prior)
                self.assertEqual(data["turnover_bars"][-1].date, today)
                self.assertIsNone(data["turnover_bars"][-1].amount_yuan)
                team = data["national_team"]
                self.assertEqual((team.as_of, team.day_yuan, team.totals[20].amount_yuan), (prior, 80000, 1600000))
                self.assertEqual(team.daily[-1], overview.OverviewFlowPoint(today, None))
        high = self.app.save_overview_anchors(sync=True, sid="000001.SH", slot="high", date=today)
        self.assertIsNone(high.items["000688.SH"].high_return_pct)
        self.assertEqual(high.items["000001.SH"].high_return_pct, 0)

    def test_turnover_can_lead_indices_and_price_alone_never_dates_flows(self):
        prior, today = self._staggered_close()
        with write(self.root) as db:
            obj = save_original(db, source="bj.turnover", fetched_at=self.at, body=b"BJ")
            facts.append(db, facts.FactKey("BJ", today), facts.MarketTurnover(amount_yuan=Decimal(0)),
                         original=obj, published_at=today)
        data = self.app.market()
        self.assertEqual((data["as_of"], data["turnover"][-1].date), (prior, prior))
        self.assertEqual(data["turnover_percentile"].as_of, today)
        with patch.object(self.app, "window", return_value=(today, today)):
            only_today = self.app.market()
        self.assertIsNone(only_today["as_of"])
        self.assertTrue(all(not c.bars and c.latest_date is None for c in only_today["indices"].values()))
        self.assertEqual(only_today["turnover_bars"][-1].amount_yuan, 2)
        team = only_today["national_team"]
        self.assertEqual((team.as_of, team.valid_count, team.day_yuan), (None, 0, None))
        self.assertTrue(all(m.flow_yuan is None for m in team.members))
        self.assertEqual(team.totals, {n: etf.Total(None, 0, n) for n in (5, 20)})

    def test_full_window_then_retry_only_one_market_and_cross_holiday(self):
        self.at = datetime(2027, 2, 4, 17, tzinfo=BEIJING)
        def daily(req):
            if req.params["date"] == "2027-02-04":
                raise TimeoutError()
            return self.reply(req)

        self.responses["bj.turnover"] = daily
        plan = self.app.preview_overview()
        self.assertEqual(plan.targets, ("overview", *CORE_POOL))
        self.assertEqual(plan.estimated_requests, 12)
        self.assertFalse(self.calls)
        result = self.app.update_overview()
        self.assertEqual((result.status, result.sent_requests), ("partial", 12))
        self.assertEqual(self.sources[:4], ["mairui.hsindex.history"] * 4)
        self.assertEqual(set(self.sources), {"mairui.hsindex.history", "sh.turnover", "sz.turnover",
                         "bj.turnover", "mairui.jj.lsjz", "mairui.jj.jjgk", "sse.yunhq", "sse.JJGM_SEARCH_L"})
        self.assertEqual({sid for _, sid, _, _ in self.calls if sid not in (*mairui.INDICES, "SH", "SZ", "BJ")},
                         set(CORE_POOL))
        data = self.app.market()
        self.assertEqual(set(data["indices"]), set(mairui.INDICES))
        for chart in data["indices"].values():
            self.assertEqual(set(chart.bars[-1].averages), {5, 10, 20, 30, 60, 120, 180, 250})
            self.assertEqual(set(chart.bars[-1].averages.values()), {Decimal("10.123456")})
            self.assertEqual(chart.bars[-1].amount_averages, dict.fromkeys(overview.AVERAGES, Decimal("123.456")))
            self.assertEqual(chart.bars[-1].volume_averages, dict.fromkeys(overview.AVERAGES, Decimal(1)))
        self.assertEqual(data["turnover_bars"][-2].amount_averages, dict.fromkeys(overview.AVERAGES, 646000000))
        self.assertEqual(data["turnover_bars"][-1].amount_averages, dict.fromkeys(overview.AVERAGES))
        self.assertEqual(data["national_team"].totals[20], etf.Total(Decimal(0), 20, 20))
        self.assertIsNone(data["turnover"][-1].total_yuan)
        self.assertEqual(data["turnover"][-2].total_yuan, 646000000)
        self.responses.clear()
        self.calls.clear()
        self.assertEqual(self.app.retry(result.job_id).status, "succeeded")
        self.assertEqual(self.sources, ["bj.turnover"])
        self.assertEqual(self.app.market()["turnover"][-1].total_yuan, 646000000)
        # 缩短显示窗口，验证首日能使用本地预读补足均线和比较基数，且旧日不进入分位样本。
        with patch.object(self.app, "window", return_value=(self.at.date(), self.at.date())):
            short = self.app.market()
        self.assertEqual(len(short["turnover"]), 1)
        self.assertEqual(short["turnover_bars"][0].amount_averages[250], 646000000)
        self.assertEqual(short["turnover_percentile"].start, self.at.date())
        self.assertEqual(short["turnover_percentile"].sample_days, 1)
        self.assertEqual(short["turnover_percentile"].ratio_20d, 1)
        for chart in short["indices"].values():
            self.assertEqual(len(chart.bars), 1)
            self.assertEqual(chart.bars[0].averages[250], Decimal("10.123456"))
            self.assertEqual(chart.bars[0].amount_averages[250], Decimal("123.456"))
            self.assertEqual(chart.bars[0].volume_averages[250], 1)
        self.calls.clear()
        self.at = self.at.replace(day=15, hour=14)
        self.assertEqual(self.app.update_overview().status, "no_change")
        self.assertFalse(self.calls)
        self.at = self.at.replace(hour=15)
        self.assertEqual(self.app.update_overview().status, "succeeded")
        self.assertEqual(len(self.calls), 7 + 4 * len(CORE_POOL))
        for source, _, scope, _ in self.calls:
            if source == "mairui.jj.jjgk":
                self.assertEqual(scope, dict(end="2027-02-15"))
            elif source.startswith("mairui") or source == "sse.yunhq":
                self.assertEqual(scope, dict(start="2027-02-15", end="2027-02-15"))
            else:
                self.assertEqual(scope, dict(date="2027-02-15"))

    def test_home_pool_controls_update_scope_and_large_member_breakdown(self):
        # 缓存普通股票与非核心 ETF，再跨日。两者都有缺口，均不属于总览更新。
        self.app.update_catalog("stock")
        self.app.update_catalog("etf")
        for sid in (STOCK, ETF):
            self.assertEqual(self.app.update(sid).status, "succeeded")
        self.at += timedelta(days=1)
        self.calls.clear()
        members = (*CORE_POOL, "510111.SH", "510222.SH")
        changes = dict(zip(members, (1, -3, 4, -2, 5, -6)))

        def shares(req):
            result = self.reply(req)
            result["result"][0]["TOT_VOL"] = 100 + (changes[req.target] if req.params["date"] == str(C) else 0)
            return result

        self.responses["sse.JJGM_SEARCH_L"] = shares
        pool = self.app.create_pool("新首页", list(members))
        self.app.set_home_pool(pool.pool_id)
        with patch.object(self.app, "window", return_value=(A, C)):
            self.assertEqual(self.app.preview_overview().targets, ("overview", *sorted(members)))
            self.assertEqual(self.app.update_overview().status, "succeeded")
            self.assertFalse(any(sid in (STOCK, ETF) for _, sid, _, _ in self.calls))
            team = self.app.market()["national_team"]
        self.assertEqual((team.member_count, team.valid_count), (6, 6))
        self.assertEqual([m.flow_yuan for m in team.members[:4]], [-120000, 100000, 80000, -60000])
        self.assertEqual(team.other_yuan, -20000)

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
        self.assertEqual(self.app.preview_overview().estimated_requests, 5 + 2 * len(CORE_POOL))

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


class Cockpit(Isolated):
    def index_prices(self, dates, *, mixed=False):
        """按同一来源写合成事实，包含可按版本更正的日价。"""
        with write(self.root) as db:
            obj = save_original(db, source="mairui.hsindex.history", fetched_at=self.at, body=b"index")
            for i, day in enumerate(dates):
                price = Decimal(100 + i)
                unit = "股" if mixed and i >= 5 else "手"
                row = facts.IndexPrice(open=price, high=price, low=price, close=price,
                                       volume=Decimal("1.5"), volume_unit=unit,
                                       amount_yuan=None if mixed and i == 6 else Decimal("12.34567"))
                facts.append(db, facts.FactKey("SH", day, "000001"), row, original=obj, published_at=day)

    def test_anchor_sync_exact_day_version_and_restart(self):
        self.at = self.at.replace(day=10)
        dates = days(date(2024, 1, 2), self.at.date())
        empty = self.app.market()
        self.assertIsNone(empty["as_of"])
        self.assertTrue(empty["anchors"].sync)
        self.assertEqual(tuple(empty["indices"]), overview.INDEX_ORDER)
        self.assertEqual([m.tracking_index for m in empty["national_team"].members],
                         ["上证50", "沪深300", "中证500", "中证1000"])
        self.assertIsNone(empty["national_team"].as_of)
        with read(self.root) as db:
            self.assertIsNone(db.execute("SELECT 1 FROM user_prefs WHERE name='overview_anchors'").fetchone())
        self.index_prices(dates)
        with write(self.root) as db:
            obj = save_original(db, source="mairui.hsindex.history", fetched_at=self.at, body=b"revision")
            corrected = facts.IndexPrice(open=Decimal(80), high=Decimal(80), low=Decimal(80), close=Decimal(80))
            facts.append(db, facts.FactKey("SH", dates[0], "000001"), corrected, original=obj, published_at=dates[0])
        save = self.app.save_overview_anchors
        sid = "000001.SH"
        synced = save(sid=sid, slot="low", date=dates[0], sync=True)
        self.assertEqual([item.low_date for item in synced.items.values()], [dates[0]] * 4)
        self.assertEqual(synced.items[sid].low_close, 80)
        self.assertEqual(synced.items[sid].low_return_pct, Decimal("32.5"))
        self.assertIsNone(synced.items["000688.SH"].low_return_pct)
        self.assertEqual(save(sync=False).items, synced.items)
        weekend = date(2024, 1, 6)
        saved = save(sid=sid, slot="high", date=weekend, sync=False)
        self.assertIsNone(saved.items[sid].high_close)
        self.assertIsNone(saved.items[sid].high_return_pct)
        self.assertIsNone(saved.items["399001.SZ"].high_date)
        self.assertEqual(self.start().market("month")["anchors"], saved)
        saved = save(sid=sid, slot="low", date=None, sync=False)
        self.assertIsNone(saved.items[sid].low_date)
        self.assertEqual(saved.items["399006.SZ"].low_date, dates[0])
        self.assertTrue(all(not item.low_date for item in save(sid=sid, slot="low", sync=True).items.values()))
        self.assertFalse(self.calls)

    def test_price_amount_and_volume_windows_are_independent(self):
        dates = days(date(2024, 1, 2), date(2024, 1, 19))
        self.index_prices(dates, mixed=True)
        with read(self.root) as db:
            daily = overview.chart(db, "000001.SH", dates[0], dates[-1], show_from=dates[4]).bars
            week = overview.chart(db, "000001.SH", dates[0], dates[-1], period="week")
        self.assertEqual((daily[0].date, daily[0].from_date), (dates[4], dates[4]))
        self.assertEqual(daily[0].volume_averages[5], Decimal("1.5"))
        self.assertIsNone(daily[1].volume_averages[5])
        self.assertEqual(daily[1].amount_averages[5], Decimal("12.34567"))
        self.assertIsNone(daily[2].amount_averages[5])
        self.assertEqual(daily[5].volume_averages[5], Decimal("1.5"))
        self.assertIsNone(daily[6].amount_averages[5])
        self.assertEqual(daily[7].amount_averages[5], Decimal("12.34567"))
        self.assertEqual(daily[7].averages[10], Decimal("106.5"))
        self.assertEqual((week.bars[0].from_date, week.bars[0].date), (dates[0], dates[3]))
        self.assertIsNone(week.bars[1].volume)
        self.assertIsNone(week.bars[1].amount_yuan)
        self.assertEqual(week.day_change_pct, Decimal(100) / 112)
        self.assertEqual(len(week.daily_closes), len(dates))

    def test_day_change_never_skips_a_missing_previous_session(self):
        self.index_prices([A, C])
        with read(self.root) as db:
            for period in ("day", "week", "month"):
                chart = overview.chart(db, "000001.SH", A, date(2024, 1, 5), period=period)
                self.assertEqual(chart.latest_date, C)
                self.assertIsNone(chart.day_change_pct)

    def test_daily_percentile_natural_years_ties_missing_and_ratio(self):
        dates = days(date(2021, 2, 25), date(2024, 3, 1))
        rows = [overview.Turnover(day, {}, Decimal(2), {}) for day in dates]
        rows[-1] = overview.Turnover(dates[-1], {}, None, {})
        rows[-2] = overview.Turnover(dates[-2], {}, Decimal(0), {})
        pct = overview.turnover_percentile(rows)
        self.assertEqual((pct.as_of, pct.start), (date(2024, 2, 29), date(2023, 2, 28)))
        self.assertEqual(pct.ratio_20d, 0)
        self.assertEqual(pct.percentile, Decimal(100) / pct.sample_days)
        self.assertEqual(overview.turnover_percentile(rows, "3y").start, date(2021, 2, 28))
        for anchor in (None, dates[-1]):
            self.assertEqual(overview.turnover_percentile(rows, "anchor", anchor=anchor), pct)
        sample = overview.turnover_percentile(rows, "anchor", anchor=dates[-7])
        self.assertEqual((sample.effective_mode, sample.sample_days, sample.max_date), ("anchor", 6, dates[-3]))
        self.assertEqual((sample.p20_yuan, sample.p80_yuan, sample.min_yuan), (2, 2, 0))
        custom = overview.turnover_percentile(rows, "custom", start=dates[-8], end=dates[-3])
        self.assertEqual((custom.max_date, custom.min_date, custom.percentile, custom.ratio_20d),
                         (dates[-3], dates[-3], 100, 1))
        self.assertEqual(custom.avg_yuan, 2)
        empty = overview.turnover_percentile(rows, "custom", start=dates[-1], end=dates[-1])
        self.assertEqual((empty.sample_days, empty.percentile, empty.avg_yuan), (0, None, None))
        rows[-4] = overview.Turnover(dates[-4], {}, None, {})
        self.assertIsNone(overview.turnover_percentile(rows).ratio_20d)
        self.assertIsNone(overview.turnover_bars(rows, "week", dates[-10])[-1].amount_yuan)
        self.assertIsNone(overview.turnover_bars(rows, "month", dates[-10])[-2].amount_yuan)
        self.assertEqual(overview.turnover_bars(rows, "day", dates[-10])[-2].amount_yuan, 0)
        ranked = [overview.Turnover(on, {}, Decimal(v), {}) for on, v in zip(dates, [4, 0, 1, 5, 2, 2])]
        tied = overview.turnover_percentile(ranked)
        self.assertEqual((tied.percentile, tied.avg_yuan), (Decimal(400) / 6, Decimal(14) / 6))
        self.assertEqual((tied.p20_yuan, tied.p80_yuan), (1, 4))

    def test_percentile_start_matches_visible_sample_with_earlier_history(self):
        dates = days(date(2024, 1, 2), date(2024, 2, 2))
        rows = [overview.Turnover(day, {}, Decimal(10), {}) for day in dates]
        for mode in ("1y", "3y", "anchor", "custom"):
            with self.subTest(mode=mode):
                pct = overview.turnover_percentile(rows, mode, anchor=dates[0], start=dates[0],
                                                   end=dates[-1], show_from=dates[-3])
                self.assertEqual((pct.start, pct.sample_days, pct.ratio_20d), (dates[-3], 3, 1))
        inside = overview.turnover_percentile(rows, "anchor", anchor=dates[-2], show_from=dates[-3])
        self.assertEqual((inside.start, inside.sample_days), (dates[-2], 2))

    def test_pool_daily_subtotal_incomplete_periods_and_full_windows(self):
        self.at = self.at.replace(day=31)
        start = date(2024, 1, 2)
        with patch.object(self.app, "window", return_value=(start, self.at.date())):
            source = "sse.JJGM_SEARCH_L"
            def shares(req):
                if req.target == CORE_POOL[0] and req.params["date"] == "2024-01-30":
                    raise TimeoutError()
                return self.reply(req)
            self.responses[source] = shares
            result = self.app.execute(self.app.preview_flows())
            self.assertEqual(result.status, "partial")
            daily = self.app.market()["national_team"]
            self.assertEqual(daily.valid_count, 3)
            self.assertEqual(daily.day_yuan, self.app.flows()["daily"][-1].flow_yuan)
            self.assertEqual(daily.daily[-1].amount_yuan, 0)
            self.assertIsNone(daily.members[0].flow_yuan)
            self.assertEqual(daily.totals, {5: etf.Total(None, 3, 5), 20: etf.Total(None, 18, 20)})
            week = self.app.market("week")["national_team"]
            self.assertEqual(week.daily[-2].amount_yuan, 0)
            self.assertIsNone(week.daily[-1].amount_yuan)
            self.assertIsNone(self.app.market("month")["national_team"].daily[-1].amount_yuan)
            self.responses.clear()
            self.calls.clear()
            self.assertEqual(self.app.retry(result.job_id).status, "succeeded")
            self.assertEqual(self.sources, [source])
            done = self.app.market("week")["national_team"]
            self.assertEqual(done.daily[-1].amount_yuan, 0)
            self.assertEqual(done.totals[20], etf.Total(Decimal(0), 20, 20))
