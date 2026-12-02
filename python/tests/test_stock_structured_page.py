"""隔离验证结构化下载的额度、披露时点、空值与更正版本。"""

from datetime import datetime
from decimal import Decimal
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from pmi.market_data.stock_lookup import StockSource
from pmi.market_data.stock_lookup.exchange_capital import (
    METHOD, SZ_CURRENT_SNAPSHOT_ONLY, a_share_figure, beijing, checked_capital,
    issued_figure, shanghai, shenzhen,
)
from pmi.market_data.stock_lookup.exchange_inputs import ExchangeInputs
from pmi.market_data.stock_lookup.mairui_finance import bank_income_lines, combine_editions, finance_editions
from pmi.market_data.stock_lookup.research import peer_finance_known
from pmi.market_data.stock_lookup.sources import SHANGHAI, StockError
from pmi.market_data.stock_lookup.sse_reports import latest_editions, PAY_SUPPLEMENT_URLS
from pmi.market_data.stock_lookup.structured_service import StructuredStockLookup, resumable
from pmi.market_data.stock_lookup.structured_view import report_set
from pmi.market_data.storage.database import digest
from sqlite_fixture import initialize


def filing(day, url, **other):
    return dict(stock_id="600123.SH", kind="finance", period_end="2026-03-31", published_at=day,
                issuer="测试公司", title="测试公司2026年一季度报告", evidence=url, **other)


