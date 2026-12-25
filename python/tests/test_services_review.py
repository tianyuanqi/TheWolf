"""精简 R3 首次复审回归。合成分页、归档移动、上市及披露边界，复用隔离发送端。"""

import json
from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import patch

from pmi.services import etf, planning
from pmi.services.common import days, due_quarters
from pmi.sources import exchange, mairui, run
from pmi.sources.fields import Invalid
from pmi.store import read, write

from test_services import A, B, C, ETF, STOCK, Isolated, bar, interval
from test_services_etf import LINK, index, notice

SZ = "159123.SZ"
HISTORY = "mairui.hsstock.history"
CAPITAL = "mairui.hsstock.financial.capital"


def sz_table(req, *, cutoff=None, size=20, direct=False):
    shares = req.source == exchange.SZ_SHARES
    archive = req.source == exchange.SZ_ARCHIVE
    params = req.params
    page = params["page"]
    dates = [d for d in interval(req) if not cutoff or shares or archive == (d <= cutoff)]
    cols = dict(code="基金代码", t="交易日期")
    cols.update(dict(s="基金份额(份)") if shares else
                dict(o="开盘", h="最高", l="最低", c="今收", v="成交量(份)", a="成交额(元)"))
    meta = dict(catalogid=req.source.split(".")[1], tabkey="tab1" if shares else "tab2",
                recordcount=len(dates), pagesize=size, pagecount=(len(dates) + size - 1) // size,
                pageno=page, cols=cols)
    if cutoff and not shares:
        if direct:
            meta["archiveDate"] = str(cutoff)
        else:
            echo = dict(txtDMorJC=req.target[:6], txtBeginDate=params["start"], txtHistoryMaxDate=str(cutoff))
            if not archive:
                echo["txtEndDate"] = params["end"]
            meta["conditions"] = [dict(name=k, defaultValue=v) for k, v in echo.items()]
    data = [dict(code=req.target[:6], t=str(on), s=10, o=1, h=2, l=1, c=2, v=1, a=2)
            for on in dates[(page - 1) * size:page * size]]
    return [dict(metadata=meta, data=data)]


