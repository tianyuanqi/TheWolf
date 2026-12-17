"""深市直接使用所属交易日的总股本，全部响应及数据库均为隔离样例。"""

from contextlib import closing, contextmanager
from datetime import datetime
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic, sleep
from unittest import TestCase
from unittest.mock import call, patch
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

from pmi.market_data.stock_lookup import StockSource
from pmi.market_data.stock_lookup.exchange_capital import may_recheck, shenzhen
from pmi.market_data.stock_lookup.sources import SHANGHAI, SourceRequests, StockError
from pmi.market_data.stock_lookup.structured_service import StructuredStockLookup
from pmi.market_data.stock_lookup.szse import SzseReports
from pmi.market_data.storage.database import canonical
from sqlite_fixture import initialize
from stock_market_fixture import put
from test_stock_lookup import settled, states
from test_stock_catalog_manual import quote_table


PREVIOUS, TODAY = "2026-11-30", "2026-12-01"
CODE, NAME = "001234", "隔离样例公司"
SID = CODE + ".SZ"
NOW = datetime(2026, 12, 1, 15, 4, tzinfo=SHANGHAI)


class ClosingExchange:
    """只提供两个合成交易日。单元测试和浏览器联调用同一份收盘及迟发股本。"""

    def __init__(self):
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
            if parse_qs(urlsplit(url).query) != {"secCode": [CODE]}:
                raise AssertionError("股本请求与隔离标的不符")
            return json.dumps(self.index).encode()
        raise AssertionError(f"未登记的隔离请求 {endpoint}")


def seed_console(stock):
    """在临时库保留一条早期行情，让控制台可为从未执行单股下载的标的补数。"""
    asset = dict(id=SID, name=NAME, code=CODE, market="SZ", pinyin=None)
    with stock.store.transaction() as c:
        stock.store.ensure_domain(c)
        stock.store.write(c, "catalog", dict(as_of=TODAY, stocks=[asset], complete=True, updated_at=NOW.isoformat()))
        stock.store.write(c, "api-prices:" + SID, dict(data={"rows": [{"date": PREVIOUS}]}))


