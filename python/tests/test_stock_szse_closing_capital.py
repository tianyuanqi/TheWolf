"""深市直接使用所属交易日的总股本，全部响应及数据库均为隔离样例。"""

from contextlib import closing
from datetime import datetime
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from unittest import TestCase
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

from pmi.market_data.stock_lookup import StockSource
from pmi.market_data.stock_lookup.exchange_capital import shenzhen
from pmi.market_data.stock_lookup.sources import SHANGHAI, StockError
from pmi.market_data.stock_lookup.structured_service import StructuredStockLookup
from pmi.market_data.stock_lookup.szse import SzseReports
from sqlite_fixture import initialize
from stock_market_fixture import put
from test_stock_lookup import settled, states
from test_stock_catalog_manual import quote_table


PREVIOUS, TODAY = "2026-11-30", "2026-12-01"
CODE, NAME = "001234", "隔离样例公司"
SID = CODE + ".SZ"


class ShenzhenClosingCapitalTest(TestCase):
    def setUp(self):
        self.bars = [[PREVIOUS, "10", "10", "10", "10", None, None, 100, 100000]]
        self.index = dict(lastDate=PREVIOUS + " 00:00:00.0", data=[dict(now_zgb="2.00", now_sjzz="20.00")])
        self.requests = []

    def exchange(self, url, limit=None):
        endpoint = urlsplit(url).path.rsplit("/", 1)[-1]
        self.requests.append(endpoint)
        if endpoint == "data":
            q = parse_qs(urlsplit(url).query)
            table = quote_table(CODE, q["txtBeginDate"][0], q["txtEndDate"][0])
            for row in table[0]["data"]:
                bar = next(bar for bar in self.bars if bar[0] == row["jyrq"])
                row.update(ks=bar[1], ss=bar[2], zd=bar[3], zg=bar[4], cjgs="1.00", cjje="11.00")
            return json.dumps(table).encode()
        if endpoint == "stockKeyIndexGeneralization":
            self.assertEqual(parse_qs(urlsplit(url).query), {"secCode": [CODE]})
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
            listing_file = root / "listing.json"
            put(listing_file, {"code": CODE, "listed_on": PREVIOUS})
            with (closing(StructuredStockLookup(initialize(database, activity=False), source, catalog_root=root)) as app,
                  patch("pmi.market_data.stock_lookup.listing.listing_for", return_value=(datetime.fromisoformat(PREVIOUS).date(), "https://www.szse.cn/test/listing", listing_file)),
                  patch.object(StockSource, "read_url", side_effect=self.exchange),
                  patch.object(SzseReports, "disclosures", return_value=([annual], {})),
                  patch.object(app, "_financial_tables", return_value=({"income": income}, None)),
                  patch("pmi.market_data.stock_lookup.structured_service.datetime", wraps=datetime) as order_clock):
                with app.store.transaction() as c:
                    app.store.ensure_domain(c)
                    app.store.write(c, "catalog", {"as_of": PREVIOUS, "stocks": [dict(id=SID, name=NAME, code=CODE, market="SZ", pinyin=None)]})

                def download(moment):
                    order_clock.now.return_value = moment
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
                    return view["date"], view["cap"], view["items"][0]["value"]

                self.assertEqual(download(datetime(2026, 12, 1, 0, 22, 10, tzinfo=SHANGHAI)), "ready")
                self.assertEqual(valuation(), (PREVIOUS, "2000000000", "20"))
                self.bars.append([TODAY, "11", "11", "11", "11", None, None, 100, 110000])
                afternoon = datetime(2026, 12, 1, 15, 4, tzinfo=SHANGHAI)
                self.assertEqual(download(afternoon), "failed")  # 总股本仍属于上一交易日。
                self.assertEqual(valuation(), (TODAY, None, None))
                self.index = dict(lastDate=TODAY, data=[dict(now_zgb="-")])
                self.assertEqual(download(afternoon), "failed")
                self.assertEqual(states(app.details(SID))["finance"], "ready")
                self.assertEqual(valuation(), (TODAY, None, None))
                self.index = dict(lastDate=TODAY, data=[dict(now_zgb="3.00", now_sjzz="1.00")])
                self.assertEqual(download(afternoon), "ready")
                self.assertEqual(valuation(), (TODAY, "3300000000", "33"))
                self.assertEqual(valuation(PREVIOUS), (PREVIOUS, "2000000000", "20"))
                self.assertEqual(self.requests.count("stockKeyIndexGeneralization"), 4)
                self.assertTrue(set(self.requests) <= {"data", "stockKeyIndexGeneralization"})
                with app.store.db.read() as c:
                    previous, current = [app.store.read(c, f"api-total-shares:{SID}:{d}") for d in (PREVIOUS, TODAY)]
                    self.assertEqual([r["shares"] for r in (previous, current)], [200000000, 300000000])
                    self.assertEqual([len(r["sources"]) for r in (previous, current)], [1, 1])

    def test_reported_total_uses_its_own_date_units_and_precision(self):
        def parse(**changes):
            return shenzhen(json.dumps(dict(self.index, **changes)).encode(), CODE, PREVIOUS)
        self.assertEqual(parse(data=[dict(now_zgb="1,020.5678", now_sjzz="1")])["shares"], 102056780000)
        self.assertEqual(parse(data=[dict(now_zgb="0.00000001")])["shares"], 1)
        for changes in (dict(lastDate=TODAY), dict(code="400"), dict(secCode="001235"),
                        dict(data=[dict(now_zgb=2, secCode="001235")]), dict(data=[]),
                        dict(data=[dict(now_zgb="0")]), dict(data=[dict(now_ltgb="2.00")]),
                        dict(data=[dict(now_zgb="0.000000001")]), dict(data=[dict(now_zgb=2), dict(now_zgb=3)])):
            with self.subTest(changes=changes), self.assertRaises(StockError):
                parse(**changes)
