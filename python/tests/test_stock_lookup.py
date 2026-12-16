"""标的查询 D1 的隔离回归，使用合成名录、已披露期次和两份可打开的合成 PDF。"""

import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic, sleep
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4

from http_test_support import ReadClient, disk
from sqlite_fixture import initialize
from pmi.api import create_app
from pmi.market_data.index_history_calendar import period_calendar
from pmi.market_data.overview_policy import HISTORY_CALENDAR
from pmi.market_data.stock_lookup import StockError, StockLookup, StockSource
from pmi.market_data.stock_lookup.catalog import BOARDS
from pmi.market_data.stock_lookup.sources import SHANGHAI, price_start
from pmi.service_config import ServiceConfig

SID = "001234.SZ"
SECOND = "601232.SH"
DAY = date(2026, 11, 12)


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf8")


def exchange_pages(root, as_of=DAY, *, renamed=None, old_bj=None):
    rows = {
        "SH": {"主板": [("601232", "明河", "mh")], "科创板": [("688321", "河明科技", "hmkj")]},
        "SZ": {
            "主板": [("001234", renamed or "明河能源", "mhny")],
            "创业板": [("300040", "新明河工程", "xmhgc")],
        },
        "BJ": {"北交所": [("920234" if old_bj else "830234", "北地研究", "bdyj")]},
    }
    for market, board in rows.items():
        src, _, domain = BOARDS[market]
        boards = {}
        for name, stocks in board.items():
            entries = [
                {"code": c, "name": n, "pinyin": p, "security_type": "普通A股"} for c, n, p in stocks
            ]
            if name == "科创板":
                entries.append(
                    {"code": "689999", "name": "合成存托", "pinyin": None, "security_type": "存托凭证"}
                )
            boards[name] = {
                "total": len(entries),
                "page_count": 1,
                "pages": [{"number": 1, "rows": entries}],
            }
        value = {
            "source_id": src,
            "source_url": "https://www." + domain + "/synthetic-list",
            "as_of": str(as_of),
            "boards": boards,
        }
        if market == "BJ" and old_bj:
            value["code_changes"] = [
                {
                    "old": old_bj,
                    "new": "920234",
                    "source_url": "https://www.bse.cn/service/code_mapping.html",
                    "effective": str(as_of),
                }
            ]
        dump(root / ("catalog-" + market + ".json"), value)


def pdf(marker):
    bodies = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 320 240] /Resources << >> >>",
    ]
    raw = b"%PDF-1.4\n% isolated stock " + marker.encode() + b"\n"
    offsets = [0]
    for i, body in enumerate(bodies, 1):
        offsets.append(len(raw))
        raw += f"{i} 0 obj\n".encode() + body + b"\nendobj\n"
    start = len(raw)
    raw += b"xref\n0 4\n0000000000 65535 f \n" + b"".join(
        f"{n:010} 00000 n \n".encode() for n in offsets[1:]
    )
    return raw + f"trailer\n<< /Size 4 /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n".encode()


def material_files(root, sid=SID):
    folder = root / sid
    folder.mkdir()
    plan = {"stock_id": sid, "as_of": str(DAY), "max_requests": 0, "parts": {}}

    def material(kind, raw, **metadata):
        filename = kind + (".pdf" if kind in ("annual", "interim") else ".json")
        (folder / filename).write_bytes(raw)
        plan["parts"][kind] = {
            "file": filename,
            "source": "隔离测试资料",
            "sha256": sha256(raw).hexdigest(),
            "bytes": len(raw),
            **metadata,
        }

    cursor = price_start(DAY)
    dates = []
    while cursor <= DAY:
        end = min(cursor + timedelta(days=30), DAY)
        dates.extend(period_calendar(cursor, end, HISTORY_CALENDAR))
        cursor = end + timedelta(days=1)
    rows = [
        dict(date=d, open="12.10", high="12.20", low="12.00", close="12.15", volume="200", amount="2420")
        for d in dates
    ]
    data = dict(
        stock_id=sid,
        kind="prices",
        currency="CNY",
        volume_unit="股",
        amount_unit="元",
        price_type="合成测试原价",
        rows=rows,
    )
    material(
        "prices",
        json.dumps(data, ensure_ascii=False).encode(),
        dates=dates,
        coverage_start=str(price_start(DAY)),
        coverage_end=str(DAY),
    )
    periods = [(f"{year}-12-31", f"{year+1}-03-15", "annual") for year in range(2021, 2026)]
    periods += [
        ("2026-03-31", "2026-04-23", "q1"),
        ("2026-06-30", "2026-08-20", "interim"),
        ("2026-09-30", "2026-10-21", "q3"),
    ]
    reports = []
    for end, published, kind in periods:
        raw = pdf(sid + end)
        reports.append(
            dict(
                stock_id=sid,
                kind=kind,
                period_end=end,
                published_at=published,
                sha256=sha256(raw).hexdigest(),
                evidence="https://example.invalid/isolated/" + sid + "/" + end,
            )
        )
        if end in ("2025-12-31", "2026-06-30"):
            material(kind, raw, period_end=end, published_at=published)
    finance = [
        {
            "date": end,
            "published_at": published,
            "values": [{"label": "营业收入", "unit": "元", "value": "365.75"}],
        }
        for end, published, _ in periods
    ]
    material(
        "finance",
        json.dumps(dict(stock_id=sid, kind="finance", rows=finance), ensure_ascii=False).encode(),
        dates=[f["date"] for f in finance],
    )
    dump(folder / "disclosures.json", {"stock_id": sid, "as_of": str(DAY), "reports": reports})
    dump(folder / "plan.json", plan)
    return folder, plan


