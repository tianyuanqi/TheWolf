"""五模块读取和金融口径的隔离回归；使用合成期间与数值。"""

from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from sqlite_fixture import initialize
from pmi.market_data.stock_lookup.research import business, read_peers, F10_GROUPS
from pmi.market_data.stock_lookup.research_finance import Report, financial_history
from pmi.market_data.stock_lookup.quarter_trend import QuarterTrend
from pmi.market_data.stock_lookup.research_prices import price_history
from pmi.market_data.stock_lookup.research_valuation import valuation, shares_at
from pmi.market_data.stock_lookup.repository import StockRepository


def report(period, published, values, *, quarter=None, basis="合并", excluded=None):
    def facts(row):
        return {k: {"value": str(v), "proof": "p.2 " + k} for k, v in row.items()}

    return Report(
        dict(date=period, published_at=published, values=[]),
        dict(facts=facts(values), quarter=facts(quarter or {}), basis=basis, inapplicable=excluded or {}),
    )


class StockResearchTest(TestCase):
    def test_candle_and_window(self):
        rows = [
            dict(date=d, open=o, high=h, low=l, close=c, volume=v, amount=a)
            for d, o, h, l, c, v, a in [
                ("2026-09-24", "7", "11", "5", "10", "150", "1000"),
                ("2026-09-28", "10", "14", "5", "12", "200", "2100"),
                ("2026-09-30", "12", "13", "10", "11", "0", "0"),
                ("2026-10-09", "11", "15", "9", "13", "10", "130"),
            ]
        ]
        h = price_history({"price_type": "不复权", "rows": rows}, "ref", "原表", "")
        self.assertEqual(len(h["daily"]), 3)
        sep = h["monthly"][0]
        self.assertEqual(
            [sep[k] for k in ("open", "high", "low", "close", "volume", "amount")],
            ["7", "14", "5", "12", "350", "3100"],
        )
        self.assertIsNone(sep["ma5"])
        self.assertEqual(h["monthly"][1]["change_pct"], "8.33")
        self.assertFalse(price_history({"price_type": "前复权", "rows": rows}, "ref", "", "")["daily"])

    def test_quarter_priority_and_missing(self):
        half = report(
            "2025-06-30", "2025-08-15", dict(sales=150, cost=110, net=20, cash=80, parent=15, shares=200)
        )
        q3 = report(
            "2025-09-30",
            "2025-10-21",
            dict(sales=250, cost=170, net=30, cash=120, parent=24, shares=200, roe=12, eps=0.4),
            quarter=dict(parent=9, eps="0.17", roe=4),
        )
        for k, n in (
            ("parent", "9"),
            ("gross_margin", "40"),
            ("net_margin", "10"),
            ("cash_ps", "0.2"),
            ("eps", "0.17"),
            ("roe", "4"),
        ):
            self.assertEqual(q3.metric(k, half, True).value, Decimal(n))
        self.assertIsNone(half.metric("eps", None, True).value)
        self.assertIsNone(q3.metric("cash_ps", None, True).value)
        self.assertIsNone(
            q3.metric("net_margin", report(half.period, half.published, {}, basis="旧口径"), True).value
        )
        bank = report(
            "2025-03-31",
            "2025-04-15",
            dict(parent=0, eps=".25"),
            excluded={"gross_margin": "没有配对营业成本"},
        )
        self.assertEqual(bank.metric("parent", None, True).value, 0)
        self.assertTrue(bank.metric("gross_margin", None, False).reason.startswith("不适用"))
        self.assertEqual(bank.metric("eps", None, True).value, Decimal(".25"))

    def test_ambiguous_share_interval_and_disclosure_time(self):
        first = report("2024-03-31", "2024-04-20", dict(cash=0))
        half = report("2024-06-30", "2024-08-20", dict(cash=-100))
        annual = report("2024-12-31", "2025-03-20", {})
        annual.data["trend"] = {"share_periods": [
            dict(start="2024-01-01", end=annual.period, values=["4","10"], proof="p.7 股份变动")
        ]}
        reports = {r.period:r for r in (first,half,annual)}
        before = QuarterTrend(reports,half).metric(half.period,"cash_ps")
        self.assertIsNone(before.value)
        history = financial_history(reports, quarter_series=True)
        point = next(p for p in history[-1]["quarter_series"] if (p["quarter"],p["key"]) == (2,"cash_ps"))
        self.assertIsNone(point["value"])
        self.assertIn("期末普通股", point["reason"])
        self.assertEqual(set(point), {"key","quarter","value","proof","reason"})
        self.assertNotRegex(point["proof"], "上限|下限|估算")
        annual.data["trend"]["share_periods"] += [
            dict(start=half.period,end=half.period,values=[str(n)],proof="同期股份表") for n in (6,7)
        ]
        self.assertIsNone(QuarterTrend(reports,annual).metric(half.period,"cash_ps").value)

    def test_cash_splits_amount_before_dividing_by_closing_shares(self):
        for sid in ("600001.SH", "000001.SZ", "920001.BJ"):
            first = report("2024-03-31", "2024-04-20", dict(cash=100, shares=31, cash_ps="3.23"))
            half = report("2024-06-30", "2024-08-20", dict(cash=140, shares=47, cash_ps="2.98"),
                          quarter={"cash_ps": 9})
            third = report("2024-09-30", "2024-10-20", dict(cash_ps="3.710"))
            annual = report("2024-12-31", "2025-03-20", dict(cash=0, shares=47))
            annual.data["reported_quarters"] = [dict(quarter=2, key="cash_ps", value="8", proof="其他单季口径")]
            for r in (first, half, third, annual):
                r.data["stock_id"] = sid
            reports = {r.period: r for r in (first, half, third, annual)}
            trend = QuarterTrend(reports, annual)
            self.assertFalse(financial_history(reports)[-1]["reported_quarters"])
            q1, q2 = Decimal(100)/31, Decimal(40)/47
            expected = (q1, q2, None, None)
            for r, want in zip((first, half, third, annual), expected):
                self.assertEqual(trend.metric(r.period, "cash_ps").value, want)
            self.assertEqual(half.metric("cash_ps", first, True).value, q2)
            self.assertIn(first.period, trend.metric(half.period, "cash_ps").proof)
            self.assertIsNone(annual.metric("cash_ps", half, True).value)
            self.assertIsNone(half.metric("cash_ps", annual, True).value)
            half.basis = "母公司"
            self.assertIsNone(trend.metric(half.period, "cash_ps").value)
            half.basis = first.basis
            half.data["trend"] = {"changed": True}
            self.assertIsNone(trend.metric(half.period, "cash_ps").value)
            half.data["trend"] = {}
            half.data["stock_id"] = "OTHER"
            self.assertIsNone(half.metric("cash_ps", first, True).value)

    def test_cash_confines_share_counts_to_contemporaneous_evidence(self):
        first = report("2024-03-31", "2024-04-20", dict(cash=100, shares=1000))
        half = report("2024-06-30", "2024-08-20", dict(cash=130))
        annual = report("2024-12-31", "2025-03-20", {})
        holding = dict(count="459", pct="51.0", step="0.1", proof="普通股股东表")
        half.data["trend"] = {"holding": holding}
        change = dict(start="2024-01-01", end=annual.period, values=["1000", "900"],
                      proof="股份变动表", discrete=True)
        annual.data["trend"] = {"share_periods": [change]}
        trend = QuarterTrend({r.period: r for r in (first, half, annual)}, annual)
        want = Decimal(30)/900
        self.assertEqual(trend.metric(half.period, "cash_ps").value, want)
        self.assertIn("股东表", trend.metric(half.period, "cash_ps").proof)
        holding["step"] = "1"
        del change["discrete"]
        self.assertNotEqual(trend.metric(half.period, "cash_ps").value, want)
        change["discrete"] = True
        holding["pct"] = "48.0"
        self.assertIn("冲突", trend.metric(half.period, "cash_ps").reason)
        half.data["trend"] = {"cumulative_cash_ps": dict(value="9.0", proof="累计原表")}
        self.assertIsNone(trend.metric(half.period, "cash_ps").value)
        half.data["trend"] = {}
        half.facts.update(half.parse_fields({"shares": dict(value="0", proof="原表冲突")}))
        self.assertIsNone(trend.metric(half.period, "cash_ps").value)

    def test_ambiguous_share_histories_do_not_supply_a_point_estimate(self):
        first = report("2024-03-31", "2024-04-20", dict(cash=100))
        half = report("2024-06-30", "2024-08-20", dict(cash=200))
        change = dict(start="2024-01-01", end=half.period, values=["200", "100"], proof="单批注销", discrete=True)
        half.data["trend"] = {"share_periods": [change]}
        trend = QuarterTrend({r.period: r for r in (first, half)}, half)
        self.assertIsNone(trend.metric(half.period, "cash_ps").value)
        first.data["trend"] = {"cumulative_cash_ps": dict(value="0.75", proof="本期累计")}
        self.assertIsNone(trend.metric(first.period, "cash_ps").value)
        first.data["trend"]["cumulative_cash_ps"]["value"] = "0.50"
        self.assertIsNone(trend.metric(first.period, "cash_ps").value)
        first.data["trend"] = {}
        change["discrete"] = False
        self.assertIsNone(trend.metric(half.period, "cash_ps").value)

    def test_cumulative_printed_ratio_requires_a_possible_positive_share_count(self):
        for cash, printed, expected in [(0, "1.00", None), (-100, "2.00", None), (100, "-2.00", None),
                                        (100, "0.00", Decimal(0)), (0, "0.00", Decimal(0))]:
            first = report("2024-03-31", "2024-04-20", dict(cash=cash, cash_ps=printed))
            self.assertIsNone(first.metric("cash_ps", None, True).value)

    def test_quarter_weighted_ratios_are_company_independent(self):
        for sid in ("600001.SH","000001.SZ","920001.BJ"):
            first = report("2024-03-31", "2024-04-20", dict(ordinary=100, roe=10, eps=1))
            half = report("2024-06-30", "2024-08-20", dict(ordinary=250, roe=20, eps="2.5"))
            first.data["stock_id"] = half.data["stock_id"] = sid
            reports = {r.period:r for r in (first,half)}
            trend = QuarterTrend(reports,half)
            self.assertIsNone(trend.metric(half.period,"eps").value)
            roe = trend.metric(half.period,"roe")
            self.assertEqual((roe.value, roe.method), (Decimal(15000) / 1475, "估算"))
            self.assertIn("利润半期权重", roe.proof)
            half.quarter_limits["roe"] = "仅披露年化 ROE"
            self.assertIsNone(trend.metric(half.period,"roe").value)
            half.data["inapplicable"] = {"gross_margin":"银行表无配对营业成本"}
            self.assertIn("不适用",trend.metric(half.period,"gross_margin").reason)
            half.data["trend"] = {"weighted_changed":True}
            self.assertIsNone(trend.metric(half.period,"eps").value)
            half.data["trend"].clear()
            first.data["stock_id"] = "OTHER"
            self.assertIsNone(QuarterTrend(reports,half).metric(half.period,"eps").value)

    def test_roe_uses_reported_cumulative_bases_zero_or_loss_and_known_rights(self):
        first = report("2024-03-31", "2024-04-22", dict(parent=15, weighted_equity=100, roe=0))
        half = report("2024-06-30", "2024-08-22", dict(parent=15, weighted_equity=130, roe=0))
        reports = {r.period:r for r in (first, half)}
        def roe():
            return QuarterTrend(reports, half).metric(half.period, "roe")
        self.assertEqual((roe().value, roe().method), (0, "估算"))
        self.assertIn("归母净利润近似普通股股东利润", roe().proof)
        half.facts.update(half.parse_fields({"parent":{"value":"12","proof":"归母"}}))
        self.assertLess(roe().value, 0)
        half.facts.update(half.parse_fields({"perpetual_equity":{"value":"8","proof":"权益"}}))
        self.assertIsNone(roe().value)
        half.facts.update(half.parse_fields({k:{"value":"1","proof":"分配"} for k in ("preferred_distribution","perpetual_distribution")}))
        self.assertLess(roe().value, 0)
        half.data["basis_by_field"] = {"weighted_equity":"重述后"}
        self.assertIsNone(roe().value)
        half.data.pop("basis_by_field")
        half.data["conflicts"] = {"quarter.roe":["两份来源不一致"]}
        self.assertIsNone(roe().value)

    def test_roe_uses_disclosed_quarter_profit_before_subtracting_cumulative_proxies(self):
        first = report("2025-03-31", "2025-04-20", dict(ordinary=10, weighted_equity=1000))
        half = report("2025-06-30", "2025-08-20", dict(weighted_equity=1100), quarter=dict(ordinary=25))
        trend = QuarterTrend({r.period:r for r in (first, half)}, half)
        result = trend.metric(half.period, "roe")
        self.assertEqual((result.value, result.method), (Decimal(2500) / Decimal("1192.5"), "估算"))

    def test_roe_later_quarter_correction_supersedes_annual_breakdown(self):
        annual = report("2025-12-31", "2026-03-20", {})
        annual.data["reported_quarters"] = [dict(quarter=2,key="roe",value="4.25",proof="年报分季加权值")]
        half = report("2025-06-30","2026-05-20",{},quarter=dict(roe=5))
        def metric(known):
            return QuarterTrend({r.period:r for r in (annual,half)}, annual, known_through=known).metric(half.period,"roe")
        self.assertEqual(metric("2026-03-20").value,Decimal("4.25"))
        self.assertEqual(metric("2026-05-20").value,5)

    def test_quarter_unique_residual_and_conflict(self):
        first = report("2024-03-31","2024-04-20",dict(parent=20))
        third = report("2024-09-30","2024-10-20",dict(parent=110),quarter=dict(parent=40))
        reports = {r.period:r for r in (first,third)}
        trend = QuarterTrend(reports,third)
        self.assertEqual(trend.metric("2024-06-30","parent").value,50)
        third.direct.clear()
        self.assertIsNone(trend.metric("2024-06-30","parent").value)
        first.published="2025-05-01"
        self.assertIsNone(QuarterTrend(reports,third).metric(first.period,"parent").value)

    def test_first_quarter_residual_and_explicit_denominators(self):
        half = report("2024-06-30","2024-08-22",dict(parent=70),quarter=dict(parent=40))
        self.assertEqual(QuarterTrend({half.period:half}, half).amount("2024-03-31","parent").value, 30)
        first = report("2024-03-31","2024-04-21",dict(ordinary=24),
                       quarter=dict(weighted_shares=12,weighted_equity=120))
        trend = QuarterTrend({first.period:first},first)
        self.assertEqual(trend.metric(first.period,"eps").value,2)
        self.assertEqual(trend.metric(first.period,"roe").value,20)
        self.assertEqual(trend.metric(first.period,"roe").method,"复算")
        first.quarter_limits["roe"] = "直接披露的比率均为年化"
        self.assertEqual(trend.metric(first.period,"roe").value,20)

    def test_duplicate_annual_quarter_cells_hold_only_that_metric(self):
        year = report("2024-12-31","2025-03-20",{})
        year.data["reported_quarters"] = [dict(quarter=1,key=key,value=str(value),proof="合并年报") for key,value in
                                          (("parent",20),("parent",30),("sales",5))]
        trend=QuarterTrend({year.period:year},year)
        self.assertIn("冲突",trend.amount("2024-03-31","parent").reason)
        self.assertEqual(trend.amount("2024-03-31","sales").value,5)
        self.assertEqual(len(financial_history({year.period:year})[0]["reported_quarters"]),1)

    def test_restatement_keeps_margin_inputs_in_one_edition(self):
        first = report("2024-03-31","2024-04-21",dict(sales=100,cost=60,net=10))
        annual = report("2024-12-31","2025-03-20",{})
        annual.data.update(trend={"changed":True}, reported_quarters=[
            dict(key="sales",quarter=1,value="200",proof="重述后的收入")])
        trend = QuarterTrend({r.period:r for r in (first,annual)},annual)
        self.assertEqual(trend.metric(first.period,"gross_margin").value,40)
        self.assertEqual(trend.metric(first.period,"net_margin").value,10)

    def test_same_period_yoy(self):
        prev = report("2025-06-30", "2025-08-13", dict(revenue=100, roe=10, eps=0, parent=-3))
        cur = report("2026-06-30", "2026-08-13", dict(revenue=120, roe=12, eps=1, parent=10))
        rows = financial_history({r.period: r for r in (prev, cur)})
        vals = {v["key"]: v for v in rows[-1]["metrics"]}
        self.assertEqual(Decimal(vals["revenue"]["yoy"]), 20)
        self.assertEqual(Decimal(vals["roe"]["yoy"]), 2)
        self.assertIn("为零", vals["eps"]["yoy_reason"])
        self.assertIn("为负", vals["parent"]["yoy_reason"])

    def test_roe_source_label(self):
        for label, expected in (
            ("扣非前、未年化", "4.1"),
            ("非年化", "4.1"),
            ("年化", None),
            ("摊薄", None),
            ("扣非后", None),
        ):
            row = dict(
                date="2025-03-31",
                published_at="2025-04-15",
                values=[dict(label="加权平均净资产收益率", unit="%", value="4.1", source_label=label)],
            )
            self.assertEqual(Report(row, {}).metric("roe", None, True).text(), expected)

    def test_market_cap_uses_verified_outstanding_shares_without_financial_reports(self):
        close_day = "2026-11-20"
        prices = {"daily": [dict(end=close_day, close="8.15")]}
        mainland = {"class": "人民币普通股", "market": "A", "issued": "820", "treasury": "20"}
        overseas = {"class": "境外普通股", "market": "H", "outstanding": "200"}
        record = dict(effective=close_day, verified_through=close_day, known_by="2026-11-19",
                      equal_rights=True, proof="合成股本公告", classes=[mainland])
        for classes, expected in (([mainland], "6520.00"), ([mainland, overseas], "8150.00")):
            with self.subTest(classes=classes):
                result = valuation(prices, {}, [dict(record, classes=classes)], None)
                self.assertEqual(result["cap"], expected)
                self.assertTrue(all(item["value"] is None for item in result["items"]))
        for change in (
            dict(equal_rights=False), dict(known_by="2026-11-21"), dict(verified_through="2026-11-19"),
            dict(classes=[overseas]), dict(classes=[mainland, {**overseas, "market": ""}]),
            dict(classes=[mainland, {"class": "境外普通股", "market": "H", "issued": "200"}]),
        ):
            with self.subTest(change=change):
                result = valuation(prices, {}, [dict(record, **change)], None)
                self.assertIsNone(result["cap"])
                self.assertEqual(result["cap_note"], result["share_note"])

    def test_parent_equity_estimate_stops_at_known_other_equity(self):
        previous = report("2025-06-30", "2025-08-25", dict(other_equity=15))
        current = report("2025-09-30", "2025-10-25", dict(parent_equity=100))
        current.data.update(scope="合并", currency="CNY", inapplicable={"ps":"收入列报不同"})
        self.assertEqual(current.ordinary_equity().method, "估算")
        self.assertIsNone(current.ordinary_equity([previous]).value)
        current.facts.update(current.parse_fields({"other_equity":dict(value="12", proof="优先股及永续工具")}))
        self.assertEqual(current.ordinary_equity([previous]).value, 88)

    def test_closed_day_ordinary_equity_and_peers(self):
        shares = [
            dict(
                effective="2025-10-01",
                known_by="2025-09-20",
                verified_through="2025-11-20",
                equal_rights=True,
                proof="发行公告",
                classes=[
                    {"class": "A", "market": "A", "issued": "820", "treasury": "20"},
                    {"class": "H", "market": "H", "outstanding": "200"},
                ],
            )
        ]
        self.assertIsNone(shares_at(shares, "2025-09-30")[0].value)
        self.assertEqual(shares_at(shares, "2025-10-31")[0].value, 1000)
        for fields in (dict(outstanding="—"), dict(outstanding="NaN"), dict(issued="82.5", treasury="0.5")):
            invalid = [dict(shares[0], classes=[dict(fields, **{"class": "A", "market": "A"})])]
            self.assertIsNone(shares_at(invalid, "2025-10-31")[0].value)
        shares[0]["classes"][0] = {"class": "A", "market": "A", "outstanding": "800"}
        end = report(
            "2024-12-31",
            "2025-03-01",
            dict(parent=100, ordinary=90, other_profit=10, parent_equity=100, other_equity=15, sales=120),
        )
        prev = report("2024-09-30", "2024-10-15", dict(parent=70, ordinary=65, sales=75))
        latest = report(
            "2025-09-30",
            "2025-10-26",
            dict(parent=70, ordinary=65, sales=75, parent_equity=100, other_equity=15, adjusted=30),
        )
        half = report("2025-06-30", "2025-08-15", dict(equity=80))
        data = {r.period: r for r in (prev, end, half, latest)}
        prices = {"daily": [{"end": "2025-10-31", "close": "9"}]}
        peers = dict(
            path="合成 / 同行 / 三级",
            comparable_pe_period=latest.period,
            metrics=[dict(key="pe_ttm", date="2025-10-31", median="-8.6", rows=[{}] * 4, valid=3)],
        )
        v = valuation(prices, data, shares, peers)
        self.assertEqual(v["cap"], "9000")
        self.assertIn("2025-10-31 · A 股收盘价", v["cap_note"])
        self.assertEqual([item["base"] for item in v["items"]], ["100", "85", "120"])
        self.assertEqual(v["items"][0]["value"], "90")
        for item in v["items"]:
            self.assertEqual(Decimal(item["value"]), Decimal(v["cap"]) / Decimal(item["base"]))
        self.assertEqual(v["items"][0]["peer"], "-8.6")
        self.assertIsNone(v["items"][1]["peer"])
        peers["metrics"][0]["date"] = "2025-10-30"
        self.assertIsNone(valuation(prices, data, shares, peers)["items"][0]["peer"])
        prices["daily"][0]["end"] = "2025-10-25"
        self.assertEqual(valuation(prices, data, shares, None)["items"][1]["period"], half.period)
        latest.facts.pop("parent")
        prices["daily"][0]["end"] = "2025-10-31"
        missing_pe = valuation(prices, data, shares, peers)["items"][0]
        self.assertIsNone(missing_pe["base"])
        self.assertIn("归母净利润", missing_pe["reason"])
        end = report("2025-12-31", "2026-03-15", dict(parent=-5, ordinary=2, equity=0, sales=-9))
        v = valuation({"daily": [{"end": "2026-03-20", "close": "2"}]}, {end.period: end}, [], None)
        self.assertEqual(
            [i["reason"] for i in v["items"]], ["归母净利润为负", "普通股净资产为零", "营业收入为负"]
        )

    def test_parent_pe_known_at_close_and_quarter_evidence(self):
        prior = report("2024-09-30", "2024-10-28", dict(parent=60))
        annual = report("2024-12-31", "2025-04-01", dict(parent=100, ordinary=90, adjusted=45, net=140))
        annual.data["reported_quarters"] = [
            dict(key="parent", quarter=i, value=str(i * 10), proof="2024 年报 p.12")
            for i in range(1, 5)
        ]
        q1 = report("2025-03-31", "2025-04-25", dict(parent=25))
        half = report("2025-06-30", "2025-08-18", dict(parent=60))
        q3 = report("2025-09-30", "2025-10-31", dict(parent=96), quarter=dict(parent=36))
        future = report("2025-12-31", "2026-03-30", dict(parent=999))
        data = {r.period: r for r in (prior, annual, q1, half, q3, future)}
        prices = {"daily": [{"end": "2025-10-31", "close": "9"}]}
        def card():
            return valuation(prices, data, [], None)["items"][0]

        self.assertTrue(card()["period"].endswith(half.period))
        q3.data["public_by_close"] = True
        result = card()
        self.assertEqual(result["base"], "136")
        self.assertIsNone(result["value"])  # 股本缺失时仍展示四季利润。
        for text in ("2024 年四季度　40 元（2024 年报 p.12", "2025 年一季度　25 元",
                     "2025 年二季度　35 元", "2025 年三季度　36 元"):
            self.assertIn(text, result["proof"])
        del data[prior.period]
        self.assertEqual(card()["base"], "136")  # 累计式缺项，四个单季仍可独立支持。
        data[prior.period] = prior
        del data[q1.period]
        self.assertEqual(card()["base"], "136")  # 缺单季拆分时保留累计式。
        self.assertIn("一季度　缺少", card()["proof"])
        data[q1.period] = q1
        q3.facts["parent"] = half.field("parent")
        self.assertEqual(card()["base"], "100")
        for text in ("2024 年四季度　40 元", "2025 年一季度　25 元", "2025 年二季度　35 元",
                     "2025 年三季度　单季拆分待核", "单季表 36 元", "累计数折算 0 元"):
            self.assertIn(text, card()["proof"])

    def test_annual_parent_pe_uses_reported_profit_including_zero(self):
        prices = {"daily": [{"end": "2026-04-30", "close": "10"}]}
        for profit, reason in ((0, "归母净利润为零"), (100, "缺少该收盘日已核实的同权在外普通股数")):
            annual = report("2025-12-31", "2026-03-30", dict(parent=profit, ordinary=90, adjusted=45, net=140))
            result = valuation(prices, {annual.period: annual}, [], None)["items"][0]
            self.assertEqual(result["base"], str(profit))
            self.assertEqual(result["reason"], reason)
            self.assertIsNone(result["value"])

    def test_same_basis_comparative_in_current_filing_supplies_prior_profit(self):
        prices = {"daily": [{"end": "2026-08-20", "close": "10"}]}
        annual = report("2025-12-31", "2026-04-14", dict(parent=100))
        half = report("2026-06-30", "2026-08-18", dict(parent=60))
        half.data["prior"] = {"parent": {"value": "40", "proof": "p.7 上年同期合并归母净利润"}}
        data = {r.period: r for r in (annual, half)}
        result = valuation(prices, data, [], None)["items"][0]
        self.assertEqual(result["base"], "120")
        self.assertIn("2026-06-30 p.7 上年同期", result["proof"])
        old = report("2025-06-30", "2025-08-19", dict(parent=38))
        data[old.period] = old
        result = valuation(prices, data, [], None)["items"][0]
        self.assertIn("本期比较列 40 元，同期原报 38 元", result["proof"])
        self.assertEqual(result["base"], "120")
        annual.basis = "未经可比重列的全年"
        self.assertIsNone(valuation(prices, data, [], None)["items"][0]["base"])

    def test_partial_business_no_denominator(self):
        part = dict(
            kind="annual",
            source="原表",
            object_id="x",
            values=[
                {"label": "报告期末", "value": "2025-12-31"},
                {"label": "披露日", "value": "2026-04-01"},
            ],
        )
        line = {"dimension": "product", "name": "项目甲", "amount": "40", "page": 3}
        content = dict(total="100", lines=[line])
        view = business(part, {"business": content})
        self.assertEqual(view["lines"][0]["pct"], "40")
        self.assertIn("40.00%", view["notes"]["product"])
        content["total"] = None
        self.assertIsNone(business(part, {"business": content})["lines"][0]["pct"])
        self.assertEqual(business(part, {"business": content})["lines"][0]["amount"], "40")

    def test_f10_source_rank_and_group_failure(self):
        with TemporaryDirectory(dir="/private/tmp") as tmp:
            root = Path(tmp)
            db = initialize(root, activity=False)
            store = StockRepository(db)
            sid = "001234.SZ"
            other = "601234.SH"
            with store.transaction() as c:
                store.ensure_domain(c)
                c.execute(
                    "INSERT INTO instrument VALUES(?,?,?,?,?)", (sid, "stock", "SZ", sid[:6], "隔离公司")
                )
                store.write(c, "f10-industry:" + sid, "sample")
                store.write(
                    c,
                    "f10-members:sample",
                    dict(path="一级/二级/三级", members=[sid, other], version="m1", observed="2026-09-20"),
                )
                for group, keys in zip(("quote", "finance"), F10_GROUPS):
                    metrics = {
                        k: dict(
                            date="2026-09-30",
                            median="-4.1",
                            rows=[dict(id=sid, rank=8, value="-5"), dict(id=other, rank=None, value=None)],
                            version=k,
                        )
                        for k in keys
                    }
                    if group == "finance":
                        metrics[keys[1]]["date"] = "2026-06-30"
                    store.write(
                        c,
                        "f10-" + group + ":sample",
                        dict(industry="sample", membership="m1", metrics=metrics,
                             comparable_ordinary_pe_ttm_period="2026-09-30"),
                    )
            with db.read() as c:
                peers = read_peers(store, c, sid)
            self.assertEqual(len(peers["metrics"]), 3)
            self.assertEqual(peers["metrics"][0]["rows"][0]["rank"], 8)
            self.assertEqual(peers["metrics"][0]["median"], "-4.1")
            self.assertEqual(peers["members"][1]["source_id"], other)
            self.assertEqual(peers["members"][1]["stock"]["id"], other)
            self.assertIsNone(peers["comparable_pe_period"])
            with store.transaction() as c:
                batch = store.read(c, "f10-quote:sample")
                batch["comparable_parent_pe_ttm_period"] = "2026-09-30"
                store.write(c, "f10-quote:sample", batch)
            with db.read() as c:
                self.assertEqual(read_peers(store, c, sid)["comparable_pe_period"], "2026-09-30")
