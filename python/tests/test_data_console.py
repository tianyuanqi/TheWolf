"""数据控制台的合成工作库、请求计数和隔离来源。"""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep
import unittest
from unittest.mock import patch
from uuid import uuid4

from pmi.market_data.etf_query.download import append_facts, read_facts
from pmi.market_data.etf_query.official import Batch, OfficialSources, fact
from pmi.market_data.etf_query.view import read_view
from pmi.market_data.stock_lookup import StockError, StockSource
from pmi.market_data.stock_lookup.mairui_quota import read_certificates, reserve
from pmi.market_data.stock_lookup.price_update import PriceUpdate
from pmi.market_data.stock_lookup.sources import SHANGHAI
from pmi.market_data.stock_lookup.structured_service import StructuredStockLookup
from pmi.market_data.storage import StorageError
from sqlite_fixture import initialize

TODAY = "2026-12-03"
NOW = datetime.fromisoformat(TODAY + "T18:00:00+08:00")
URL = "https://query.sse.com.cn/commonQuery.do?sqlId=fixture"
REPORT = "https://www.sse.com.cn/disclosure/fund/announcement/sample.pdf"
STOCKS = [f"60000{i}.SH" for i in range(1, 7)]
FUNDS = [f"51000{i}.SH" for i in range(1, 5)]
FUNDS_NAMES = ["岚川宽基ETF", "远川红利ETF", "临江科技ETF", "明浦制造ETF"]
STOCK_NAMES = ["云岚电芯", "海岫能源", "长风电池", "澄野储能", "星渡电芯", "栖川储能"]


def private(path, data):
    path.write_text(data)
    path.chmod(0o600)


def certificates(root, current="a1.licence"):
    settings = {"current": current, "certificates": [
        {"file": "a1.licence", "alias": "证书 A1", "account": "账号 A", "limit": 500},
        {"file": "a2.licence", "alias": "证书 A2", "account": "账号 A", "limit": 500},
        {"file": "b1.licence", "alias": "证书 B1", "account": "账号 B", "limit": 500},
    ]}
    for index, entry in enumerate(settings["certificates"]):
        private(root / entry["file"], f"synthetic-mairui-token-{index:02d}")
    private(root / "mairui-certificates.json", json.dumps(settings))


def populate(lookup):
    store = lookup.store
    lookups = dict(zip(STOCKS, STOCK_NAMES))
    stocks = [dict(id=sid, code=sid[:6], market="SH", name=name) for sid, name in lookups.items()]
    funds = [dict(id=sid, code=sid[:6], market="SH", name=name, listed_on="2026-12-01")
             for sid, name in zip(FUNDS, FUNDS_NAMES)]
    with store.transaction() as c:
        store.ensure_domain(c)
        store.write(c, "catalog", {"stocks": stocks})
        store.write(c, "etf-catalog", {"funds": funds})
        days = ["2026-11-27", "2026-11-30", "2026-12-01", "2026-12-02", TODAY]
        for sid in STOCKS[:5]:
            coverage = [on for on in days if sid != STOCKS[3] or on not in ("2026-11-30", TODAY)]
            store.write(c, "api-prices:" + sid, dict(data={"rows": [{"date": on} for on in coverage]},
                        acquired="2026-12-02T17:31:00+08:00"))
        for sid in FUNDS[:3]:
            for on in days[-3:]:
                from pmi.market_data.etf_query.daily import kline_url
                quote = dict(open=2,high=2,low=2,close=2,volume=100,amount=200,trade_currency="CNY")
                append_facts(c,sid,[fact("kline",on,on,kline_url(sid[:6]),quote)],TODAY)
                row = dict(nav="2.1")
                if sid != FUNDS[2] or on != TODAY:
                    row["shares"] = 1000
                append_facts(c, sid, [fact("daily", on, on, URL, row)], TODAY)
            store.write(c, "etf-saved:" + sid, "2026-12-02T17:35:00+08:00")
        append_facts(c, FUNDS[2], [
            fact("notice", "2026-09-30", "2026-10-28", REPORT, {"type": "定期报告", "title": "2026 年第三季度报告"}),
        ], TODAY)
        for name in ("income", "cashflow", "capital", "balance"):
            first = "2020-12-31" if name == "capital" else "2021-01-01"
            store.write(c, f"api-mairui:{STOCKS[2]}:{name}",
                        dict(requested=[first, TODAY], click=NOW.isoformat(), windows=["[]"], checked=TODAY))
        store.write(c, "api-job:" + STOCKS[2], dict(as_of=TODAY, first_click_at=NOW.isoformat(), materials=[
            dict(kind="finance", state="failed", coverage="partial", note="剩余两张表待核对"),
        ]))
        if lookup.source:
            certs, _ = read_certificates(lookup.source)
            for certificate, used in zip(certs, (476, 128, 500)):
                store.write(c, f"mairui-certificate:{certificate.key}:{TODAY}", used)


class DataConsoleTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(prefix="wolf-console-test-")
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        source = root / "source"
        source.mkdir()
        (root / "db").mkdir()
        certificates(source)
        self.lookup = StructuredStockLookup(initialize(root / "db"), StockSource(source))
        self.addCleanup(self.lookup.close)
        self.console = self.lookup.console
        self.moment = NOW
        self.console.clock = lambda: self.moment
        populate(self.lookup)

    def test_four_confirmed_examples_read_only(self):
        sid = FUNDS[-1]
        with self.lookup.store.transaction() as c:
            issue = dict(kind="price", code="request_failed", stage="request", source="交易所日行情",
                         first=TODAY, last=TODAY, reason="隔离来源超时")
            self.lookup.store.write(c, "etf-job:" + sid, dict(start=TODAY, result=dict(state="failed", saved=0, issues=[issue])))
        with (patch.object(StockSource, "read_url", side_effect=AssertionError("读取不能联网")),
              patch.object(self.lookup.store, "transaction", side_effect=AssertionError("读取不能写库"))):
            snap = self.console.snapshot()
            rows = {row["id"]: row for row in snap["assets"]}
            self.assertFalse(rows[sid]["cached"])
            self.assertEqual(rows[sid]["materials"]["price"]["count"], 0)
            self.assertIn("隔离来源超时", rows[sid]["materials"]["price"]["issue"])
            self.lookup.etf_downloads.clock = lambda: NOW
            page = read_view(self.lookup, sid, availability=True)
            self.assertEqual(page["job"]["result"]["issues"][0]["reason"], "隔离来源超时")
            gaps = rows[sid]["materials"]["price"]["gaps"]
            self.assertTrue(any(f"日行情待补 {len(gaps)} 日" in note for note in page["issues"]))
            self.assertEqual(rows[STOCKS[3]]["materials"]["price"]["gaps"], ["2026-11-30", TODAY])
            self.assertEqual(rows[FUNDS[2]]["materials"]["shares"]["gaps"], [TODAY])
            self.assertEqual(rows[FUNDS[2]]["materials"]["holdings"]["gaps"], ["2026-09-30"])
            self.assertEqual(sum(not row["cached"] for row in rows.values()), 2)
            plan = self.console.preview(None, ("price", "shares"))
            self.assertEqual((plan["assets"], plan["estimated"]), (8, 0))
            finances = self.console.preview(None, ("price", "shares", "finance"))
            self.assertEqual((finances["estimated"], finances["certificate"]["remaining"]), (26, 24))
            self.assertEqual([cert["remaining"] for cert in snap["certificates"]], [24, 372, 0])
            self.assertNotIn("synthetic-mairui-token", json.dumps(snap))
            self.assertEqual(snap["runs"], [])

    def test_http_boundary_rejects_invalid_admission_and_binds_read_only_preview(self):
        from http_test_support import ReadClient, disk

        client = ReadClient(self.lookup.store.db.root)
        self.addCleanup(client.app.state.updates.close)
        service = client.config.market_data.stock_lookup
        self.addCleanup(service.close)
        service.console.clock = self.console.clock
        before = disk(self.lookup.store.db.root)
        result = client.request("/api/data-console")
        self.assertEqual(result.status, 200)
        self.assertEqual(len(result.json()["assets"]), 10)
        preview = client.request("/api/data-console/preview?kinds=price,shares")
        self.assertEqual(preview.status, 200)
        self.assertEqual(preview.json()["assets"], 8)
        self.assertEqual(client.request("/api/data-console/preview?kinds=unknown").status, 422)
        self.assertEqual(client.request("/api/data-console/update", "POST", body=b"{}",
                                        headers={"content-type": "application/json"}).status, 422)
        self.assertEqual(disk(self.lookup.store.db.root), before)

    def test_each_attempt_is_counted_and_only_one_gets_the_last_slot(self):
        store = self.lookup.store
        _, certificate = read_certificates(self.lookup.source)
        key = f"mairui-certificate:{certificate.key}:{TODAY}"
        with store.transaction() as c:
            store.write(c, key, 499)

        def attempt():
            try:
                with store.transaction() as c:
                    reserve(store, c, certificate, TODAY)
            except StockError as error:
                self.assertEqual(error.code, "stock_budget")
                return 0
            return 1

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sum(pool.map(lambda _: attempt(), range(2))), 1)
        self.moment = datetime.fromisoformat("2026-12-04T00:00:00+08:00")
        self.assertEqual([row["used"] for row in self.console.snapshot()["certificates"]], [0, 0, 0])

    def _start(self, asset, kinds):
        plan = self.console.preview(asset, kinds)
        token = str(uuid4())
        self.console.start(token, dict(asset=asset, kinds=kinds, preview_id=plan["preview_id"]))
        return token

    def _wait(self, token):
        deadline = monotonic() + 8
        while monotonic() < deadline:
            if self.console.active is None:
                return next(run for run in self.console.snapshot()["runs"] if run["id"] == token)
            sleep(0.025)
        self.fail("隔离任务未退出")

    def test_stock_price_is_saved_when_same_day_capital_is_missing(self):
        sid = STOCKS[0]
        quote = {"data": {"rows": [{"date": TODAY, "close": "4"}]}, "through": TODAY}
        task = PriceUpdate(quote, None, (TODAY,), None, (TODAY,), 2)
        with (patch.object(self.lookup, "prepare_daily_price", return_value=task) as prices,
              patch.object(self.lookup, "prepare_daily_capital",
                           side_effect=StockError("fixture_missing", "深交所股本尚未公布")) as capital,
              patch("pmi.market_data.data_console.publish_prices",
                    side_effect=[StorageError("storage_writer_busy"), None]) as publish):
            item, = self._wait(self._start(sid, ["price"]))["items"]
        prices.assert_called_once()
        self.assertEqual(prices.call_args.kwargs["window"], (TODAY, TODAY))
        self.assertEqual([call.args[-1] for call in publish.call_args_list], [task, task])
        self.assertEqual(capital.call_args.args[-1]["date"], TODAY)
        self.assertEqual(item["status"], "failed")
        self.assertEqual(item["dates"], [TODAY])
        self.assertEqual(item["reused"], 2)
        self.assertIn("总股本待补", item["note"])

    def test_selected_etf_material_preserves_other_fields_and_recovers(self):
        calls = []

        class Provider:
            def collect(self, store, fund, job, rows, stop):
                calls.append(job["console_kinds"])
                yield Batch([fact("daily", TODAY, TODAY, URL, {"shares": 1200, "nav": "9"})], b"{}"), ""

        self.lookup.etf_downloads.provider = Provider()
        run = self._wait(self._start(FUNDS[2], ["shares"]))
        self.assertEqual(calls, [("shares",)])
        item, = run["items"]
        self.assertEqual((item["status"], item["used"], item["dates"]), ("updated", 0, [TODAY]))
        with self.lookup.store.db.read() as c:
            facts = read_facts(self.lookup.store, c, FUNDS[2])
        self.assertEqual([row["data"]["nav"] for row in facts if "nav" in row["data"]], ["2.1"] * 3)
        self.assertEqual(self._wait(self._start(FUNDS[2], ["shares"]))["items"][0]["status"], "current")

    def test_selected_portfolio_keeps_report_original_for_other_fields(self):
        from threading import Event
        from pmi.market_data.etf_query.official import QUARTERLY_VERSION
        sid, period, published = FUNDS[2], "2026-09-30", "2026-10-28"
        report = dict(url=REPORT, period=period, public=published, title="合成基金2026年第三季度报告", version=QUARTERLY_VERSION)
        rows = [fact("portfolio", period, published, REPORT, dict(positions=[], assets=[{"name":"股票","weight":"80"}])),
                fact("daily", period, published, REPORT, dict(nav="1.25"))]
        class Provider:
            def collect(self, *_):
                yield Batch(rows, b"%PDF-isolated", report), ""
        self.lookup.etf_downloads.provider = Provider()
        run = self._wait(self._start(sid, ["holdings"]))
        self.assertEqual(run["items"][0]["status"], "updated")
        store = self.lookup.store
        with store.db.read() as c:
            saved = store.read(c, "etf-documents:"+sid)[REPORT]
            old = read_facts(store, c, sid)
            fund = store.etf_catalog(c)[1][sid]
        self.assertEqual(saved["selection"], "holdings")
        self.assertFalse(any(r["date"] == period and r["kind"] == "daily" for r in old))
        job = dict(start="2026-09-01", end=TODAY, clicked=NOW.isoformat())
        with (patch("pmi.market_data.etf_query.official.daily.sync", return_value=()),
              patch("pmi.market_data.etf_query.official.extract_report", return_value=rows.copy()) as parser):
            full = OfficialSources()._collect(store, fund, job, old, Event(), lambda *_: self.fail("应先读本地原件"))
            batch, note = next(full)
            full.close()
            parser.assert_called_once_with(b"%PDF-isolated", sid, period, published, REPORT)
            self.assertFalse(note)
            self.assertEqual(batch[1]["data"]["nav"], "1.25")
            self.assertNotIn("selection", batch.document)

    def test_finance_pauses_and_retries_original_certificate(self):
        store = self.lookup.store
        certs, a1 = read_certificates(self.lookup.source)
        key = f"mairui-certificate:{a1.key}:{TODAY}"
        with store.transaction() as c:
            store.write(c, key, 499)
        plan = {"parts": {"finance": {}}, "issuer": "云岚电芯", "as_of": TODAY, "max_requests": 20}
        def finance(sid, token, args, market, *, change):
            _, issue = self.lookup._financial_tables(sid, args)
            change("finance", lambda c, job, part: part.update(note=issue))

        with (patch.object(self.lookup, "_plan", return_value=(plan, None)),
              patch.object(self.lookup, "_market"), patch.object(self.lookup, "update_finance", side_effect=finance),
              patch("pmi.market_data.stock_lookup.mairui_finance.build_opener") as factory):
            send = factory.return_value.open
            send.side_effect = lambda *_, **__: BytesIO(b"[]")
            token = self._start(STOCKS[0], ["finance"])
            run = self._wait(token)
            self.assertEqual((run["items"][0]["status"], run["used"], send.call_count), ("paused", 1, 1))
            self.assertFalse(run["retry"])
            certificates(self.lookup.source.root, "a2.licence")
            with self.assertRaises(StockError):
                self.console.start(str(uuid4()), {"retry": token})
            self.moment = datetime.fromisoformat("2026-12-04T00:01:00+08:00")
            retry = str(uuid4())
            self.console.start(retry, {"retry": token})
            done = self._wait(retry)
            self.assertEqual((done["certificate"]["alias"], done["used"], send.call_count), ("证书 A1", 5, 6))
            self.assertEqual([cert["used"] for cert in self.console.snapshot()["certificates"]], [5, 0, 0])
            self.assertFalse(next(run["retry"] for run in self.console.snapshot()["runs"] if run["id"] == token))

    def test_finance_rolled_back_table_is_still_pending_for_retry(self):
        from pmi.market_data.storage import StorageError
        store = self.lookup.store
        plan = dict(parts={"finance":{}}, as_of=TODAY, max_requests=20)
        def finance(sid, token, plan, market, *, change):
            with store.transaction() as c:
                plan["count_mairui"](c)
            with store.transaction() as c:
                plan["finish_table"](c,"income")
                raise StorageError("storage_writer_busy")
        with (patch.object(self.lookup,"_plan",return_value=(plan,None)), patch.object(self.lookup,"_market"),
              patch.object(self.lookup,"update_finance",side_effect=finance)):
            token = self._start(STOCKS[0],["finance"])
            item, = self._wait(token)["items"]
        self.assertEqual((item["status"],item["used"],item["dates"]),("failed",1,[]))
        with store.db.read() as c:
            saved = store.read(c,f"console-item:{token}:{STOCKS[0]}:finance")
            self.assertEqual(saved["completed_tables"],[])
            self.assertEqual(saved["issues"][-1]["code"],"save_failed")

    def test_changing_current_certificate_requires_new_preview(self):
        plan = self.console.preview(STOCKS[0], ["finance"])
        certificates(self.lookup.source.root, "a2.licence")
        with self.assertRaisesRegex(StockError, "预览或当前证书已变化"):
            self.console.start(str(uuid4()), dict(asset=STOCKS[0], kinds=["finance"], preview_id=plan["preview_id"]))
        self.assertFalse(self.console.snapshot()["runs"])

    def test_complete_etf_price_uses_existing_rows_without_requesting_other_sources(self):
        store = self.lookup.store
        sid = FUNDS[0]
        with store.db.read() as c:
            fund = store.etf_catalog(c)[1][sid]
            saved = read_facts(store, c, sid)
        job = dict(start="2026-12-01", end=TODAY, clicked=NOW.isoformat(), console_kinds=["price"], wanted_dates=set())
        def unexpected(*args):
            self.fail("已经覆盖的行情不需要请求，也不应请求未选资料")
        self.assertEqual(list(OfficialSources()._collect(store, fund, job, saved, self.console.stop, unexpected)), [])
