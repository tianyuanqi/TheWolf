"""普通目录成员的手动下载，所有请求均由临时目录和传输替身承接。"""

from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

from pmi.market_data.stock_lookup import StockError, StockSource
from pmi.market_data.stock_lookup.bse_prices import read_bse_prices
from pmi.market_data.stock_lookup.bse_reports import BseReports
from pmi.market_data.stock_lookup.market_sources import Material
from pmi.market_data.stock_lookup.research import read_research
from pmi.market_data.stock_lookup.sources import SHANGHAI, day, decode, exchange_sessions
from pmi.market_data.stock_lookup.szse import ANNOUNCEMENTS, DAY_K, SzseReports, price_rows, read_szse_prices
from pmi.market_data.storage.database import canonical
from stock_market_fixture import put, report_pdf, seed
from test_stock_lookup import settled, states


def quote_chart(code, begin, end):
    bars = [[stamp, "9.10", "9.20", "9.00", "9.40", "0.10", "1.00", 321, 293200]
            for stamp in exchange_sessions("SZ", day(begin), day(end))]
    return {"data": {"code": code, "picupdata": bars}}


class ManualMarketTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        self.app = seed(root)
        self.addCleanup(self.app.close)
        self.root = root / "manual-sources"
        self.root.mkdir()
        self.app.source = StockSource(self.root, hosts=("www.bse.cn","query.sse.com.cn","static.sse.com.cn",
                                                        "yunhq.sse.com.cn","www.szse.cn","disc.static.szse.cn"))
        self.market_file = self.root / "markets" / "manual.json"
        self.now = patch("pmi.market_data.stock_lookup.service.datetime", wraps=datetime).start()
        self.addCleanup(patch.stopall)
        self.at(26, 11)

    def at(self, day_number, hour):
        self.now.now.return_value = datetime(2026, 11, day_number, hour, tzinfo=SHANGHAI)

    def test_only_listed_manual_stocks_and_closed_session(self):
        self.assertFalse(self.app.details("001234.SZ")["enabled"])
        put(self.market_file, {"markets":["SH","SZ","BJ"]})
        with patch.object(StockSource, "read_url", side_effect=AssertionError("查询不应联网")):
            for code in ("601232.SH","001234.SZ","920234.BJ"):
                preview = self.app.details(code)
                self.assertTrue(preview["enabled"])
                self.assertIn("至 2026-11-25", preview["materials"][0]["period"])
                self.assertEqual(preview["as_of"], "2026-11-26")
                self.assertIsNone(preview["request_id"])
            self.at(26, 16)
            self.assertIn("至 2026-11-26", self.app.details("001234.SZ")["materials"][0]["period"])
            self.at(29, 12)
            self.assertIn("至 2026-11-27", self.app.details("001234.SZ")["materials"][0]["period"])
            with self.assertRaises(StockError):
                self.app.details("000099.SZ")
            self.assertFalse(self.app.source.plan("000099.SZ", day("2026-11-26"))["registered"])
            with self.app.store.db.read() as c:
                identity = self.app.store.identity(c, "001234.SZ")
            with patch.object(self.app.store, "catalog_data", return_value={"stocks": [identity], "complete": False}):
                self.assertFalse(self.app.details("001234.SZ")["enabled"])

    def test_beijing_price_retry_uses_saved_listing_evidence(self):
        sid, last = "920234.BJ", day("2026-11-25")
        inputs = Mock(source=self.app.source)
        inputs.plan = dict(manual=True, listing_dates={"2026-11-24": ["https://www.bse.cn/report.pdf", "listing-pdf"]})
        reader = BseReports(sid, last, inputs)
        rows = [dict(jsrq=d, jrkp=10, drzd=11, drzx=9, jrsp=10, cjl=120, cjje=1200)
                for d in ("20261123", "20261124", "20261125")]
        inputs.fetch.return_value = b"wolfBars(" + canonical(dict(status=0, data=rows)) + b");"
        inputs.save.return_value = [dict(object_id="quote-response")]
        material = Material(b"", {"provider": "bse-prices"})
        quote = decode(read_bse_prices(inputs, reader, sid, last, material))
        self.assertEqual([row["date"] for row in quote["rows"]], ["2026-11-24", "2026-11-25"])
        self.assertIn("listing-pdf", material.retained)
        inputs.fetch.assert_called_once()

    def test_click_download_and_retry_keep_new_listing_and_original_dates(self):
        put(self.market_file, {"markets":["SZ"]})
        self.app.catalog_root = self.root
        sid = "001234.SZ"
        names = {"2025": ("年度", "2026-04-22"), "2026": ("半年度", "2026-11-26")}
        urls, price_requests = [], []
        failed = True
        evidence = self.root / "listing.json"
        put(evidence, dict(code=sid, listed_on="2026-11-23"))

        def read(url, limit, *, json_body=None):
            nonlocal failed
            urls.append(url)
            if url == ANNOUNCEMENTS:
                self.assertEqual(json_body["stock"], ["001234"])
                start, end = json_body["seDate"]
                rows = [dict(annId=y, secCode=["001234"], secName=["明河能源"], publishTime=public+" 09:30:00",
                             title=y+"年"+title+"报告", attachPath="/disc/disk01/finalpage/"+public+"/"+y+".PDF")
                        for y,(title,public) in names.items() if start <= public <= end]
                return canonical(dict(announceCount=len(rows), data=rows))
            if urlsplit(url).hostname == "disc.static.szse.cn":
                y = Path(urlsplit(url).path).stem
                return report_pdf(["明河能源", y+"年"+names[y][0]+"报告", "证券代码：001234", "报告期内公司从事的主要业务",
                                   "公司主要从事电池材料研究。", "合并利润表", "单位：元",
                                   "项目 本期发生额 上期发生额", "营业收入 100.00 90.00"])
            self.assertEqual(url.partition("?")[0], DAY_K)
            price_requests.append(parse_qs(urlsplit(url).query))
            if failed:
                failed = False
                raise StockError("stock_material_unavailable", "隔离行情暂不可用")
            return canonical(quote_chart("001234", "2026-11-23", "2026-11-26"))

        listing = (day("2026-11-23"), "https://www.szse.cn/market/product/stock/list/index.html", evidence)
        with patch.object(StockSource, "read_url", side_effect=read), patch(
                "pmi.market_data.stock_lookup.listing.listing_for", return_value=listing):
            preview = self.app.details(sid)
            self.assertFalse(urls)
            self.app.start(sid, str(uuid4()), preview["plan_id"])
            initial = settled(self.app,sid)
            self.assertEqual(states(initial)["annual"], "ready", initial["materials"])
            self.assertEqual(states(initial)["prices"], "failed")
            self.at(27,16)
            again = self.app.details(sid)
            self.assertIn("至 2026-11-25", again["materials"][0]["period"])
            self.app.start(sid, str(uuid4()), again["plan_id"])
            self.assertEqual(states(settled(self.app,sid))["prices"], "ready")
            self.assertEqual(price_requests, [{"cycleType": ["32"], "marketId": ["1"], "code": ["001234"]}]*2)
            daily = read_research(self.app, sid)["prices"]["daily"]
            self.assertEqual(daily[-1]["volume"], "32100")
            self.assertEqual(daily[-1]["end"], "2026-11-25")

    def test_shenzhen_rejects_wrong_stock_units_and_future_publication(self):
        chart = quote_chart("001234", "2026-11-24", "2026-11-25")
        first, last = day("2026-11-24"), day("2026-11-25")
        with self.assertRaises(StockError):
            price_rows(canonical(chart), "000001.SZ", first, last)
        chart["data"]["picupdata"][0][7] = "321"
        with self.assertRaises(StockError):
            price_rows(canonical(chart), "001234.SZ", first, last)
        reader = SzseReports("001234.SZ",day("2026-11-26"), self)
        self.plan = {"first_click_at": "2026-11-26T11:00:00+08:00"}
        row = dict(annId=123, secCode=["001234"], secName=["明河能源"], publishTime="2026-11-26 17:00:00",
                   title="2026年半年度报告", attachPath="/disc/disk01/finalpage/2026-11-26/sample.pdf")
        self.assertEqual(reader.entries("annual",row,"2026-01-01","2026-11-26")[0], [])

    def test_structured_shenzhen_price_retries_missing_close_before_saving(self):
        sid, on = "001234.SZ", day("2026-11-25")
        good = quote_chart(sid[:6], "2026-11-23", str(on))
        bad = quote_chart(sid[:6], "2026-11-23", "2026-11-24")
        for retry_click in (False, True):
            with self.subTest(retry_click=retry_click):
                inputs = Mock(source=self.app.source, plan={"structured": True, "retry_click": retry_click})
                inputs.fetch.side_effect = [canonical(bad), canonical(good)]
                inputs.save.return_value = [dict(object_id="good-response")]
                material = Material(b"", {})
                quote = decode(read_szse_prices(inputs, sid, on, material))
                self.assertEqual(quote["coverage_start"], "2026-11-23")
                self.assertEqual(quote["coverage_end"], str(on))
                self.assertEqual(quote["turnover_basis"], "szse_day_k")
                self.assertEqual(quote["rows"][-1]["amount"], "293200")
                self.assertEqual(inputs.fetch.call_count, 2)
                self.assertEqual(inputs.save.call_count, 1)
                self.assertEqual(inputs.save.call_args.args[2][0][1], canonical(good))
                self.assertEqual(quote["rows"][0]["close"], "9.20")
