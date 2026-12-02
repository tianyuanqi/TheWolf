"""深市股本在盘前与盘后使用同次采集的官方输入。所有响应和数据库均为隔离样例。"""

from contextlib import closing
from datetime import datetime
from decimal import Decimal
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from unittest import TestCase
from unittest.mock import patch
from urllib.parse import urlsplit
from uuid import uuid4
from zipfile import ZipFile

from pmi.market_data.stock_lookup import StockSource
from pmi.market_data.stock_lookup.exchange_capital import shenzhen
from pmi.market_data.stock_lookup.sources import SHANGHAI, StockError
from pmi.market_data.stock_lookup.structured_service import StructuredStockLookup
from pmi.market_data.stock_lookup.szse import SzseReports
from sqlite_fixture import initialize
from stock_market_fixture import put
from test_stock_lookup import settled, states


PREVIOUS, TODAY = "2026-11-30", "2026-12-01"
CODE, NAME = "001234", "隔离样例公司"
SID = CODE + ".SZ"


def export_workbook(stock_rows, header=("A股代码", "A股简称", "A股总股本")):
    sheet = []
    for row_number, row in enumerate([header, *stock_rows], 1):
        cells = [f'<c r="{column}{row_number}" t="inlineStr"><is><t>{value}</t></is></c>'
                 for column, value in zip("ABCDE", row)]
        sheet.append("<row>" + "".join(cells) + "</row>")
    content = BytesIO()
    with ZipFile(content, "w") as book:
        book.writestr("xl/worksheets/sheet1.xml", "<worksheet><sheetData>" + "".join(sheet) + "</sheetData></worksheet>")
    return content.getvalue()


