"""合成资料核对个股下载明细与整页结果。"""

from copy import deepcopy
import json
from types import SimpleNamespace
import unittest

from pmi.market_data.stock_lookup.download_status import capital_conflicts, explain_materials, set_page_result
from pmi.market_data.stock_lookup.eps_capital import CAPITAL_PENDING
from pmi.market_data.stock_lookup.finance_results import missing_fields


class StockDownloadStatusTest(unittest.TestCase):
    def setUp(self):
        self.end = "2025-06-30"
        self.finance = dict(kind="finance", state="ready", coverage="partial",
                            note="0 个报告期缺数据，2 项累计或单季字段待补")
        self.interim = dict(kind="interim", state="ready", period=self.end, coverage="partial")
        self.job = dict(materials=[self.finance, self.interim], business_updated=["interim"])
        self.metrics = [dict(key="eps", value="0", quarter="0"),
                        dict(key="gross_margin", value=None, quarter=None)]
        self.page = dict(prices=dict(daily=[{}]), business=[{}], peers_current=True, issues=dict(peers=""),
                         income_periods=dict(interim=self.end), finance_gaps=[], capital_conflicts=set(),
                         finance=[dict(period=self.end, metrics=self.metrics)], inapplicable={self.end: ("gross_margin", "ps")},
                         valuation=dict(items=[dict(key="pe", value=None, base="0"),
                                               dict(key="pb", value=None, base="-1"),
                                               dict(key="ps", value=None, base=None)]))

    def check(self, complete):
        explain_materials(self.job, self.page)
        set_page_result(self.job, self.page)
        self.assertEqual(self.job["page_complete"], complete)

    def test_zero_and_inapplicable_fields_are_not_gaps_and_old_counts_clear(self):
        self.check(True)
        self.assertIsNone(self.finance["note"])
        self.assertEqual(self.interim["coverage"], "complete")
        self.assertNotIn("待补", self.job["summary"])

    def test_totals_only_fallback_or_different_period_cannot_clear_partial(self):
        for periods, updated in (({}, ["interim"]), ({"interim": "2024-06-30"}, ["interim"]),
                                 ({"interim": self.end}, [])):
            self.page["income_periods"] = periods
            self.job["business_updated"] = updated
            self.check(False)
            self.assertEqual(self.interim["coverage"], "partial")
            self.assertIn("分项", self.interim["note"])

    def test_count_each_period_metric_once_preserve_source_fault_and_distinct_causes(self):
        self.finance["note"] = "财务接口超时，已保留上次结果"
        self.metrics.append(dict(key="adjusted", value=None, reason="未披露", quarter=None, quarter_reason="缺少累计值"))
        self.page["finance"] += [dict(period="2025-09-30", metrics=[
            dict(key="adjusted", value="0", quarter=None, quarter_reason="相邻版本不一致"),
            dict(key="eps", value="1.1", quarter=None, quarter_reason="与披露值不符")])]
        self.page["finance_gaps"] = [dict(period="2025-03-31", reason="最新版本待核")]
        self.check(False)
        note = self.finance["note"]
        self.assertEqual(missing_fields(self.page["finance"], self.page["inapplicable"]), 3)
        self.assertIn("财务接口超时", note)
        self.assertIn("2025-03-31 报告期 · 最新版本待核", note)
        self.assertIn("3 项指标待补", note)
        self.assertIn("扣非归母净利润（累计、单季） · 2025 年二季度", note)
        self.assertIn("财务接口未提供累计值", note)
        self.assertIn("扣非归母净利润（单季） · 2025 年三季度", note)
        self.assertIn("相邻版本不一致", note)
        self.assertIn("基本每股收益（单季） · 2025 年三季度", note)
        self.assertIn("与披露值不符", note)
        self.assertNotIn("毛利率", note)

    def test_eps_explanation_needs_same_release_and_preserves_underlying_measure(self):
        self.metrics[0].update(quarter=None, quarter_reason=CAPITAL_PENDING)
        history = self.page["finance"]
        before = deepcopy(history)
        public = "2025-07-01"
        trend = {self.end: SimpleNamespace(published="2025-08-20",
            data=dict(eps_capital=[dict(day=self.end, published=public, shares=None)]))}
        for released, floating, expected in ((public, 90, False), ("2025-07-02", 60, False), (public, 60, True)):
            row = dict(bdrq=self.end, plrq=released, zgb=100, xsltgf=10, ysltag=floating)
            conflicts = capital_conflicts(history, trend, "2025-09-01", lambda: dict(windows=[json.dumps([row])]))
            self.assertEqual(bool(conflicts), expected)
        self.page["capital_conflicts"] = conflicts
        self.check(False)
        self.assertIn("限售股和流通 A 股合计与总股本不一致", self.finance["note"])
        self.assertEqual(history, before)

    def test_page_notes_identify_unavailable_peers_valuation_and_business(self):
        self.job.update(business_partial=True, business_issue="经营分析 · 模拟分项接口超时")
        self.page.update(peers_current=False, peers=None, issues=dict(peers="没有当前行业批次"))
        self.page["valuation"]["items"][0].update(base=None, reason="缺少归母净利润")
        self.check(False)
        self.assertIn("同行对比（行情、财务） · 没有当前行业批次", self.job["summary"])
        self.assertIn("市盈率", self.job["summary"])
        self.assertIn("缺少归母净利润", self.job["summary"])
        self.assertIn("模拟分项接口超时", self.job["summary"])
        self.assertNotIn("市销率", self.job["summary"])