class Shenzhen(Isolated):
    def setUp(self):
        super().setUp()
        self.app.update_catalog("etf")
        self.calls.clear()

    def test_five_calendar_days_dynamic_split_archive_restart_and_increment(self):
        self.at = self.at.replace(day=19)
        cutoff = date(2024, 1, 10)
        failed_day = str(C)

        def respond(req):
            if req.source == exchange.SZ_ARCHIVE and req.params["start"] == failed_day:
                raise TimeoutError()
            return sz_table(req, cutoff=cutoff, direct=self.at.day == 22)

        self.responses.update({source: respond for source in
                               (exchange.SZ_CURRENT, exchange.SZ_ARCHIVE, exchange.SZ_SHARES)})
        with read(self.root) as db:
            requests = planning.requests_for(db, self.app.preview(SZ).work[0])
        self.assertFalse(self.calls)
        for req in requests:
            if req.source == exchange.SZ_CURRENT:
                self.assertLessEqual((interval(req)[-1] - interval(req)[0]).days, 4)
        job = self.app.update(SZ)
        self.assertEqual(job.status, "partial")
        self.assertIn("超时", job.reason)
        archived = [p for s, _, p, _ in self.calls if s == exchange.SZ_ARCHIVE]
        self.assertEqual([p["start"] for p in archived], [str(d) for d in reversed(days(A, cutoff))])
        self.assertTrue(all(p["start"] == p["end"] for p in archived))
        for source, _, p, _ in self.calls:
            if source == exchange.SZ_CURRENT:
                self.assertLess((date.fromisoformat(p["end"]) - date.fromisoformat(p["start"])).days, 5)
        self.calls.clear()
        self.app = self.start()
        failed_day = None
        self.assertEqual(self.app.update(SZ).status, "succeeded")
        self.assertEqual(self.sources, [exchange.SZ_ARCHIVE])
        self.assertEqual(self.calls[0][2], dict(start=str(C), end=str(C), page=1))
        self.assertEqual(self.app.inventory().pending, 0)
        self.assertEqual(self.app.preview(SZ).total, 0)
        self.calls.clear()
        self.at = self.at.replace(day=22)
        cutoff = self.at.date()
        self.assertEqual(self.app.update(SZ).status, "succeeded")
        self.assertEqual([s for s in self.sources if s.startswith("szse.1815")],
                         [exchange.SZ_CURRENT, exchange.SZ_ARCHIVE])
        with read(self.root) as db:
            self.assertEqual(planning.sz_boundary(db), cutoff)
        self.assertEqual(self.app.inventory().pending, 0)
        self.assertTrue(all(row.close == 2 for row in self.app.etf_detail(SZ)["rows"]))

    def test_invalid_or_conflicting_boundary_not_saved(self):
        with self.assertRaisesRegex(Invalid, "五个自然日"):
            exchange.etf_history(SZ, A, date(2024, 1, 8))
        req = exchange.etf_history(SZ, A, B)
        response = sz_table(req, cutoff=A)
        response[0]["metadata"]["archiveDate"] = str(B)
        self.responses[req.source] = response
        result = run(self.root, req, self.send, clock=lambda: self.at)
        self.assertIn("冲突", result.reason)
        with read(self.root) as db:
            self.assertIsNone(planning.sz_boundary(db))

    def test_failed_page_two_reuses_first_page_and_its_range(self):
        def paged(req):
            if req.params["page"] == 2:
                raise TimeoutError()
            return sz_table(req, size=1)

        for source in (exchange.SZ_CURRENT, exchange.SZ_SHARES):
            self.responses[source] = paged
        failed = self.app.update(SZ)
        self.assertEqual(failed.status, "partial")
        for source in self.responses:
            self.responses[source] = lambda req: sz_table(req, size=1)
        self.calls.clear()
        self.assertEqual(self.start().retry(failed.job_id).status, "succeeded")
        self.assertEqual(self.sources, [exchange.SZ_CURRENT, exchange.SZ_SHARES])
        self.assertTrue(all(p == dict(start=str(A), end=str(B), page=2) for _, _, p, _ in self.calls))
        self.assertTrue(all(d["bypass_failure_cache"] for d in self.app.details(failed.job_id)[-2:]))
        self.assertEqual(self.app.inventory().pending, 0)

    def test_retry_first_page_with_recorded_pages_checks_real_scope(self):
        self.responses[exchange.SZ_CURRENT] = TimeoutError()
        self.responses[exchange.SZ_SHARES] = sz_table
        failed = self.app.update(SZ)
        first = next(d for d in self.app.details(failed.job_id) if d["kind"] == exchange.SZ_CURRENT)
        with write(self.root) as db:
            db.execute("UPDATE jobs SET scope=json_set(scope,'$.pages',2) WHERE job_id=?", (first["job_id"],))
        wrong = exchange.etf_history(SZ, A, B, page=2)
        with self.assertRaisesRegex(Invalid, "重试范围"):
            run(self.root, wrong, self.send, retry_of=first["job_id"], clock=lambda: self.at)
        self.responses[exchange.SZ_CURRENT] = lambda req: sz_table(req, size=1)
        self.calls.clear()
        self.assertEqual(self.app.retry(failed.job_id).status, "succeeded")
        self.assertEqual([call[2]["page"] for call in self.calls], [1, 2])
        retry = self.app.details(failed.job_id)[-2]
        self.assertEqual(retry["retry_of"], first["job_id"])
        self.assertEqual(json.loads(retry["scope"])["pages"], 2)
        self.assertEqual(self.app.inventory().pending, 0)

    def test_daily_retry_when_first_page_already_has_last_session(self):
        self.responses[exchange.SZ_SHARES] = sz_table
        self.responses[exchange.SZ_CURRENT] = sz_table
        self.app.update(SZ)
        self.at = self.at.replace(day=5)

        def descending(req):
            table = sz_table(req, size=1)
            table[0]["data"][0]["t"] = req.params["end" if req.params["page"] == 1 else "start"]
            return table

        def interrupted(req):
            if req.params["page"] == 2:
                raise TimeoutError()
            return descending(req)

        self.responses[exchange.SZ_CURRENT] = interrupted
        failed = self.app.execute(self.app.preview_batch())
        self.assertEqual(failed.status, "partial")
        self.calls.clear()
        self.responses[exchange.SZ_CURRENT] = descending
        self.assertEqual(self.app.retry(failed.job_id).status, "succeeded")
        self.assertEqual([p["page"] for _, _, p, _ in self.calls], [2])
        self.assertEqual(self.app.inventory().pending, 0)