class ShenzhenClosingCapitalTest(TestCase):
    def setUp(self):
        self.bars = [[PREVIOUS, "10", "10", "10", "10", None, None, 100, 100000]]
        self.tick = dict(code=CODE, name=NAME, marketTime=PREVIOUS + " 15:00:00", now="10", isCDR=False)
        self.stock_rows = [(CODE, NAME, "200,000,000")]
        self.export_override = None
        self.index = dict(lastDate=PREVIOUS + " 00:00:00.0", data=[dict(now_zgb="2.00", now_sjzz="20.00")])
        self.requests = []

    def exchange(self, url, limit=None):
        endpoint = urlsplit(url).path.rsplit("/", 1)[-1]
        self.requests.append(endpoint)
        if endpoint == "getHistoryData":
            return json.dumps({"data": {"code": CODE, "picupdata": self.bars}}).encode()
        if endpoint == "getTimeData":
            return json.dumps({"data": self.tick}).encode()
        if endpoint == "ShowReport":
            return self.export_override if self.export_override is not None else export_workbook(self.stock_rows)
        if endpoint == "stockKeyIndexGeneralization":
            return json.dumps(self.index).encode()
        self.fail(f"未登记的隔离请求 {endpoint}")

    def test_retry_publishes_new_close_and_shares_and_keeps_yesterdays_valuation(self):
        annual = dict(stock_id=SID, issuer=NAME, period_end="2025-12-31", published_at="2026-04-20",
                      title=NAME + "2025年年度报告", kind="annual", evidence="https://www.szse.cn/synthetic.pdf")
        income = json.dumps([dict(jzrq=annual["period_end"], plrq=annual["published_at"], gsmgsyzzdjlr=100000000)])
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            put(root / "sources" / "markets" / "manual.json", {"markets": ["SZ"]})
            database = root / "store"
            database.mkdir()
            source = StockSource(root / "sources", hosts=("www.szse.cn", "disc.static.szse.cn"))
            with (closing(StructuredStockLookup(initialize(database, activity=False), source)) as app,
                  patch.object(StockSource, "read_url", side_effect=self.exchange),
                  patch.object(SzseReports, "disclosures", return_value=([annual], {})),
                  patch.object(app, "_financial_tables", return_value=({"income": income}, None)),
                  patch("pmi.market_data.stock_lookup.structured_service.datetime", wraps=datetime) as order_clock,
                  patch("pmi.market_data.stock_lookup.exchange_capital.datetime", wraps=datetime) as share_clock):
                with app.store.transaction() as c:
                    app.store.ensure_domain(c)
                    app.store.write(c, "catalog", {"stocks": [dict(id=SID, name=NAME, code=CODE, market="SZ", pinyin=None)]})

                def download(moment):
                    order_clock.now.return_value = share_clock.now.return_value = moment
                    token = str(uuid4())
                    app.start(SID, token, app.details(SID)["plan_id"])
                    job = settled(app, SID)
                    deadline = monotonic() + 2
                    while token in app.running and monotonic() < deadline:
                        sleep(0.01)
                    self.assertNotIn(token, app.running)
                    self.assertEqual(job["request_id"], token)
                    return states(job)["capital"]

                def valuation(as_of=None):
                    view = app.research(SID, as_of=as_of)["valuation"]
                    return view["date"], view["a_share_cap"], view["items"][0]["value"]

                self.assertEqual(download(datetime(2026, 12, 1, 0, 22, 10, tzinfo=SHANGHAI)), "ready")
                self.assertEqual(valuation(), (PREVIOUS, "2000000000", "20"))
                self.bars.append([TODAY, "11", "11", "11", "11", None, None, 100, 110000])
                self.stock_rows = [(CODE, NAME, "300,000,000")]
                afternoon = datetime(2026, 12, 1, 15, 4, tzinfo=SHANGHAI)
                self.assertEqual(download(afternoon), "failed")  # 个股行情仍明确属于上一交易日。
                self.assertEqual(valuation(), (TODAY, None, None))
                self.tick.update(marketTime=TODAY + " 15:00:00", now="11")
                self.export_override = b"<html>service unavailable</html>"
                self.assertEqual(download(afternoon), "failed")
                self.assertEqual(states(app.details(SID))["finance"], "ready")
                self.assertEqual(valuation(), (TODAY, None, None))
                self.export_override = None
                self.assertEqual(download(afternoon), "ready")  # 辅助指标仍为 11-30。
                self.assertEqual(valuation(), (TODAY, "3300000000", "33"))
                self.assertEqual(valuation(PREVIOUS), (PREVIOUS, "2000000000", "20"))
                self.assertEqual(self.requests.count("stockKeyIndexGeneralization"), 1)
                with app.store.db.read() as c:
                    previous, current = [app.store.read(c, f"api-total-shares:{SID}:{d}") for d in (PREVIOUS, TODAY)]
                    self.assertEqual([r["a_shares"] for r in (previous, current)], [200000000, 300000000])
                    self.assertEqual([len(r["sources"]) for r in (previous, current)], [3, 2])

    def test_close_boundary_and_conflicting_primary_inputs(self):
        with patch("pmi.market_data.stock_lookup.exchange_capital.datetime", wraps=datetime) as clock:
            clock.now.return_value = datetime(2026, 12, 1, 0, 22, tzinfo=SHANGHAI)
            with patch.dict(self.index, lastDate="2026-11-27"), self.assertRaisesRegex(StockError, "指标日期 2026-11-27"):
                shenzhen(self.exchange, CODE, NAME, PREVIOUS, Decimal(10))
            with patch.dict(self.index, data=[]), self.assertRaisesRegex(StockError, "匹配 0 条"):
                shenzhen(self.exchange, CODE, NAME, PREVIOUS, Decimal(10))
            with patch.dict(self.index, data=[dict(now_zgb="2.00", now_sjzz="21.00")]), self.assertRaisesRegex(StockError, "市值不一致"):
                shenzhen(self.exchange, CODE, NAME, PREVIOUS, Decimal(10))
            clock.now.return_value = datetime(2026, 12, 1, 15, 4, tzinfo=SHANGHAI)
            with self.assertRaisesRegex(StockError, "历史收盘日"):
                shenzhen(self.exchange, CODE, NAME, PREVIOUS, Decimal(10))
            self.tick.update(marketTime=TODAY + " 15:00:00", now="11")
            for fields in (dict(now="10"), dict(marketTime=TODAY + " 14:59:59"), dict(code="001235")):
                with self.subTest(fields=fields), patch.dict(self.tick, fields), self.assertRaisesRegex(StockError, "快照"):
                    shenzhen(self.exchange, CODE, NAME, TODAY, Decimal(11))
            for future in (TODAY + " 23:55:00", TODAY + "T14:00:00Z"):
                with self.subTest(future=future), patch.dict(self.tick, marketTime=future), self.assertRaisesRegex(StockError, "晚于获取时间"):
                    shenzhen(self.exchange, CODE, NAME, TODAY, Decimal(11))
            with patch.dict(self.tick, marketTime=TODAY + "T07:00:00Z"):
                self.assertEqual(shenzhen(self.exchange, CODE, NAME, TODAY, Decimal(11))["a_shares"], 200000000)
            self.stock_rows = [("001235", NAME, "200000000")]
            with self.assertRaisesRegex(StockError, "导出的股本行"):
                shenzhen(self.exchange, CODE, NAME, TODAY, Decimal(11))
            header = ("A股代码", "A股简称", "A股总股本", "A股总股本")
            self.export_override = export_workbook([(CODE, NAME, "200000000", "300000000")], header)
            with self.assertRaisesRegex(StockError, "重复的「A股总股本」"):
                shenzhen(self.exchange, CODE, NAME, TODAY, Decimal(11))

    def test_previous_day_snapshot_expires_if_request_spans_the_next_close(self):
        before = datetime(2026, 12, 1, 14, 59, 59, tzinfo=SHANGHAI)
        after = datetime(2026, 12, 1, 15, 0, 0, tzinfo=SHANGHAI)
        with patch("pmi.market_data.stock_lookup.exchange_capital.datetime", wraps=datetime) as clock:
            clock.now.return_value = before

            def exchange(url):
                if "ShowReport" in url:
                    clock.now.return_value = after
                return self.exchange(url)

            with self.assertRaisesRegex(StockError, "历史收盘日"):
                shenzhen(exchange, CODE, NAME, PREVIOUS, Decimal(10))
