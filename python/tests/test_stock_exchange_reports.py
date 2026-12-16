"""单股点击才读取交易所分页和原件。传输替身、中文 PDF 和数据库均属于临时测试。"""

from collections import Counter
from contextlib import nullcontext
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

from http_test_support import disk
from pmi.market_data.stock_lookup import StockError, StockSource
from pmi.market_data.stock_lookup.filing_pdf import from_pages
from pmi.market_data.stock_lookup.filing_tables import business_extract
from pmi.market_data.stock_lookup.filing_tables import financial_row
from pmi.market_data.stock_lookup.filing_identity import verify_filing_pages
from pmi.market_data.stock_lookup.research_finance import Report, financial_history
from pmi.market_data.stock_lookup.reports import text_pages
from pmi.market_data.stock_lookup.research import read_research
from pmi.market_data.stock_lookup.sources import SHANGHAI
from pmi.market_data.stock_lookup.sse_reports import disclosures_for_row, index_page, pdf_url
from pmi.market_data.stock_lookup.bse_reports import index_page as bse_page, previous_code
from pmi.market_data.stock_lookup.bse_tables import bse_tables, statement_cells
from pmi.market_data.stock_lookup.bank_statement import group_summary, quarter_body, quarter_statement
from pmi.market_data.stock_lookup.bank_notes import annual_quarters, ordinary_equity, parent_basis_page, region_income
from pmi.market_data.stock_lookup.research_valuation import cumulative_ttm
from pmi.market_data.stock_lookup.sse_reports import SseReports
from pmi.market_data.storage.documents import Documents
from pmi.market_data.stock_lookup.sse_prices import price_rows
from pmi.market_data.stock_lookup.exchange_inputs import count_request
from pmi.market_data.storage.database import canonical
from stock_market_fixture import BANK_INTERIM_STATEMENT, CUTOFF, put, report_pdf, seed
from test_stock_lookup import settled, states

SID = "601232.SH"
HOSTS = ("query.sse.com.cn", "www.sse.com.cn")
FOLDER = "/disclosure/listedinfo/announcement/c/new/"


def announcement(year, label, public):
    return dict(SECURITY_CODE=SID[:6], SECURITY_NAME="明河", TITLE=f"明河{year}年{label}报告",
                SSEDATE=public, URL=FOLDER + public + ".pdf")


