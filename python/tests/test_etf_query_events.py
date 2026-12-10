"""ETF 官方定期报告事件提取的隔离用例，不下载或修改真实基金资料。"""

import unittest

from pmi.market_data.etf_query.events import ReportEvents


class Page:
    def __init__(self, tables=()):
        self.tables = tables

    def extract_tables(self):
        return self.tables


PERIOD = "本报告期自2026年1月1日起至6月30日止。"
SPLITS = """§9 开放式基金份额变动
本报告期期初基金份额总额 325,000.00
本报告期基金总申购份额 20,000
减：本报告期基金总赎回份额 10,000
本报告期基金拆分变动份额 -
本报告期期末基金份额总额 335,000
"""
HEADER = ["序号", "权益登记日", "场内除息日", "场外除息日", "每10份基金份额分红数", "现金形式发放总额",
          "再投资形式发放总额", "本期利润分配合计", "备注"]
PAYOUT = ["1", "2026年1月16日", "2026年1月19日", "-", "1.23", "100.00", "-", "100.00", "-"]
TOTAL = ["合计", "-", "-", "-", "1.23", "100.00", "-", "100.00", "-"]
NO_DIV = "本基金本报告期未进行利润分配，符合基金合同的规定。"
DIV_HEAD = "本期利润分配情况 单位：人民币元 场内除 场外除 息日 息日"


def parse(dividend, splits=SPLITS, period=PERIOD):
    evidence = ReportEvents()
    evidence.observe(2, Page(), period)
    for i, text, table in dividend:
        evidence.observe(i, Page(table), text)
    evidence.observe(54, Page(), splits)
    return evidence.rows("2026-06-30", "2026-08-29", "https://www.sse.com.cn/test.pdf")


class ReportEventTests(unittest.TestCase):
    def test_explicit_no_distribution_and_zero_split(self):
        records = parse([(11, NO_DIV, [])])
        self.assertEqual(len(records), 116)
        self.assertTrue(all(r["public"] == "2026-08-29" and r["data"]["verified_events"] == [] for r in records))
        self.assertTrue(all(r["source"].endswith("#page=11") and r["data"]["split_evidence_page"] == 54 for r in records))
        self.assertFalse(parse([(11, "本基金根据需要进行利润分配。", [])]))
        for split_table in (SPLITS.replace(" 335,000", " 335,001"), SPLITS.replace("份额 -", "份额 15")):
            income_only = parse([(11, NO_DIV, [])], split_table)
            self.assertEqual(len(income_only), 116)
            self.assertTrue(all(r["data"] == {"income_verified":True} for r in income_only))
        self.assertFalse(parse([(11, NO_DIV, [])], period="上年度可比期间为2026年1月1日至6月30日"))

    def test_complete_cash_table_paid_per_ten_and_report_time(self):
        records = parse([(32, DIV_HEAD, [[HEADER]]), (33, "续表", [[PAYOUT, TOTAL]])])
        event, *daily = records
        self.assertEqual(event["date"], "2026-01-19")
        self.assertEqual(event["public"], "2026-08-29")
        self.assertEqual(event["data"], {"type": "dividend", "per_unit": "0.123"})
        self.assertTrue(event["source"].endswith("#page=33"))
        self.assertEqual(len(daily), 116)
        self.assertEqual([r["date"] for r in daily if r["data"]["verified_events"]], ["2026-01-19"])
        self.assertEqual(parse([(32, DIV_HEAD, [[HEADER, PAYOUT, TOTAL]])], "")[0]["kind"], "event")
        income = parse([(32, DIV_HEAD, [[HEADER, PAYOUT, TOTAL]])], "")[1:]
        self.assertEqual(len(income),116)
        self.assertTrue(all(r["data"] == {"income_verified":True} for r in income))

    def test_missing_or_conflicting_table_is_not_proof(self):
        self.assertFalse(parse([(30, DIV_HEAD, [[HEADER, PAYOUT]])]))
        self.assertFalse(parse([(30, DIV_HEAD, [[HEADER, PAYOUT, [*TOTAL[:4], "1.24", *TOTAL[5:]]]])]))
        self.assertFalse(parse([(30, DIV_HEAD, [[HEADER, PAYOUT, TOTAL]]), (31, NO_DIV, [])]))
        self.assertFalse(parse([(30, DIV_HEAD, [[HEADER, PAYOUT, TOTAL], [HEADER, PAYOUT, TOTAL]])]))
        self.assertFalse(parse([(30, DIV_HEAD.replace("人民币元", "美元"), [[HEADER, PAYOUT, TOTAL]])]))
        swapped = [*HEADER[:2], HEADER[3], HEADER[2], *HEADER[4:]]
        self.assertFalse(parse([(30, DIV_HEAD, [[swapped, PAYOUT, TOTAL]])]))

    def test_explicit_reinvestment_day(self):
        for terms in ("场内基金份额的红利再投资金额按除息日基金份额净值折算。",
                      "对于场内基金份额，红利再投资金额按除息日的本基金份额净值折算。"):
            with self.subTest(terms=terms):
                records = parse([(20, terms, []), (32, DIV_HEAD, [[HEADER, PAYOUT, TOTAL]])])
                self.assertTrue(records[0]["data"]["reinvest_at_ex_nav"])
                self.assertEqual(records[0]["data"]["reinvestment_basis_page"], 20)

    def test_cash_distribution_without_applicable_reinvestment_terms(self):
        for terms in ("", "红利再投资金额按除息日基金份额净值折算。", "场外基金份额的红利再投资金额按除息日基金份额净值折算。",
                      "场内基金份额的红利再投资金额按红利发放日基金份额净值折算。"):
            with self.subTest(terms=terms):
                records = parse([(20, terms, []), (32, DIV_HEAD, [[HEADER, PAYOUT, TOTAL]])])
                self.assertEqual(records[0]["data"], {"type": "dividend", "per_unit": "0.123"})
