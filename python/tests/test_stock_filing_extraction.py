"""财报原件字段、缺季、失败回执和同版本补提的隔离回归。"""
from collections import Counter
from datetime import date
from decimal import Decimal
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest import TestCase
from unittest.mock import patch
from types import SimpleNamespace
from uuid import uuid4

from pmi.market_data.stock_lookup.exchange_inputs import ExchangeInputs
from pmi.market_data.stock_lookup.filing_business import geographic_note, horizontal_sales, vertical_sales
from pmi.market_data.stock_lookup.filing_coverage import period_checks
from pmi.market_data.stock_lookup.filing_cells import table_facts
from pmi.market_data.stock_lookup.filing_identity import verify_filing_pages
from pmi.market_data.stock_lookup.filing_layout import merge_cells, statements, summaries
from pmi.market_data.stock_lookup.filing_tables import business_extract, financial_row
from pmi.market_data.stock_lookup.filing_trend import add_annual, financial_basis, share_evidence, summary_current
from pmi.market_data.stock_lookup.market_sources import MarketDownload
from pmi.market_data.stock_lookup.reports import CellText
from pmi.market_data.stock_lookup.research import read_research
from pmi.market_data.stock_lookup.sources import StockError, StockSource
from pmi.market_data.stock_lookup.szse import SzseReports
from pmi.market_data.storage.database import canonical
from pmi.market_data.storage.documents import Documents
from pmi.market_data.storage.originals import Originals
from stock_market_fixture import CUTOFF, filing, put, seed
from test_stock_lookup import settled


def cells(*items):
    return tuple(CellText(x-8, x+8, word) for x, word in items)


def title(word):
    return cells((180, word))


def empty():
    return {k: [] for k in ("current", "prior", "quarter")}


