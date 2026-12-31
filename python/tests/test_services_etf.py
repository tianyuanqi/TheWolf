"""ETF 默认路径与按需报告相互独立，四只成员复用同一张日值表。"""

import json
from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import MagicMock, patch

from pmi.services import etf
from pmi.sources import disclosures, exchange
from pmi.store import facts, jobs, read, write
from pmi.store.originals import save_original

from test_services import CORE_POOL, A, B, C, ETF, Isolated, interval

CORE = CORE_POOL[0]
LINK = "https://www.sse.com.cn/disclosure/fund/announcement/a.pdf"


def notice(sid, title="2023年年度报告", url=LINK):
    return dict(SECURITY_CODE=sid[:6], SSEDATE=str(B), TITLE=title, URL=url)


def index(rows):
    return dict(sqlId=disclosures.SH_ANN, pageHelp=dict(pageNo=1, pageSize=100, total=len(rows)), result=rows)


class ShenzhenNotices(Isolated):
    sid = "159123.SZ"

    def setUp(self):
        super().setUp()
        self.app.update_catalog("etf")
        self.calls.clear()

    def page(self, on, total, start, count, page=1):
        rows = [dict(secCode=[self.sid[:6]], title=f"普通公告{i}", publishTime=str(on),
                     attachPath=f"/disc/disk03/finalpage/{on}/{i}.pdf") for i in range(start, start + count)]
        return dict(announceCount=total, pageNum=page, pageSize=50, data=rows)

    @property
    def windows(self):
        return [(p["start"], p["end"], p["page"]) for source, _, p, _ in self.calls if source == "sz.notices"]

    def test_split_then_resume_missing_page_only_and_extend_by_one_day(self):
        def respond(req):
            query = json.loads(req.body)
            self.assertEqual(query["pageSize"], 50)
            first, last = query["seDate"]
            if first != last:
                return self.page(A, 52, 999, 1)  # 不得保存截断页
            if first == str(A):
                if query["pageNum"] == 2:
                    raise TimeoutError()
                return self.page(A, 51, 0, 50)
            return self.page(B, 1, 51, 1)

        self.responses["sz.notices"] = respond
        failed = self.app.load_reports(self.sid)
        self.assertEqual(failed.status, "partial")
        self.assertIn("超时", failed.reason)
        self.assertEqual(self.windows, [(str(A), str(B), 1), (str(A), str(A), 1),
                                        (str(A), str(A), 2), (str(B), str(B), 1)])
        self.calls.clear()
        self.responses["sz.notices"] = self.page(A, 51, 50, 1, page=2)
        self.app = self.start()
        self.assertEqual(self.app.retry(failed.job_id).status, "succeeded")
        self.assertEqual(self.windows, [(str(A), str(A), 2)])
        with read(self.root) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM etf_report_fact WHERE kind='notice'").fetchone()[0], 52)
        self.calls.clear()
        self.assertEqual(self.app.load_reports(self.sid).status, "no_change")
        self.assertFalse(self.calls)
        self.at += timedelta(days=1)
        self.responses["sz.notices"] = self.page(C, 0, 0, 0)
        self.assertEqual(self.app.load_reports(self.sid).status, "no_change")
        self.assertEqual(self.windows, [(str(C), str(C), 1)])

    def test_short_second_page_reroutes_remaining_pages_and_checks_split_sum(self):
        def respond(req):
            p = req.params
            if p["start"] != p["end"]:
                return self.page(A, 101, 0, 50 if p["page"] == 1 else 0, p["page"])
            if p["start"] == str(A):
                return self.page(A, 50, 0, 50)
            return self.page(B, 0, 0, 0)

        self.responses["sz.notices"] = respond
        result = self.app.load_reports(self.sid)
        self.assertTrue(result.retryable)
        self.assertIn("总数不符", result.reason)
        self.assertEqual(self.windows, [(str(A), str(B), 1), (str(A), str(B), 2),
                                        (str(A), str(A), 1), (str(B), str(B), 1)])
        self.calls.clear()
        self.responses["sz.notices"] = lambda r: (self.page(B, 51, 50, 50) if r.params["page"] == 1
                                                  else self.page(B, 51, 100, 1, 2))
        self.assertEqual(self.app.retry(result.job_id).status, "succeeded")
        self.assertEqual(self.windows, [(str(B), str(B), 1), (str(B), str(B), 2)])
        with read(self.root) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM etf_report_fact WHERE kind='notice'").fetchone()[0], 101)

    def test_stop_after_split_keeps_boundaries_for_restart(self):
        self.at += timedelta(days=2)

        def stop(req):
            self.app.stopping.set()
            return self.page(A, 1, 0, 0)

        self.responses["sz.notices"] = stop
        ticket = self.app.load_reports(self.sid)
        self.assertEqual(ticket.status, "incomplete")
        self.calls.clear()
        self.responses["sz.notices"] = lambda r: (self.page(A, 1, 0, 1) if r.params["start"] == str(A)
                                                  else self.page(C, 0, 0, 0))
        self.assertEqual(self.start().retry(ticket.job_id).status, "succeeded")
        self.assertEqual(self.windows, [(str(A), str(B), 1), (str(C), "2024-01-05", 1)])

    def test_previous_hundred_row_receipt_only_needs_the_unseen_part(self):
        with write(self.root) as db:
            scope = dict(start=str(A), end=str(B), kind="etf", page=1, pages=2)
            old = jobs.enqueue(db, kind="sz.notices", target=self.sid, scope=json.dumps(scope))
            jobs.start(db, old)
            jobs.finish(db, old, "succeeded")
        self.responses["sz.notices"] = lambda r: (self.page(B, 151, 100, 50, 3) if r.params["page"] == 3
                                                  else self.page(B, 151, 150, 1, 4))
        self.assertEqual(self.app.load_reports(self.sid).status, "succeeded")
        self.assertEqual(self.windows, [(str(A), str(B), 3), (str(A), str(B), 4)])
        self.assertEqual(self.app.preview_reports(self.sid).total, 0)