class Coverage(Isolated):
    def test_new_notice_window_replaces_earlier_failed_index(self):
        self.app.update_catalog("etf")
        self.responses["sh.notices"] = TimeoutError()
        self.assertEqual(self.app.load_reports(ETF).status, "failed")
        self.assertEqual(self.app.inventory().pending, 1)
        self.at += timedelta(days=1)
        self.responses["sh.notices"] = index([])
        self.assertEqual(self.app.load_reports(ETF).status, "no_change")
        self.assertEqual(self.app.inventory().pending, 0)

    def test_later_window_clears_old_failures_without_deleting_history(self):
        self.app.update_catalog("stock")
        self.responses.update({HISTORY: TimeoutError(), CAPITAL: TimeoutError()})
        failed = self.app.update(STOCK)
        self.assertEqual(self.app.inventory().pending, 1)
        self.at += timedelta(days=1)
        self.responses.clear()
        self.responses[HISTORY] = [bar(A), bar(C)]
        self.assertEqual(self.app.update(STOCK).status, "partial")
        item, = self.app.inventory(pending_only=True).items
        self.assertTrue(all(g.dates == (B,) for g in item.gaps))
        self.assertTrue(any("超时" in g.reason for g in item.gaps))
        self.responses.clear()
        self.calls.clear()
        self.assertEqual(self.app.update(STOCK).status, "succeeded")
        self.assertEqual(self.sources, [HISTORY])
        self.assertEqual(self.calls[0][2], dict(start=str(B), end=str(B)))
        self.assertEqual(self.app.inventory().pending, 0)
        self.assertEqual(self.app.inventory(pending_only=True).items, [])
        self.assertTrue(all("超时" in d["reason"] for d in self.app.details(failed.job_id)))

    def test_unknown_listing_first_full_history_ignores_only_leading_gap(self):
        self.at += timedelta(days=1)
        self.responses["mairui.hslt.list"] = [dict(dm=STOCK, mc="示例科技")]
        self.responses[HISTORY] = [bar(C), bar(A)]
        self.app.update_catalog("stock")
        job = self.app.update(STOCK)
        self.assertEqual(job.status, "partial")
        self.assertIn("仍缺 1 日", job.reason)
        self.assertEqual(self.app.stock_detail(STOCK)["chart"].missing, [B])
        self.assertIsNone(self.app.search(STOCK)[0].listed)
        self.assertEqual(self.app.preview(STOCK).work[0].first, A)
        self.responses.clear()
        self.calls.clear()
        reopened = self.start()
        self.assertEqual(reopened.retry(job.job_id).status, "succeeded")
        self.assertEqual([c[2] for c in self.calls], [dict(start=str(B), end=str(B))])
        self.assertEqual(reopened.inventory().pending, 0)
        self.assertEqual(reopened.preview(STOCK).total, 0)

    def test_missing_listing_uses_capital_after_timeout(self):
        self.responses["mairui.hslt.list"] = [dict(dm=STOCK, mc="新股")]
        self.responses[HISTORY] = TimeoutError()
        self.responses[CAPITAL] = [dict(bdrq=str(B), zgb=150), dict(bdrq=str(A), zgb=100)]
        self.app.update_catalog("stock")
        failed = self.app.update(STOCK)
        self.assertEqual(failed.status, "partial")
        del self.responses[HISTORY]
        self.calls.clear()
        self.assertEqual(self.app.retry(failed.job_id).status, "succeeded")
        self.assertEqual([c[2] for c in self.calls], [dict(start=str(A), end=str(B))])
        self.assertEqual(self.app.inventory().pending, 0)

    def test_missing_listing_etf_uses_profile_before_exchange_and_retry(self):
        self.responses["mairui.fd.list.etf"] = [dict(dm=ETF, mc="新基金")]
        self.responses["mairui.jj.jjgk"] = dict(pub="20240102")
        self.responses[mairui.NAV_SOURCE] = TimeoutError()
        self.app.update_catalog("etf")
        failed = self.app.update(ETF)
        self.assertEqual(failed.status, "partial")
        self.assertEqual([p for s, _, p, _ in self.calls if s == "sse.yunhq"],
                         [dict(start=str(A), end=str(B))])
        self.assertEqual(self.sources.count("sse.JJGM_SEARCH_L"), 2)
        self.responses.clear()
        self.calls.clear()
        reopened = self.start()
        self.assertEqual(reopened.retry(failed.job_id).status, "succeeded")
        self.assertEqual([c[2] for c in self.calls], [dict(start=str(A), end=str(B))])
        self.assertEqual(reopened.inventory().pending, 0)
        self.assertEqual(reopened.preview(ETF).total, 0)

    def test_first_complete_net_values_trim_exchange_and_inventory(self):
        self.responses["mairui.fd.list.etf"] = [dict(dm=ETF, mc="新基金")]
        self.responses[mairui.NAV_SOURCE] = [dict(t=str(d), dwjz=1, ljjz=1) for d in (B, A)]
        self.app.update_catalog("etf")
        self.assertEqual(self.app.update(ETF).status, "succeeded")
        self.assertEqual(self.sources.count("sse.JJGM_SEARCH_L"), 2)
        self.assertEqual(self.app.inventory().pending, 0)
        self.assertEqual(self.start().preview(ETF).total, 0)

    def test_quarter_cutoffs_exclude_deadline_itself(self):
        for month, last_day, count in ((4, 30, 2), (8, 31, 1), (10, 31, 1)):
            deadline = date(2025, month, last_day)
            before = due_quarters(A, deadline)
            after = due_quarters(A, deadline + timedelta(days=1))
            self.assertEqual(len(after) - len(before), count)
            self.assertEqual(before, due_quarters(A, deadline.replace(day=1)))
        self.assertEqual(due_quarters(A, date(2025, 4, 30))[-1], date(2024, 9, 30))

    def test_not_due_reports_no_inventory_gap_or_repeated_charges(self):
        self.at = self.at.replace(year=2025, month=4, day=30)
        self.app.update_catalog("stock")
        self.responses["sz.notices"] = dict(announceCount=0, data=[])
        self.responses["mairui.hscp.jnfh"] = []
        financial = ["mairui.hsstock.financial." + table for table in mairui.FINANCE]
        available = due_quarters(A, self.at.date())
        for source in financial:
            self.responses[source] = lambda req: [
                dict(jzrq=str(on), plrq=str(on + timedelta(days=15)), yysr=10, jbmgsy=2,
                     jyhdcsdxjlxj=1, zczj=5) for on in available]
        self.assertEqual(self.app.update(STOCK, finance=True).status, "succeeded")
        self.assertEqual(self.app.inventory().pending, 0)
        self.calls.clear()
        self.assertEqual(self.app.update(STOCK, finance=True).sent_requests, 0)
        self.assertFalse(self.calls)
        self.at = self.at.replace(month=5, day=6)
        item, = self.app.inventory(pending_only=True).items
        expected = (date(2024, 12, 31), date(2025, 3, 31))
        self.assertEqual([g.dates for g in item.gaps if g.part in mairui.FINANCE], [expected] * 4)
        available.extend(expected)
        self.assertEqual(self.app.update(STOCK, finance=True).status, "succeeded")
        self.assertEqual([p for s, _, p, _ in self.calls if s in financial],
                         [dict(start=str(expected[0]), end=str(expected[1]))] * 4)
        self.assertEqual(self.app.inventory().pending, 0)