class GeometryTests(TestCase):
    def test_identity_binds_market_share_class_and_equal_length_lists(self):
        filing = dict(stock_id="000008.SZ", kind="annual", period_end="2025-12-31")
        title = "2025年年度报告"
        horizontal = "股票种类 股票上市交易所 股票代码 股票简称\nB股 深圳证券交易所 200008 样本B\nA股 深圳证券交易所 000008 样本"
        verify_filing_pages([title,horizontal],filing,"样本")
        vertical = "股票种类 H股 A股\n股票上市交易所 联交所 深交所\n股票简称 样本股份 样本\n股票代码 1234 000008"
        verify_filing_pages([title,vertical],filing,"样本")
        for line in ("股票简称 样本、样本B 股票代码 000008、200008",
                     "股票简称 样本（A股）、样本股份（H股） 股票代码 000008、01234、81234"):
            verify_filing_pages([title,line],filing,"样本")
        for bad in (horizontal.replace("深圳证券交易所","上海证券交易所"), vertical.replace("深交所","上交所"),
                    vertical.replace("1234 000008","000008 1234"),
                    "股票简称 样本A、样本B 股票代码 200008、000008",
                    "股票简称 样本（A股）、样本（H股） 股票代码 01234、000008、81234"):
            with self.assertRaises(StockError):
                verify_filing_pages([title,bad],filing,"样本")

    def test_scanned_statements_require_two_years_and_two_group_notes(self):
        from pmi.market_data.stock_lookup.filing_statement_cells import corroborated_annual_summary
        summary = ("近三年主要会计数据\n单位：元\n主要会计数据 2025年 2024年 本期比上年同期增减(%) 2023年\n"
                   "营业收入 100 90 11 70\n净利润 12 9 33 7\n经营活动产生的现金流量净额 15 11 36 8")
        note = "2025年度 人民币元\n合并财务报表主要项目注释\n"
        revenue = note + ("(1) 营业收入和营业成本情况\n2025年 2024年\n收入 成本 收入 成本\n"
                          "主营业务 90 70 80 62\n其他业务 10 7 10 6\n合计 100 77 90 68")
        cash = note + "将净利润调节为经营活动现金流量：\n2025年 2024年\n净利润 12 9\n经营活动产生的现金流量净额 15 11"
        def facts(pages):
            result = empty()
            corroborated_annual_summary(pages, "2025-12-31", {"currency": "CNY"}, result)
            return {c["label"]: c["value"] for c in result["current"]}
        self.assertEqual(facts([summary, revenue, cash])["营业成本"], "77")
        for other in (cash.replace("15 11", "15 10"), cash.replace("合并", "母公司"),
                      cash.replace("2025年 2024年", "2024年 2025年")):
            self.assertEqual(facts([summary, revenue, other]), {})
        self.assertEqual(facts([summary, revenue.replace("80 62", "80 60"), cash]), {})

    def test_combined_statement_uses_printed_group_and_year_even_when_reversed(self):
        from pmi.market_data.stock_lookup.filing_statement_cells import paired_facts
        # 母公司的两列在左，合并的两列在右，且合并上年在本年左侧。
        lines = [["项目","附注","2025年度","2024年度","2024年度","2025年度"],
                 ["公司","公司","合并","合并"],["一、营业总收入","80","70","10","13"]]
        xs = [[10,95,150,220,290,360],[150,220,290,360],[10,150,220,290,360]]
        words = [dict(text=s,x0=x,x1=x+24,top=20*i,bottom=20*i+8)
                 for i,row in enumerate(lines) for s,x in zip(row,xs[i])]
        page = SimpleNamespace(extract_words=lambda **options:words,width=420,page_number=7)
        physical = [dict(text=" ".join(row),top=20*i,bottom=20*i+8) for i,row in enumerate(lines)]
        out = empty()
        paired_facts(page,physical,2025,"利润表","千元",out)
        self.assertEqual([(c["value"],c["page"]) for c in out["current"]],[("13000",7)])
        self.assertEqual([c["value"] for c in out["prior"]],["10000"])
        words[8]["text"] = "公司"
        out = empty()
        paired_facts(page,physical,2025,"利润表","千元",out)
        self.assertEqual(out,empty())

    def test_conflicting_summary_and_statement_propagate_pages_to_metric(self):
        from pmi.market_data.stock_lookup.research_finance import Report
        left = dict(label="归母净利润",value="10001600",unit="元",source_value="10001600",source_unit="元",page=4)
        right = dict(left,value="10000000",source_value="10000",source_unit="千元",page=28)
        eps = dict(label="基本每股收益",value="1.23",unit="元/股",page=4)
        tables = dict(empty(),currency="CNY",scope="合并",current=[left,eps])
        merge_cells(tables,dict(empty(),current=[right]))
        filing = dict(stock_id="000008.SZ",period_end="2025-12-31",published_at="2026-03-30",sha256="a"*64)
        row, extract = financial_row(tables,filing)
        metric = Report(row,extract).metric("parent",None,False)
        self.assertIsNone(metric.value)
        self.assertIn("p.4、p.28",metric.reason)

    def test_amount_agreement_uses_disclosed_precision_and_preserves_conflicts(self):
        from pmi.market_data.stock_lookup.filing_layout import same_disclosure
        def cell(value, raw, unit):
            return dict(unit="元", value=value, source_value=raw, source_unit=unit)
        precise = cell("-1980351.22", "-1980351.22", "元")
        rounded = cell("-1980000", "-1980", "千元")
        self.assertEqual(same_disclosure([rounded, precise]), precise)
        self.assertIsNone(same_disclosure([rounded, cell("-1978000", "-1978000", "元")]))
        self.assertIsNone(same_disclosure([precise, dict(unit="元",value="-1980000")]))

    def test_rmb_translation_proves_presentation_only_with_explicit_group_policy(self):
        from pmi.market_data.stock_lookup.bse_financial import currency_declaration
        parent = "本公司采用人民币为记账本位币。"
        group = "本公司下属子公司根据经营环境确定其记账本位币，在编制财务报表时按照外币报表折算所述方法折算为人民币。"
        self.assertEqual(currency_declaration([parent + group]), (True, 1))
        for text in (parent, group, parent + group.replace("编制财务报表", "结算外币交易")):
            self.assertEqual(currency_declaration([text]), (None, None))
        self.assertEqual(currency_declaration([parent + group, "合并财务报表的列报货币为港币。"]), (False, None))

    def test_unchanged_shares_verify_both_endpoints_and_exclude_net_dividend_base(self):
        from pmi.market_data.stock_lookup.filing_layout import compact
        from pmi.market_data.stock_lookup.filing_share_cells import unchanged_ordinary_shares
        dividend = "报告期内，公司实施了2024年度利润分配方案：以实施权益分派股权登记日的公司总股本8,000股扣减回购股份300股后的7,700股为基数"
        no_change = "报告期内，公司股份总数及股本结构未发生变化。"
        note = "股本 期初余额 本次变动 期末余额\n股份总数 8,000.00 8,000.00"
        def verify(pages, period="2025-12-31"):
            return unchanged_ordinary_shares(pages, [compact(p) for p in pages], period)
        cells = [dividend, no_change, note]
        result = verify(cells)
        self.assertEqual((result["value"], result["page"]), ("8000", 3))
        for pages in ([dividend, note], [dividend.replace("实施了", "拟实施"), no_change, note],
                      [dividend, no_change, note.replace("8,000.00", "7,700.00", 1)]):
            self.assertIsNone(verify(pages))
        self.assertIsNone(verify(cells, "2025-06-30"))

    def test_ordinary_share_change_and_dated_cross_listing(self):
        from pmi.market_data.stock_lookup.filing_share_cells import total_row_change, share_cells
        def change(closing):
            row = ["三、股份", "1000", "100%", "200", "-50", "150", closing, "100%"]
            return [[SimpleNamespace(text=s) for s in row], [SimpleNamespace(text="总数")]]
        self.assertEqual(total_row_change(change("1150")), 1150)
        self.assertIsNone(total_row_change(change("1200")))
        quote = "截至2025年9月30日，公司总股本为1,500股，其中A股为900股，H股为600股。"
        for statement, expected in ((quote, ["1500"]), (quote.replace("900股", "901股"), []),
                                    (quote.replace("9月", "10月"), [])):
            values = empty()
            share_cells(b"", [statement], "2025-09-30", values)
            self.assertEqual([v["value"] for v in values["current"]], expected)

    def test_audit_currency_needs_two_matching_consolidated_figures(self):
        from pmi.market_data.stock_lookup.bse_financial import audited_currency
        filing = dict(period_end="2025-12-31", sha256="a"*64)
        parts = ["本公司采用人民币作为记账本位币", "审计报告\n关键审计事项\n截至2025年12月31日，公司货币资金余额为人民币5.23万元。",
                 "2025年度，财务报表所示营业收入发生额为人民币8.91万元。",
                 "合并资产负债表\n2025年12月31日\n单位：元\n项目 期末余额 期初余额\n货币资金 52325 40000",
                 "合并利润表\n单位：元\n项目 2025年度 2024年度\n其中：营业收入 89123 55111"]
        self.assertEqual(audited_currency(parts, filing)["statement_pages"], [4,5])
        for old,new in (("89123","90000"),("合并利润表","母公司利润表"),("2025年度 2024年度","2024年度 2025年度")):
            self.assertIsNone(audited_currency([*parts[:-1],parts[-1].replace(old,new)],filing))

    def test_cover_separates_announcement_id_and_normalizes_both_names(self):
        report = {"stock_id":"000008.SZ", "kind":"q3", "period_end":"2025-09-30"}
        cover = ["证券代码：000008 证券简称：样本A 公告编号：临2025-01\n2025年第三季度报告"]
        verify_filing_pages(cover, report, "样 本Ａ")
        for issuer, code in (("样本B", "000008"), ("样本A", "000009")):
            with self.assertRaises(StockError):
                verify_filing_pages(cover, report, issuer, code=code)

    def test_split_label_negative_thousands_and_separate_quarter_and_ytd(self):
        rows = [["项目", "本报告期", "同比增减", "年初至报告期末", "上年同期增减"],
                ["归属于上市公司股东的", "(2)", "42%", "0", "5%"],
                ["净利润（千元）", "", "", "", ""],
                ["基本每股收益（元/股）", "—", "", "0.12", ""]]
        boxes = [(i*100, 0, (i+1)*100, 20) for i in range(5)]
        tab = SimpleNamespace(extract=lambda:rows, rows=[SimpleNamespace(cells=boxes) for _ in rows])
        for rmb in (False, True):
            out = empty()
            table_facts(tab, 3, "2025-09-30", None, rmb, out)
            if rmb:
                self.assertEqual([(f["label"],f["value"]) for f in out["current"]], [("归母净利润","0"),("基本每股收益","0.12")])
                self.assertEqual([(f["value"],f["source_unit"],f["page"]) for f in out["quarter"]], [("-2000","千元",3)])
            else:
                self.assertEqual(out, empty())
            self.assertFalse(out["prior"])

    def test_annual_quarter_table_requires_columns_currency_and_reconciliation(self):
        rows = [title("九、2024年分季度主要财务数据"), title("单位：万元 币种：人民币"),
                cells(*zip((180,260,340,420), ("第一季度","第二季度","第三季度","第四季度"))),
                cells((80,"营业收入"),(180,"2"),(260,"3"),(340,"4"),(420,"5"))]
        tables = {"current":[dict(label="营业收入",unit="元",value="140000")]}
        add_annual({4:rows},"2024",tables)
        self.assertEqual([v["value"] for v in tables["reported_quarters"]],["20000","30000","40000","50000"])
        tables = {"current":[dict(label="营业收入",unit="元",value="10000")]}
        add_annual({4:rows},"2024",tables)
        self.assertNotIn("reported_quarters",tables)
        add_annual({4:[title("某子公司2024年分季度主要财务数据"),*rows[1:]]},"2024",tables)
        self.assertNotIn("reported_quarters",tables)

    def test_equity_evidence_rejects_preferred_or_unbound_date(self):
        rows = [title("合并资产负债表"),title("2024年6月30日"),title("单位：元 币种：人民币"),
                cells((60,"项目"),(200,"期末余额"),(300,"期初余额")),
                cells((60,"实收资本（或股本）"),(200,"100"),(300,"100")),
                cells((60,"其他权益工具")),cells((60,"其中：优先股")),cells((60,"永续债")),
                cells((60,"资本公积"),(200,"30"),(300,"20"))]
        self.assertIn("ordinary_basis",financial_basis({3:rows},"2024-06-30"))
        rows[6] = cells((60,"其中：优先股"),(200,"10"),(300,"10"))
        self.assertNotIn("ordinary_basis",financial_basis({3:rows},"2024-06-30"))
        self.assertNotIn("ordinary_basis",financial_basis({3:rows},"2024-09-30"))
        foreign = ["普通股股东 持股数量 持股比例（%） 国有法人 5,100 51.00 股　"
                   "截至2024年6月30日，公司总股本为10,000股"]
        self.assertNotIn("holding",share_evidence(foreign,"2024-06-30",{3:rows}))

    def test_old_summary_header_cannot_exchange_prior_with_current(self):
        rows = [title("2.1 主要财务数据"),title("单位：元 币种：人民币"),
                cells((100,"上年初至上年报告期末"),(200,"年初至报告期末"),(300,"增减")),
                cells((30,"营业总收入"),(100,"11"),(200,"88"),(300,"700"))]
        extracted = empty()
        summary_current({3:rows},"2024-03-31",extracted)
        self.assertFalse(any(c["value"]=="11" for c in extracted["current"]))

    def test_ordinary_profit_excludes_intraquarter_perpetual_payments(self):
        with patch("pmi.market_data.stock_lookup.filing_trend.financial_basis",return_value={"ordinary_basis":"两期表未列值"}):
            fields=share_evidence(["公司本季度发行并于季度末赎回永续债，本期向永续债持有人支付利息3元。"],
                                  "2024-06-30",{})
        self.assertNotIn("ordinary_basis",fields)
        self.assertTrue(fields["weighted_changed"])

    def test_effective_date_and_same_year_restatement(self):
        pages = ["股份变动情况表\n三、股份总数 100 100 40 40 140 100\n"
                 "2024年7月4日公司完成股份登记，公司股份总数由100股增加至140股。"
                 "会计差错更正：本年第一季度归属于母公司股东的净利润由40追溯调整为70。"]
        with patch("pmi.market_data.stock_lookup.filing_trend.financial_basis",return_value={"ordinary_basis":"合并权益表"}):
            output = share_evidence(pages,"2024-12-31",{})
        self.assertTrue(output["changed"])
        self.assertEqual([(p["start"],p["end"],p["values"]) for p in output["share_periods"]],
                         [("2024-01-01","2024-07-03",["100"]),("2024-07-04","2024-12-31",["140"])])

    def test_share_cancellation_disclosure_and_forecasts_have_no_effective_date(self):
        from pmi.market_data.stock_lookup.filing_trend import effective_day

        note = ("股份变动情况表\n三、股份总数 200 100 -10 -10 190 100\n根据公司2024年8月30日披露"
                "的实施结果公告，公司累计回购股份10股，并完成注销，公司股份总数由200股减少至190股。")
        with patch("pmi.market_data.stock_lookup.filing_trend.financial_basis", return_value={"ordinary_basis":"合并权益表"}):
            periods = share_evidence([note], "2024-12-31", {})["share_periods"]
            batches = share_evidence([note.replace("公司累计", "公司分批注销并累计")], "2024-12-31", {})["share_periods"]
            projected = share_evidence(["按目前预计，截至2024年9月30日，公司总股本为140股。"], "2024-06-30", {})
        self.assertTrue(periods[0]["discrete"])
        self.assertFalse(any(item.get("discrete") for item in batches))
        self.assertEqual(periods[1]["start"], "2024-12-31")
        self.assertEqual(projected["share_periods"], [])
        self.assertIsNone(effective_day("按照公司预计，股份变更登记完成日为2024年7月4日"))
        self.assertIsNone(effective_day("预计于2024年7月4日完成股份注销"))
        self.assertEqual(str(effective_day("原预计6月完成。2024年7月4日公司完成股份注销")), "2024-07-04")

    def test_current_shareholder_rows_constrain_the_same_denominator(self):
        from pmi.market_data.stock_lookup.research_finance import Report

        page = ("报告期末普通股股东总数和前十名股东\n股东性质 持股数量 持股比例（%）\n"
                "甲 国有法人 600 30.00 无\n乙 境内自然人 300 30.00 无\n前10名无限售条件股东")
        with patch("pmi.market_data.stock_lookup.filing_trend.financial_basis", return_value={"ordinary_basis":"合并权益表"}):
            evidence = share_evidence([page], "2024-03-31", {})
        self.assertEqual([x["count"] for x in evidence["holdings"]], ["600", "300"])
        rpt = Report(dict(date="2024-03-31", published_at="2024-04-20", values=[]),
                     dict(trend=evidence, facts={"cash": dict(value="100", proof="现金流量表")}))
        self.assertIn("冲突", rpt.metric("cash_ps", None, True).reason)

    def test_opposing_share_transactions_only_prove_closing_total(self):
        pages = ["股份变动情况表\n三、股份总数 100 100 40 40 140 100\n"
                 "本年先因可转债转股增加100股，随后回购注销60股，本年其他变动净额为40股，"
                 "公司股份总数由100股增加至140股。"]
        with patch("pmi.market_data.stock_lookup.filing_trend.financial_basis",return_value={"ordinary_basis":"合并权益表"}):
            result=share_evidence(pages,"2024-12-31",{})
        self.assertEqual([(p["start"],p["end"],p["values"]) for p in result["share_periods"]],
                         [("2024-12-31","2024-12-31",["140"])])

    def test_consolidated_dates_units_and_continuation(self):
        heading = title("合成公司2026年第三季度报告")
        header = cells((60, "项目"), (150, "附注"), (270, "2026年前三季度"), (400, "2025年前三季度"))
        sales = cells((60, "其中：营业收入"), (150, "25"), (270, "9.25"), (400, "8.25"))
        cost = cells((60, "营业成本"), (270, "(3.21)"), (400, "0"))
        raw = [heading, title("合并利润表"), title("2026年1—9月"), title("编制单位：合成公司"),
               title("单位：万元 币种：人民币 审计类型：未经审计"), header, sales]
        tail = [heading, cost, title("母公司利润表"), sales]
        result = empty()
        statements({1: raw, 2: tail}, [], "2026-09-30", result)
        self.assertEqual([(c["label"], c["value"], c["page"]) for c in result["current"]],
                         [("营业收入", "92500.00", 1), ("营业成本", "-32100.00", 2)])
        self.assertEqual([c["value"] for c in result["prior"]], ["82500.00", "0"])
        self.assertEqual(result["current"][0]["source_unit"], "万元")
        for replacement in [
            title("项目"), cells((60,"项目"), (270,"2026年第三季度"), (400,"2025年第三季度")),
            cells((60,"项目"), (270,"2026年前三季度"), (335,"2026年前三季度"), (400,"2025年前三季度")),
            cells((60,"项目"), (270,"2026年前三季度"), (330,"2024年前三季度"), (400,"2025年前三季度")),
        ]:
            result = empty()
            statements({1: [*raw[:-2], replacement, sales]}, [], "2026-09-30", result)
            self.assertFalse(result["current"])
        for index, replacement in [(1,title("母公司利润表")), (4,title("单位：美元")), (4,title("币种未知"))]:
            changed = list(raw)
            changed[index] = replacement
            result = empty()
            statements({1: changed}, [], "2026-09-30", result)
            self.assertFalse(result["current"])
        result = empty()
        statements({1: raw, 2: [title("其他公司2026年第三季度报告"), cost], 4: [heading, cost]}, [],
                   "2026-09-30", result)
        self.assertEqual([c["label"] for c in result["current"]], ["营业收入"])

    def test_summary_quarter_and_cumulative_stay_separate(self):
        head = title("合成公司2026年第三季度报告")
        first = [head, title("（一）主要会计数据和财务指标"), title("单位：元 币种：人民币"),
                 cells((50,"项目"), (200,"本报告期"), (270,"本报告期比上年同期增减"),
                       (360,"年初至报告期末"), (460,"年初至报告期末比上年同期增减")),
                 cells((50,"营业收入"), (200,"25"), (270,"3.00"), (360,"75"), (460,"4.00"))]
        tail = [head, cells((50,"加权平均净资产收益率")),
                cells((50,"（%）"), (200,"6.78"), (270,"减少"), (271,"0.01个百分点"), (360,"18.92"), (460,"增加"))]
        result = empty()
        summaries({1:first,2:tail}, ["合并利润表"], "2026-09-30", result)
        self.assertEqual([c["value"] for c in result["current"]], ["75","18.92"])
        self.assertEqual([c["value"] for c in result["quarter"]], ["25","6.78"])
        self.assertEqual(result["prior"], [])
        other = empty()
        other["current"] = [dict(result["current"][0], value="76")]
        merge_cells(result, other)
        self.assertEqual([c["label"] for c in result["current"]], ["加权平均净资产收益率"])

    def test_explicit_business_headings_columns_currency_and_notes(self):
        vertical = [title("主营业务分行业、分产品、分地区情况"), title("单位：元 币种：人民币"),
                    title("主营业务分行业情况"), cells((60,"分行业"), (200,"营业收入"), (350,"营业成本")),
                    cells((60,"甲行业"), (200,"200"), (350,"90")),
                    title("主营业务分销售模式情况"), cells((60,"直销"), (200,"200"), (350,"90"))]
        self.assertEqual([(r["dimension"], r["amount"]) for r in vertical_sales(vertical, 3)], [("industry","200")])
        group = cells((40,"项目"), (160,"按产品档次"), (310,"按销售渠道"), (460,"按地区"))
        names = cells((135,"产品甲"),(185,"产品乙"),(280,"直销"),(340,"代销"),(435,"国内"),(485,"国外"))
        values = cells((40,"主营业务收入"),(135,"5"),(185,"4"),(280,"2"),(340,"7"),(435,"8"),(485,"1"))
        horizontal = [title("销售情况"), title("单位：万元 币种：人民币"), group, names, values]
        self.assertEqual([r["amount"] for r in horizontal_sales(horizontal, 8)], ["50000","40000","80000","10000"])
        self.assertFalse(horizontal_sales([horizontal[0], title("单位：万元"), *horizontal[2:]], 8))
        self.assertFalse(horizontal_sales([*horizontal[:-1], cells((40,"销售成本"), *[(c.center,c.text) for c in values[1:]])], 8))
        note = [title("地理信息"), title("对外交易收入的分布："),
                cells((40,"项目"),(210,"本年发生额"),(390,"上年发生额")),
                cells((40,"境内"),(210,"8"),(390,"7")), cells((40,"境外"),(210,"2"),(390,"1")),
                cells((40,"合计"),(210,"10"),(390,"8")), title("注：对外交易收入归属于客户所处区域。")]
        totals = {"current":Decimal(10), "prior":Decimal(8)}
        self.assertEqual(len(geographic_note(note, 9, totals)), 2)
        for altered in [note[:-1], [*note[:-1], title("注：按非流动资产位置。")], [title("单位：美元"), *note]]:
            self.assertFalse(geographic_note(altered, 9, totals))
        self.assertFalse(geographic_note(note, 9, dict(totals, prior=Decimal(7))))

    def test_missing_states_and_cutoff_evidence(self):
        known = {"2025-09-30":{"published_at":"2025-10-27"}}
        self.assertNotIn("2026-09-30", period_checks(known, {}, date(2026,10,20)))
        self.assertIn("2026-09-30", period_checks(known, {}, date(2026,11,20)))
        self.assertNotIn("2026-09-30", period_checks(known, {"2026-09-30":"来源已核实"}, CUTOFF))
        filing_info = dict(stock_id="001234.SZ", period_end="2026-09-30", published_at="2026-10-21", sha256="a"*64)
        table = dict(scope="合并", currency="CNY", current=[
            dict(label="营业总收入", unit="元", value="0", page=1),
            dict(label="扣非归母净利润", unit="元", value=None, reason="原表明确未披露", page=1)],
            inapplicable=[dict(label="销售毛利率", reason="原表明确不适用", page=2)])
        _, extraction = financial_row(table, filing_info)
        self.assertEqual({k:v["state"] for k,v in extraction["fields"].items() if k in ("revenue","adjusted","eps","gross_margin")},
                         dict(revenue="extracted", adjusted="undisclosed", eps="pending", gross_margin="inapplicable"))
        business = business_extract(dict(currency="CNY", operations={"profile":{"text":"合成主业。","page":1},
            "income":{"unit":"元", "rows":[], "notes":{"region":"本期未披露地区分拆"},"disclosure_pages":{"region":4}}}))
        self.assertEqual(business["fields"]["region"]["state"], "undisclosed")
        self.assertEqual(business["fields"]["denominator"]["state"], "pending")