class Funds(Isolated):
    def setUp(self):
        super().setUp()
        self.app.update_catalog("etf")
        self.calls.clear()

    def test_one_click_non_pool_no_disclosure_no_pdf_no_auto(self):
        self.assertNotIn(ETF, CORE_POOL)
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
            self.assertNotIn(ETF, {m["sid"] for m in self.app.flows()["members"]})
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

    def test_manager_nav_timeout_and_retry_fills_missing_day(self):
        for sid, name, source in ((CORE, "华夏基金", "huaxia.nav"), (ETF, "华泰柏瑞基金", "huatai_pb.nav")):
            with self.subTest(source=source):
                self.responses["mairui.jj.jjgk"] = dict(glr=name)
                self.responses["mairui.jj.lsjz"] = [dict(t=str(A), dwjz=2, ljjz=3)]
                self.responses[source] = TimeoutError()
                failed = self.app.update(sid)
                summary = self.app.etf_detail(sid)["summary"]
                self.assertEqual(summary.nav_errors, {str(B): "来源连接或读取超时"})
                self.assertEqual(summary.nav_unpublished, [])

                del self.responses["mairui.jj.lsjz"]
                self.app.retry(failed.job_id)
                filled = self.app.etf_detail(sid)["summary"]
                self.assertEqual(filled.latest_nav_date, B)
                self.assertEqual((filled.nav_errors, filled.nav_unpublished), ({}, []))

    def test_empty_manager_result_does_not_hide_primary_nav_timeout(self):
        self.responses["mairui.jj.jjgk"] = dict(glr="南方基金")
        self.responses["mairui.jj.lsjz"] = TimeoutError()
        self.responses["southern.nav"] = dict(code="ETS-5BP00000", data=dict(jjjzList=dict(
            list=[], pageNum=1, pageSize=31, size=0, total=0, isLastPage=True, hasNextPage=False)))
        failed = self.app.update(ETF)
        summary = self.app.etf_detail(ETF)["summary"]
        self.assertEqual(summary.nav_errors, {str(d): "来源连接或读取超时" for d in (A, B)})
        self.assertEqual(summary.nav_unpublished, [])

        self.responses["mairui.jj.lsjz"] = []
        self.app.retry(failed.job_id)
        empty = self.app.etf_detail(ETF)["summary"]
        self.assertEqual(empty.nav_errors, {})
        self.assertEqual(empty.nav_unpublished, [str(A), str(B)])

    def test_nav_status_uses_latest_attempt_per_day_and_source(self):
        with write(self.root) as db:
            def record(source, scope, status, reason):
                job = jobs.enqueue(db, kind=source, target=ETF, scope=json.dumps(scope))
                jobs.start(db, job)
                jobs.finish(db, job, status, reason=reason)

            record("mairui.jj.lsjz", dict(start=str(A), end=str(C)), "failed", "超时")
            record("mairui.jj.lsjz", dict(start=str(B), end=str(B)), "quota_paused", "额度不足")
            record("harvest.nav", dict(date=str(A)), "failed", "超时")
            record("harvest.nav", dict(date=str(B)), "incomplete", "补查未完成")
            record("harvest.nav", dict(date=str(C)), "failed", "旧错误")
            record("harvest.nav", dict(date=str(C)), "not_published", "未发布")
            errors, unpublished = etf._nav_statuses(db, ETF, [A, B, C])
        self.assertEqual(errors, {str(A): "超时", str(B): "额度不足；补查未完成", str(C): "超时"})
        self.assertEqual(unpublished, [])

    def test_retry_reuses_manager_values_after_restart_without_charging_again(self):
        self.responses["mairui.jj.jjgk"] = dict(glr="华泰柏瑞基金")
        self.responses["mairui.jj.lsjz"] = TimeoutError()
        self.responses["huatai_pb.nav"] = lambda req: dict(
            totalCount=1, totalPage=1, isHb=False, currentPage=1,
            dataList=[dict(fundcode=ETF[:6], date=req.params["date"], netvalue="1.98", totalnetvalue=3)])
        failed = self.app.update(ETF)
        self.assertEqual(self.app.etf_detail(ETF)["rows"][-1].unit_nav, Decimal("1.98"))
        self.assertIn("超时", failed.reason)
        used = sum(b.used for b in self.app.balances())
        self.calls.clear()
        reopened = self.start()
        done = reopened.retry(failed.job_id)
        self.assertEqual((done.status, done.retryable, done.completed), ("succeeded", False, done.total))
        self.assertFalse(self.calls)
        self.assertEqual(done.sent_requests, failed.sent_requests)
        self.assertEqual(sum(b.used for b in reopened.balances()), used)
        self.assertEqual(reopened.etf_detail(ETF)["rows"][-1].unit_nav, Decimal("1.98"))
        last = reopened.details(failed.job_id)[-1]
        self.assertEqual((last["status"], last["sent_requests"]), ("no_change", 0))
        self.assertEqual(reopened.inventory().pending, 0)

    def test_retry_only_requests_dates_missing_either_nav_field(self):
        self.at += timedelta(days=2)
        last = self.at.date()
        self.responses["mairui.jj.jjgk"] = dict(glr="华泰柏瑞基金")
        self.responses["mairui.jj.lsjz"] = TimeoutError()

        def manager(req):
            stamp = req.params["date"]
            row = dict(fundcode=ETF[:6], date=stamp, netvalue="1.98", totalnetvalue=3)
            if stamp == str(B):
                del row["totalnetvalue"]
            if stamp == str(last):
                del row["netvalue"]
            return dict(totalCount=1, totalPage=1, isHb=False, currentPage=1, dataList=[row])

        self.responses["huatai_pb.nav"] = manager
        failed = self.app.update(ETF)
        self.assertTrue(failed.retryable)
        self.calls.clear()
        del self.responses["mairui.jj.lsjz"]
        done = self.app.retry(failed.job_id)
        self.assertEqual((done.status, done.retryable), ("succeeded", False))
        self.assertEqual(self.sources, ["mairui.jj.lsjz"] * 2)
        self.assertEqual([r[2] for r in self.calls], [dict(start=str(d), end=str(d)) for d in (B, last)])
        self.assertEqual(done.sent_requests - failed.sent_requests, 2)
        self.assertEqual(self.app.inventory().pending, 0)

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
        self.assertEqual(next(m for m in pool["members"] if m["sid"] == CORE)["institution"], page["institution"])
        self.assertEqual(page["institution"]["values"]["institution_shares"], 600)
        self.assertIsNone(page["institution"]["change_shares"])
        self.assertEqual(page["notices"][0]["disclosure_url"], LINK)
        self.assertFalse(self.calls)

    def test_core_pool_reports_only_when_requested_and_no_default_notices(self):
        self.responses["sh.notices"] = index([])
        self.assertEqual(self.app.load_reports().status, "no_change")
        self.assertCountEqual([c[1] for c in self.calls], CORE_POOL)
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
        self.assertEqual({m["sid"] for m in pool["members"]}, set(CORE_POOL))
        rows = next(m for m in pool["members"] if m["sid"] == CORE)["rows"]
        self.assertEqual([{k: vars(r)[k] for k in etf.Daily.__annotations__} for r in rows], [vars(r) for r in detail["rows"]])
        self.assertEqual((pool["daily"][-1].flow_yuan, pool["daily"][-1].valid_flow), (0, 1))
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

    def test_etf_summary_pools_staggered_perf_curves_and_notice_categories(self):
        self.app.update_catalog("etf")
        self.calls.clear()
        self.responses["mairui.jj.lsjz"] = [
            dict(t=str(A), dwjz="2.0000", ljjz="2.2000"),
            dict(t=str(B), dwjz="2.1000", ljjz="2.3000"),
        ]
        self.assertEqual(self.app.update(CORE).status, "succeeded")
        detail = self.app.etf_detail(CORE)
        s = detail["summary"]
        self.assertTrue(s.cached)
        self.assertFalse(s.staggered)
        self.assertTrue(any(p.is_home for p in s.pools))
        self.assertEqual(s.latest_unit_nav, Decimal("2.1000"))
        self.assertEqual(detail["perf_ranges"]["all"].performance.fund_pct, Decimal("5"))
        self.assertEqual(len(detail["perf_ranges"]["all"].points), 2)
        self.assertEqual(detail["perf_ranges"]["all"].points[-1].return_pct, Decimal("5"))

        # 模拟盘后错峰：新增 C 日场内价而无 C 日净值/份额
        with write(self.root) as db:
            orig = save_original(db, source="sse.yunhq", fetched_at=self.at, body=b"staggered")
            facts.append(db, facts.FactKey("SH", C, CORE[:6], "price"),
                         facts.EtfDaily(open=Decimal("2.12"), high=Decimal("2.15"), low=Decimal("2.10"),
                                        close=Decimal("2.14"), volume_shares=Decimal("100"), amount_yuan=Decimal("214")),
                         original=orig, published_at=C)
        self.at += timedelta(days=1)
        stag = self.app.etf_detail(CORE)["summary"]
        self.assertTrue(stag.staggered)
        self.assertEqual(stag.latest_price_date, C)
        self.assertEqual(stag.latest_nav_date, B)
        self.assertEqual(stag.latest_flow_date, B)
        self.assertIsNotNone(stag.latest_change_pct)

        # B2 & B3：已有历史有效申赎（B日），C日出现反向跳变时 latest_reason 不得被吞没，且规模份额与申赎份额按各自日期分离
        with write(self.root) as db:
            orig = save_original(db, source="mairui.jj.lsjz", fetched_at=self.at, body=b"revjump")
            facts.append(db, facts.FactKey("SH", C, CORE[:6], "nav"),
                         facts.EtfDaily(unit_nav=Decimal("1.0500"), cumulative_nav=Decimal("2.3000"), currency="CNY"),
                         original=orig, published_at=C)
            facts.append(db, facts.FactKey("SH", C, CORE[:6], "shares"),
                         facts.EtfDaily(total_shares=Decimal("240000")), original=orig, published_at=C)
        rev = self.app.etf_detail(CORE)["summary"]
        self.assertEqual(rev.latest_flow_date, B)
        self.assertEqual(rev.latest_nav_date, C)
        self.assertIsNotNone(rev.latest_reason)
        self.assertIn("跳变", rev.latest_reason)
        self.assertEqual(rev.latest_assets_shares, Decimal("240000"))
        self.assertEqual(rev.latest_flow_shares, Decimal("120000"))
        self.assertEqual(rev.latest_raw_diff, Decimal("120000"))
        self.assertIsNone(rev.latest_change_pct)

        # B4：存在真实缺日（缺 2024-01-05，仅有 2024-01-08）时详情与目录列表均不跨缺日计算日涨跌幅
        gap_day = date(2024, 1, 8)
        self.at = self.at.replace(year=2024, month=1, day=8)
        with write(self.root) as db:
            orig = save_original(db, source="sse.yunhq", fetched_at=self.at, body=b"gapday")
            facts.append(db, facts.FactKey("SH", gap_day, CORE[:6], "price"),
                         facts.EtfDaily(open=Decimal("1.10"), high=Decimal("1.12"), low=Decimal("1.08"),
                                        close=Decimal("1.11"), volume_shares=Decimal("100"), amount_yuan=Decimal("111")),
                         original=orig, published_at=gap_day)
        gapped = self.app.etf_detail(CORE)["summary"]
        self.assertEqual(gapped.latest_price_date, gap_day)
        self.assertIsNone(gapped.latest_change_pct)

    def test_confirmed_split_blanks_change_pct_everywhere_and_nav_error_vs_unpublished(self):
        # 1. 已核实 1 拆 2 折算日，详情、搜索、自选、最近浏览均不得将份额拆分误报为暴跌 -50%
        self.responses["sse.yunhq"] = lambda req: dict(
            code=req.target[:6], begin=0, end=2, total=2,
            kline=[[str(A), 2, 2, 2, 2, 100, 200], [str(B), 1, 1, 1, 1, 200, 200]],
        )
        self.responses["mairui.jj.lsjz"] = [
            dict(jzrq=str(A), dwjz="2.0000", ljjz="2.0000"),
            dict(jzrq=str(B), dwjz="1.0000", ljjz="2.0000"),
        ]
        self.responses["sse.JJGM_SEARCH_L"] = lambda req: dict(
            sqlId=exchange.SCALE,
            result=[dict(SEC_CODE=CORE[:6], TOT_VOL="10" if req.params["date"] == str(A) else "20",
                         STAT_DATE=req.params["date"])])
        self.assertEqual(self.app.update(CORE).status, "succeeded")
        self.responses["sh.notices"] = index([notice(CORE, "基金份额折算结果公告")])
        self.responses["sh.etf.conversion"] = b"%PDF-synthetic"
        page = MagicMock()
        page.extract_text.return_value = "交易代码：510050，折算基准日为2024年1月3日，折算比例为2.00。"
        with patch("pmi.sources.disclosures.pdfplumber.open") as pdf:
            pdf.return_value.__enter__.return_value.pages = [page]
            self.assertEqual(self.app.load_reports(CORE).status, "succeeded")
        self.app.favorite(CORE, True)
        self.app.visit(CORE)
        self.assertIsNone(self.app.etf_detail(CORE)["summary"].latest_change_pct)
        self.assertIsNone(next(x for x in self.app.search(CORE[:6]) if x.sid == CORE).change_pct)
        self.assertIsNone(next(x for x in self.app.watchlist("favorites") if x.sid == CORE).change_pct)
        self.assertIsNone(next(x for x in self.app.watchlist("recent") if x.sid == CORE).change_pct)

        # 2. 净值接口超时失败 vs 净值空响应（未发布）：严格区分，绝不把超时误标为「净值未发布」
        self.responses["mairui.jj.lsjz"] = TimeoutError()
        failed_nav = self.app.update(ETF)
        self.assertEqual(failed_nav.status, "partial")
        err_sum = self.app.etf_detail(ETF)["summary"]
        self.assertIn(str(B), err_sum.nav_errors)
        self.assertIn("超时", err_sum.nav_errors[str(B)])
        self.assertNotIn(str(B), err_sum.nav_unpublished)

        self.responses["mairui.jj.lsjz"] = []
        self.app.retry(failed_nav.job_id)
        unpub_sum = self.app.etf_detail(ETF)["summary"]
        self.assertNotIn(str(B), unpub_sum.nav_errors)
        self.assertIn(str(B), unpub_sum.nav_unpublished)
        listed_item = next(x for x in self.app.search(CORE[:6]) if x.sid == CORE)
        self.assertIsNone(listed_item.change_pct)