class Boundaries(Isolated):
    def test_performance_trims_edges_but_never_bridges_missing_nav(self):
        self.at = self.at.replace(day=8)
        self.app.update_catalog("etf")
        self.app.update(ETF)
        rows = self.app.etf_detail(ETF)["rows"]
        path = [replace(row, unit_nav=value) for row, value in
                zip(rows, [None, Decimal(2), Decimal("2.5"), Decimal("2.25"), None], strict=True)]
        result = etf.performance(path, benchmark={B: Decimal(1), path[3].date: Decimal("1.1")},
                                 benchmark_currency="CNY")
        self.assertEqual((result.fund_pct, result.max_drawdown_pct, result.difference_pct),
                         (Decimal("12.5"), 10, Decimal("2.5")))
        self.assertIsNone(etf.performance(path[:2] + path[3:]).fund_pct)
        path[2] = replace(path[2], unit_nav=None)
        self.assertIsNone(etf.performance(path).fund_pct)
        self.assertIsNone(etf.performance(path).max_drawdown_pct)
        self.assertIsNone(etf.performance(path[:2]).fund_pct)

    def test_only_original_periodic_reports_trigger_download(self):
        self.app.update_catalog("etf")
        titles = ["提示性信息", "更正", "补充", "说明", "公告", "摘要"]
        notices = [notice(ETF, "2023年年度报告" + suffix, LINK.replace("a.pdf", f"{i}.pdf"))
                   for i, suffix in enumerate(titles)]
        self.responses["sh.notices"] = index(notices + [notice(ETF)])
        self.responses["sh.etf.report"] = b"%PDF-synthetic"
        with patch("pmi.sources.disclosures.extract_report", return_value=[]) as parse:
            self.app.load_reports(ETF)
            parse.assert_called_once()
        self.assertEqual([p["url"] for s, _, p, _ in self.calls if s == "sh.etf.report"], [LINK])
        self.assertEqual(len(self.app.etf_detail(ETF)["notices"]), 7)

    def test_stock_trend_only_links_formal_document_on_matching_date(self):
        self.at = self.at.replace(month=5, day=6)
        self.app.update_catalog("stock")
        period = date(2024, 3, 31)
        for table in mairui.FINANCE:
            self.responses["mairui.hsstock.financial." + table] = [
                dict(jzrq=str(period), plrq="2024-04-25", yysr=100, jbmgsy=2, jyhdcsdxjlxj=30, zczj=500)]
        self.responses["mairui.hscp.jnfh"] = []
        rows = [dict(secCode=[STOCK[:6]], title=prefix + "2024年第一季度报告",
                     publishTime="2024-04-25", attachPath=f"/disc/disk03/finalpage/2024-04-25/{i}.pdf")
                for i, prefix in enumerate(("", "关于更正", "补充说明"))]
        self.responses["sz.notices"] = dict(announceCount=len(rows), data=rows)
        self.assertEqual(self.app.update(STOCK, finance=True).status, "succeeded")
        trend, = self.app.stock_detail(STOCK)["trends"]
        self.assertEqual(trend.links, ("https://disc.static.szse.cn" + rows[0]["attachPath"],))

    def test_unimplemented_bonus_does_not_cancel_market_cap(self):
        self.app.update_catalog("stock")
        self.responses["sz.notices"] = dict(announceCount=0, data=[])
        self.responses["mairui.hscp.jnfh"] = [
            dict(rdate=f"2023-0{i}-28", sdate=str(A), cdate=str(B), change=1, line=line)
            for i, line in enumerate(("停止实施", "已取消", "股东大会未通过", "终止实施", "预案"), 1)]
        self.assertEqual(self.app.update(STOCK, finance=True).status, "succeeded")
        page = self.app.stock_detail(STOCK)
        self.assertTrue(page["dividends"])
        self.assertEqual(page["valuations"][-1].market_cap, 10000)

    def test_gbk_abbreviations_when_missing_and_source_takes_priority(self):
        self.responses["mairui.hslt.list"] = [
            dict(dm=STOCK, mc="示例科技"), dict(dm="600123.SH", mc="合成实业", py="CUSTOM")]
        self.responses["mairui.fd.list.etf"] = [dict(dm=ETF, mc="沪深300ETF", py="")]
        self.app.update_catalog()
        self.calls.clear()
        self.assertEqual([s.sid for s in self.app.search("slkj")], [STOCK])
        self.assertEqual(self.app.search("00001")[0].sid, STOCK)
        self.assertEqual(self.app.search("hs300etf")[0].sid, ETF)
        self.assertEqual(self.start().search("custom")[0].pinyin, "CUSTOM")
        self.assertFalse(self.calls)