class ShenzhenClosingCapitalTest(TestCase):
    def setUp(self):
        self.market = ClosingExchange()

    def test_current_valuation_available_before_older_prices_then_gap_and_resume(self):
        listed, missing = "2026-11-19", "2026-11-25"
        annual = dict(stock_id=SID, issuer=NAME, period_end="2025-12-31", published_at="2026-04-20",
                      title=NAME + "2025年年度报告", kind="annual", evidence="https://www.szse.cn/synthetic.pdf")
        income = json.dumps([dict(jzrq=annual["period_end"], plrq=annual["published_at"], gsmgsyzzdjlr=100000000)])
        entered, release = Event(), Event()
        calls, prices_before_capital = [], []
        def exchange(url, limit):
            if url.endswith("secCode=" + CODE):
                calls.append("capital")
                view = app.research(SID)
                detail = app.details(SID)
                part = next(p for p in detail["materials"] if p["kind"] == "prices")
                prices_before_capital.append((view["valuation"]["date"], view["valuation"]["cap"], part["count"]))
                return canonical(dict(lastDate=TODAY, data=[dict(now_zgb="3.00")]))
            q = parse_qs(urlsplit(url).query)
            first, last = q["txtBeginDate"][0], q["txtEndDate"][0]
            calls.append((first, last))
            if last < TODAY and not entered.is_set():
                entered.set()
                if not release.wait(10):
                    raise AssertionError("隔离测试未释放历史行情")
            table, = quote_table(CODE, first, last)
            if not fill:
                table["data"] = [row for row in table["data"] if row["jyrq"] != missing]
                table["metadata"]["recordcount"] = len(table["data"])
            return canonical([table])
        fill = False
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            put(root / "sources" / "markets" / "manual.json", {"markets": ["SZ"]})
            (root / "store").mkdir()
            source = StockSource(root / "sources", hosts=("www.szse.cn", "disc.static.szse.cn"))
            listing_file = root / "listing.json"
            put(listing_file, {"code": CODE, "listed_on": listed})
            with (closing(StructuredStockLookup(initialize(root / "store", activity=False), source, catalog_root=root)) as app,
                  patch("pmi.market_data.stock_lookup.listing.listing_for", return_value=(
                      datetime.fromisoformat(listed).date(), "https://www.szse.cn/test/listing", listing_file)),
                  patch.object(StockSource, "read_url", side_effect=exchange),
                  patch.object(SzseReports, "disclosures", return_value=([annual], {})) as disclosures,
                  patch.object(app, "_financial_tables", return_value=({"income": income}, None)) as finance,
                  patch("pmi.market_data.stock_lookup.structured_service.datetime", wraps=datetime) as clock):
                clock.now.return_value = NOW
                with app.store.transaction() as c:
                    app.store.ensure_domain(c)
                    app.store.write(c, "catalog", dict(as_of=TODAY, stocks=[dict(id=SID, code=CODE, market="SZ", name=NAME)]))
                token = str(uuid4())
                app.start(SID, token, app.details(SID)["plan_id"])
                try:
                    self.assertTrue(entered.wait(5), calls)
                    self.assertEqual(prices_before_capital, [(TODAY, None, 3)])
                    self.assertTrue(app.details(SID)["job_active"])
                    current = app.research(SID)
                    self.assertIsNone(current["prices"]["version"])
                    value = current["valuation"]
                    self.assertEqual((value["date"], value["cap"], value["items"][0]["value"]), (TODAY, "2760000000.00", "27.60"))
                    self.assertIsNone(value["items"][1]["value"])
                    self.assertFalse(app.research(SID, as_of=TODAY)["prices"]["daily"])
                finally:
                    release.set()
                result = settled(app, SID)
                self.assertEqual(result["request_id"], token)
                self.assertEqual(states(result)["prices"], "failed")
                self.assertEqual((finance.call_count, disclosures.call_count, calls.count("capital")), (1, 1, 1))
                page = app.research(SID)
                self.assertEqual(page["valuation"]["cap"], "2760000000.00")
                self.assertNotIn("倍数待发布", page["prices"]["note"])
                self.assertIsNone(next(r for r in page["prices"]["daily"] if r["end"] == "2026-11-26")["change"])
                with app.store.db.read() as c:
                    self.assertIsNone(app.store.read(c, "api-prices:" + SID))
                    self.assertEqual(app.store.read(c, "price-gap:" + SID)["missing"], [missing])
                # 首次下载中断时，整段尚未发布，但上市日期及其依据已经随分段保存。
                app.console.clock = lambda: NOW
                price = next(a for a in app.console.snapshot()["assets"] if a["id"] == SID)["materials"]["price"]
                self.assertEqual(price["gaps"], [missing])
                history, = app.console.preview(SID, ["price"], "history")["price_windows"]
                daily, = app.console.preview(SID, ["price"], "daily")["price_windows"]
                self.assertEqual((history["first"], history["last"], len(history["missing"])), (listed, TODAY, 1))
                self.assertEqual(history["missing"], [missing])
                self.assertEqual((daily["missing"], daily["earlier"]), ([], 1))
                calls.clear()
                fill = True
                app.start(SID, str(uuid4()), app.details(SID)["plan_id"])
                self.assertEqual(states(settled(app, SID))["prices"], "ready")
                self.assertEqual(calls, [(missing, missing)])
                self.assertTrue(app.research(SID)["prices"]["version"])
                self.assertEqual(app.research(SID)["valuation"]["cap"], "2760000000.00")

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
                  patch.object(StockSource, "read_url", side_effect=self.market.exchange),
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
                self.market.bars.append([TODAY, "11", "11", "11", "11", None, None, 100, 110000])
                afternoon = datetime(2026, 12, 1, 15, 4, tzinfo=SHANGHAI)
                # 模拟实际盘后时刻，避免测试日期与运行日不同而跳过原来的长等待。
                with (patch("pmi.market_data.stock_lookup.exchange_capital.datetime", wraps=datetime) as clock,
                      patch.object(app.stop_event, "wait", return_value=False) as wait):
                    clock.now.return_value = afternoon
                    self.assertEqual(download(afternoon), "failed")  # 总股本仍属于上一交易日。
                    wait.assert_not_called()
                self.assertEqual(self.market.requests.count("stockKeyIndexGeneralization"), 2)
                details = app.details(SID)
                self.assertFalse(details["job_active"])
                self.assertFalse(details["page_complete"])
                self.assertEqual(states(details)["prices"], "ready")
                self.assertEqual(states(details)["finance"], "ready")
                with app.store.db.read() as c:
                    self.assertIsNone(app.store.read(c, f"api-total-shares:{SID}:{TODAY}"))
                self.assertEqual(valuation(), (TODAY, None, None))
                self.market.index = dict(lastDate=TODAY, data=[dict(now_zgb="-")])
                self.assertEqual(download(afternoon), "failed")
                self.assertEqual(states(app.details(SID))["finance"], "ready")
                self.assertEqual(valuation(), (TODAY, None, None))
                self.market.index = dict(lastDate=TODAY, data=[dict(now_zgb="3.00", now_sjzz="1.00")])
                self.assertEqual(download(afternoon), "ready")
                self.assertEqual(valuation(), (TODAY, "3300000000", "33"))
                self.assertEqual(valuation(PREVIOUS), (PREVIOUS, "2000000000", "20"))
                self.assertEqual(self.market.requests.count("stockKeyIndexGeneralization"), 4)
                self.assertTrue(set(self.market.requests) <= {"data", "stockKeyIndexGeneralization"})
                with app.store.db.read() as c:
                    previous, current = [app.store.read(c, f"api-total-shares:{SID}:{d}") for d in (PREVIOUS, TODAY)]
                    self.assertEqual([r["shares"] for r in (previous, current)], [200000000, 300000000])
                    self.assertEqual([len(r["sources"]) for r in (previous, current)], [1, 1])

    @contextmanager
    def console_case(self):
        self.market.bars.append([TODAY, "11", "11", "11", "11", None, None, 100, 110000])
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            put(root / "sources" / "markets" / "manual.json", {"markets": ["SZ"]})
            source = StockSource(root / "sources", hosts=("www.szse.cn", "disc.static.szse.cn"))
            (root / "store").mkdir()
            listing = root / "listing.json"
            put(listing, {"code": CODE, "listed_on": TODAY})
            with (closing(StructuredStockLookup(initialize(root / "store", activity=False), source, catalog_root=root)) as app,
                  patch("pmi.market_data.stock_lookup.listing.listing_for", return_value=(
                      datetime.fromisoformat(TODAY).date(), "https://www.szse.cn/test/listing", listing)),
                  patch.object(StockSource, "read_url", side_effect=self.market.exchange),
                  patch("pmi.market_data.data_console.may_recheck", return_value=True)):
                seed_console(app)
                app.console.clock = lambda: NOW
                yield app

    def test_shenzhen_empty_same_day_price_retries_the_same_date_and_does_not_repeat_capital(self):
        with self.console_case() as app:
            self.market.index = dict(lastDate=TODAY, data=[dict(now_zgb="3.00")])

            def exchange(url, limit):
                raw = self.market.exchange(url, limit)
                if len(self.market.requests) == 1:
                    table, = json.loads(raw)
                    table["metadata"].update(recordcount=0, pagecount=0)
                    table["data"] = []
                    return json.dumps([table]).encode()
                return raw

            with (patch.object(StockSource, "read_url", side_effect=exchange) as reader,
                  patch.object(SourceRequests, "wait") as wait):
                item = self.submit_console(app)
            self.assertEqual((item["status"], item["dates"]), ("updated", [TODAY]))
            self.assertEqual(self.market.requests, ["data", "data", "stockKeyIndexGeneralization"])
            self.assertEqual(reader.call_args_list[0], reader.call_args_list[1])
            wait.assert_called_once_with(.5)

    def test_same_day_price_is_visible_before_capital_http_starts(self):
        with self.console_case() as app:
            confirmed = []
            def exchange(url, limit):
                if "stockKeyIndexGeneralization" in url:
                    with app.store.db.read() as c:
                        confirmed.append(app.store.read(c, "api-prices:" + SID).get("through"))
                return self.market.exchange(url, limit)
            self.market.index = dict(lastDate=TODAY, data=[dict(now_zgb="3.00")])
            with patch.object(StockSource, "read_url", side_effect=exchange):
                item = self.submit_console(app)
            self.assertEqual(confirmed, [TODAY])
            self.assertEqual((item["status"], item["dates"]), ("updated", [TODAY]))

    def test_console_disclosure_outage_preserves_the_close_and_does_not_spend_on_finance(self):
        from test_data_console import certificates
        with self.console_case() as app:
            certificates(app.source.root)
            self.market.index = dict(lastDate=TODAY, data=[dict(now_zgb="3.00")])
            sent = []

            def exchange(url, limit, **kwargs):
                endpoint = urlsplit(url).path.rsplit("/", 1)[-1]
                sent.append(endpoint)
                if endpoint == "annList":
                    raise ConnectionResetError()
                return self.market.exchange(url, limit)

            with (patch.object(StockSource, "read_url", side_effect=exchange),
                  patch.object(app, "_financial_tables", return_value=({}, None)),
                  patch.object(SourceRequests, "wait") as waits):
                kinds = ["finance", "price"]
                plan = app.console.preview(SID, kinds)
                app.console.start(str(uuid4()), dict(asset=SID, kinds=kinds, preview_id=plan["preview_id"]))
                app.console.pool.shutdown(wait=True)
            run, = app.console.snapshot()["runs"]
            items = {item["kind"]: item for item in run["items"]}
            self.assertEqual((items["price"]["status"], items["price"]["dates"]), ("updated", [TODAY]))
            self.assertEqual((items["finance"]["status"], items["finance"]["used"]), ("failed", 0))
            self.assertEqual(sent, ["data", "stockKeyIndexGeneralization", *(["annList"] * 5)])
            self.assertEqual(waits.call_args_list, [call(.5), call(1), call(2), call(4)])
            with app.store.db.read() as c:
                self.assertEqual(app.store.read(c, "api-prices:" + SID)["through"], TODAY)
                self.assertEqual(app.store.read(c, f"api-total-shares:{SID}:{TODAY}")["shares"], 300000000)
                self.assertIsNone(app.store.read(c, "api-index-through:" + SID))

    def test_console_one_order_publishes_before_waiting_and_rechecks_only_capital(self):
        with self.console_case() as app:
            waits = []

            def publish(delay):
                waits.append(delay)
                with app.store.db.read() as c:
                    self.assertEqual(app.store.read(c, "api-prices:" + SID)["through"], TODAY)
                    self.assertIsNone(app.store.read(c, f"api-total-shares:{SID}:{TODAY}"))
                self.market.index = dict(lastDate=TODAY, data=[dict(now_zgb="3.00")])
                return False

            plan = app.console.preview(SID, ["price"])
            token = str(uuid4())
            with patch.object(app.console.stop, "wait", side_effect=publish):
                app.console.start(token, dict(asset=SID, kinds=["price"], preview_id=plan["preview_id"]))
                app.console.pool.shutdown(wait=True)
            run, = app.console.snapshot()["runs"]
            self.assertEqual(run["id"], token)
            item, = run["items"]
            self.assertEqual(item["status"], "updated", item)
            self.assertEqual(item["dates"], [TODAY])
            self.assertEqual(waits, [300])
            self.assertEqual(self.market.requests, ["data", "stockKeyIndexGeneralization", "stockKeyIndexGeneralization"])
            with app.store.db.read() as c:
                self.assertEqual(app.store.read(c, f"api-total-shares:{SID}:{TODAY}")["shares"], 300000000)

            # 没有单股下载记录时也须按已发布行情核验股本，读页面不创建单股订单。
            detail = app.details(SID)
            capital = next(p for p in detail["materials"] if p["kind"] == "capital")
            self.assertEqual(capital["state"], "ready")
            self.assertIn(TODAY, capital["period"])
            self.assertEqual(capital["values"][0]["value"], "300000000")
            self.assertIsNone(detail["request_id"])
            with app.store.db.read() as c:
                self.assertIsNone(app.store.read(c, "api-job:" + SID))

    def submit_console(self, app):
        plan = app.console.preview(SID, ["price"])
        token = str(uuid4())
        intent = dict(asset=SID, kinds=["price"], preview_id=plan["preview_id"])
        app.console.start(token, intent)
        app.console.pool.shutdown(wait=True)
        # 回执未送达时相同请求号只能取回已有订单。
        self.assertEqual(app.console.start(token, intent), {"id": token})
        run, = app.console.snapshot()["runs"]
        self.assertEqual(run["id"], token)
        item, = run["items"]
        return item

    def test_console_and_lookup_show_the_same_close_while_capital_is_late(self):
        old = dict(kind="capital", source="所属交易所总股数", period=PREVIOUS + " 收盘的交易所总股数",
                   state="ready", count=1, coverage="complete", object_id="a"*64, note=None,
                   values=[dict(label="交易所总股数", value="200000000", unit="股")])
        job = dict(as_of=PREVIOUS, price_day=PREVIOUS, request_id=str(uuid4()), lease=0,
                   materials=[old, dict(kind="finance", state="missing")], page_complete=False)
        with self.console_case() as app:
            with app.store.transaction() as c:
                app.store.write(c, "api-job:" + SID, job)
            pending = []

            def read_before_publication(delay):
                current = app.details(SID)
                pending.append(current["materials"][0])
                self.assertTrue(current["job_active"])
                with self.assertRaises(StockError) as duplicate:
                    app.start(SID, str(uuid4()), current["plan_id"])
                self.assertEqual(duplicate.exception.code, "stock_console_busy")
                self.market.index = dict(lastDate=TODAY, data=[dict(now_zgb="3.00")])
                return False

            with patch.object(app.console.stop, "wait", side_effect=read_before_publication):
                item = self.submit_console(app)
            self.assertEqual(item["status"], "updated")
            early, = pending
            self.assertIn(TODAY, early["period"])
            self.assertEqual((early["state"], early["count"], early["object_id"], early["values"]),
                             ("failed", 0, None, []))
            self.assertFalse(app.details(SID)["job_active"])
            final = app.details(SID)["materials"][0]
            self.assertIn(TODAY, final["period"])
            self.assertEqual((final["state"], final["coverage"], final["values"][0]["value"]),
                             ("ready", "complete", "300000000"))
            self.assertNotEqual(final["object_id"], old["object_id"])
            self.assertEqual(self.market.requests, ["data", "stockKeyIndexGeneralization", "stockKeyIndexGeneralization"])
            with app.store.db.read() as c:
                self.assertEqual(app.store.read(c, "api-job:" + SID), job)
            self.assertIn(TODAY, app.research(SID)["issues"]["peers"])

    def test_later_console_release_clears_the_old_price_error_without_editing_history(self):
        with self.console_case() as app:
            old = dict(price_day=TODAY, request_id=str(uuid4()), materials=[
                dict(kind="prices", state="failed", note="行情来源超时"),
                dict(kind="capital", state="failed", source="所属交易所总股数", note="缺当日股本")])
            with app.store.transaction() as c:
                app.store.write(c, "api-job:" + SID, old)

            def issue():
                row, = app.console.snapshot()["assets"]
                return row["materials"]["price"]["issue"]

            self.assertIn("缺当日股本", issue())
            self.assertIn("行情来源超时", issue())
            self.market.index = dict(lastDate=TODAY, data=[dict(now_zgb="3.00")])
            self.assertEqual(self.submit_console(app)["status"], "updated")
            self.assertEqual(issue(), "")
            with app.store.db.read() as c:
                self.assertEqual(app.store.read(c, "api-job:" + SID), old)

    def test_repeated_verification_preserves_arrival_time_only_for_same_value_and_day(self):
        from unittest.mock import Mock
        from pmi.market_data.stock_lookup.exchange_capital import capital_acquired, read_total_shares
        inputs = Mock(plan={"stock_id": SID})
        inputs.fetch.return_value = json.dumps(dict(lastDate=TODAY, data=[dict(now_zgb="3")])).encode()
        start, later = "2026-12-01T09:00:00+00:00", "2026-12-01T09:30:00+00:00"
        inputs.save.return_value = [dict(object_id="first", retrieved_at=start)]
        initial = read_total_shares(inputs, TODAY)
        inputs.save.return_value = [dict(object_id="second", retrieved_at=later)]
        repeated = read_total_shares(inputs, TODAY, prior=initial)
        self.assertEqual(repeated["sources"][0]["retrieved_at"], later)
        self.assertEqual(capital_acquired(repeated), start)
        for mismatch in (dict(date=PREVIOUS), dict(stock_id="000009.SZ"), dict(shares=100)):
            changed = read_total_shares(inputs, TODAY, prior=dict(initial, **mismatch))
            self.assertEqual(capital_acquired(changed), later)

    def test_stale_until_request_cap_never_repeats_quote_or_publishes_wrong_day(self):
        with (self.console_case() as app, patch.object(SourceRequests, "CAPITAL_LIMIT", 4),
              patch.object(app.console.stop, "wait", return_value=False) as wait,
              patch("pmi.market_data.run_log.event") as events):
            item = self.submit_console(app)
            self.assertEqual(wait.call_args_list, [call(300), call(900), call(1800)])
            self.assertEqual(self.market.requests, ["data"] + ["stockKeyIndexGeneralization"] * 4)
            self.assertEqual(item["status"], "failed")
            self.assertEqual(item["dates"], [TODAY])
            with app.store.db.read() as c:
                self.assertEqual(app.store.read(c, "api-prices:" + SID)["through"], TODAY)
                self.assertIsNone(app.store.read(c, f"api-total-shares:{SID}:{TODAY}"))
            events = [e for e in events.call_args_list if e.args[0] in ("batch.start", "batch.end")]
            self.assertEqual([e.args[0] for e in events], ["batch.start", "batch.end"])
            self.assertEqual(events[0].kwargs["request"],events[1].kwargs["request"])
            self.assertEqual(events[1].kwargs["failed"], 1)
            self.assertEqual(events[1].kwargs["state"], "failed")

    def test_interrupt_during_publication_wait_returns_incomplete_and_keeps_prices(self):
        with self.console_case() as app, patch.object(app.console.stop, "wait", return_value=True) as wait:
            item = self.submit_console(app)
            wait.assert_called_once_with(300)
            self.assertEqual(self.market.requests, ["data", "stockKeyIndexGeneralization"])
            self.assertEqual(item["status"], "failed")
            self.assertEqual(item["dates"], [TODAY])
            with app.store.db.read() as c:
                self.assertIsNone(app.store.read(c, f"api-total-shares:{SID}:{TODAY}"))

    def test_wrong_identity_is_not_a_publication_delay(self):
        self.market.index["secCode"] = "001235"
        with self.console_case() as app, patch.object(app.console.stop, "wait", return_value=False) as wait:
            item = self.submit_console(app)
            wait.assert_not_called()
            self.assertEqual(self.market.requests, ["data", "stockKeyIndexGeneralization"])
            self.assertEqual(item["status"], "failed")

    def test_only_wait_for_todays_close_without_spilling_into_next_day(self):
        with patch("pmi.market_data.stock_lookup.exchange_capital.datetime") as clock:
            for hour, minute, expected in [(14,59,False), (15,0,True), (23,54,True), (23,55,False)]:
                clock.now.return_value = datetime(2026, 12, 1, hour, minute, tzinfo=SHANGHAI)
                self.assertEqual(may_recheck(TODAY, 300),expected)
                self.assertFalse(may_recheck(PREVIOUS))

    def test_reported_total_uses_its_own_date_units_and_precision(self):
        def parse(**changes):
            return shenzhen(json.dumps(dict(self.market.index, **changes)).encode(), CODE, PREVIOUS)
        self.assertEqual(parse(data=[dict(now_zgb="1,020.5678", now_sjzz="1")])["shares"], 102056780000)
        self.assertEqual(parse(data=[dict(now_zgb="0.00000001")])["shares"], 1)
        for changes in (dict(lastDate=TODAY), dict(code="400"), dict(secCode="001235"),
                        dict(data=[dict(now_zgb=2, secCode="001235")]), dict(data=[]),
                        dict(data=[dict(now_zgb="0")]), dict(data=[dict(now_ltgb="2.00")]),
                        dict(data=[dict(now_zgb="0.000000001")]), dict(data=[dict(now_zgb=2), dict(now_zgb=3)])):
            with self.subTest(changes=changes), self.assertRaises(StockError):
                parse(**changes)