class StockStructuredPageTest(unittest.TestCase):
    def test_verified_pay_notice_keeps_prior_annual_but_other_notice_blocks(self):
        for period, url in PAY_SUPPLEMENT_URLS.items():
            original = dict(stock_id="000001.SZ", kind="annual", period_end=period,
                            published_at=str(int(period[:4])+1)+"-03-15", evidence="original", title="年报")
            notice = dict(original, evidence=url, published_at=url.split("/")[-2], title="年度报告补充公告", issue="待核")
            self.assertEqual(latest_editions([original, notice]), [original])
            unknown = dict(notice, evidence=url+".other")
            self.assertEqual(latest_editions([original, notice, unknown]), [unknown])

    def test_cash_per_share_requires_matching_dated_share_count_and_ratio(self):
        link = filing("2026-04-20", "https://www.sse.com.cn/report.pdf")
        row = dict(jzrq=link["period_end"], plrq=link["published_at"])
        tables = {"cashflow": json.dumps([dict(row, jyhdcsdxjlxj=-30,jyhdxjlrxj=20,jyhdxjlcxj=50)]),
                  "pershareindex": json.dumps([dict(row, mgjyhdxjl=-0.3)])}
        def receipt(pub, shares):
            return dict(method="query_profit_data", stock="sh.600123", params=["2026","1"], fields=["code","statDate","pubDate","totalShare"],
                        rows=[["sh.600123",row["jzrq"],pub,shares]])
        def shares(receipts):
            e, = finance_editions(link["stock_id"],[link],tables,"2026-04-21",profit_receipts=receipts)
            return e["supplement"]["facts"].get("shares",{}).get("value")
        valid = receipt(row["plrq"],"100.00")
        self.assertEqual(shares([valid]),"100")
        self.assertIsNone(shares([receipt("2026-04-21","100.00")]))
        self.assertIsNone(shares([receipt(row["plrq"],"90")]))
        self.assertIsNone(shares([valid,receipt(row["plrq"],"99")]))
        capital = dict(bdrq=row["jzrq"], plrq=row["plrq"], zgb=110, xsltgf=10, ysltag=100)
        tables["capital"] = json.dumps([capital])
        self.assertIsNone(shares([valid]))
        self.assertEqual(shares([]), "110")
        tables["capital"] = json.dumps([capital, dict(capital, zgb=111, xsltgf=11)])
        self.assertIsNone(shares([valid]))
        tables["capital"] = [json.dumps([capital]), json.dumps([dict(capital, zgb=100, xsltgf=0)])]
        self.assertIsNone(shares([valid]))

    def test_peer_finance_cutoff_uses_observation_or_fixed_legacy_disclosure(self):
        legacy = dict(latest_effective="2026-11-30", latest_disclosure="2026-10-31", as_of="2026-12-01")
        self.assertTrue(peer_finance_known(legacy, "2026-11-30"))
        observed = {"as_of": "2026-11-30"}
        self.assertTrue(peer_finance_known(observed, "2026-11-30"))
        for cached in (legacy, observed, {}, {"latest_disclosure": "2026-10-31"}):
            self.assertFalse(peer_finance_known(cached, "2026-11-29"))

    def test_beijing_uses_dated_issued_count_even_with_treasury_and_trailing_code_metadata(self):
        code, date = "920123", "2026-11-27"
        row = dict(xxzqdm=code, xxjsrq="20261127", xxzgb=10200, xxfxsgb=10000)
        def response(rows):
            return lambda url: ("wolfInfo(" + json.dumps(rows) + ")").encode()
        shares, proof = beijing(response([row, {"isExistOldCode": True}]), code, date)
        self.assertEqual(shares, 10200)
        for rows in ([dict(row, xxjsrq="20261126")], [dict(row, xxzqdm="920124")],
                     [row, row], [row, {"isExistOldCode": True, "xxzgb": 100}]):
            with self.assertRaises(StockError):
                beijing(response(rows), code, date)
        saved = dict(method=METHOD, stock_id=code+".BJ", date=date, shares=shares, proof=proof, sources=[{"object_id": "receipt"}])
        self.assertEqual(issued_figure(dict(saved, treasury=200), code+".BJ", date).value, shares)
        self.assertEqual(issued_figure(saved, code+".BJ", date).value, shares)
        self.assertIsNone(a_share_figure(saved, code+".BJ", date).value)
        classified = dict(saved, a_shares=9000, a_proof="同日分类，一部分为其他市场普通股")
        self.assertEqual(a_share_figure(classified, code+".BJ", date).value, 9000)
        self.assertEqual(issued_figure(classified, code+".BJ", date).value, 10200)

    def test_verified_a_share_subtotal_reuses_the_receipt_and_leaves_issuer_market_cap_missing(self):
        sid, date = "000123.SZ", "2026-11-27"
        covered = dict(method=METHOD, stock_id=sid, date=date, a_shares=50000, sources=[{"object_id": "receipt"}],
                       issue="已核 A 股小计，缺公司普通股合计")
        self.assertTrue(checked_capital(covered, sid, date))
        self.assertEqual(a_share_figure(covered, sid, date).value, 50000)
        self.assertIsNone(a_share_figure(covered, sid, "2026-11-26").value)
        figure = issued_figure(covered, sid, date)
        self.assertIsNone(figure.value)
        self.assertEqual(figure.reason, covered["issue"])
        for record in (dict(covered, method="earlier"), dict(covered, sources=[]),
                       dict(covered, date="2026-11-26"), dict(covered, stock_id="000124.SZ")):
            self.assertFalse(checked_capital(record, sid, date))
            self.assertIsNone(issued_figure(record, sid, date).value)

    def test_market_cap_names_the_missing_shenzhen_share_date(self):
        shares = a_share_figure(None, "001234.SZ", "2026-11-27", SZ_CURRENT_SNAPSHOT_ONLY)
        self.assertIsNone(shares.value)
        self.assertEqual(shares.reason,
                         "缺少 2026-11-27 收盘日的 A 股股本，当前深交所接口只提供最新股本快照")

    def test_shanghai_uses_reported_total_without_restricted_share_breakdown(self):
        code, date = "600123", "2026-11-27"
        capital = dict(TRADE_DATE="20261127", B_VOL="0.00", CDR_VOL="0.00", TOTAL_DOMESTIC_VOL="30.12")
        profile = dict(COMPANY_CODE=code, A_STOCK_CODE=code, B_STOCK_CODE="-",
                       FOREIGN_LISTING_DESC="否", FOREIGN_LISTING_ADDRESS="香港")

        def get(url):
            self.assertEqual(parse_qs(urlsplit(url).query)["COMPANY_CODE"], [code])
            for marker, row in (("GBJG_C", capital), ("GSGK_C", profile)):
                if marker in url:
                    return json.dumps({"result": [row]}).encode()
            self.fail("未识别的上交所查询")

        with patch("pmi.market_data.stock_lookup.exchange_capital.latest_closed", return_value=date):
            result = shanghai(get, code, date)
            self.assertEqual((result["a_shares"], result["a_reported_wan"], result["other_ordinary"]),
                             (301200, "30.12", True))
            with patch.dict(profile, FOREIGN_LISTING_ADDRESS="-"), patch.dict(capital, TOTAL_DOMESTIC_VOL="30.1234"):
                result = shanghai(get, code, date)
                self.assertEqual((result["a_shares"], result["other_ordinary"]), (301234, False))
            with patch.dict(profile, A_STOCK_CODE="600124"):
                result = shanghai(get, code, date)
                self.assertEqual(result["a_shares"], 301200)
                self.assertTrue(result["retry_company"])
            with patch.dict(profile, B_STOCK_CODE="900123"), self.assertRaisesRegex(StockError, "单列"):
                shanghai(get, code, date)
            for key, value in (("TRADE_DATE", "20261126"), ("A_STOCK_CODE", "600124"),
                               ("B_VOL", "2"), ("CDR_VOL", "1"), ("B_VOL", None),
                               ("TOTAL_DOMESTIC_VOL", "0"), ("TOTAL_DOMESTIC_VOL", "0.00001"),
                               ("TOTAL_DOMESTIC_VOL", "-")):
                with self.subTest(key=key, value=value), patch.dict(capital, {key: value}), self.assertRaises(StockError):
                    shanghai(get, code, date)
        with patch("pmi.market_data.stock_lookup.exchange_capital.latest_closed", return_value="2026-11-30"):
            result = shanghai(get, code, date)
            self.assertEqual(result["a_shares"], 301200)
            self.assertNotIn("other_ordinary", result)

    def test_shenzhen_a_share_export_identifies_an_explicit_b_share_code(self):
        code, name, date = "000123", "测试公司", "2026-11-27"

        def get(url):
            if "getTimeData" in url:
                return json.dumps({"data": dict(code=code, name=name, now=10, isCDR=False,
                                                marketTime=f"{date}T15:00:00+08:00")}).encode()
            if "stockKeyIndexGeneralization" in url:
                return json.dumps({"lastDate": date, "data": [{"now_zgb": 2, "now_sjzz": 20}]}).encode()
            return b"exchange spreadsheet"

        def rows(b_code):
            yield {k: (v,) for k, v in zip("ABCD", ("A股代码", "A股简称", "A股总股本", "B股代码"))}
            yield {k: (v,) for k, v in zip("ABCD", (code, name, "200000000", b_code))}

        source = "pmi.market_data.stock_lookup.exchange_capital"
        with patch(f"{source}.datetime", wraps=datetime) as clock, patch(f"{source}.excel_rows") as sheet:
            clock.now.return_value = datetime(2026, 11, 27, 16, tzinfo=SHANGHAI)
            for b_code, other in (("200123", True), ("-", False)):
                sheet.return_value = rows(b_code)
                capital = shenzhen(get, code, name, date, Decimal(10))
                self.assertEqual((capital["a_shares"], capital["other_ordinary"]), (200000000, other))

    def test_finance_binds_to_one_edition_and_only_enters_valuation_after_publication(self):
        original = filing("2026-04-20", "https://www.sse.com.cn/original.pdf",
                          published_time="2026-04-20T17:00:00+08:00")
        edition = filing("2026-04-23", "https://www.sse.com.cn/revised.pdf")
        raw = json.dumps([dict(jzrq="2026-03-31", plrq="2026-04-20", yyzsr=0)]).encode()
        reports = finance_editions(original["stock_id"], [original, edition], {"income": raw}, "2026-04-26")
        self.assertEqual(len(reports), 1)
        self.assertEqual(reports[0]["supplement"]["facts"]["revenue"]["value"], "0")
        self.assertFalse(report_set(reports, [original, edition], "2026-04-20"))
        self.assertIn(original["period_end"], report_set(reports, [original, edition], "2026-04-21"))
        self.assertFalse(report_set(reports, [original, edition], "2026-04-24"))
        expected = report_set(reports, [original, edition], "2026-04-24", keep_missing=True)[original["period_end"]]
        self.assertEqual(expected.published, edition["published_at"])
        self.assertIsNone(expected.field("revenue").value)
        competing = filing("2026-04-20", "https://www.sse.com.cn/other.pdf")
        self.assertFalse(report_set(reports, [competing, original]))
        early = dict(original, published_time="2026-04-20T14:00:00+08:00")
        self.assertFalse(finance_editions(original["stock_id"], [early, competing], {"income": raw}, "2026-04-26"))
        self.assertFalse(report_set(reports, [early, competing], "2026-04-20"))

    def test_bank_shows_components_only_when_independent_subtotals_match(self):
        row = dict(lxzc="-", sxfjyjzc="-", yysr=50, yyzsr=50, yyzcb=30, yylr=20, lxsr=30,
                   sxfjyjsr=12, tzsy=3, gyjzbdsy=-1, hdsy=1, qtywsr=2, qtsy=2, fldzcczsy=1)
        link = filing("2026-04-20", "https://www.sse.com.cn/report.pdf")
        proof = dict(stock_id=link["stock_id"], period=link["period_end"], published=link["published_at"],
                     filing=link["evidence"], reference=link["evidence"], net_amounts=["50", "30", "12", "8"])
        self.assertEqual([r["amount"] for r in bank_income_lines(row, proof, link)], ["30", "12", "8"])
        self.assertEqual(len(bank_income_lines(dict(row, lxsr=Decimal("30.00")), proof, link)), 3)
        self.assertFalse(bank_income_lines(row, {}, link))
        self.assertFalse(bank_income_lines(row, proof, dict(link, published_at="2026-04-23")))
        self.assertFalse(bank_income_lines(dict(row, tzsy=4), proof, link))
        self.assertFalse(bank_income_lines(dict(row, hdsy="-"), proof, link))
        self.assertFalse(bank_income_lines(dict(row, lxzc=5), proof, link))

    def test_partial_retry_keeps_verified_facts_of_the_same_filing(self):
        link = filing("2026-04-20", "https://www.sse.com.cn/original.pdf")
        row = dict(jzrq=link["period_end"], plrq=link["published_at"])
        income = json.dumps([dict(row, yyzsr=30)]).encode()
        index = json.dumps([dict(row, jqjzcsyl=4)]).encode()
        before = finance_editions(link["stock_id"], [link], {"income": income, "pershareindex": index}, link["published_at"])
        subset = finance_editions(link["stock_id"], [link], {"income": income}, link["published_at"])
        merged = combine_editions(before, subset, partial=True)
        self.assertEqual(merged, before)
        conflicting = finance_editions(link["stock_id"], [link], {"income": income.replace(b"30", b"31")}, link["published_at"])
        corrected = combine_editions(before, conflicting, partial=False)[0]["supplement"]
        self.assertEqual(corrected["facts"]["roe"]["value"], "4")
        self.assertNotIn("revenue", corrected["facts"])
        self.assertIn("revenue", corrected["conflicts"])
        new = dict(link, published_at="2026-04-23", evidence="https://www.sse.com.cn/revised.pdf")
        self.assertFalse(report_set(merged, [link, new]))

    def test_financial_calls_start_directly_and_failed_attempts_count_toward_daily_limit(self):
        with TemporaryDirectory(prefix="wolf-stock-budget-") as name:
            root = Path(name).resolve()
            store, source = root / "store", root / "source"
            store.mkdir()
            source.mkdir()
            certificate = source / "mairui.licence"
            certificate.write_text("isolated-test-credential")
            certificate.chmod(0o600)
            lookup = StructuredStockLookup(initialize(store, activity=False), StockSource(source))
            self.addCleanup(lookup.close)
            meter = "mairui-used:" + datetime.now(SHANGHAI).date().isoformat()
            with lookup.store.transaction() as c:
                lookup.store.ensure_domain(c)
                lookup.store.write(c, meter, 498)
            with patch("pmi.market_data.stock_lookup.mairui_finance.build_opener") as make:
                call = make.return_value.open
                call.side_effect = [BytesIO(b"[]"), OSError("offline")]
                plan = {"as_of": "2026-11-27", "finance_links": [filing("2026-04-20", "https://www.sse.com.cn/report.pdf")]}
                tables, issue = lookup._financial_tables("600123.SH", plan)
                self.assertIn("连接失败", issue)
                self.assertIn("income", tables)
                tables, issue = lookup._financial_tables("600123.SH", plan)
                self.assertIn("500", issue)
                self.assertEqual(call.call_count, 2)
                for attempt, table in zip(call.call_args_list, ("income", "pershareindex")):
                    self.assertTrue(attempt.args[0].full_url.startswith(
                        f"https://api.mairuiapi.com/hsstock/financial/{table}/600123.SH/"))
            with lookup.store.db.read() as c:
                self.assertEqual(lookup.store.read(c, meter), 500)

    def test_same_disclosures_reuse_all_four_tables_on_later_date_and_interrupted_job_keeps_its_window(self):
        from pmi.market_data.stock_lookup.mairui_finance import TABLES
        link = filing("2026-04-20", "https://www.sse.com.cn/report.pdf")
        stamp = digest([link["period_end"], link["published_at"], link["evidence"]])
        with TemporaryDirectory(prefix="wolf-stock-reuse-") as name:
            root = Path(name).resolve()
            app = StructuredStockLookup(initialize(root, activity=False), StockSource(root))
            self.addCleanup(app.close)
            with app.store.transaction() as c:
                app.store.ensure_domain(c)
                for k in TABLES:
                    app.store.write(c, "api-mairui:600123.SH:"+k,
                                    dict(windows=["[]"], covered={link["period_end"]: stamp}, checked="2026-04-21"))
            with patch("pmi.market_data.stock_lookup.mairui_finance.build_opener", side_effect=AssertionError):
                tables, issue = app._financial_tables("600123.SH", dict(as_of="2026-04-22", finance_links=[link]))
            self.assertEqual(set(tables), set(TABLES))
            self.assertIsNone(issue)
        old = dict(lease=1, as_of="2026-04-20", first_click_at="2026-04-20T09:00:00+08:00")
        self.assertIs(resumable(old, "2026-04-22"), old)
        self.assertIsNone(resumable(dict(old, lease=0), "2026-04-22"))

    def test_exchange_failure_keeps_metadata_without_writing_an_unexpected_document(self):
        with TemporaryDirectory(prefix="wolf-stock-links-") as name:
            root = Path(name).resolve()
            app = StructuredStockLookup(initialize(root, activity=False), StockSource(root))
            self.addCleanup(app.close)
            job = {}
            def change(kind, action):
                with app.store.transaction() as c:
                    app.store.ensure_domain(c)
                    action(c, job, {})
                return True
            inputs = ExchangeInputs(app.store, app.source, dict(structured=True, market="SH", as_of="2026-04-22",
                                    stock_id="600123.SH"), change, app.check_writes)
            with patch.object(inputs.originals, "put", side_effect=AssertionError):
                inputs.failed_page("finance", "https://www.sse.com.cn/index", b"%PDF-test", {"reason": "索引格式错误"})
            with app.store.db.read() as c:
                record = app.store.read(c, next(iter(job["report_page_failures"])))
                self.assertEqual(record["byte_length"], 9)
                self.assertNotIn("object_id", record)


if __name__ == "__main__":
    unittest.main()