class FilingWorkflowTests(TestCase):
    sid = "001234.SZ"

    def setUp(self):
        # 这组固定原件覆盖 2021 至 2025 五个完整财年。
        self.enterContext(patch("pmi.market_data.history_config.HISTORY_YEARS", 5))
        temp = TemporaryDirectory(dir="/private/tmp")
        self.addCleanup(temp.cleanup)
        self.app = seed(Path(temp.name))
        self.addCleanup(self.app.close)
        self.base = self.app.source.root / "markets" / "SZ" / str(CUTOFF)
        self.path = self.base / "disclosures" / (self.sid + ".json")

    def run_job(self, kind=None):
        detail = self.app.details(self.sid)
        plan_key = "local_plan_id" if kind and kind != "finance_index" else "plan_id"
        self.app.start(self.sid, str(uuid4()), detail[plan_key], kind)
        return {p["kind"]:p for p in settled(self.app, self.sid)["materials"]}

    def record(self):
        with self.app.store.db.read() as c:
            return self.app.store.read(c, "download:" + self.sid)

    def test_absent_quarter_is_retryable_and_restored(self):
        index = json.loads(self.path.read_bytes())
        for y in range(2021,2025):
            for suffix, public, kind in [("03-31","04-25","q1"),("06-30","08-20","interim"),("09-30","10-21","q3")]:
                index["reports"].append(filing(self.base,self.sid,"明河能源",32,f"{y}-{suffix}",f"{y}-{public}",kind))
        missing = "2026-09-30"
        put(self.path, dict(index, reports=[r for r in index["reports"] if r["period_end"] != missing]))
        finance = self.run_job()["finance"]
        self.assertEqual((finance["count"], finance["coverage"]), (22,"partial"))
        self.assertIn(missing, finance["note"])
        self.assertTrue(self.app.details(self.sid)["enabled"])
        self.assertEqual(self.record()["period_checks"], [missing])
        put(self.path, index)
        finance = self.run_job("finance_index")["finance"]
        self.assertEqual((finance["count"], self.record()["period_checks"]), (23, []))
        self.assertNotIn(missing, [r["period"] for r in read_research(self.app,self.sid)["finance_gaps"]])
        self.assertEqual(finance["coverage"], "partial")  # 部分指标仍待核对

    def test_zero_periods_retains_each_failure_and_recovers(self):
        with patch("pmi.market_data.stock_lookup.market_sources.financial_row", side_effect=StockError("test", "列头不明")):
            result = self.run_job()
        record = self.record()
        disclosed = {r["period_end"] for r in json.loads(self.path.read_bytes())["reports"]}
        self.assertTrue(disclosed.issubset(record["financial_failures"]))
        self.assertTrue(all("原表字段 · 列头不明" in record["financial_failures"][end] for end in disclosed))
        self.assertIsNone(result["finance"]["object_id"])
        self.assertTrue(disclosed.issubset({g["period"] for g in read_research(self.app,self.sid)["finance_gaps"]}))
        self.assertEqual(self.run_job()["finance"]["count"], len(disclosed))
        self.assertNotIn("financial_failures", self.record())

    def test_local_reextract_reads_receipt_without_source_files_or_http(self):
        self.run_job()
        before = self.record()
        self.path.rename(self.path.with_suffix(".held"))
        (self.base/"filings").rename(self.base/"held-filings")
        (self.base/"sources.json").rename(self.base/"sources.held")
        with patch.object(StockSource, "read_url", side_effect=AssertionError("本地补提发生网络请求")), \
                patch.object(StockSource, "read_exchange_browser", side_effect=AssertionError("本地补提启动浏览器")):
            result = self.run_job("annual")
        after = self.record()
        self.assertEqual((result["annual"]["state"], result["annual"]["coverage"]), ("ready","partial"))
        self.assertEqual(before["requests"], after["requests"])
        self.assertEqual({k for k in before["receipts"] if before["receipts"][k]!=after["receipts"][k]}, {"annual"})
        self.assertEqual(before["materials"][2]["object_id"], after["materials"][2]["object_id"])
        with self.app.store.db.read() as c:
            self.assertTrue(Documents(c).get(before["receipts"]["annual"]))

    def test_conflicting_supplement_preserves_visible_business(self):
        self.run_job()
        before = self.record()
        def changed(table):
            result = business_extract(table)
            result["lines"][0]["amount"] = "999"
            return result
        with patch("pmi.market_data.stock_lookup.market_sources.business_extract", side_effect=changed):
            annual = self.run_job("annual")["annual"]
        self.assertEqual(annual["state"], "failed")
        self.assertIn("与原摘录不符", annual["note"])
        self.assertEqual(before["receipts"]["annual"], self.record()["receipts"]["annual"])
        prior = next(b for b in read_research(self.app,self.sid)["business"] if b["kind"] == "annual")
        self.assertNotEqual(prior["lines"][0]["amount"], "999")

    def test_old_ready_profile_recovers_fields_from_same_original(self):
        def profile_only(table):
            return business_extract({"operations":{"profile":table["operations"]["profile"]}})
        with patch("pmi.market_data.stock_lookup.market_sources.business_extract", side_effect=profile_only):
            self.run_job()
        old = self.record()
        annual = next(p for p in old["materials"] if p["kind"] == "annual")
        self.assertEqual(annual["state"], "ready")
        version = annual["object_id"]
        del annual["coverage"]
        del old["extract_versions"]["annual"]
        with self.app.store.transaction() as c:
            self.app.store.write(c,"download:"+self.sid,old)
        view = self.app.details(self.sid)
        self.assertEqual(next(p for p in view["materials"] if p["kind"]=="annual")["coverage"], "partial")
        self.assertEqual(self.run_job("annual")["annual"]["object_id"], version)
        new = self.record()
        with self.app.store.db.read() as c:
            first = Documents(c).get(old["receipts"]["annual"])["report_extracts"][version]["business"]
            final = Documents(c).get(new["receipts"]["annual"])["report_extracts"][version]["business"]
        self.assertEqual(first["profile"], final["profile"])
        self.assertEqual(first["lines"], [])
        self.assertEqual(final["lines"][0]["dimension"], "product")

    def test_busy_target_does_not_consume_other_request_id(self):
        self.run_job()
        token = self.app.details(self.sid)["local_plan_id"]
        entered, release = Event(), Event()
        original = MarketDownload.read
        def hold(job, kind):
            if kind == "annual":
                entered.set()
                release.wait(5)
            return original(job, kind)
        first, next_id = str(uuid4()), str(uuid4())
        with patch.object(MarketDownload, "read", hold):
            self.app.start(self.sid,first,token,"annual")
            try:
                self.assertTrue(entered.wait(4))
                with self.assertRaisesRegex(StockError, "正在处理其他资料"):
                    self.app.start(self.sid,next_id,token,"interim")
            finally:
                release.set()
            settled(self.app,self.sid)
        self.app.start(self.sid,next_id,token,"interim")
        self.assertEqual(settled(self.app,self.sid)["request_id"], next_id)
        with self.assertRaisesRegex(StockError, "标识已用于其他操作"):
            self.app.start(self.sid,next_id,token,"annual")


