"""股票停牌、财务、估值和 F10 的隔离服务回归。"""

from datetime import date, datetime, timedelta
from decimal import Decimal

from pmi.services import finance
from pmi.services.common import quarters
from pmi.sources import f10
from pmi.store import read, write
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
        # 2025-08-21 的未实施送转（股东大会通过）不得按已送转处理；2025-08-22 的已实施送转照常置空总市值
        self.responses["mairui.hscp.jnfh"] = [
            dict(sdate="2025-08-18", rdate="2025-03-31", cdate="2025-08-21", give=2, change=1, line="股东大会通过"),
            dict(sdate="2025-08-20", rdate="2025-06-30", cdate="2025-08-22", give=2, change=1),
        ]
        self.app.update(STOCK, finance=True)
        unimpl, row = self.app.stock_detail(STOCK)["valuations"][-2:]
        self.assertEqual(unimpl.date, date(2025, 8, 21))
        self.assertEqual(unimpl.market_cap, 10000)
        self.assertIsNone(unimpl.reason)
        self.assertEqual(row.date, date(2025, 8, 22))
        self.assertIsNone(row.market_cap)
        self.assertIn("送转", row.reason)
        self.assertIn("亏损", row.pe_ttm.reason)
        self.assertIn("为零", row.ps.reason)
        self.assertIn("缺", row.pb.reason)
        self.assertTrue(all(v.value is None for v in (row.pe_ttm, row.pb, row.ps)))

    def test_optional_business_and_industry_no_repeat(self):
        self.at = self.at.replace(month=8, day=22)
        metric = dict(index_id="income", index_value=1, index_unit="万元", index_currency="CNY", account="0.50")
        group = dict(time="2024-06-30", product_index_item_list=[
            dict(level=1, product_name="示例分项", index_analysis_list=[metric])])
        small_industry = dict(time="2024-06-30", product_index_item_list=[
            dict(level=1, product_name="小业务", index_analysis_list=[
                dict(index_id="income", index_value=500, index_unit="万元", index_currency="CNY", account="0.005")]),
            dict(level=1, product_name="主营", index_analysis_list=[
                dict(index_id="income", index_value=99500, index_unit="万元", index_currency="CNY", account=None)]),
        ])
        self.responses["ths.business"] = dict(status_code=0, product_introduction="合成业务", data=[
            dict(analysis_type=k, time_operate_index_item_list=[small_industry] if k == "industry" else [group])
            for k in ("product", "industry", "area")])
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
        prod_ratio = next(r["value"] for r in result["business"]["2024-06-30"]["product"] if r["metric"] == "ratio")
        self.assertEqual(Decimal(prod_ratio), Decimal("50"))
        # 已按 100 倍入库的小占比（0.5%，即使同维度其余项缺占比）绝不被二次放大成 50%
        small_ratio = next(r["value"] for r in result["business"]["2024-06-30"]["industry"]
                           if r["item"] == "小业务" and r["metric"] == "ratio")
        self.assertEqual(Decimal(small_ratio), Decimal("0.5"))
        # 兼容旧库未乘 100 的 0~1 小数占比（严格依据 original_object 原件核实，绝不误放大小占比项）
        with write(self.root) as db:
            db.execute("UPDATE stock_supplement SET value='0.50' WHERE code=? AND as_of_date='2024-06-30' AND kind='product' AND metric='ratio'",
                       (STOCK[:6],))
        refreshed = self.app.stock_detail(STOCK)["supplements"]["business"]["2024-06-30"]
        legacy_ratio = next(r["value"] for r in refreshed["product"] if r["metric"] == "ratio")
        self.assertEqual(Decimal(legacy_ratio), Decimal("50"))
        still_small = next(r["value"] for r in refreshed["industry"]
                           if r["item"] == "小业务" and r["metric"] == "ratio")
        self.assertEqual(Decimal(still_small), Decimal("0.5"))
        self.assertEqual(result["members"], ["000012"])
        self.assertEqual(set(result["peers"]), set(f10.METRICS))
        self.assertTrue(all(len(batch) == 3 for batch in result["peers"].values()))
        self.calls.clear()
        self.app.update(STOCK, business=True, peers=True)
        self.assertFalse(self.calls)

    def test_compact_business_dates_normalize_only_verified_legacy_ratios(self):
        self.at = self.at.replace(month=8, day=22)
        items = [("旧分项", 500, "0.50"), ("小业务", 5, "0.005")]
        frame = dict(time="20240630", product_index_item_list=[
            dict(level=1, product_name=name, index_analysis_list=[
                dict(index_id="income", index_value=amount, index_unit="万元", index_currency="CNY", account=ratio)])
            for name, amount, ratio in items])
        self.responses["ths.business"] = dict(status_code=0, data=[
            dict(analysis_type="product", time_operate_index_item_list=[frame])])
        self.responses["eastmoney.business"] = dict(zygcfx=[
            dict(SECUCODE=STOCK, SECURITY_CODE=STOCK[:6], REPORT_DATE="20240630", MAINOP_TYPE=1,
                 ITEM_NAME=name, MAIN_BUSINESS_INCOME=amount * 10000, MBI_RATIO=ratio)
            for name, amount, ratio in items])
        self.app.update(STOCK, business=True)
        # 只把旧分项恢复为旧版存法。两行库内数值相等，必须逐项核对原件才能区分。
        with write(self.root) as db:
            db.execute("UPDATE stock_supplement SET value='0.50' WHERE metric='ratio' AND item='旧分项'")
        business = self.start().stock_detail(STOCK)["supplements"]["business"]["2024-06-30"]
        for kind, source in (("product", "ths.business"), ("industry", "eastmoney.business")):
            with self.subTest(source=source):
                result = {r["item"]: Decimal(r["value"]) for r in business[kind]
                          if r["source"] == source and r["metric"] == "ratio"}
                self.assertEqual(result, {"旧分项": Decimal("50"), "小业务": Decimal("0.5")})
        with read(self.root) as db:
            saved = db.execute("SELECT value FROM stock_supplement WHERE metric='ratio' AND item='旧分项'")
            self.assertEqual([row[0] for row in saved], ["0.50", "0.50"])

    def test_daily_dividend_yield_rules_slots_proposals_bonus_scaling_and_expiry(self):
        """核对已批准的逐日股息率三条正式口径：仅已实施、报告期 15 月滚动、送转比例折算。"""
        self.at = datetime(2026, 12, 28, 18, tzinfo=BEIJING)
        self.responses["mairui.hsstock.history"] = lambda req: [bar(on, 20) for on in interval(req)]
        self.responses["mairui.hsstock.financial.capital"] = [
            dict(bdrq="2023-01-01", plrq="2023-01-02", zgb=10000, ysltag=8000),
            dict(bdrq="2026-06-01", plrq="2026-06-01", zgb=12000, ysltag=9600),
        ]
        sample_fin = [dict(jzrq="2025-12-31", plrq="2026-04-20", yyzsr=400, yysr=380,
                           gsmgsyzzdjlr=40, jlrhfcjcx=35, jlr=42, yycb=200,
                           jqjzcsyl=12, jbmgsy="0.50", mgjyhdxjl=1, jyhdcsdxjlxj=100,
                           gsmgdqsyhj=500, zczj=1000, fzhj=500)]
        for name in ("income", "pershareindex", "cashflow", "balance"):
            self.responses["mairui.hsstock.financial." + name] = sample_fin
        self.responses["sz.notices"] = dict(announceCount=0, data=[])
        self.responses["mairui.hscp.jnfh"] = [
            # 2023年报：2024-05-27 除权，每10股派 2.40 元
            dict(sdate="2024-05-20", rdate="2023-12-31", cdate="2024-05-27", edate="2024-05-24", send="2.40", line="实施"),
            # 2024年报：顺延 2 天到 2025-05-29 除权，验证 2025-05-28 不跌零
            dict(sdate="2025-05-21", rdate="2024-12-31", cdate="2025-05-29", edate="2025-05-28", send="3.60", line="已实施"),
            # 2025中报：2025-10-15 除权，每10股派 1.20 元（送转前）
            dict(sdate="2025-10-08", rdate="2025-06-30", cdate="2025-10-15", edate="2025-10-14", send="1.20", line="已实施"),
            # 2025年报：2026-06-01 除权，每10股派 4.50 元转增 2.0 股（倍率 1.2）
            dict(sdate="2026-05-22", rdate="2025-12-31", cdate="2026-06-01", edate="2026-05-29", send="4.50", change="2.0", line="已实施"),
            # 2026中报：2026-09-23 除权，每10股派 1.80 元（送转后新股本，不折算）
            dict(sdate="2026-09-16", rdate="2026-06-30", cdate="2026-09-23", edate="2026-09-22", send="1.80", line="已实施"),
            # 未实施预案与股东大会通过：绝不可计入股息率
            dict(sdate="2026-11-10", rdate="2026-09-30", cdate="2026-11-20", edate="2026-11-19", send="9.00", line="董事会预案"),
            dict(sdate="2026-11-12", rdate="2026-03-31", cdate="2026-11-25", edate="2026-11-24", send="5.00", line="股东大会通过"),
        ]
        self.assertEqual(self.app.update(STOCK, finance=True).status, "succeeded")
        summary = self.app.stock_detail(STOCK)["dividend_summary"]
        self.assertEqual(len(summary.plans), 7)
        by_day = {pt.date: pt for pt in summary.yield_series}

        # 1. 跨年除权顺延 2 天：2025-05-28 仍保持 2023年报 2.40，绝不跌零
        self.assertEqual(by_day[date(2025, 5, 28)].rolling_send_per_10, Decimal("2.40"))
        self.assertEqual(by_day[date(2025, 5, 28)].yield_pct, Decimal("1.2"))
        # 2. 2025-05-29 除权：年报槽位切换为 3.60，并标注除权事件
        self.assertEqual(by_day[date(2025, 5, 29)].rolling_send_per_10, Decimal("3.60"))
        self.assertEqual(by_day[date(2025, 5, 29)].ex_events, ("2024年报",))
        # 3. 2025-10-15 除权：年报 3.60 + 中报 1.20 = 4.80
        self.assertEqual(by_day[date(2025, 10, 15)].rolling_send_per_10, Decimal("4.80"))
        # 4. 2026-06-01 送转 10转2（倍率 1.2）：同方案 4.50 -> 3.75，前期 2025中报 1.20 -> 1.00，合计 4.75
        self.assertEqual(by_day[date(2026, 6, 1)].rolling_send_per_10, Decimal("4.75"))
        self.assertEqual(by_day[date(2026, 6, 1)].yield_pct, Decimal("2.375"))
        # 5. 2026-09-23 送转后中报 1.80 替换 2025中报（不折算），3.75 + 1.80 = 5.55
        self.assertEqual(by_day[date(2026, 9, 23)].rolling_send_per_10, Decimal("5.55"))
        # 6. 11 月的董事会预案和股东大会通过均不计入股息率
        self.assertEqual(by_day[date(2026, 12, 28)].rolling_send_per_10, Decimal("5.55"))
        self.assertEqual(summary.latest_rolling_send_per_10, Decimal("5.55"))
        self.assertEqual(summary.latest_yield_pct, Decimal("2.775"))

        # 7. 验证连续停派超 15 个月自然归零（满 15 个月当日 2025-08-27 仍有效，次日 2025-08-28 归零）
        self.at = datetime(2026, 12, 29, 18, tzinfo=BEIJING)
        self.responses["mairui.hscp.jnfh"] = [
            dict(sdate="2024-05-20", rdate="2023-12-31", cdate="2024-05-27", edate="2024-05-24", send="2.00", line="已实施"),
        ]
        with write(self.root) as db:
            db.execute("DELETE FROM stock_finance_fact WHERE code=?", (STOCK[:6],))
        self.assertEqual(self.app.update(STOCK, finance=True).status, "succeeded")
        expired = {pt.date: pt for pt in self.app.stock_detail(STOCK)["dividend_summary"].yield_series}
        self.assertEqual(expired[date(2025, 8, 26)].rolling_send_per_10, Decimal("2.00"))
        self.assertEqual(expired[date(2025, 8, 27)].rolling_send_per_10, Decimal("2.00"))
        self.assertEqual(expired[date(2025, 8, 27)].yield_pct, Decimal("1"))
        self.assertEqual(expired[date(2025, 8, 28)].rolling_send_per_10, Decimal("0"))
        self.assertEqual(expired[date(2025, 8, 28)].yield_pct, Decimal("0"))

        # 8. 非常规分红 12 个月含边界 & 除息日遇停牌顺延标记须保留真实除息日
        self.at = datetime(2026, 12, 30, 18, tzinfo=BEIJING)
        self.responses["mairui.hscp.jnfh"] = [
            dict(sdate="2024-05-20", rdate="2024-05-10", cdate="2024-05-27", edate="2024-05-24", send="2.00", line="已实施"),
        ]
        with write(self.root) as db:
            db.execute("DELETE FROM stock_finance_fact WHERE code=?", (STOCK[:6],))
            db.execute("UPDATE stock_daily_price SET sf=1, close='0' WHERE code=? AND as_of_date='2024-05-27'",
                       (STOCK[:6],))
        self.assertEqual(self.app.update(STOCK, finance=True).status, "succeeded")
        special = {pt.date: pt for pt in self.app.stock_detail(STOCK)["dividend_summary"].yield_series}
        self.assertNotIn(date(2024, 5, 27), special)
        self.assertTrue(any("2024-05-27" in ev and "顺延" in ev for ev in special[date(2024, 5, 28)].ex_events))
        self.assertEqual(special[date(2025, 5, 27)].rolling_send_per_10, Decimal("2.00"))
        self.assertEqual(special[date(2025, 5, 28)].rolling_send_per_10, Decimal("0"))

        # 9. N2：仅存在未来除权日的已实施分红时，不输出全 0% 股息率曲线
        self.at = datetime(2026, 12, 31, 18, tzinfo=BEIJING)
        self.responses["mairui.hscp.jnfh"] = [
            dict(sdate="2026-12-20", rdate="2026-09-30", cdate="2027-01-15", edate="2027-01-14", send="3.00", line="已实施"),
        ]
        with write(self.root) as db:
            db.execute("DELETE FROM stock_finance_fact WHERE code=?", (STOCK[:6],))
        self.assertEqual(self.app.update(STOCK, finance=True).status, "succeeded")
        future_only = self.app.stock_detail(STOCK)["dividend_summary"]
        self.assertEqual(future_only.yield_series, [])
        self.assertIsNone(future_only.latest_yield_pct)

    def test_float_capital_turnover_trailing_metrics_gaps_and_stock_anchors(self):
        """核对流通市值、流通换手、20日均量额/换手、缺口留空、停牌跳过与单股独立锚点持久化。"""
        self.at = datetime(2024, 3, 15, 18, tzinfo=BEIJING)
        # 构造连续 25+ 个交易日，其中 2024-02-20 核实停牌（跳过不算缺口）
        paused_day = date(2024, 2, 20)
        def synth(req):
            out = []
            for idx, on in enumerate(interval(req), start=1):
                if on == paused_day:
                    out.append(dict(t=str(on), sf=1, c=0, v=0, a=0))
                else:
                    price = 10 + idx * Decimal("0.5")
                    out.append(dict(t=str(on), o=str(price), h=str(price + 1), l=str(price - 1),
                                    c=str(price), a=str(1000 * idx), v=100, sf=0, pc=str(price)))
            return out

        self.responses["mairui.hsstock.history"] = synth
        self.responses["mairui.hsstock.financial.capital"] = [
            dict(bdrq="2024-01-01", plrq="2024-01-01", zgb=1000000, ysltag=500000),
        ]
        self.assertEqual(self.app.update(STOCK).status, "succeeded")
        detail = self.app.stock_detail(STOCK)
        m = detail["metrics"]
        self.assertEqual(m.total_shares, Decimal("1000000"))
        self.assertEqual(m.tradable_shares, Decimal("500000"))
        self.assertEqual(m.float_ratio_pct, Decimal("50"))
        # 100 手 = 10,000 股，流通 500,000 股 -> 换手率 2%
        self.assertEqual(m.turnover_pct, Decimal("2"))
        self.assertEqual(m.turnover_ma20, Decimal("2"))
        self.assertEqual(m.turnover_ratio_20d, Decimal("1"))
        self.assertEqual(m.turnover_sum_5d, Decimal("10"))
        self.assertIsNotNone(m.amount_ma20)
        self.assertIsNotNone(m.amount_ratio_20d)
        self.assertIsNotNone(m.return_5d_pct)
        self.assertIsNotNone(m.return_20d_pct)
        self.assertIsNone(m.return_60d_pct)
        self.assertIsNotNone(m.year_position_pct)
        self.assertEqual(len(detail["turnover_bars"]), len(detail["chart"].bars))
        # 未下载财务与分红时绝不伪造 0% 股息率曲线
        self.assertEqual(detail["dividend_summary"].yield_series, [])
        self.assertIsNone(detail["dividend_summary"].latest_yield_pct)

        # 单股独立锚点：正常交易日计算涨跌、停牌日留空不借相邻日、重启后保留
        low_day = detail["chart"].bars[0].date
        saved = self.app.save_stock_anchors(STOCK, slot="low", date=low_day)
        self.assertEqual(saved.low_date, low_day)
        self.assertIsNotNone(saved.low_return_pct)
        paused_anchor = self.app.save_stock_anchors(STOCK, slot="high", date=paused_day)
        self.assertEqual(paused_anchor.high_date, paused_day)
        self.assertIsNone(paused_anchor.high_close)
        self.assertIsNone(paused_anchor.high_return_pct)
        reopened = self.start().stock_detail(STOCK)["anchors"]
        self.assertEqual(reopened, paused_anchor)
        cleared = self.app.save_stock_anchors(STOCK, slot="high", date=None)
        self.assertIsNone(cleared.high_date)

        # 缺流通股本时流通市值与换手静默留空，总市值照常发布
        with write(self.root) as db:
            db.execute("UPDATE stock_capital SET tradable_a_shares=NULL WHERE code=?", (STOCK[:6],))
        no_float = self.app.stock_detail(STOCK)["metrics"]
        self.assertIsNotNone(no_float.market_cap)
        self.assertIsNone(no_float.float_market_cap)
        self.assertIsNone(no_float.turnover_pct)
        self.assertIsNone(no_float.turnover_sum_5d)

        # 人为制造最近 20 日内的真实缺日：对应滚动 20 日均额与 20 日涨跌留空
        hole = detail["chart"].bars[-3].date
        with write(self.root) as db:
            db.execute("DELETE FROM stock_daily_price WHERE code=? AND as_of_date=?", (STOCK[:6], hole.isoformat()))
        gapped = self.app.stock_detail(STOCK)["metrics"]
        self.assertIsNone(gapped.return_5d_pct)
        self.assertIsNone(gapped.return_20d_pct)
        self.assertIsNone(gapped.amount_ma20)
