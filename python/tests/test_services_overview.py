"""从空库完整跑一轮三年四指数与三所日报，随后只续缺项。"""

from datetime import date, datetime, timedelta
from decimal import Decimal

from pmi.services import overview
from pmi.sources import mairui
from pmi.store import read
from pmi.store.database import BEIJING

from test_services import Isolated, bar, interval


class Market(Isolated):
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
