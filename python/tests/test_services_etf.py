"""ETF 默认路径与按需报告相互独立，四只成员复用同一张日值表。"""

from datetime import timedelta
from decimal import Decimal
from unittest.mock import MagicMock, patch

from pmi.services import etf
from pmi.sources import disclosures
from pmi.store import facts, read, write
from pmi.store.originals import save_original

from test_services import A, B, C, ETF, Isolated, interval

CORE = etf.POOL[0]
LINK = "https://www.sse.com.cn/disclosure/fund/announcement/a.pdf"


def notice(sid, title="2023年年度报告", url=LINK):
    return dict(SECURITY_CODE=sid[:6], SSEDATE=str(B), TITLE=title, URL=url)


def index(rows):
    return dict(sqlId=disclosures.SH_ANN, pageHelp=dict(pageNo=1, pageSize=100, total=len(rows)), result=rows)


class Funds(Isolated):
    def setUp(self):
        super().setUp()
        self.app.update_catalog("etf")
        self.calls.clear()

    def test_one_click_non_pool_no_disclosure_no_pdf_no_auto(self):
        self.assertNotIn(ETF, etf.POOL)
        with patch("pmi.sources.disclosures.pdfplumber.open") as pdf:
            result = self.app.update(ETF)
            self.assertEqual(result.status, "succeeded")
            self.assertEqual(self.sources, ["mairui.jj.lsjz", "mairui.jj.jjgk", "sse.yunhq",
                                            "sse.JJGM_SEARCH_L", "sse.JJGM_SEARCH_L"])
            self.assertEqual(result.sent_requests, 2)
            self.calls.clear()
            self.assertEqual(self.app.update(ETF).status, "no_change")
            page = self.app.etf_detail(ETF)
            self.assertEqual(page["holders"], {})
            self.assertEqual(page["profile"]["glr"]["text_value"], "合成管理人")
            a, b = page["rows"]
            self.assertIsNone(a.flow_yuan)
            self.assertEqual((b.raw_difference, b.comparable_difference, b.flow_yuan), (20000, 20000, 40000))
            self.assertEqual((b.premium_pct, b.estimated_assets, b.nav_currency, b.price_currency),
                             (5, 240000, "CNY", "CNY"))
            self.assertNotIn(ETF, self.app.flows()["members"])
            self.assertFalse(self.calls)
            self.at += timedelta(days=1)
            self.start().etf_detail(ETF)
            self.assertFalse(self.calls)
            self.app.update(ETF)
            self.assertEqual(self.calls[0][2], {"start": str(C), "end": str(C)})
            self.assertFalse(any("notice" in s or "report" in s for s in self.sources))
            pdf.assert_not_called()
        with read(self.root) as db:
            self.assertFalse(db.execute("SELECT 1 FROM etf_daily_fact WHERE currency IS NOT NULL").fetchone())

    def test_manager_only_fills_missing_field_and_retries_alone(self):
        self.responses["mairui.jj.jjgk"] = dict(glr="华泰柏瑞基金")
        self.responses["mairui.jj.lsjz"] = [dict(t=str(A), dwjz=1, ljjz=2), dict(t=str(B), dwjz=2)]
        self.responses["huatai_pb.nav"] = TimeoutError()
        failed = self.app.update(ETF)
        self.assertEqual((failed.status, self.calls[-1][2]), ("partial", {"date": str(B)}))
        row = self.app.etf_detail(ETF)["rows"][-1]
        self.assertEqual((row.close, row.unit_nav, row.cumulative_nav), (Decimal("2.10"), 2, None))
        self.responses["huatai_pb.nav"] = dict(totalCount=1, totalPage=1, isHb=False, currentPage=1,
            dataList=[dict(fundcode=ETF[:6], date=str(B), netvalue=99, totalnetvalue="2.30")])
        self.calls.clear()
        done = self.app.retry(failed.job_id)
        self.assertEqual(done.status, "succeeded")
        self.assertEqual(self.sources, ["huatai_pb.nav"])
        row = self.app.etf_detail(ETF)["rows"][-1]
        self.assertEqual((row.unit_nav, row.cumulative_nav), (2, Decimal("2.30")))
        self.assertEqual(row.inputs["unit_nav"].source, "mairui.jj.lsjz")
        self.assertEqual(row.inputs["cumulative_nav"].source, "huatai_pb.nav")

    def test_manual_retry_primary_after_manager_filled_days(self):
        self.responses["mairui.jj.jjgk"] = dict(glr="华泰柏瑞基金")
        self.responses["mairui.jj.lsjz"] = TimeoutError()
        self.responses["huatai_pb.nav"] = lambda req: dict(
            totalCount=1, totalPage=1, isHb=False, currentPage=1,
            dataList=[dict(fundcode=ETF[:6], date=req.params["date"], netvalue="1.98", totalnetvalue=3)])
        failed = self.app.update(ETF)
        self.assertEqual(self.app.etf_detail(ETF)["rows"][-1].unit_nav, Decimal("1.98"))
        self.assertIn("超时", failed.reason)
        self.calls.clear()
        del self.responses["mairui.jj.lsjz"]
        self.assertEqual(self.app.retry(failed.job_id).status, "succeeded")
        self.assertEqual(self.sources, ["mairui.jj.lsjz"])
        self.assertEqual(self.app.etf_detail(ETF)["rows"][-1].unit_nav, 2)
        self.assertEqual(self.app.details(failed.job_id)[-1]["bypass_failure_cache"], 1)

    def test_report_failure_retry_and_holder_merging(self):
        self.app.update(CORE)
        self.calls.clear()
        self.responses["sh.notices"] = index([notice(CORE)])
        self.responses["sh.etf.report"] = TimeoutError()
        failed = self.app.load_reports(CORE)
        self.assertEqual(self.sources, ["sh.notices", "sh.etf.report"])
        self.assertEqual((failed.sent_requests, failed.status), (0, "partial"))
        self.assertIn("超时", failed.reason)
        self.assertEqual(self.app.etf_detail(CORE)["rows"][-1].flow_yuan, 40000)
        self.calls.clear()
        self.responses["sh.etf.report"] = b"%PDF-synthetic"
        payload = [dict(kind="holders", source=LINK + "#page=4", data=dict(
            scope=CORE + ":上市份额", total_shares="1000", institution_shares="600", feeder_shares="100",
            personal_shares="400", institution="60", personal="40"))]
        with patch("pmi.sources.disclosures.extract_report", return_value=payload) as parse:
            self.assertEqual(self.app.retry(failed.job_id).status, "succeeded")
            parse.assert_called_once()
        self.assertEqual(self.sources, ["sh.etf.report"])
        self.calls.clear()
        self.assertEqual(self.app.load_reports(CORE).status, "no_change")
        page, pool = self.app.etf_detail(CORE), self.app.flows()
        self.assertEqual(pool["members"][CORE]["institution"], page["institution"])
        self.assertEqual(page["institution"]["values"]["institution_shares"], 600)
        self.assertIsNone(page["institution"]["change_shares"])
        self.assertEqual(page["notices"][0]["disclosure_url"], LINK)
        self.assertFalse(self.calls)

    def test_core_pool_reports_only_when_requested_and_no_default_notices(self):
        self.responses["sh.notices"] = index([])
        self.assertEqual(self.app.load_reports().status, "no_change")
        self.assertCountEqual([c[1] for c in self.calls], etf.POOL)
        self.assertEqual(self.sources, ["sh.notices"] * 4)
        self.assertTrue(all(call[3] is None for call in self.calls))
        self.calls.clear()
        self.app.load_reports()
        self.assertFalse(self.calls)

    def test_confirmed_conversion_in_both_views_and_valid_zero(self):
        self.at += timedelta(days=1)
        self.app.update(CORE)
        self.responses["sh.notices"] = index([notice(CORE, "基金份额折算结果公告")])
        self.responses["sh.etf.conversion"] = b"%PDF-synthetic"
        page = MagicMock()
        page.extract_text.return_value = "交易代码：510050，折算基准日为2024年1月3日，折算比例为1.20。"
        with patch("pmi.sources.disclosures.pdfplumber.open") as pdf:
            pdf.return_value.__enter__.return_value.pages = [page]
            self.assertEqual(self.app.load_reports(CORE).status, "succeeded")
        detail = self.app.etf_detail(CORE)
        self.app.favorite(CORE)
        self.app.favorite(CORE, False)
        pool = self.app.flows()
        self.assertEqual(set(pool["members"]), set(etf.POOL))
        self.assertEqual(pool["members"][CORE]["rows"][-3:], detail["rows"])
        self.assertEqual((pool["amount_yuan"], pool["valid_members"]), (0, 1))
        _, b, c = detail["rows"]
        self.assertEqual((b.raw_difference, b.ratio, b.comparable_difference, b.flow_yuan),
                         (20000, Decimal("1.20"), 0, 0))
        self.assertEqual((c.ratio, c.flow_yuan), (1, 0))
        for n in (5, 20, 60):
            self.assertEqual(detail["totals"][n], etf.Total(0, 2, n))

    def test_unresolved_event_failure_keeps_raw_difference_only(self):
        self.app.update(CORE)
        self.responses["sh.notices"] = index([notice(CORE, "基金份额折算公告")])
        self.responses["sh.etf.conversion"] = b"error"
        failed = self.app.load_reports(CORE)
        self.assertIn("格式", failed.reason)
        row = self.app.etf_detail(CORE)["rows"][-1]
        self.assertEqual((row.raw_difference, row.ratio, row.comparable_difference, row.flow_yuan),
                         (20000, None, None, None))

    def test_missing_shares_and_incomparable_currency(self):
        self.at += timedelta(days=1)
        self.responses["mairui.jj.lsjz"] = lambda req: [
            dict(t=str(on), dwjz=2, ljjz=2, currency="USD") for on in interval(req)]
        self.responses["sse.JJGM_SEARCH_L"] = lambda req: (
            dict(sqlId="incorrect", result=[]) if req.params["date"] == str(B) else self.reply(req))
        result = self.app.update(ETF)
        self.assertEqual(result.status, "partial")
        a, b, c = self.app.etf_detail(ETF)["rows"]
        self.assertEqual(a.nav_currency, "USD")
        self.assertIsNone(a.premium_pct)
        self.assertIsNone(b.shares)
        self.assertIsNone(c.raw_difference)
        self.assertIsNone(c.flow_yuan)
        self.responses.clear()
        self.calls.clear()
        self.app.retry(result.job_id)
        self.assertEqual(self.sources, ["sse.JJGM_SEARCH_L"])
        self.assertIsNone(self.app.etf_detail(ETF)["rows"][-1].flow_yuan)

    def test_reverse_jump_and_no_forced_one(self):
        self.responses["mairui.jj.lsjz"] = [dict(t=str(A), dwjz=2, ljjz=2), dict(t=str(B), dwjz=1, ljjz=1)]
        self.app.update(ETF)
        with write(self.root) as db:
            original = save_original(db, source="sse.JJGM_SEARCH_L", fetched_at=self.at, body=b"synthetic change")
            facts.append(db, facts.FactKey("SH", B, ETF[:6], "shares"),
                         facts.EtfDaily(total_shares=Decimal("200000")), original=original, published_at=B)
        row = self.app.etf_detail(ETF)["rows"][-1]
        self.assertEqual(row.raw_difference, 100000)
        self.assertIsNone(row.ratio)
        self.assertIsNone(row.flow_yuan)

    def test_sz_price_pages_and_range_shares(self):
        sid = "159123.SZ"
        def sz(req):
            shares = req.source.endswith("jjgm")
            page = req.params["page"]
            cols = dict(code="代码", date="日期")
            cols.update(dict(s="规模(万份)") if shares else
                        dict(o="开盘", h="最高", l="最低", c="今收", v="成交量(份)", a="成交额(元)"))
            meta = dict(catalogid=req.source.split(".")[1], tabkey="tab1" if shares else "tab2",
                        pagecount=2, pageno=page, recordcount=2, pagesize=1, cols=cols)
            row = dict(code=sid[:6], date=str((A, B)[page - 1]), s=page, o=1, h=2, l=1, c=2, v=1, a=2)
            return [dict(metadata=meta, data=[row])]
        self.responses.update({"szse.1815_stock_snapshot": sz, "szse.scsj_fund_jjgm": sz})
        self.assertEqual(self.app.update(sid).status, "succeeded")
        self.assertEqual([c[2]["page"] for c in self.calls if c[0].startswith("szse.")], [1, 2, 1, 2])
        self.assertEqual(self.app.etf_detail(sid)["rows"][-1].flow_yuan, 20000)
        self.calls.clear()
        self.app.update(sid)
        self.assertFalse(self.calls)