def settled(service, sid=SID):
    deadline = monotonic() + 12
    while monotonic() < deadline:
        result = service.details(sid)
        # 各项资料可能先于整单结束。等后台整理完明细，再核对最终缺项。
        if result["request_id"] and not result.get("job_active") and not any(
            p["state"] in ("checking", "downloading") for p in result["materials"]
        ):
            return result
        sleep(0.03)
    raise AssertionError("隔离任务未完成")


def states(detail):
    return {p["kind"]: p["state"] for p in detail["materials"]}


class StockTests(TestCase):
    def test_transient_disconnect_accounting_cancel_and_retry_after(self):
        from http.client import RemoteDisconnected
        from unittest.mock import Mock
        from urllib.error import HTTPError
        from pmi.market_data.stock_lookup.sources import SourceRequests, network_error
        stop=Mock()
        stop.is_set.return_value=False
        stop.wait.return_value=False
        sends=Mock(side_effect=[RemoteDisconnected() for _ in range(4)]+[b"ok"])
        reserve=Mock()
        policy=SourceRequests(stop)
        self.assertEqual(policy.run("test-disconnect",sends,reserve=reserve),b"ok")
        self.assertEqual((sends.call_count,reserve.call_count),(5,5))
        self.assertEqual([a.args[0] for a in stop.wait.call_args_list],[.5,1,2,4])
        stop.wait.return_value=True
        with self.assertRaises(InterruptedError):
            policy.run("test-cancel",Mock(side_effect=TimeoutError()))
        deny=Mock(side_effect=network_error(HTTPError("",403,"",{},None)))
        with self.assertRaises(StockError):
            policy.run("test-denied",deny)
        self.assertEqual(deny.call_count,1)
        with patch.dict(SourceRequests._cooldowns,{},clear=True):
            limited=Mock(side_effect=network_error(HTTPError("",429,"",{"Retry-After":"120"},None)))
            with self.assertRaises(StockError):
                policy.run("test-limit",limited)
            with self.assertRaises(StockError):
                SourceRequests().run("test-limit",limited)
            self.assertEqual(limited.call_count,1)
        with patch("pmi.market_data.stock_lookup.sources.time",return_value=100), patch.object(
                policy,"retry_deadline",side_effect=[102,120]):
            stop.wait.return_value=False
            unsent=Mock()
            with self.assertRaises(StockError) as blocked:
                policy.run("extended",unsent,reserve=unsent)
            self.assertEqual(blocked.exception.retry_after,20)
            unsent.assert_not_called()

    def setUp(self):
        # 这组固定原件覆盖 2021 至 2025 五个完整财年。
        self.enterContext(patch("pmi.market_data.history_config.HISTORY_YEARS", 5))
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        parent = Path(temp.name).resolve()
        root = parent / "store"
        root.mkdir()
        self.db = initialize(root, activity=False)
        self.inputs = parent / "sources"
        self.inputs.mkdir()
        exchange_pages(self.inputs)
        self.source = StockSource(self.inputs, "08:00")
        self.app = StockLookup(self.db, self.source)
        self.addCleanup(self.app.close)
        self.app.refresh_if_due(datetime.combine(DAY, datetime.min.time(), tzinfo=SHANGHAI).replace(hour=8))
        self.folder, self.plan = material_files(self.inputs)

    def test_stock_writes_wait_for_a_slow_reader_and_another_writer(self):
        store = self.app.store
        first_staged = Event()
        key = "test-saved-price-days"

        def save_day(on, staged=None):
            with store.transaction() as connection:
                days = store.read(connection, key) or []
                store.write(connection, key, [*days, on])
                if staged is not None:
                    staged.set()

        with ThreadPoolExecutor(2) as pool:
            with self.db.read() as reader:
                self.assertIsNone(store.read(reader, key))
                first = pool.submit(save_day, "2026-11-11", first_staged)
                self.assertTrue(first_staged.wait(5))
                second = pool.submit(save_day, "2026-11-12")
                # 读取持续六秒，跨过原先提交的五秒和另一个写者排队的三秒。
                with self.assertRaises(TimeoutError):
                    first.result(timeout=6)
                self.assertFalse(second.done())
            first.result(timeout=10)
            second.result(timeout=10)
        with self.db.read() as reader:
            self.assertEqual(store.read(reader, key), ["2026-11-11", "2026-11-12"])

    def test_search_ranking_legacy_read_only_and_favorites_replay(self):
        store = self.app.store
        initial = disk(self.db.root)
        self.assertEqual([s["id"] for s in store.search("明河", 0)["items"]], [SECOND, SID, "300040.SZ"])
        for q in ("  MHNy ", "hnY", "明河能", "0123", "234"):
            self.assertIn(SID, [s["id"] for s in store.search(q, 0)["items"]])
        self.assertEqual(store.search("", 0)["catalog_count"], 5)
        self.assertEqual(store.search("689999", 0)["total"], 0)
        self.assertEqual(self.app.favorites(), {"items": []})
        self.assertEqual(disk(self.db.root), initial)
        add, remove = str(uuid4()), str(uuid4())
        store.set_favorite(SID, True, add)
        store.set_favorite(SID, False, remove)
        self.assertEqual(store.set_favorite(SID, True, add)["items"], [])
        with self.assertRaises(StockError):
            store.set_favorite(SECOND, True, add)
        store.set_favorite(SECOND, True, str(uuid4()))
        store.set_favorite(SID, True, str(uuid4()))
        again = StockLookup(self.db)
        try:
            self.assertEqual([s["id"] for s in again.favorites()["items"]], [SID, SECOND])
            self.assertFalse(again.details(SID)["enabled"])
        finally:
            again.close()

    def test_search_ignores_spacing_in_stock_names(self):
        next_day = DAY + timedelta(days=1)
        display_name = "明 河\u3000能源"
        exchange_pages(self.inputs, next_day, renamed=display_name)
        self.app.store.refresh(self.source.catalog(next_day), next_day.isoformat())
        store = self.app.store

        for query in ("明河能源", "明河能", "河能", " 明\u3000河 能源 "):
            with self.subTest(query=query):
                items = store.search(query, 0)["items"]
                self.assertEqual([(row["id"], row["name"]) for row in items], [(SID, display_name)])

        for query in ("明河", "明 河"):
            with self.subTest(query=query):
                items = store.search(query, 0)["items"]
                self.assertEqual([row["id"] for row in items], [SECOND, SID, "300040.SZ"])

        for query in ("明能", "00 1234", "mh ny"):
            with self.subTest(query=query):
                self.assertEqual(store.search(query, 0)["total"], 0)

    def test_daily_atomic_catalog_and_bse_favorite_mapping(self):
        self.app.store.set_favorite("830234.BJ", True, str(uuid4()))
        first = self.app.store.search("", 0)
        next_day = DAY + timedelta(days=1)
        exchange_pages(self.inputs, next_day, renamed="明河新名", old_bj="830234")
        bad = self.inputs / "catalog-SH.json"
        data = json.loads(bad.read_text())
        data["boards"]["主板"]["page_count"] = 2
        dump(bad, data)
        at = datetime.combine(next_day, datetime.min.time(), tzinfo=SHANGHAI)
        self.app.refresh_if_due(at.replace(hour=7))
        with self.assertRaises(StockError):
            self.app.refresh_if_due(at.replace(hour=8))
        after = self.app.store.search("", 0)
        self.assertIn("沪市", after["issue"])
        self.assertEqual(after["updated_at"], first["updated_at"])
        next_day += timedelta(days=1)
        exchange_pages(self.inputs, next_day, renamed="明河新名", old_bj="830234")
        self.app.refresh_if_due(at.replace(day=next_day.day, hour=9))
        self.assertIsNone(self.app.store.search("", 0)["issue"])
        self.assertEqual(self.app.store.search("新名", 0)["total"], 1)
        self.assertEqual(self.app.favorites()["items"][0]["id"], "920234.BJ")
        self.app.store.set_favorite("830234.BJ", False, str(uuid4()))
        self.assertEqual(self.app.favorites()["items"], [])

    def test_valid_stock_partial_retry_and_offline_original(self):
        path = self.folder / "interim.pdf"
        original = path.read_bytes()
        path.unlink()
        token = str(uuid4())
        detail = self.app.details(SID)
        self.assertTrue(detail["enabled"])
        self.assertEqual(set(states(detail).values()), {"missing"})
        self.app.start(SID, token, detail["plan_id"])
        result = settled(self.app)
        self.assertEqual(
            states(result), {"prices": "ready", "finance": "ready", "annual": "ready", "interim": "failed"}
        )
        self.assertEqual(self.app.start(SID, token)["request_id"], token)
        retained = {p["kind"]: p["object_id"] for p in result["materials"] if p["state"] == "ready"}
        for k in retained:
            (self.folder / self.plan["parts"][k]["file"]).unlink()
        path.write_bytes(original)
        with patch.object(StockSource, "fetch", autospec=True, side_effect=StockSource.fetch) as fetch:
            self.app.start(SID, str(uuid4()))
            end = settled(self.app)
            self.assertEqual([args.args[2]["file"] for args in fetch.call_args_list], ["interim.pdf"])
        self.assertEqual(set(states(end).values()), {"ready"})
        for p in end["materials"]:
            if p["kind"] in retained:
                self.assertEqual(p["object_id"], retained[p["kind"]])
        self.assertEqual(self.app.favorites()["items"], [])
        original_id = end["materials"][-1]["object_id"]
        self.assertEqual(base64.b64decode(self.app.file(SID, "interim", original_id)["content"]), original)
        with self.assertRaises(StockError):
            self.app.file(SECOND, "interim", original_id)
        offline = StockLookup(self.db)
        try:
            self.assertEqual(states(offline.details(SID)), states(end))
        finally:
            offline.close()

    def test_independent_validation_and_repaired_plan(self):
        finance = self.plan["parts"]["finance"]
        finance["dates"] = finance["dates"][:5]
        self.plan["parts"]["interim"].update(
            sha256=self.plan["parts"]["annual"]["sha256"],
            file="annual.pdf",
            bytes=self.plan["parts"]["annual"]["bytes"],
        )
        dump(self.folder / "plan.json", self.plan)
        self.app.start(SID, str(uuid4()))
        bad = settled(self.app)
        self.assertEqual(
            states(bad), {"prices": "ready", "finance": "failed", "annual": "ready", "interim": "failed"}
        )
        self.assertIn("已披露", bad["materials"][1]["note"])
        self.assertIn("摘要", bad["materials"][3]["note"])

    def test_one_bad_disclosure_keeps_annual_and_prices(self):
        path = self.folder / "disclosures.json"
        index = json.loads(path.read_bytes())
        next(row for row in index["reports"] if row["kind"] == "interim")["period_end"] = "2026-07-01"
        dump(path, index)
        self.app.start(SID, str(uuid4()))
        bad = settled(self.app)
        self.assertEqual(
            states(bad), {"prices": "ready", "finance": "failed", "annual": "ready", "interim": "failed"}
        )
        self.assertIn("披露", bad["materials"][3]["note"])

    def test_double_click_concurrent_and_slow_source(self):
        entered, release = Event(), Event()
        reads = []
        real = StockSource.fetch

        def slow(source, sid, spec):
            reads.append(spec["file"])
            if spec["file"] == "annual.pdf":
                entered.set()
                release.wait(4)
            return real(source, sid, spec)

        with patch.object(StockSource, "fetch", slow):
            with ThreadPoolExecutor(2) as pool:
                jobs = list(pool.map(lambda _: self.app.start(SID, str(uuid4())), range(2)))
            self.assertEqual(jobs[0]["request_id"], jobs[1]["request_id"])
            self.assertTrue(entered.wait(4))
            try:
                with patch("pmi.market_data.stock_lookup.service.time", return_value=10**13):
                    duplicate = self.app.start(SID, str(uuid4()))
                    self.assertEqual(duplicate["request_id"], jobs[0]["request_id"])
                    self.assertNotEqual(states(self.app.details(SID))["annual"], "failed")
            finally:
                release.set()
            self.assertEqual(set(states(settled(self.app)).values()), {"ready"})
        self.assertEqual(reads.count("annual.pdf"), 1)

    def test_http_binding_download_plan_and_store_health(self):
        from pmi.market_data.stock_lookup.market_sources import Material
        markets = self.inputs / "markets"
        markets.mkdir(exist_ok=True)
        dump(markets / "manual.json", {"markets": ["SH", "SZ", "BJ"]})
        source = StockSource(self.inputs, hosts=("www.szse.cn", "disc.static.szse.cn", "query.sse.com.cn",
                                                "static.sse.com.cn", "yunhq.sse.com.cn", "www.bse.cn"))
        config = ServiceConfig(self.db.root, 18080, ("http://127.0.0.1:18081",), stock_source=source)
        client = ReadClient.__new__(ReadClient)
        client.app = create_app(config)
        service = config.market_data._stock_lookup
        self.addCleanup(service.close)
        client.headers = {
            "host": config.authority,
            "origin": config.allowed_origins[0],
            "x-wolf-client": "1",
            "x-wolf-expected-config": config.config_id,
            "x-wolf-expected-instance": client.app.state.boundary.instance,
        }
        route = "/api/stocks/" + SID
        self.assertEqual(client.request("/api/stocks/catalog?query=23").status, 200)
        quotes = "/api/stocks/quotes?ids=" + SID
        self.assertEqual(client.request(quotes + "&quick=1").json(), {"items": []})
        for invalid in ("", ",", "000001", "000001.SZ,000001", ",".join([SID]*21), SID+"%0A", SID+"&quick=2"):
            self.assertEqual(client.request("/api/stocks/quotes?ids=" + invalid).status, 422)
        detail = client.request(route + "/details").json()
        self.assertEqual(detail["requested_id"], SID)
        headers = {"content-type": "application/json", "x-wolf-request-id": str(uuid4())}
        self.assertEqual(
            client.request(
                route + "/download",
                "POST",
                headers=headers,
                body=json.dumps({"plan_id": "0" * 64}).encode(),
            ).status,
            409,
        )
        price = Material((self.folder / "prices.json").read_bytes(), self.plan["parts"]["prices"])
        monitor = SimpleNamespace(editions=[], history_issue=None, disclosures=lambda kind, material: ([], set()))
        inputs = SimpleNamespace(plan={"stock_id": SID}, fetch=lambda *_: b"{}")
        with patch.object(service, "_market", return_value=SimpleNamespace(remote=monitor, inputs=inputs, read=lambda kind: price)):
            resp = client.request(route + "/download", "POST", headers=headers,
                                  body=json.dumps({"plan_id": detail["plan_id"]}).encode())
            self.assertEqual(resp.status, 202, resp.body)
            result = settled(service)
            self.assertEqual(states(result)["prices"], "ready")
            self.assertEqual(states(result)["capital"], "failed")
            self.assertEqual(states(result)["finance"], "failed")
            self.assertFalse(result["page_complete"])
        self.assertEqual(
            client.request(
                route + "/favorite",
                "POST",
                headers={**headers, "x-wolf-request-id": str(uuid4())},
                body=b'{"selected":true}',
            ).status,
            200,
        )
        # 合成测试原价不能冒充已核验的不复权价格。
        self.assertEqual(client.request(quotes).json(), {"items": []})
        with service.store.transaction() as c:
            service.store.write(c, "api-prices:" + SID, {
                "data": dict(json.loads((self.folder / "prices.json").read_bytes()), price_type="不复权"), "version": "0"*64})
        row = client.request(route + "/research").json()["prices"]["daily"][-1]
        self.assertEqual(client.request(quotes).json(), {"items": [
            dict(id=SID, date=row["end"], close=row["close"], change_pct=row["change_pct"])]})
        config.market_data._maintenance.failure = "storage_quarantined"
        self.assertEqual(client.request(quotes).status, 409)
        self.assertEqual(client.request(route + "/details").status, 409)
        obj = detail["materials"][0]["object_id"] or "0" * 64
        self.assertEqual(client.request(route + "/materials/prices/" + obj).status, 409)