def page_of(rows, number):
    start = (number - 1) * 25
    raw = canonical(dict(result=rows[start:start+25], pageHelp=dict(
        pageCount=(len(rows)+24)//25, total=len(rows), pageNo=number, pageSize=25)))
    return b"wolfStockReports(" + raw + b");"


def bank_region_pages(period):
    year = int(period[:4])
    annual = period.endswith("12-31")
    end = "12月31日" if annual else "6月30日"
    dates = (f"{year}年{end} {year-1}年12月31日 " * 3 +
             (f"{year}年 {year-1}年 " if annual else
              f"截至{year}年6月30日止6个月期间 截至{year-1}年6月30日止6个月期间 ") * 2)
    period_label = f"{year}年12月31日止年度" if annual else f"截至{year}年6月30日止6个月期间"
    notes = "财务报表附注\n" + period_label + "\n（除特别注明外，货币单位均以人民币百万元列示）\n1. 集团简介"
    table = ("经营分部（续）\n地区分部（续）\n总资产 总负债 非流动性资产 营业收入 税前利润\n" + dates
             + "\n总行 30 20 25 16 3 2 8 6 6 4\n境外 8 6 7 5 1 1 4 4 2 2\n合计 38 26 32 21 4 3 12 10 8 6")
    return [notes, table]


class ExchangeReportTests(TestCase):
    def setUp(self):
        # 这组固定原件覆盖 2021 至 2025 五个完整财年。
        self.enterContext(patch("pmi.market_data.history_config.HISTORY_YEARS", 5))
        tmp = TemporaryDirectory(dir="/private/tmp")
        self.addCleanup(tmp.cleanup)
        self.app = seed(Path(tmp.name))
        self.addCleanup(self.app.close)
        root = self.app.source.root
        self.base = root / "markets" / "SH" / str(CUTOFF)
        self.app.source = StockSource(root, hosts=HOSTS)
        (self.base / "disclosures" / (SID + ".json")).unlink()
        self.assertFalse(list(root.rglob("plan.json")))
        self.expiry = (datetime.now(SHANGHAI).date() + timedelta(days=1)).isoformat()
        self.grant()
        self.rows = [announcement(y, "年度", f"{y+1}-04-01") for y in range(2021, 2026)]
        self.middle = announcement(2026, "半年度", "2026-08-01")
        self.rows.append(self.middle)
        # 与全文同类别的摘要也占分页行数，但不能成为财报或报告原件。
        self.rows += [dict(self.rows[0], TITLE=f"明河2021年年度报告摘要（{i}）") for i in range(26)]
        self.calls = []
        self.failed = set()
        self.failed_window = None
        self.pdf_code = SID[:6]
        self.transport = patch.object(StockSource, "read_url", self.read)
        self.transport.start()
        self.addCleanup(self.transport.stop)

    def grant(self, quota=20, *, sid=SID, prices=True):
        sources = {"prices": "隔离市场行情"} if prices else {}
        put(self.base / "sources.json", dict(market="SH", as_of=str(CUTOFF), sources=sources,
            sse_periodic={sid: dict(max_requests=quota, valid_until=self.expiry)}))

    def read(self, url, limit):
        self.calls.append(url)
        path = urlsplit(url)
        if path.path in self.failed:
            raise StockError("stock_material_unavailable", "来源返回 HTTP 403")
        if path.netloc == HOSTS[0]:
            q = parse_qs(path.query)
            if q["productId"] != [SID[:6]]:
                raise AssertionError("未经点击的证券请求")
            if q["beginDate"][0] == self.failed_window:
                raise StockError("stock_material_unavailable", "来源返回 HTTP 503")
            rows = [r for r in self.rows if q["beginDate"][0] <= r["SSEDATE"] <= q["endDate"][0]]
            return page_of(rows, int(q["pageHelp.pageNo"][0]))
        row = next(r for r in self.rows if r["URL"] == path.path)
        return report_pdf([row["TITLE"], "证券代码：" + self.pdf_code + " 证券简称：明河", "合并利润表",
                           "单位：元 币种：人民币", "项目 年初至报告期末 上年同期",
                           "营业总收入 1500 1400", "营业收入 1500 1400", "归属于母公司股东的净利润 40 35",
                           "报告期内公司从事的主要业务", "公司主要从事明河的合成业务。"])

    def download(self):
        self.app.start(SID, str(uuid4()), self.app.details(SID)["plan_id"])
        return settled(self.app, SID)

    def test_explicit_unlimited_grant_is_per_stock_and_bound_to_click(self):
        old = self.app.details(SID)["plan_id"]
        grant = dict(max_requests="unlimited", reports=True)
        put(self.base / "sources.json", dict(market="SH", as_of=str(CUTOFF), sources={}, official_downloads={SID:grant}))
        preview = self.app.details(SID)
        self.assertTrue(preview["enabled"])
        self.assertNotEqual(preview["plan_id"], old)
        self.assertFalse(self.app.details("688321.SH")["enabled"])
        self.assertEqual(self.calls, [])
        self.download()
        with self.app.store.db.read() as c:
            record = self.app.store.read(c, "download:"+SID)
        self.assertEqual(record["max_requests"], "unlimited")
        self.assertEqual(record["requests"], len(self.calls))
        record["requests"] = 5000
        count_request(record, grant)
        self.assertEqual(record["requests"], 5001)
        with self.assertRaisesRegex(StockError, "用完"):
            count_request(record, {"max_requests":5, "valid_until":self.expiry})

    def test_click_paginates_and_retries_only_one_missing_pdf(self):
        before = disk(self.app.store.db.root)
        self.assertEqual(self.app.store.search("明河", 0)["items"][0]["id"], SID)
        preview = self.app.details(SID)
        self.assertTrue(preview["enabled"])
        self.assertIsNone(preview["request_id"])
        self.assertFalse(read_research(self.app, SID)["finance"])
        self.assertEqual((self.calls, disk(self.app.store.db.root)), ([], before))
        self.failed = {self.middle["URL"]}
        partial = self.download()
        self.assertEqual(states(partial), dict(prices="ready", finance="failed", annual="ready", interim="failed"))
        self.assertIn("HTTP 403", partial["materials"][1]["note"])
        first_calls = list(self.calls)
        self.assertEqual(len(first_calls), 9)  # 两段日期、其中一段两页，六份不同原件各尝试一次。
        self.assertEqual(max(Counter(first_calls).values()), 1)
        view = read_research(self.app, SID)
        self.assertEqual(len(view["finance"]), 5)
        self.assertEqual(view["business"][0]["profile"], "公司主要从事明河的合成业务。")
        self.failed.clear()
        self.calls.clear()
        with patch("pmi.market_data.stock_lookup.sse_reports.text_pages", wraps=text_pages) as parsed:
            final = self.download()
        self.assertEqual(parsed.call_count, 1)
        self.assertEqual(set(states(final).values()), {"ready"})
        self.assertEqual(self.calls, [pdf_url(self.middle["URL"])])
        latest = read_research(self.app, SID)["finance"][-1]
        self.assertEqual((latest["period"], latest["published"]), ("2026-06-30", "2026-08-01"))
        self.assertEqual(next(m["value"] for m in latest["metrics"] if m["key"] == "revenue"), "1500")
        with self.app.store.db.read() as c:
            self.assertEqual(self.app.store.read(c, "download:" + SID)["requests"], 10)

    def test_manual_bank_refresh_reuses_pdfs_and_keeps_period_that_fails_recheck(self):
        year_end, interim = "2025-12-31", "2026-06-30"
        def tables(pages, period):
            if period not in (year_end, interim):
                return from_pages(pages, period)
            statement = BANK_INTERIM_STATEMENT
            if period == year_end:
                statement = statement.replace("未经审计合并利润表", "合并利润表\n2025年12月31日止年度")
                statement = statement.replace("截至6月30日止6个月期间\n", "").replace("2026年 2025年", "2025年 2024年")
            return from_pages([statement, *bank_region_pages(period)], period)

        def snapshots():
            with self.app.store.db.read() as c:
                rec = self.app.store.read(c, "download:" + SID)
                return rec, Documents(c).get(rec["receipts"]["finance"])

        with patch.object(SseReports, "extract", staticmethod(tables)):
            with patch("pmi.market_data.stock_lookup.filing_tables.BANK_EXTRACT_VERSION", 1), patch(
                    "pmi.market_data.stock_lookup.filing_pdf.region_income", return_value=[]):
                self.assertEqual(set(states(self.download()).values()), {"ready"})
            old, _ = snapshots()
            self.calls.clear()
            before = disk(self.app.store.db.root)
            self.assertEqual(states(self.app.details(SID))["finance"], "failed")
            self.assertEqual(disk(self.app.store.db.root), before)
            self.assertTrue(read_research(self.app, SID)["business"])

            def incomplete(table, filing):
                row, fields = financial_row(table, filing)
                if filing["period_end"] == year_end:
                    row["values"] = [v for v in row["values"] if v["label"] != "归母净利润"]
                return row, fields
            with patch("pmi.market_data.stock_lookup.market_sources.financial_row", side_effect=incomplete):
                partly = self.download()
            self.assertIn("已保留原有摘录", partly["materials"][1]["note"])
            partial, proof = snapshots()
            self.assertEqual(set(proof["evidence"]["refresh_issues"]), {year_end})
            self.assertNotIn(year_end, proof["evidence"]["pending_reports"])
            self.assertNotEqual(partial["receipts"]["interim"], old["receipts"]["interim"])
            self.assertEqual(partial["receipts"]["annual"], old["receipts"]["annual"])
            view = read_research(self.app, SID)
            previous_year = next(r for r in view["finance"] if r["period"] == year_end)
            self.assertEqual(next(v["value"] for v in previous_year["metrics"] if v["key"] == "parent"), "4000000")
            self.assertEqual(len([r for b in view["business"] if b["kind"] == "interim" for r in b["lines"] if r["dimension"] == "region"]), 2)
            with patch("pmi.market_data.stock_lookup.sse_reports.text_pages", wraps=text_pages) as parsed:
                self.assertEqual(set(states(self.download()).values()), {"ready"})
            self.assertEqual(parsed.call_count, 1)
            final, _ = snapshots()
            self.assertNotEqual(final["receipts"]["annual"], old["receipts"]["annual"])
            self.assertEqual((final["requests"], self.calls), (old["requests"], []))
            self.assertEqual(final["receipts"]["prices"], old["receipts"]["prices"])
            with self.app.store.db.read() as c:
                self.assertTrue(Documents(c).get(old["receipts"]["annual"]))

    def test_zero_unlisted_or_expired_never_starts_and_preview_version_binds_grant(self):
        for quota, sid, expiry in [(0, SID, self.expiry), (5, "600001.SH", self.expiry), (5, SID, "2024-01-01")]:
            self.expiry = expiry
            self.grant(quota, sid=sid, prices=False)
            self.assertFalse(self.app.details(SID)["enabled"])
            with self.assertRaises(StockError):
                self.app.start(SID, str(uuid4()))
            self.assertIsNone(self.app.details(SID)["request_id"])
        self.expiry = (datetime.now(SHANGHAI).date() + timedelta(days=1)).isoformat()
        self.grant(5, prices=False)
        old = self.app.details(SID)["plan_id"]
        self.grant(1, prices=False)
        with self.assertRaisesRegex(StockError, "已变化"):
            self.app.start(SID, str(uuid4()), old)
        self.assertEqual(self.calls, [])
        result = self.download()
        self.assertEqual(set(states(result).values()), {"failed"})
        self.assertIn("额度已用完", result["materials"][1]["note"])
        self.download()
        self.assertEqual(len(self.calls), 1)

    def test_wrong_stock_pdf_is_not_saved_and_recovery_reuses_only_verified_index(self):
        self.pdf_code = "601999"
        first = self.download()
        self.assertIn("证券代码", first["materials"][1]["note"])
        self.assertFalse(read_research(self.app, SID)["finance"])
        self.pdf_code = SID[:6]
        self.calls.clear()
        self.assertEqual(set(states(self.download()).values()), {"ready"})
        self.assertEqual(len(self.calls), 6)
        self.assertTrue(all(urlsplit(u).netloc == HOSTS[1] for u in self.calls))

    def test_earlier_index_failure_preserves_newer_data_and_newest_reports(self):
        self.failed_window = "2021-01-01"
        partial = self.download()
        self.assertEqual(states(partial), dict(prices="ready", finance="failed", annual="ready", interim="ready"))
        self.assertIn("2023-12-31 公告未核全，来源返回 HTTP 503", partial["materials"][1]["note"])
        periods = [item["period"] for item in read_research(self.app, SID)["finance"]]
        self.assertEqual(periods, ["2023-12-31", "2024-12-31", "2025-12-31", "2026-06-30"])
        old_urls = set(self.calls)
        self.calls.clear()
        self.failed_window = None
        final = self.download()
        self.assertEqual(set(states(final).values()), {"ready"})
        self.assertEqual(len(old_urls.intersection(self.calls)), 1)
        self.assertEqual(len(self.calls), 4)  # 补早期两页公告及两份全文。

    def test_unresolved_later_correction_does_not_publish_older_version(self):
        current = next(row for row in self.rows if row["SSEDATE"] == "2026-04-01")
        self.assertEqual(current["TITLE"], "明河2025年年度报告")
        notice = dict(current, TITLE="关于" + current["TITLE"] + "及摘要的更正公告", SSEDATE="2026-11-12",
                      URL=FOLDER + "correction.pdf")
        self.rows.append(notice)
        partial = self.download()
        self.assertEqual(states(partial), dict(prices="ready", finance="failed", annual="failed", interim="ready"))
        self.assertIn("变更公告", partial["materials"][2]["note"])
        self.assertNotIn(pdf_url(notice["URL"]), self.calls)
        self.assertNotIn(pdf_url(current["URL"]), self.calls)
        periods = [item["period"] for item in read_research(self.app, SID)["finance"]]
        self.assertNotIn("2025-12-31", periods)
        self.rows.append(dict(current, TITLE=current["TITLE"] + "（更正版）", SSEDATE="2026-11-13",
                              URL=FOLDER + "revised.pdf"))
        self.calls.clear()
        self.assertEqual(set(states(self.download()).values()), {"ready"})
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(self.calls[1], pdf_url(FOLDER + "revised.pdf"))

    def test_missing_annual_edition_can_appear_on_manual_retry(self):
        missing = next(row for row in self.rows if row["SSEDATE"] == "2025-04-01")
        self.rows.remove(missing)
        partial = self.download()
        self.assertIn("2024-12-31", partial["materials"][1]["note"])
        self.rows.append(missing)
        self.calls.clear()
        self.assertEqual(set(states(self.download()).values()), {"ready"})
        self.assertEqual(len(self.calls), 2)
        self.assertIn("beginDate=2024-01-01", self.calls[0])
        self.assertEqual(self.calls[1], pdf_url(missing["URL"]))

    def test_index_retry_withdraws_a_previously_ready_annual_affected_by_correction(self):
        gap = next(row for row in self.rows if row["SSEDATE"] == "2025-04-01")
        self.rows.remove(gap)
        first = self.download()
        old_annual = first["materials"][2]["object_id"]
        self.assertEqual(states(first)["annual"], "ready")
        self.rows.append(gap)
        self.rows.append(dict(self.rows[0], TITLE="关于明河2025年年度报告及摘要的更正公告",
                              SSEDATE="2026-11-12", URL=FOLDER+"change.pdf"))
        next_try = self.download()
        self.assertEqual(states(next_try)["annual"], "failed")
        view = read_research(self.app, SID)
        self.assertEqual([r["kind"] for r in view["business"]], ["interim"])
        self.assertNotIn("2025-12-31", [r["period"] for r in view["finance"]])
        self.assertEqual(self.app.file(SID, "annual", old_annual)["object_id"], old_annual)

    def test_pdf_requires_the_issuer_and_full_report_on_the_cover(self):
        filing = dict(stock_id=SID, kind="annual", period_end="2025-12-31", published_at="2026-04-01")
        for pages in (["明河2025年年度报告摘要\n证券代码：601232"],
                      ["其他公司2025年年度报告\n证券代码：601999", "持有明河（证券代码：601232）的股份"],
                      ["其他公司2025年年度报告\n证券代码：601999", "证券代码：601232 证券简称：明河"],
                      ["其他公司 601999.SH 期末 2025-12-31 披露 2026-04-01"]):
            for local in (True, False):
                with self.assertRaises(StockError):
                    verify_filing_pages(pages, filing, "明河", local=local)
        for separator in ("\n", " "):
            dual = "明河股份有限公司2025年年度报告\nA股股票代码：601232 股票简称：明河" + separator + "B股股票代码：900099 股票简称：明河B"
            verify_filing_pages([dual], filing, "明河")
            with self.assertRaisesRegex(StockError, "证券代码"):
                verify_filing_pages([dual.replace("B股股票代码", "A股股票代码")], filing, "明河")

    def test_rejects_wrong_scope_dates_pagination_and_unrecognized_editions(self):
        row = self.rows[0]
        for bad in (dict(row, SECURITY_CODE="601999"), dict(row, SSEDATE="2026-12-01"),
                    dict(row, URL="https://other.invalid/example.pdf")):
            with self.assertRaises(StockError):
                disclosures_for_row(bad, SID, "2021-01-01", str(CUTOFF))
        with self.assertRaisesRegex(StockError, "分页|页码"):
            index_page(page_of(self.rows, 2), 1)
        with self.assertRaises(StockError):
            index_page(b"other(" + page_of([], 1) + b")", 1)
        for tail in ("摘要", "摘要的更正公告", "（英文版）"):
            self.assertFalse(disclosures_for_row(dict(row, TITLE=row["TITLE"] + tail), SID, "2021-01-01", str(CUTOFF)))
        for title in ("关于取消明河2021年年度报告业绩说明会的公告", "[H股公告]明河2021年年度报告"):
            self.assertFalse(disclosures_for_row(dict(row, TITLE=title), SID, "2021-01-01", str(CUTOFF)))
        supplement = dict(row, TITLE="关于对明河2021年年度报告全文予以补充披露的公告")
        self.assertIn("变更公告", disclosures_for_row(supplement, SID, "2021-01-01", str(CUTOFF))[0]["issue"])
        self.assertIn("版本", disclosures_for_row(dict(row, TITLE=row["TITLE"] + "（待修订）"), SID,
                                                "2021-01-01", str(CUTOFF))[0]["issue"])
        q3 = dict(row, TITLE="明河2026年三季度报告", SSEDATE="2026-10-21")
        self.assertEqual(disclosures_for_row(q3, SID, "2024-01-01", str(CUTOFF))[0]["kind"], "q3")


class OfficialInputTests(TestCase):
    def test_continuous_transfer_can_outlast_default_in_isolated_debug(self):
        url = "https://static.sse.com.cn/sample.pdf"
        with TemporaryDirectory() as folder, patch("pmi.market_data.stock_lookup.sources.build_opener") as opener:
            source = StockSource(Path(folder).resolve(), hosts=("static.sse.com.cn",))
            response = Mock()
            opener.return_value.open.return_value = nullcontext(response)
            for options in ({}, {"total_timeout_seconds": None}):
                elapsed = 0
                chunks = iter([b"a", b"b", b"c", b"d", b"e", b""])

                def next_chunk(size):
                    nonlocal elapsed
                    elapsed += 19
                    return next(chunks)

                response.read1.side_effect = next_chunk
                with self.subTest(options=options), patch("pmi.market_data.stock_lookup.sources.monotonic", lambda: elapsed):
                    if options:
                        self.assertEqual(source.read_url(url, 5, **options), b"abcde")
                    else:
                        with self.assertRaisesRegex(StockError, "超过本次时限"):
                            source.read_url(url, 5)
                    self.assertGreater(elapsed, 90)
                    self.assertEqual(opener.return_value.open.call_args.kwargs["timeout"], 45)
            response.read1.side_effect = TimeoutError()
            with self.assertRaisesRegex(StockError, "来源文件暂时无法取得"):
                source.read_url(url, 5, total_timeout_seconds=None)

    @patch("pmi.market_data.history_config.HISTORY_YEARS", 5)
    def test_bank_retry_can_recheck_saved_reports_when_first_index_page_is_offline(self):
        begin, end = "2021-01-01", "2023-12-31"
        inputs = Mock()
        inputs.source.hosts = HOSTS
        reader = SseReports(SID, CUTOFF, inputs)
        url = reader.index_url(SID, begin, end, 1)
        archived = [dict(url=url, object_id="a"*64)]
        inputs.stored.side_effect = lambda locator, include_unresolved=False: archived if include_unresolved and locator == url else None
        inputs.fetch.side_effect = StockError("stock_material_unavailable", "来源返回 HTTP 503")
        inputs.originals.get.return_value = page_of([announcement(2021, "年度", "2022-04-01")], 1)
        with self.assertRaises(StockError):
            reader._window("finance", begin, end)
        reader.refresh_saved = True
        filings = reader._window("finance", begin, end)
        self.assertEqual([f["period_end"] for f in filings], ["2021-12-31"])
        self.assertIn("HTTP 503", reader.history_issue)
        inputs.save.assert_not_called()
        inputs.fetch.side_effect = StockError("stock_material_invalid", "目录身份不符")
        with self.assertRaisesRegex(StockError, "目录身份不符"):
            reader._window("finance", begin, end)

    def test_roe_belongs_to_the_unannualized_cumulative_columns(self):
        from pmi.market_data.stock_lookup.bse_tables import quarterly_roe
        title = "加权平均净资产收益率%（依据归属于上市公司股东的净利润计算）"
        cumulative = ("年初至报告期末比\n项目 年初至报告期末（2026年1-9月）上年同期（2025年1-9月）\n"
                      "营业收入 12 10 20%\n" + title + " 5% 4% -\n")
        single = "本报告期\n项目（2026年7-9月） 上年同期（2025年7-9月）\n" + title + " 2% 1% -\n"
        def extract(table):
            return quarterly_roe(["主要财务数据\n" + table, "合并利润表"], "2026-09-30")
        for table in (cumulative + single, single + cumulative):
            self.assertEqual([v["value"] for v in extract(table)], ["5", "4"])
            self.assertIsNone(extract(table.replace(title+" 5% 4% -", "")))
            note = "本表加权平均净资产收益率均为年化值"
            self.assertIsNone(extract(table.replace("营业收入", note + "\n营业收入")))
            self.assertIsNotNone(extract(table.replace("营业收入", note.replace("年化", "未年化") + "\n营业收入")))

    def test_bse_page_and_two_way_code_mapping(self):
        info = dict(content=[{}], totalElements=1, totalPages=1, number=0, size=20, numberOfElements=1,
                    firstPage=True, lastPage=True)
        def raw(info):
            return b"wolfReports(" + canonical([dict(status=0, listInfo=info)]) + b")"
        self.assertEqual(bse_page(raw(info), 1), (1, [{}]))
        with self.assertRaises(StockError):
            bse_page(raw(dict(info, lastPage=False)), 1)
        rows = [["序号","证券简称","上市日期","旧代码","新代码"], ["1","合成","2021/1/1","830200","920200"]]
        def table():
            return "".join("<tr>"+"".join("<td>"+v+"</td>" for v in row)+"</tr>" for row in rows).encode()
        self.assertEqual(previous_code(table(), "920200", "合成"), "830200")
        rows.append(["2","另一股","2022/1/1","830200","920201"])
        with self.assertRaises(StockError):
            previous_code(table(), "920200", "合成")

    def test_bse_units_columns_and_full_report_cover(self):
        begin = "（三） 合并利润表\n单位：元\n项目 附注 2026 年 1-6 月 2025 年 1-6 月\n其中：营业收入 10 9"
        for heading, units in [("合并利润表（续）","万元"), ("母公司利润表（续）","元"), ("","千美元")]:
            later = f"{heading}\n单位：{units}\n归属于母公司所有者的净利润 3 2"
            self.assertNotIn("归母净利润", statement_cells([begin, later], "2026-06-30"))
        result = bse_tables(["释义\n元、万元指人民币元、人民币万元\n本集团合并财务报表以美元列报。", begin], "2026-06-30")
        self.assertFalse(result["current"])
        pages = ["合成\n本地合成股份有限公司\n半年度报告\n2026", "证券代码 830200\n证券简称：合成"]
        filing = dict(stock_id="920200.BJ", kind="interim", period_end="2026-06-30")
        verify_filing_pages(pages, filing, "合成", code="830200")
        with self.assertRaises(StockError):
            verify_filing_pages([pages[0]+"\n摘要",pages[1]], filing, "合成", code="830200")
        with self.assertRaises(StockError):
            verify_filing_pages(pages, filing, "合成", code="920200")

    def test_shanghai_date_identity_and_decimal_precision(self):
        from datetime import date
        import json
        row = [20261120, 10.1, 10.3, 10, 10.2, 101, 1030.55]
        data = dict(code="601232", total=500, begin=499, end=500, kline=[row])
        dates = (date(2026,11,19), date(2026,11,20))
        result = price_rows(json.dumps(data).encode(), SID, *dates)
        self.assertEqual((result[0]["date"],result[0]["volume"],result[0]["amount"]), ("2026-11-20","101","1030.55"))
        for changed in (dict(code="601233"), dict(end=499), dict(kline=[[20261121,*row[1:]]])):
            with self.assertRaises(StockError):
                price_rows(json.dumps(dict(data, **changed)).encode(), SID, *dates)


class BankInterimTests(TestCase):
    statement = BANK_INTERIM_STATEMENT
    summary = """2.1 本集团主要会计数据和财务指标
（人民币百万元，特别注明除外）
2026年 1-6月 2025年 1-6月 本期比上年同期 增减(%) 2024年 1-6月
经营业绩
营业收入 12 10 20.00 9
归属于本行股东的净利润 4 3 33.33 2
扣除非经常性损益后归属于本行股东的净利润 3 2 50.00 2
经营活动产生的现金流量净额 (2) 1 -300.00 1
每股计（人民币元）
归属于本行普通股股东的基本每股收益(1) 0.80 0.60 33.33 0.40
财务比率(%)（年化）
归属于本行普通股股东的加权平均净资产收益率 13.42 13.85 -3.10 15.44"""

    def test_bank_cumulative_cash_uses_each_printed_precision(self):
        from pmi.market_data.stock_lookup.bank_statement import group_summary

        row = "每股经营活动产生的现金流量净额 (0.667) 0.3333 (300.00) 0.33\n"
        sample = self.summary.replace("财务比率(%)", row + "财务比率(%)")
        annual = sample.replace("2026年 1-6月 2025年 1-6月 本期比上年同期 增减(%) 2024年 1-6月",
                                "2026年 2025年 本年比上年 增减(%) 2024年")
        for pages, is_annual in (([sample], False), ([annual], True)):
            with patch("pmi.market_data.stock_lookup.bank_statement.ordinary_shares", return_value=(3000000, 5)):
                result = group_summary(pages, 2026, (12, 10), (4, 3), annual=is_annual)
            self.assertEqual(next(v["value"] for v in result["current"] if v["label"] == "每股经营现金流"), "-0.667")
            if is_annual:
                self.assertEqual(next(v["value"] for v in result["prior"] if v["label"] == "每股经营现金流"), "0.3333")

    def test_group_period_source_units_and_business(self):
        profile = "1.2 公司业务概要\n本公司向客户提供批发及零售金融服务。后续展望。"
        result = from_pages([profile, self.summary, self.statement], "2026-06-30")
        values = {r["label"]: (r["value"], r["page"]) for r in result["current"]}
        self.assertEqual(values, {"营业收入": ("12000000", 3), "合并净利润": ("5000000", 3),
                                  "归母净利润": ("4000000", 3), "扣非归母净利润": ("3000000", 2),
                                  "经营活动现金流量净额": ("-2000000", 2), "基本每股收益": ("0.80", 2)})
        self.assertEqual([r["label"] for r in result["inapplicable"]], ["销售毛利率"])
        data = business_extract(result)
        self.assertEqual((data["profile"], data["profile_page"]), ("本公司向客户提供批发及零售金融服务。", 1))
        self.assertEqual(data["total"], "12000000")
        self.assertEqual([r["amount"] for r in data["income_original"]["rows"]], ["10", "4", "-2"])
        filing = dict(stock_id=SID, kind="interim", period_end="2026-06-30", published_at="2026-08-01", sha256="a"*64)
        row, proof = financial_row(result, filing)
        metrics = {r["key"]: r for r in financial_history({"2026-06-30": Report(row, proof)})[0]["metrics"]}
        self.assertEqual(metrics["adjusted"]["yoy"], "50.0")
        self.assertIsNotNone(metrics["eps"]["yoy"])
        self.assertIsNotNone(metrics["net_margin"]["value"])
        self.assertIsNotNone(metrics["net_margin"]["yoy"])
        self.assertIsNone(metrics["revenue"]["value"])
        self.assertIn("可比性", proof["reasons"]["ps"])
        self.assertTrue(data["net_income_breakdown"])

    def test_region_income_checks_both_totals_dates_and_note_currency(self):
        period = "2026-06-30"
        notes, table = bank_region_pages(period)
        rows = region_income([notes, table], period, (12, 10))
        self.assertEqual([(r["name"], r["amount"], r["page"]) for r in rows],
                         [("总行", "8000000", 2), ("境外", "4000000", 2)])
        for pages in ([table], [notes.replace("人民币百万元", "人民币千元"), table],
                      [notes, "本表金额单位为百万美元\n" + table],
                      [notes, table.replace("2026年6月30日", "2025年6月30日", 1)],
                      [notes, table.replace("1 1 4 4 2 2", "1 1 4 5 2 2")]):
            self.assertEqual(region_income(pages, period, (12, 10)), [])

    def test_group_equity_reconciles_other_equity_and_minority_in_both_columns(self):
        table = ("未经审计合并资产负债表（续）\n（除特别注明外，货币单位均以人民币百万元列示）\n"
                 "项目 2026年9月30日 2025年12月31日\n负债\n股东权益\n其他权益工具 20 17\n其中：优先股- 2\n"
                 "永续债 20 15\n归属于本行股东权益合计 135 120\n少数股东权益 3 2\n股东权益合计 138 122")
        self.assertEqual(ordinary_equity([table], "2026-09-30")[0]["value"], "115000000")
        for source in (table.replace("合并资产", "公司资产"), table.replace("20 15", "20 17"),
                       table.replace("138 122", "138 120"), table.replace("其中：优先股- 2", "")):
            self.assertEqual(ordinary_equity([source], "2026-09-30"), [])

    def test_bank_quarters_and_earnings_bridge_need_matching_comparatives(self):
        heading = "".join(f"2025年第{q}季度" for q in "一二三四")
        table = ("（人民币百万元）" + heading + "按季度披露的经营业绩指标\n"
                 "归属于本行股东的净利润 1 2 3 4\n经营活动产生的现金流量净额 (1) 2 3 0")
        facts = [dict(label=label, value=v, unit="元") for label, v in (
            ("归母净利润", "10000000"), ("经营活动现金流量净额", "4000000"))]
        quarters = annual_quarters([table], 2025, facts)
        self.assertEqual([v["value"] for v in quarters if v["key"] == "cash"], ["-1000000","2000000","3000000","0"])
        def report(period, value):
            return Report(dict(date=period, published_at=period, values=[
                dict(label="归母净利润", value=value, unit="元")]),
                dict(stock_id=SID, parent_basis_page=3))
        annual = report("2025-12-31", "10000000")
        annual.data["reported_quarters"] = quarters
        prior, latest = report("2025-09-30", "6000000"), report("2026-09-30", "7000000")
        latest.data["prior"] = {"parent": dict(value="6000000", proof="p.2 上年同期")}
        periods = {r.period:r for r in (annual, prior, latest)}
        self.assertEqual(cumulative_ttm(periods, latest, "parent").value, 11000000)
        latest.data["prior"]["parent"]["value"] = "7000000"
        self.assertIsNone(cumulative_ttm(periods, latest, "parent").value)
        note = ("本集团按中国会计准则和按国际财务报告会计准则编制的财务报表中，截至2026年9月30日止报告期"
                "归属于本行股东的净利润和报告期末归属于本行股东权益均无差异。")
        self.assertEqual(parent_basis_page([note], latest.period), 1)
        self.assertIsNone(parent_basis_page([note, "上年四季度归母净利润已追溯重述。"], latest.period))

    def test_unverified_unit_parent_company_and_column_mismatch(self):
        for source in (self.statement.replace("合并利润表", "公司利润表"),
                       self.statement.replace("人民币百万元", "港币百万元"),
                       self.statement.replace("2026年 2025年", "2025年 2026年")):
            data = from_pages([self.summary, source], "2026-06-30")
            self.assertFalse(data["current"])
            self.assertFalse(data["operations"]["income"]["rows"])
        wrong_comparison = self.summary.replace("4 3 33.33", "4 2 33.33")
        data = from_pages([wrong_comparison, self.statement], "2026-06-30")
        self.assertEqual({r["label"] for r in data["current"]}, {"归母净利润", "营业收入", "合并净利润"})
        data = from_pages([self.summary, self.statement.replace("合计 12 10", "合计 12 11")], "2026-06-30")
        self.assertFalse(data["operations"]["income"]["rows"])
        self.assertEqual({r["label"] for r in data["current"]}, {"归母净利润", "合并净利润"})

    def test_quarter_columns_are_bound_to_the_group_header(self):
        unit = "（除特别注明外，货币单位均以人民币百万元列示）"
        start = "未经审计合并利润表\n" + unit + "\n"
        body = ("营业收入\n利息收入 10 9\n净利息收入 7 5\n净手续费及佣金收入 2 3\n其他净收入小计 1 1\n"
                "营业收入合计 10 9\n营业支出\n营业支出合计 (3) (2)\n净利润 5 4\n归属于：\n"
                "本行股东的净利润 4 3\n少数股东的净利润 1 1\n每股收益\n基本及稀释每股收益\n（人民币元） 1.50 1.30")
        q1 = start + "项目 2026年1-3月 2025年1-3月\n" + body
        self.assertIn("本行股东的净利润 4 3", quarter_body(q1, 2026, 3))
        self.assertIsNone(quarter_body(q1, 2025, 3))
        q3 = start + "截至9月30日止 截至9月30日止 项目 1-9月期间 7-9月期间 2026年 2025年 2026年 2025年\n"
        four = "\n".join(line + " 2 1" if any(char.isdigit() for char in line) else line for line in body.splitlines())
        self.assertIn("净利润 5 4", quarter_body(q3 + four, 2026, 9))
        self.assertIsNone(quarter_body(q3.replace("1-9月期间 7-9", "7-9月期间 1-9") + four, 2026, 9))
        q3 = start + "项目 截至9月30日止1-9月期间 2026年 2025年\n" + body
        q3 += "\n截至9月30日止7-9月期间 2026年 2025年\n3 3\n2 2\n1 1\n1 1\n4 4\n(1) (1)\n3 2\n2 1\n1 1\n0.60 0.55"
        top = {"营业收入": ("营业收入", 4, 10), "归母净利润": ("归母净利润", 2, 4),
               "基本每股收益": ("基本每股收益", Decimal("0.60"), Decimal("1.50"))}
        net, prior = quarter_statement([q3], 2026, top)
        self.assertEqual((net["value"], prior["value"]), ("3000000", "1.30"))
        self.assertIsNone(quarter_statement([q3.replace("3 2\n2 1", "3 1\n2 1")], 2026, top))

    def test_annual_cash_comparisons_and_roe_are_checked_separately(self):
        summary = (self.summary.replace("2026年 1-6月 2025年 1-6月 本期比上年同期 增减(%) 2024年 1-6月",
                                        "2026年 2025年 本年比上年增减(%) 2024年")
                   .replace("财务比率(%)（年化）", "每股经营活动产生的现金流量净额 (2.00) 0.90 -300 1\n财务比率(%)")
                   .replace("13.42 13.85 -3.10 15.44", "13.42 13.85 下降0.43个百分点 15.44"))
        shares = "报告期内本公司普通股股份变动情况\n2025年12月31日 2026年12月31日 数量（股）\n股份总数 1000000 100.00 – 1000000 100.00"
        result = group_summary([summary, shares], 2026, (12,10), (4,3), annual=True)
        self.assertIn("1000000", [v["value"] for v in result["current"] if v["label"] == "期末普通股总股数"])
        self.assertNotIn("每股经营现金流", [v["label"] for v in result["prior"]])
        self.assertEqual([v["value"] for v in result["current"] if v["label"] == "加权平均净资产收益率"], ["13.42"])
