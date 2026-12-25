"""股票停牌、财务、估值和 F10 的隔离服务回归。"""

from datetime import date, datetime, timedelta
from decimal import Decimal

from pmi.services import finance
from pmi.services.common import quarters
from pmi.sources import f10
from pmi.store import read
from pmi.store.database import BEIJING

from test_services import A, B, C, STOCK, Isolated, bar, interval


class Stocks(Isolated):
    def setUp(self):
        super().setUp()
        self.app.update_catalog("stock")
        self.calls.clear()

    def test_suspension_only_on_focus_and_skips_ma_cap(self):
        self.at = self.at.replace(day=9)
        self.responses["mairui.hsstock.history"] = lambda req: [
            dict(t=str(on), sf=1, c=0, v=0, a=0) if on == B else bar(on, on.day) for on in interval(req)]
        self.app.update(STOCK)
        self.assertEqual(self.sources, ["mairui.hsstock.history", "mairui.hsstock.financial.capital"])
        page = self.app.stock_detail(STOCK, focus=B)
        chart = page["chart"]
        self.assertEqual(chart.suspended_on, B)
        self.assertEqual(chart.missing, [])
        self.assertEqual([r.date.day for r in chart.bars], [2, 4, 5, 8, 9])
        self.assertEqual(chart.bars[-1].averages[5], Decimal("5.6"))
        self.assertEqual(chart.bars[-1].previous_close, Decimal("9.8"))
        self.assertNotIn(B, [r.date for r in page["valuations"]])
        self.assertIsNone(self.app.stock_detail(STOCK, focus=C)["chart"].suspended_on)
        self.assertIsNone(self.app.stock_detail(STOCK)["chart"].suspended_on)
        self.assertEqual(self.app.stock_detail(STOCK, period="week")["chart"].bars[0].volume, 3)
        self.assertEqual(self.app.preview(STOCK).estimated_requests, 0)

    def test_interior_hole_retry_sends_only_that_day(self):
        self.at += timedelta(days=1)
        self.responses["mairui.hsstock.history"] = [bar(A), bar(C)]
        job = self.app.update(STOCK)
        self.assertEqual(job.status, "partial")
        self.assertEqual(self.app.stock_detail(STOCK)["chart"].missing, [B])
        self.responses.clear()
        self.calls.clear()
        self.assertEqual(self.app.retry(job.job_id).status, "succeeded")
        self.assertEqual(self.calls[0][2], dict(start=str(B), end=str(B)))
        self.assertEqual(len(self.calls), 1)

    def test_effective_day_and_latest_late_announcement_conflict_and_future(self):
        self.at = self.at.replace(day=5)
        self.responses["mairui.hsstock.financial.capital"] = [
            dict(bdrq=str(B), plrq=str(B), zgb=100),
            dict(bdrq=str(B), plrq=str(C), zgb=120),
            dict(bdrq=str(C), plrq=str(C), zgb=140),
            dict(bdrq="20240105", plrq="20240105", zgb=100),
            dict(bdrq="20240105", plrq="20240105", zgb=160),
            dict(bdrq="20240201", plrq="20240102", zgb=900)]
        self.app.update(STOCK)
        a, b, c, d = self.app.stock_detail(STOCK)["valuations"]
        self.assertIsNone(a.market_cap)
        self.assertEqual((b.market_cap, b.capital.basis.date, b.capital.basis.published_at), (1200, B, str(C)))
        self.assertEqual((b.capital.confirmation, c.capital.confirmation), ("事后公告确认", "事后公告确认"))
        self.assertEqual(c.market_cap, 1400)
        self.assertIsNone(d.market_cap)
        self.assertIn("冲突", d.reason)
        self.assertTrue(all(s.startswith("mairui.") for s in self.sources))

    def prepare_finance(self):
        self.at = datetime(2025, 8, 22, 18, tzinfo=BEIJING)
        periods = quarters(A, self.at.date())
        for name in ("income", "pershareindex", "cashflow", "balance"):
            values = []
            for on in periods:
                q = on.month // 3
                growth = 2 if on.year == 2025 else 1
                amount = 100 * q * growth
                public = str(on + timedelta(days=30)) if on != periods[-1] else "2025-08-21"
                values.append(dict(jzrq=str(on), plrq=public, yyzsr=amount, yysr=amount - q * 10,
                                   gsmgsyzzdjlr=amount // 10, jlrhfcjcx=amount // 20, jlr=18 * q,
                                   yycb=45 * q, jqjzcsyl=5 * q * growth, jbmgsy="0.25", mgjyhdxjl=3,
                                   jyhdcsdxjlxj=200, gsmgdqsyhj=500, zczj=1300, fzhj=700))
            self.responses["mairui.hsstock.financial." + name] = values
        self.responses["mairui.hscp.jnfh"] = []
        self.responses["sz.notices"] = dict(announceCount=1, data=[dict(secCode=[STOCK[:6]],
            title="2025年半年度报告", publishTime="2025-08-21 18:00:00",
            attachPath="/disc/disk03/finalpage/2025-08-21/a.pdf")])

    def test_financial_trend_ttm_same_day_cutoff_and_link(self):
        self.prepare_finance()
        preview = self.app.preview(STOCK, finance=True)
        self.assertEqual(preview.estimated_requests, 7)
        self.assertEqual(self.app.execute(preview).status, "succeeded")
        self.assertEqual(self.app.preview(STOCK, finance=True).estimated_requests, 0)
        trends = self.app.stock_detail(STOCK, annual=True)["trends"]
        self.assertEqual([t.period for t in trends], [date(2024, 12, 31), date(2025, 6, 30)])
        latest = trends[-1]
        self.assertTrue(latest.is_latest)
        self.assertEqual(len(latest.metrics), 8)
        self.assertEqual(latest.metrics["revenue"].value, 400)
        self.assertEqual(latest.metrics["revenue"].yoy, 100)
        self.assertEqual(latest.metrics["roe"].yoy, 10)
        self.assertEqual(latest.metrics["roe"].yoy_unit, "百分点")
        self.assertTrue(latest.links[0].endswith("/a.pdf"))
        page = self.app.stock_detail(STOCK, quarter=True)
        quarter = page["trends"][-1].metrics
        self.assertEqual([quarter[k].value for k in ("revenue", "parent", "adjusted")], [200, 20, 10])
        self.assertEqual(quarter["gross_margin"].value, Decimal(14500) / 190)
        self.assertEqual(quarter["net_margin"].value, Decimal(1800) / 190)
        for k in ("roe", "eps", "cash_per_share"):
            self.assertIsNone(quarter[k].value)
        with read(self.root) as db:
            bank = finance.trends(db, STOCK, industry="银行")[-1]
            self.assertIn("不适用", bank.metrics["gross_margin"].reason)
            self.assertIsNone(bank.metrics["gross_margin"].value)
        before, after = page["valuations"][-2:]
        self.assertEqual(before.date, date(2025, 8, 21))
        self.assertEqual(before.period, date(2025, 3, 31))
        self.assertEqual(after.period, date(2025, 6, 30))
        self.assertEqual(after.market_cap, 10000)
        self.assertEqual(after.pe_ttm.denominator, 60)
        self.assertEqual(after.pe_ttm.value, Decimal(10000) / 60)
        self.assertEqual(after.pb.value, 20)
        self.assertEqual(after.ps.value, Decimal(10000) / 560)

    def test_loss_zero_missing_and_bonus_are_not_zero_multiples(self):
        self.prepare_finance()
        self.responses["mairui.hsstock.financial.income"][-1].update(gsmgsyzzdjlr=-100, yysr=-180)
        self.responses["mairui.hsstock.financial.balance"][-1]["gsmgdqsyhj"] = None
        self.responses["mairui.hscp.jnfh"] = [dict(sdate="2025-08-20", rdate="2025-06-30",
                                                    cdate="2025-08-22", give=2, change=1)]
        self.app.update(STOCK, finance=True)
        row = self.app.stock_detail(STOCK)["valuations"][-1]
        self.assertIsNone(row.market_cap)
        self.assertIn("送转", row.reason)
        self.assertIn("亏损", row.pe_ttm.reason)
        self.assertIn("为零", row.ps.reason)
        self.assertIn("缺", row.pb.reason)
        self.assertTrue(all(v.value is None for v in (row.pe_ttm, row.pb, row.ps)))

    def test_optional_business_and_industry_no_repeat(self):
        self.at = self.at.replace(month=8, day=22)
        metric = dict(index_id="income", index_value=1, index_unit="万元", index_currency="CNY", account="50")
        group = dict(time="2024-06-30", product_index_item_list=[
            dict(level=1, product_name="示例分项", index_analysis_list=[metric])])
        self.responses["ths.business"] = dict(status_code=0, product_introduction="合成业务", data=[
            dict(analysis_type=k, time_operate_index_item_list=[group]) for k in ("product", "industry", "area")])
        self.responses["ths.industry"] = """<title>示例(000012)</title>
            <p class="threecate">三级行业分类：甲--乙--丙（共1家）</p><a targ="hy3_1">2024-06-30</a>
            <table id="hy3_table_1"><tr><td>000012</td><td>示例</td></tr></table>""".encode()

        def peers(req):
            key = req.params["kind"]
            owner = dict(code="000012", market_id=33, rank=1, value="12")
            rank = dict(index=dict(key=key, unit=f10.METRICS[key][1]), industry=dict(name="丙", median_value="12"),
                        that=owner, detail=[owner], version=dict(that=dict(id="2024-06-30", name="2024-08-22")))
            return dict(status_code=0, data=dict(rank=rank))

        self.responses["ths.peers"] = peers
        self.assertEqual(self.app.update(STOCK, business=True, peers=True).status, "succeeded")
        result = self.app.stock_detail(STOCK)["supplements"]
        self.assertEqual(set(result["business"]["2024-06-30"]), {"product", "industry", "region", "introduction"})
        self.assertEqual(result["members"], ["000012"])
        self.assertEqual(set(result["peers"]), set(f10.METRICS))
        self.assertTrue(all(len(batch) == 3 for batch in result["peers"].values()))
        self.calls.clear()
        self.app.update(STOCK, business=True, peers=True)
        self.assertFalse(self.calls)