class PaginationTests(TestCase):
    def test_truncated_response_is_retained_and_only_verified_intervals_reused(self):
        temp = TemporaryDirectory(dir="/private/tmp")
        self.addCleanup(temp.cleanup)
        app = seed(Path(temp.name))
        self.addCleanup(app.close)
        sid, begin, end = "001234.SZ", "2026-03-01", "2026-03-04"
        plan = dict(stock_id=sid, market="SZ", as_of=str(CUTOFF), max_requests=10)
        record = {"requests":0, "max_requests":10}
        def change(kind, update):
            with app.store.transaction() as c:
                app.store.ensure_domain(c)
                update(c, record, {})
            return True
        inputs = ExchangeInputs(app.store, app.source, plan, change, lambda: None)
        reader = SzseReports(sid,CUTOFF,inputs)
        bad = canonical({"announceCount":2,"data":[]})
        calls=Counter()
        def fetch(kind, url, limit, *, json_body):
            dates=tuple(json_body["seDate"])
            calls[dates]+=1
            if dates==(begin,end):
                return bad
            if dates == ("2026-03-03", end) and calls[dates] == 1:
                raise StockError("stock_material_unavailable", "合成子段超时")
            public=dates[1]
            row=dict(secCode=[sid[:6]],secName=["合成公司"],publishTime=public,
                     title="合成公司2025年年度报告",attachPath=f"/disc/disk03/finalpage/{public}/synthetic.PDF")
            return canonical({"announceCount":1,"data":[row]})
        with patch.object(inputs,"fetch",side_effect=fetch):
            with self.assertRaisesRegex(StockError, "子段超时"):
                reader._window("finance",begin,end)
            self.assertEqual(len(SzseReports(sid,CUTOFF,inputs)._window("finance",begin,end)),2)
            self.assertEqual(len(SzseReports(sid,CUTOFF,inputs)._window("finance",begin,end)),2)
        self.assertEqual(calls, {(begin,end):1,(begin,"2026-03-02"):1,("2026-03-03",end):2})
        locator=reader.index_url(sid,begin,end,1)
        self.assertIsNone(inputs.stored(locator))
        with app.store.db.read() as c:
            failure=Documents(c).get(next(iter(record["report_page_failures"].values())))
        self.assertEqual([failure[k] for k in ("declared","expected","received","page")],[2,2,0,1])
        self.assertEqual(Originals(app.store.db).get(failure["object_id"]), bad)
        # 日期不变也不能以少收的两段当作完整目录。
        locator=reader.split_locator(begin, end)
        inputs.remember_split("finance",locator,3)
        with self.assertRaisesRegex(StockError,"合计"):
            SzseReports(sid,CUTOFF,inputs)._window("finance",begin,end)
        self.assertIsNone(inputs.split_total(locator))
