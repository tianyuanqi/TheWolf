"""STOCK-QUERY 按需下载、可展示缓存及浏览顺序，用真实服务和隔离库验证。"""

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4

from http_test_support import disk
from pmi.market_data.stock_lookup import StockError, StockLookup
from pmi.market_data.stock_lookup.market_sources import MarketDownload
from pmi.market_data.stock_lookup.research import has_displayable_detail, read_research
from pmi.market_data.storage.documents import Documents
from pmi.market_data.storage.originals import Originals
from stock_market_fixture import CUTOFF, PEER_ONLY, SAMPLES, put, seed, seed_browsing
from test_stock_lookup import material_files, settled, states, DAY


class OnDemandTests(TestCase):
    def setUp(self):
        # 这组固定原件覆盖 2021 至 2025 五个完整财年。
        self.enterContext(patch("pmi.market_data.history_config.HISTORY_YEARS", 5))
        temp = TemporaryDirectory(dir="/private/tmp")
        self.addCleanup(temp.cleanup)
        self.app = seed(Path(temp.name))
        self.addCleanup(self.app.close)
        self.store = self.app.store

    def begin(self, sid):
        detail = self.app.details(sid)
        self.app.start(sid, str(uuid4()), detail["plan_id"])
        return settled(self.app, sid)

    def base(self, sid):
        return self.app.source.root / "markets" / sid[-2:] / str(CUTOFF)

    def test_three_markets_no_prebuilt_plan_and_offline_receipts(self):
        self.assertFalse(list(self.app.source.root.rglob("plan.json")))
        for (sid, (name, n)), query in zip(SAMPLES.items(), ("601232", "mhny", "北地")):
            with self.subTest(sid=sid):
                before = disk(self.store.db.root)
                with patch.object(MarketDownload, "read", side_effect=AssertionError("点选不得取数")):
                    self.assertEqual(self.store.search(query, 0)["items"][0]["id"], sid)
                    self.assertFalse(has_displayable_detail(read_research(self.app, sid)))
                    self.assertIsNone(self.app.details(sid)["request_id"])
                self.assertEqual(before, disk(self.store.db.root))
                end = self.begin(sid)
                self.assertEqual(set(states(end).values()), {"ready"})
                self.assertEqual(end["as_of"], str(CUTOFF))
                offline = StockLookup(self.store.db)
                try:
                    view = read_research(offline, sid)
                finally:
                    offline.close()
                self.assertEqual(view["prices"]["daily"][-1]["close"], str(n))
                self.assertEqual(view["prices"]["daily"][-1]["end"], str(CUTOFF))
                self.assertEqual(
                    [(b["kind"], b["period"]) for b in view["business"]],
                    [("annual", "2025-12-31"), ("interim", "2026-06-30")],
                )
                self.assertEqual(view["business"][-1]["profile"], "公司主要从事" + name + "的合成主营业务。")
                self.assertEqual(view["business"][-1]["lines"][0]["pct"], "50")
                self.assertEqual(view["business"][-1]["notes"]["region"], "本期原表未披露地区分拆")
                financial = view["finance"][-1]
                self.assertEqual((financial["period"], financial["published"]), ("2026-09-30", "2026-10-21"))
                values = {m["key"]: m["value"] for m in financial["metrics"]}
                self.assertEqual(values["revenue"], str(n * 100000000))
                self.assertIsNone(values["gross_margin"])
                self.assertIsNone(view["peers"])
                self.assertEqual(view["valuation"]["shares"], "1000000")
                if sid.endswith(".SH"):
                    self.assertIsNone(view["valuation"]["items"][0]["value"])
                    self.assertIn("同口径", view["valuation"]["items"][0]["reason"])
                else:
                    self.assertEqual(view["valuation"]["items"][0]["value"], "1")
                with self.store.db.read() as c:
                    rec = self.store.read(c, "download:" + sid)
                    proof = Documents(c).get(rec["receipts"]["finance"])
                    self.assertIn(financial["version"], proof["report_extracts"])
                    for ref in proof["source_objects"]:
                        self.assertTrue(Originals(self.store.db).get(ref))

    def test_duplicate_click_and_interrupted_partial_retry_only_interim(self):
        sid = "001234.SZ"
        entered, release = Event(), Event()
        calls = []
        read = MarketDownload.read

        def controlled(job, kind):
            calls.append(kind)
            if kind == "interim":
                entered.set()
                release.wait(6)
                raise StockError("stock_input_invalid", "中报原件摘要不符")
            return read(job, kind)

        with patch.object(MarketDownload, "read", controlled):
            with ThreadPoolExecutor(2) as pool:
                started = list(pool.map(lambda _: self.app.start(sid, str(uuid4())), range(2)))
            self.assertEqual(started[0]["request_id"], started[1]["request_id"])
            try:
                self.assertTrue(entered.wait(5))
                self.assertTrue(has_displayable_detail(read_research(self.app, sid)))
            finally:
                release.set()
            partial = settled(self.app, sid)
        self.assertEqual(calls, ["prices", "finance", "annual", "interim"])
        self.assertEqual(states(partial)["interim"], "failed")
        self.assertIn("摘要", read_research(self.app, sid)["issues"]["interim"])
        refs = [p["object_id"] for p in partial["materials"][:3]]
        calls.clear()

        def count_retry(job, kind):
            calls.append(kind)
            return read(job, kind)

        with patch.object(MarketDownload, "read", count_retry):
            final = self.begin(sid)
        self.assertEqual(calls, ["interim"])
        self.assertEqual([p["object_id"] for p in final["materials"][:3]], refs)
        self.assertEqual(set(states(final).values()), {"ready"})

    def test_scope_errors_and_repaired_source_keep_original_cutoff(self):
        sid = "920234.BJ"
        path = self.base(sid) / "sources.json"
        original = json.loads(path.read_bytes())
        put(path, dict(original, sources={}))
        failed = self.begin(sid)
        self.assertEqual(set(states(failed).values()), {"failed"})
        self.assertTrue(all("北市" in p["note"] and "核准" in p["note"] for p in failed["materials"]))
        self.assertFalse(has_displayable_detail(read_research(self.app, sid)))
        reviewed_scope = failed["plan_id"]
        put(self.base(sid).parent / "current.json", {"market": "BJ", "as_of": "2026-11-21"})
        put(path, original)
        self.app.start(sid, str(uuid4()), reviewed_scope)
        final = settled(self.app, sid)
        self.assertEqual((final["as_of"], set(states(final).values())), (str(CUTOFF), {"ready"}))

    def test_first_click_previews_selected_cutoff_before_sources_are_ready(self):
        sid = "601232.SH"
        marker = self.base(sid).parent / "current.json"
        registry = self.base(sid) / "sources.json"
        registered = registry.read_bytes()
        registry.unlink()
        put(marker, {"market": "SH", "as_of": str(CUTOFF), "as_of_stocks": [sid]})
        before = disk(self.store.db.root)
        preview = self.app.details(sid)
        self.assertEqual(preview["as_of"], str(CUTOFF))
        self.assertIn(str(CUTOFF), preview["materials"][0]["period"])
        self.assertFalse(preview["enabled"])
        self.assertIsNone(preview["plan_id"])
        self.assertIsNone(preview["request_id"])
        with self.assertRaisesRegex(StockError, "来源"):
            self.app.start(sid, str(uuid4()))
        self.assertIsNone(self.app.details(sid)["request_id"])
        self.assertEqual(disk(self.store.db.root), before)
        next_day = CUTOFF + timedelta(days=1)
        other = self.app.source.plan(PEER_ONLY, next_day)
        self.assertEqual(other["as_of"], str(next_day))
        registry.write_bytes(registered)
        ready = self.app.details(sid)
        self.assertEqual(ready["as_of"], preview["as_of"])
        self.assertTrue(ready["enabled"])
        self.assertIsNone(ready["request_id"])
        self.assertEqual(disk(self.store.db.root), before)
        self.assertEqual(set(states(self.begin(sid)).values()), {"ready"})

    def test_only_unverified_inputs_and_corrupt_read_are_distinguished(self):
        sid = "601232.SH"
        self.assertFalse(has_displayable_detail(read_research(self.app, sid)))
        self.assertTrue(has_displayable_detail(read_research(self.app, PEER_ONLY)))
        base = self.base(sid)
        registry = json.loads((base / "sources.json").read_bytes())
        put(base / "sources.json", dict(registry, sources={"prices": "沪市隔离行情"}))
        end = self.begin(sid)
        self.assertEqual(
            states(end), {"prices": "ready", "finance": "failed", "annual": "failed", "interim": "failed"}
        )
        self.assertTrue(has_displayable_detail(read_research(self.app, sid)))
        with patch.object(Originals, "get", side_effect=FileNotFoundError):
            with self.assertRaisesRegex(StockError, "读取失败"):
                read_research(self.app, sid)

    def test_financial_disclosure_version_and_future_rows_do_not_leak(self):
        sid = "920234.BJ"
        path = self.base(sid) / "disclosures" / (sid + ".json")
        index = json.loads(path.read_bytes())
        latest = index["reports"][-1]
        index["reports"].append(dict(latest, published_at="2026-11-21", tables_sha256="0" * 64))
        # 故意把中报独立原表指向另一公司的原表，校验只挡住受影响的项。
        interim = next(r for r in index["reports"] if r["period_end"] == "2026-06-30")
        original_interim = interim["tables_sha256"]
        other = "001234.SZ"
        other_index = json.loads((self.base(other) / "disclosures" / (other + ".json")).read_bytes())
        ref = next(r["tables_sha256"] for r in other_index["reports"] if r["period_end"] == "2026-06-30")
        (self.base(sid) / "filings" / (ref + ".json")).write_bytes(
            (self.base(other) / "filings" / (ref + ".json")).read_bytes()
        )
        interim["tables_sha256"] = ref
        put(path, index)
        result = self.begin(sid)
        self.assertEqual(
            states(result), {"prices": "ready", "finance": "failed", "annual": "ready", "interim": "failed"}
        )
        self.assertIn("公司", result["materials"][1]["note"])
        self.assertEqual([b["kind"] for b in read_research(self.app, sid)["business"]], ["annual"])
        interim["tables_sha256"] = original_interim
        put(path, index)
        self.assertEqual(set(states(self.begin(sid)).values()), {"ready"})
        report = read_research(self.app, sid)["finance"][-1]
        self.assertEqual((report["published"], report["version"]), ("2026-10-21", latest["sha256"]))

    def test_old_ready_originals_without_visible_fields_and_readable_versions(self):
        sid = "001234.SZ"
        # 先按旧清单保存非不复权行情和仅有封面、单一营业收入而无详情指标的原件。
        material_files(self.app.source.root, sid)
        market = self.base(sid).parent
        current = market / "current.json"
        current.rename(market / "held.json")
        old = self.begin(sid)
        self.assertEqual(old["as_of"], str(DAY))
        self.assertEqual(set(states(old).values()), {"ready"})
        self.assertFalse(has_displayable_detail(read_research(self.app, sid)))
        old_annual = next(p["object_id"] for p in old["materials"] if p["kind"] == "annual")
        # 同一截至日只补获准的本地来源。旧年报仍由旧固定原件标识读取。
        base = market / str(DAY)
        put(base / "sources.json", dict(market="SZ", as_of=str(DAY), sources={"annual": "隔离补充年报"}))
        source = self.base(sid)
        index = json.loads((source / "disclosures" / (sid + ".json")).read_bytes())
        index["as_of"] = str(DAY)
        put(base / "disclosures" / (sid + ".json"), index)
        (base / "filings").mkdir()
        report = next(r for r in index["reports"] if r["period_end"] == "2025-12-31")
        for name in [report["sha256"] + ".pdf", report["tables_sha256"] + ".json"]:
            (base / "filings" / name).write_bytes((source / "filings" / name).read_bytes())
        self.assertTrue(self.app.details(sid)["enabled"])
        result = self.begin(sid)
        self.assertEqual(set(states(result).values()), {"ready"})
        self.assertTrue(has_displayable_detail(read_research(self.app, sid)))
        self.assertEqual(self.app.file(sid, "annual", old_annual)["object_id"], old_annual)

    def test_verified_missing_fiscal_years_keep_available_reports(self):
        sid = "920234.BJ"
        path = self.base(sid) / "disclosures" / (sid + ".json")
        index = json.loads(path.read_bytes())
        index["reports"] = [r for r in index["reports"] if r["period_end"] >= "2025-01-01"]
        put(path, index)
        result = self.begin(sid)
        self.assertEqual(states(result)["finance"], "failed")
        self.assertTrue(read_research(self.app, sid)["finance"])
        index["finance_gaps"] = [
            dict(
                stock_id=sid,
                period_end=f"{y}-12-31",
                known_by=str(CUTOFF),
                reason="合成披露索引已确认该年无公司财报",
                evidence="https://example.invalid/formation",
            )
            for y in range(2021, 2025)
        ]
        put(path, index)
        self.assertEqual(states(self.begin(sid))["finance"], "ready")
        view = read_research(self.app, sid)
        self.assertEqual(view["finance"][0]["period"], "2025-03-31")
        self.assertIn("2021-12-31 · 合成披露索引已确认", view["issues"]["finance"])

    def test_partial_finance_keeps_other_periods_and_retries_only_missing_report(self):
        sid = "001234.SZ"
        base = self.base(sid)
        index = json.loads((base / "disclosures" / (sid + ".json")).read_bytes())
        missing = next(r for r in index["reports"] if r["period_end"] == "2025-03-31")
        path = base / "filings" / (missing["tables_sha256"] + ".json")
        good = path.read_bytes()
        path.write_bytes(b"bad")
        partial = self.begin(sid)
        self.assertEqual(states(partial)["finance"], "failed")
        saved = next(p for p in partial["materials"] if p["kind"] == "finance")
        self.assertGreater(saved["count"], 0)
        view = read_research(self.app, sid)
        self.assertIn("2025-03-31", view["issues"]["finance"])
        self.assertNotIn("2025-03-31", [r["period"] for r in view["finance"]])
        self.assertIn("2026-09-30", [r["period"] for r in view["finance"]])
        path.write_bytes(good)
        original = MarketDownload.tables
        with patch.object(MarketDownload, "tables", autospec=True, side_effect=original) as tables:
            self.assertEqual(states(self.begin(sid))["finance"], "ready")
        self.assertEqual([call.args[1]["period_end"] for call in tables.call_args_list], ["2025-03-31"])
        self.assertIn("2025-03-31", [r["period"] for r in read_research(self.app, sid)["finance"]])
        self.assertEqual(self.app.file(sid, "finance", saved["object_id"])["object_id"], saved["object_id"])

    def test_raw_report_labels_units_and_period_selection(self):
        from pmi.market_data.stock_lookup.filing_pdf import from_pages
        from pmi.market_data.stock_lookup.filing_tables import business_extract, financial_row
        from pmi.market_data.stock_lookup.research_finance import Report

        page = "\n".join(
            ["合并利润表", "单位：元 币种：人民币", "项目 本期金额 上期金额", "营业总收入 47 20"]
        )
        self.assertEqual(from_pages([page], "2026-09-30")["current"], [])
        self.assertEqual(from_pages([page], "2025-12-31")["current"][0]["value"], "47")
        tables = dict(
            currency="CNY",
            scope="合并",
            current=[dict(label="营业收入", unit="元", value="10", page=2)],
            inapplicable=[dict(label="销售毛利率", reason="原表没有与净收入配对的营业成本", page=3)],
            operations={
                "income": dict(
                    unit="元",
                    total="99",
                    page=2,
                    rows=[dict(dimension="product", name="甲", amount="8", page=3)],
                )
            },
        )
        filing = dict(
            stock_id="001234.SZ", period_end="2026-06-30", published_at="2026-08-20", sha256="0" * 64
        )
        row, extract = financial_row(tables, filing)
        self.assertIn("不适用", Report(row, extract).metric("gross_margin", None, False).reason)
        composition = business_extract(tables)
        self.assertIsNone(composition["total"])
        self.assertEqual(composition["lines"][0]["amount"], "8")
        self.assertIn("分母", composition["notes"]["product"])

    def test_default_and_recent_persist_without_page_events(self):
        items = seed_browsing(self.store)
        ids = [item["id"] for item in items]
        for sid in ids[:10]:
            self.store.record_visit(sid, str(uuid4()))
        token = str(uuid4())
        self.store.record_visit(ids[0], token)
        self.store.record_visit(ids[10], str(uuid4()))
        self.store.record_visit(ids[0], token)
        expected = [ids[10], ids[0], *reversed(ids[2:10])]
        self.assertEqual(self.app.default_stock()["id"], ids[0])
        full = next(iter(SAMPLES))
        self.begin(full)
        for sid in (full, ids[2], ids[10]):
            self.store.set_favorite(sid, True, str(uuid4()))
        # 首只无缓存、第二只仅有行业、第三只完整时，第二只优先于最近浏览。
        self.assertEqual(self.app.default_stock()["id"], ids[2])
        self.store.set_favorite(ids[10], False, str(uuid4()))
        self.assertEqual(self.app.default_stock()["id"], ids[2])
        for sid in (ids[2], full):
            self.store.set_favorite(sid, False, str(uuid4()))
        self.store.set_favorite(ids[10], True, str(uuid4()))
        offline = StockLookup(self.store.db)
        self.addCleanup(offline.close)
        before = disk(self.store.db.root)
        self.assertEqual(offline.default_stock()["id"], ids[0])
        self.assertIsNone(offline.details(ids[10])["request_id"])
        with offline.store.db.read() as c:
            self.assertEqual([s["id"] for s in offline.store.recent(c)], expected)
        self.assertEqual(disk(self.store.db.root), before)
        with self.store.transaction() as c:
            self.store.write(c, "recent", [items[10]])
        self.assertIsNone(self.app.default_stock())

    def test_wrapped_financial_summary_needs_exact_period_columns_and_currency(self):
        from pmi.market_data.stock_lookup.filing_pdf import from_pages
        from pmi.market_data.stock_lookup.filing_tables import financial_row

        period = "2026-09-30"
        filing = dict(stock_id="001234.SZ", period_end=period, published_at="2026-10-20", sha256="a"*64)
        cover = "明河能源 2026 年第三季度报告\n合并年初到报告期末利润表"
        table = "\n".join([
            "（一）主要会计数据和财务指标", "本报告期 本报告期比上年同期", "增减 年初至报告期末 年初至报告期末比上年同期增减",
            "营业收入（元） 40 10% 90 20%", "归属于上市公司股东", "的净利润（元） 4 11% 9 18%",
            "加权平均净资产收益率 2.1% 1% 6.4% 2%", "本报告期末 上年度末",
        ])
        pages = [cover + "\n本公司以人民币为记账本位币", table]
        row, extract = financial_row(from_pages(pages, period), filing)
        self.assertEqual([v["value"] for v in row["values"]], ["90", "9", "6.4"])
        self.assertEqual(extract["quarter"]["parent"]["value"], "4")
        self.assertEqual(row["values"][1]["source_page"], 2)
        row, _ = financial_row(from_pages([cover, table], period), filing)
        self.assertEqual([(v["label"], v["value"]) for v in row["values"]], [("加权平均净资产收益率", "6.4")])
        self.assertFalse(from_pages(pages, "2026-06-30")["current"])
        self.assertFalse(from_pages([cover, table.replace("年初至报告期末", "调整后")], period)["current"])
        self.assertFalse(from_pages([cover, table.replace("加权平均", "年化\n加权平均")], period)["current"])

    def test_consolidated_columns_end_at_parent_statement_and_foreign_summary_currency(self):
        from pmi.market_data.stock_lookup.filing_pdf import from_pages

        statement = ("合并利润表\n单位：人民币元\n项目 附注 本期金额 上期金额\n"
                     "母公司利润表\n项目 本期金额 上期金额\n营业收入 500 490\n营业成本 200 190\n净利润 150 140")
        self.assertFalse(from_pages([statement], "2026-03-31")["current"])
        cover = "样本公司2026年第一季度报告\n合并利润表\n本公司以人民币为记账本位币"
        body = "主要会计数据和财务指标\n本报告期 上年同期 本报告期比上年同期增减\n营业收入（元） 160 100 60%"
        self.assertEqual(from_pages([cover, body], "2026-03-31")["current"][0]["value"], "160")
        parent = body.replace("本报告期 上年同期", "母公司主要指标\n本报告期 上年同期")
        for pages in ([cover, parent], [cover + "\n本合并财务报表以港元列报", body]):
            self.assertFalse(from_pages(pages, "2026-03-31")["current"])

    def test_financial_heading_at_page_break_requires_the_same_report_and_table(self):
        from pmi.market_data.stock_lookup.filing_pdf import from_pages

        period = "2025-06-30"
        report = "明河能源股份有限公司 2025 年半年度报告全文"
        cover = report + "\n合并利润表\n本公司以人民币为记账本位币"
        heading = "四、主要会计数据和财务指标\n公司是否需追溯调整或重述以前年度会计数据\n2"
        body = ("本报告期 上年同期 本报告期比上年同期增减\n"
                "营业收入（元） 160 100 60%\n本报告期末 上年度末")
        running_header = report + "\n3\n□是 ☑否\n"
        tables = from_pages([cover, heading, running_header + body], period)
        self.assertEqual([(v["value"], v["page"]) for v in tables["current"]], [("160", 3)])
        self.assertEqual(tables["prior"][0]["value"], "100")
        for page2, page3 in (
            (heading, running_header + "母公司主要指标\n" + body),
            (heading, running_header.replace("明河", "北地") + body),
            (heading, running_header + body.replace("上年同期 ", "上年末 ")),
            (heading + "\n资产情况", running_header + body),
        ):
            with self.subTest(page2=page2, page3=page3):
                self.assertEqual(from_pages([cover, page2, page3], period)["current"], [])

    def test_restated_annual_uses_only_intact_cells_and_prior_adjusted_column(self):
        from pmi.market_data.stock_lookup.filing_pdf import from_pages
        from pmi.market_data.stock_lookup.filing_tables import financial_row

        period = "2023-12-31"
        cover = "明河能源 2023 年年度报告\n合并利润表\n本公司以人民币为记账本位币"
        adjusted = "调整前 调整后 调整后 调整前 调整后"
        page = "\n".join([
            "六、主要会计数据和财务指标", "公司是否需追溯调整或重述以前年度会计数据", "☑是 □否",
            "追溯调整或重述原因", "会计政策变更", "2023 年 2022 年 本年比上年增减 2021 年", adjusted,
            "营业收入（元） 12,34\n5.67 10,000 11,000 12.23% 9,000 9,100",
            "基本每股收益（元/股） 0.42 0.30 0.35 20.00% 0.26 0.27", "2023 年末",
        ])
        filing = dict(stock_id="001234.SZ", period_end=period, published_at="2024-04-20", sha256="f" * 64)
        row, extract = financial_row(from_pages([cover, page], period), filing)
        self.assertEqual([(v["label"], v["value"]) for v in row["values"]], [("基本每股收益", "0.42")])
        self.assertEqual(extract["prior"]["eps"], dict(value="0.35", proof="p.2 基本每股收益 · 上年同期调整后"))
        self.assertFalse(from_pages([cover, page.replace(adjusted, "调整前 调整后")], period)["current"])
        self.assertFalse(from_pages([cover, page.replace("20.00%", "20.00")], period)["current"])
