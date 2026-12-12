"""数据控制台的合成工作库、请求计数和隔离来源。"""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timedelta
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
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

    def test_slow_projections_release_readers_and_keep_the_original_version(self):
        """慢计算期间另一个线程必须能提交，不能把新资料拼进先开始的查询。"""
        from pmi.market_data import data_console_inventory as inventory
        from pmi.market_data.etf_query import fact_integrity
        store = self.lookup.store
        sid = FUNDS[2]
        self.lookup.etf_downloads.clock = lambda: NOW

        def detail():
            return read_view(self.lookup, sid, availability=True)

        def asset(result):
            return next(row for row in result["assets"] if row["id"] == sid)

        for query, module, name, day in ((detail, fact_integrity, "validate", "2026-11-30"),
                                         (self.console.snapshot, inventory, "stock_materials", "2026-11-27"),
                                         (self.console.snapshot, inventory, "etf_coverage_materials", "2026-11-26")):
            with self.subTest(name=name), ThreadPoolExecutor(2) as pool:
                original = getattr(module, name)
                reading, resume = Event(), Event()
                before = query()

                def pause(*args, **kwargs):
                    if not reading.is_set():
                        reading.set()
                        self.assertTrue(resume.wait(8))
                    return original(*args, **kwargs)

                def save(c):
                    # 版本改变时连同订单和额度一起提交。
                    count = store.read(c, "mairui-used:" + TODAY) or 0
                    store.write(c, "mairui-used:" + TODAY, count + 1)
                    store.write(c, "etf-job:" + sid, dict(note=f"已更新 {count+1}", start=TODAY))
                    return append_facts(c, sid, [fact("daily", day, TODAY, URL,
                                        {"nav": str(4 + count)})], TODAY)

                with patch.object(module, name, side_effect=pause):
                    pending = pool.submit(query)
                    try:
                        self.assertTrue(reading.wait(3))
                        writing = pool.submit(store.save_response, save)
                        self.assertEqual(writing.result(timeout=1.5), 1)
                    finally:
                        resume.set()
                    self.assertEqual(pending.result(timeout=3), before)
                after = query()
                if query is detail:
                    self.assertNotEqual(after["job"], before["job"])
                else:
                    self.assertEqual(after["legacy_used"], before["legacy_used"] + 1)
                    self.assertEqual(asset(after)["materials"]["nav"]["count"],
                                     asset(before)["materials"]["nav"]["count"] + 1)

    def test_planning_rechecks_concurrent_fills_without_occupying_the_writer(self):
        from pmi.market_data import data_console_inventory as inventory
        store, sid = self.lookup.store, FUNDS[2]
        plan = self.console.preview(sid, ["shares"])
        intent = dict(asset=sid, kinds=["shares"], preview_id=plan["preview_id"])
        token = str(uuid4())
        reading, resume = Event(), Event()
        original = inventory.etf_coverage_materials

        def pause(*args, **kwargs):
            if not reading.is_set():
                reading.set()
                self.assertTrue(resume.wait(8))
            return original(*args, **kwargs)

        def fill(c):
            return append_facts(c, sid, [fact("daily", TODAY, TODAY, URL, {"shares": 1500})], TODAY)

        with (ThreadPoolExecutor(2) as pool, patch.object(inventory, "etf_coverage_materials", side_effect=pause),
              patch.object(self.console.pool, "submit", side_effect=AssertionError("旧预览不能发单"))):
            posting = pool.submit(self.console.start, token, intent)
            try:
                self.assertTrue(reading.wait(3))
                self.assertEqual(pool.submit(store.save_response, fill).result(timeout=1.5), 1)
            finally:
                resume.set()
            with self.assertRaisesRegex(StockError, "预览"):
                posting.result(timeout=4)
        with store.db.read() as c:
            self.assertIsNone(store.read(c, "console-run:" + token))

    def test_stock_transaction_during_preview_version_check(self):
        """预览已固定读快照，普通股票写入准备提交时，仍须能从观察连接复核版本。"""
        sid, store = STOCKS[2], self.lookup.store
        before = self.console.preview(sid, ["finance"])
        self.assertEqual(before["estimated"], 2)
        watch = store.db.watch_changes
        checking, staged = Event(), Event()

        @contextmanager
        def overlap():
            with watch() as unchanged:
                def check():
                    checking.set()
                    self.assertTrue(staged.wait(3))
                    # 留出进入提交阶段的时间，此时预览的读事务仍未释放。
                    sleep(.1)
                    return unchanged()
                yield check

        def update():
            self.assertTrue(checking.wait(3))
            with store.transaction() as c:
                store.write(c, f"api-mairui:{sid}:income", {})
                staged.set()

        with ThreadPoolExecutor(2) as pool, patch.object(store.db, "watch_changes", side_effect=overlap):
            saving = pool.submit(update)
            preview = pool.submit(self.console.preview, sid, ["finance"])
            self.assertEqual(preview.result(timeout=3), before)
            saving.result(timeout=3)
        after = self.console.preview(sid, ["finance"])
        self.assertEqual(after["estimated"], 3)
        token = str(uuid4())
        with self.assertRaisesRegex(StockError, "预览"):
            self.console.start(token, dict(asset=sid, kinds=["finance"], preview_id=before["preview_id"]))
        self.assertEqual(self.console.snapshot()["runs"], [])

    def test_continuous_commits_release_planning_without_sending(self):
        sid, store = FUNDS[2], self.lookup.store
        preview = self.console.preview(sid, ["shares"])
        intent = dict(asset=sid, kinds=["shares"], preview_id=preview["preview_id"])
        token = str(uuid4())
        original = self.console._assets
        writes = []

        def concurrent_update(inputs, now, latest):
            rows = original(inputs, now, latest)
            writes.append(len(writes) + 1)
            store.save_response(lambda c: store.write(c, "mairui-used:" + TODAY, writes[-1]))
            return rows

        with (patch.object(self.console, "_assets", side_effect=concurrent_update),
              patch.object(self.console.pool, "submit", side_effect=AssertionError("不能发送"))):
            with self.assertRaisesRegex(StockError, "持续更新"):
                self.console.start(token, intent)
        self.assertEqual(writes, [1, 2])
        after = self.console.snapshot()
        self.assertEqual(after["legacy_used"], 2)
        self.assertEqual(after["runs"], [])
        self.assertEqual(self.console.preview(sid, ["shares"])["preview_id"], preview["preview_id"])

    def test_cross_year_keeps_facts_limits_only_dependent_actions(self):
        from pmi.market_data.stock_lookup.peer_quotes import latest_closed
        from pmi.market_data.activity.three_market import bse_dates
        from pmi.market_data.activity.model import ActivityError
        for market in ("BJ", "SH"):
            for hour, expected in ((14,30),(15,31),(18,31)):
                with self.subTest(market=market, hour=hour):
                    self.assertEqual(latest_closed(market, NOW.replace(day=31,hour=hour)), f"2026-12-{expected}")
        self.assertEqual(bse_dates("2026-12-31", "2026-12-31"), [])
        with self.assertRaises(ActivityError):
            bse_dates("2026-12-31", "2026-12-30")
        def cached():
            return {r["id"]: (r["saved_at"], r["materials"]["price"]["last"])
                    for r in self.console.snapshot()["assets"] if r["cached"]}
        previous = cached()
        self.assertEqual(len(previous), 8)
        for on in (1, 4):
            self.moment = NOW.replace(year=2027, month=1, day=on)
            self.assertEqual(cached(), previous)
            self.assertEqual(self.console.preview(None, ["price","shares"])["items"], 0)
            self.assertEqual(self.console.preview(None, ["finance"])["assets"], 5)
            for r in self.console.snapshot()["assets"]:
                if r["cached"]:
                    self.assertIn("日历待核", r["materials"]["price"]["issue"])

    def test_preview_replay_and_changed_tables(self):
        sid = STOCKS[2]
        previous = self.console.preview(sid, ["finance"])
        self.assertEqual(previous["estimated"], 2)
        store = self.lookup.store
        with store.transaction() as c:
            store.write(c, f"api-mairui:{sid}:income", {})
        with self.assertRaisesRegex(StockError, "预览"):
            self.console.start(str(uuid4()), dict(asset=sid, kinds=["finance"], preview_id=previous["preview_id"]))
        current = self.console.preview(sid, ["finance"])
        self.assertEqual(current["estimated"], 3)
        intent = dict(asset=sid, kinds=["finance"], preview_id=current["preview_id"])
        with patch.object(self.console, "_update_stock", side_effect=StockError("offline","模拟断线")) as send:
            token = str(uuid4())
            self.console.start(token, intent)
            self._wait(token)
            self.moment = NOW.replace(day=4)
            self.assertEqual(self.console.start(token, intent), {"id": token})
            send.assert_called_once()
            self.assertEqual(len(self.console.snapshot()["runs"]), 1)
            with self.assertRaisesRegex(StockError, "预览"):
                self.console.start(str(uuid4()), intent)

    def test_resolve_failed_writes_without_repeating_work(self):
        for nth, done in ((1, 0), (6, 3), (10, 5)):
            calls = []
            save = self.console._save_item
            writes = 0
            def inject(item):
                nonlocal writes
                writes += 1
                if writes == nth:
                    raise StorageError("storage_writer_busy")
                save(item)
            def update(item, certificate, now):
                calls.append(item["asset"])
                item.update(status="current", note="已核对")
            with (self.subTest(nth=nth), patch.object(self.console, "_save_item", side_effect=inject),
                  patch.object(self.console, "_update_stock", side_effect=update)):
                run = self._wait(self._start(None, ["finance"]))
                self.assertEqual(len(calls), done)
                for i, item in enumerate(run["items"]):
                    if i < done:
                        self.assertEqual(item["status"], "current")
                    else:
                        self.assertIn("未发送", item["note"])
            self.moment += timedelta(seconds=1)

    def test_fund_binding_acquisition_and_legacy_evidence(self):
        from pmi.market_data.etf_query.fact_integrity import check_query, fingerprint
        store, sid = self.lookup.store, FUNDS[0]
        with store.transaction() as c:
            append_facts(c, sid, [fact("daily", TODAY, TODAY, URL, {"nav":"1.8"})], TODAY,
                         fetched_at=NOW.isoformat())
            counts = check_query(c)
            self.assertEqual(counts["etf_query_verified"], 1)
            self.assertGreater(counts["etf_query_limited_evidence"], 0)
            n = c.execute("SELECT max(ordinal) FROM etf_query_fact").fetchone()[0]
            for sql in ("UPDATE etf_query_fact SET fund='510999.SH' WHERE ordinal=?",
                        "DELETE FROM etf_query_acquisition WHERE ordinal=?"):
                c.execute("SAVEPOINT damage")
                c.execute(sql, (n,))
                with self.assertRaisesRegex(StorageError, "etf_query"):
                    check_query(c)
                c.execute("ROLLBACK TO damage")
                c.execute("RELEASE damage")
            row = c.execute("SELECT kind,as_of,public_day,source,payload FROM etf_query_fact WHERE ordinal=1").fetchone()
            c.execute("UPDATE etf_query_fact SET fingerprint=? WHERE ordinal=1", (fingerprint(*row, None),))
            self.assertEqual(check_query(c), counts)

    def test_date_only_acquisition_is_limited_and_wall_time_needs_offset(self):
        from pmi.market_data.etf_query.fact_integrity import check_query
        store, sid = self.lookup.store, FUNDS[0]
        with store.transaction() as c:
            old = check_query(c)
            row = fact("daily", TODAY, TODAY, URL, {"nav":"3.5"})
            append_facts(c, sid, [row], TODAY, fetched_at=TODAY)
            self.assertEqual(check_query(c)["etf_query_limited_evidence"], old["etf_query_limited_evidence"]+1)
            with self.assertRaises(ValueError):
                append_facts(c, sid, [row], TODAY, fetched_at=TODAY+"T17:01:30")

    def test_legacy_chain_survives_v2_backfill_correction_and_replay(self):
        from hashlib import sha256
        from pmi.market_data.etf_query.fact_integrity import check_query
        from pmi.market_data.storage.originals import Originals

        sid, store = FUNDS[3], self.lookup.store
        first, second = "2026-12-01", "2026-12-02"
        with store.transaction() as c:
            baseline = check_query(c)
            old = Originals(store.db).put(b"old receipt")
            new = Originals(store.db).put(b"new receipt")
            # 按旧写入端独立构造两版，避免用待测的新版指纹函数生成预期结果。
            ancestor = None
            for public, value in ((first, "2.0"), (second, "2.1")):
                payload = json.dumps({"nav": value}, separators=(",", ":"))
                parts = ["daily", first, public, URL, payload, ancestor]
                ancestor = sha256(json.dumps(parts, ensure_ascii=False).encode()).hexdigest()
                c.execute("""INSERT INTO etf_query_fact
                    (fund,kind,as_of,public_day,source,payload,fingerprint,original_id) VALUES(?,?,?,?,?,?,?,?)""",
                          (sid, *parts[:-1], ancestor, old))
            self.assertEqual(check_query(c)["etf_query_limited_evidence"],
                             baseline["etf_query_limited_evidence"] + 2)
            # 补早期字段时只能接第一版，此后更正应接披露日更晚的第二版。
            rows = [fact("daily", first, first, URL, {"shares": 400}),
                    fact("daily", first, TODAY, URL, {"nav": "2.2", "shares": 400})]
            for expected in (2, 0):
                self.assertEqual(append_facts(c, sid, rows, TODAY, new, fetched_at=NOW.isoformat()), expected)
            self.assertEqual(check_query(c), dict(etf_query_verified=baseline["etf_query_verified"] + 2,
                etf_query_limited_evidence=baseline["etf_query_limited_evidence"] + 2))
            n = c.execute("SELECT max(ordinal) FROM etf_query_fact WHERE fund=?", (sid,)).fetchone()[0]
        for cutoff, value in ((first, 2), (second, 2.1), (TODAY, 2.2)):
            row = read_view(self.lookup, sid, as_of=cutoff)["rows"][0]
            self.assertEqual((row["nav"], row["shares"]), (value, 400))
        normal = read_view(self.lookup, FUNDS[0], as_of=TODAY)
        with store.transaction() as c:
            for table, field, value in (("fact", "original_id", old), ("fact", "public_day", second),
                                        ("acquisition", "fetched_at", TODAY+"T18:01:00+08:00")):
                with self.subTest(field=field):
                    c.execute("SAVEPOINT changed")
                    c.execute(f"UPDATE etf_query_{table} SET {field}=? WHERE ordinal=?", (value, n))
                    with self.assertRaisesRegex(StorageError, "storage_etf_query_version_conflict"):
                        check_query(c)
                    with self.assertRaisesRegex(StorageError, "storage_etf_query_version_conflict"):
                        read_view(self.lookup, sid, as_of=TODAY)
                    self.assertEqual(read_view(self.lookup, FUNDS[0], as_of=TODAY), normal)
                    c.execute("ROLLBACK TO changed")
                    c.execute("RELEASE changed")

    def test_fund_full_and_read_detect_changed_evidence(self):
        from pmi.market_data.storage.validation import check_all
        from pmi.market_data.storage.integrity import Integrity
        store, sid = self.lookup.store, FUNDS[0]
        with store.transaction() as c:
            append_facts(c, sid, [fact("daily", TODAY, TODAY, URL, {"nav": "2.3"})], TODAY,
                         fetched_at=NOW.isoformat())
        def replay(c):
            return check_all(store.db, c)
        check = Integrity(store.db)
        check.run("full", semantic_check=replay)
        with store.transaction() as c:
            self.assertEqual(read_facts(store, c, sid)[-1]["data"]["nav"], "2.3")
            c.execute("UPDATE etf_query_fact SET payload=? WHERE ordinal=(SELECT max(ordinal) FROM etf_query_fact)",
                      ('{"nav":"9.9"}',))
        with store.db.read() as c, self.assertRaisesRegex(StorageError, "etf_query"):
            read_facts(store, c, sid)
        with store.db.read() as c:
            self.assertEqual(check_all(store.db, c, include_query=False), {})
        damaged = next(r for r in self.console.snapshot()["assets"] if r["id"] == sid)
        self.assertTrue(damaged["cached"])
        self.assertIn("完整性", damaged["materials"]["nav"]["issue"])
        self.assertEqual(self.console.preview(sid, ["nav", "price", "holdings"])["items"], 0)
        self.assertEqual(self.console.preview(None, ["nav"])["items"], 2)
        with self.assertRaisesRegex(StorageError, "etf_query"):
            check.run("full", semantic_check=replay)

    def test_uncertain_commit_stops_further_sends_and_is_not_retried(self):
        from pmi.market_data.storage.database import CommitUncertain
        with patch.object(self.console, "_update_stock", side_effect=CommitUncertain("test")) as update:
            run = self._wait(self._start(None, ["finance"]))
        self.assertEqual(update.call_count, 1)
        self.assertIn("待核", run["items"][0]["note"])
        self.assertTrue(all("未发送" in i["note"] for i in run["items"][1:]))
        with patch.object(self.console, "_update_stock", side_effect=lambda i, *_: i.update(status="current")) as retry:
            token = str(uuid4())
            self.console.start(token, {"retry":run["id"]})
            self._wait(token)
        self.assertEqual(retry.call_count, 4)

    def test_manual_capital_gap_and_same_day_repair(self):
        from pmi.market_data.stock_lookup.exchange_capital import METHOD
        sid, store = STOCKS[0], self.lookup.store
        with store.transaction() as c:
            store.write(c, "api-job:"+sid, dict(price_day=TODAY, materials=[
                dict(kind="capital", state="failed", note="股本来源未返回", source="所属交易所总股数")]))
        def issue():
            return next(a for a in self.console.snapshot()["assets"] if a["id"] == sid)["materials"]["price"]["issue"]
        self.assertIn(TODAY, issue())
        for on in ("2026-12-02", TODAY):
            with store.transaction() as c:
                store.write(c, f"api-total-shares:{sid}:{on}", dict(stock_id=sid,method=METHOD,date=on,
                              shares=105,proof="合成股本",sources=[{"object_id":"local"}]))
            self.assertEqual("股本" in issue(), on != TODAY)

    def test_scope_notes_profile_and_storage_size(self):
        from http_test_support import ReadClient
        from pmi.market_data.data_console_inventory import storage_bytes
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "child").mkdir()
            file = root / "child" / "x"
            file.write_bytes(b"12345")
            (root / "link").symlink_to(file)
            (root / "hard").hardlink_to(file)
            self.assertEqual(storage_bytes([root, root / "child"]), 5)
        client = ReadClient(self.lookup.store.db.root)
        self.addCleanup(client.app.state.updates.close)
        self.addCleanup(client.config.market_data.stock_lookup.close)
        client.config.market_data._stock_lookup.console.clock = self.console.clock
        route = "/api/data-console/preview?kinds=finance,nav"
        self.assertNotIn("scope_notes", client.request(route).json())
        new = client.request(route, headers={"accept":"application/json;profile=console-scope-v1"}).json()
        self.assertEqual(len(new["scope_notes"]), 8)

    def test_submission_failure_has_receipt_and_releases_lock(self):
        with patch.object(self.console.pool, "submit", side_effect=RuntimeError("模拟调度异常")):
            run = self._wait(self._start(STOCKS[0], ["price"]))
        self.assertIn("未发送", run["items"][0]["note"])
        self.assertTrue(run["retry"])

    def test_correction_only_reopens_affected_table(self):
        sid, store = STOCKS[2], self.lookup.store
        with store.transaction() as c:
            notice = dict(period_end="2024-12-31", published_at=TODAY, evidence=REPORT,
                          stock_id=sid, title="年度报告更正（利润表）", kind="annual")
            store.write(c, "api-links:"+sid, [notice])
        self.assertEqual(self.console.preview(sid, ["finance"])["estimated"], 3)
        plan = dict(as_of=TODAY, first_click_at=NOW.isoformat(), refresh_sources=True,
                    completed_tables=["income","capital","balance","cashflow"])
        with store.db.read() as c:
            _, _, pending = self.lookup.financial_plan(c, sid, plan)
            self.assertEqual({k for k,_ in pending}, {"income","dividends","pershareindex"})
        _, cert = read_certificates(self.lookup.source)
        plan["certificate"] = cert
        with patch("pmi.market_data.stock_lookup.mairui_finance.MairuiClient.fetch", return_value=b"[]") as fetch:
            self.lookup._financial_tables(sid, plan)
            self.assertEqual(next(call.args[2] for call in fetch.call_args_list if call.args[1]=="income"), "2024-12-31")
        with store.db.read() as c:
            _, _, pending = self.lookup.financial_plan(c, sid, plan)
            self.assertNotIn("income", {k for k,_ in pending})

    def test_stale_members_never_enter_queue_or_spend(self):
        store = self.lookup.store
        plans = {kind: self.console.preview(None, [kind]) for kind in ("finance", "nav", "holdings")}
        self.assertEqual((plans["finance"]["assets"], plans["finance"]["estimated"]), (5, 26))
        with store.transaction() as c:
            store.write(c, "api-prices:"+STOCKS[-1], dict(data=dict(rows=[dict(date=TODAY)])))
            append_facts(c, FUNDS[-1], [fact("daily", TODAY, TODAY, URL, {"nav": "1"})], TODAY)
        with patch.object(self.console.pool, "submit") as submit:
            for kind, plan in plans.items():
                with self.subTest(kind=kind), self.assertRaisesRegex(StockError, "预览"):
                    self.console.start(str(uuid4()), dict(asset=None, kinds=[kind], preview_id=plan["preview_id"]))
            submit.assert_not_called()
        self.assertEqual(self.console.snapshot()["runs"], [])
        self.assertEqual(self.console.preview(None, ["finance"])["estimated"], 32)
        self.assertEqual(self.console.preview(None, ["nav"])["assets"], 4)
        self.assertEqual(self.console.snapshot()["certificates"][0]["remaining"], 24)

    def test_release_after_first_click_is_not_accepted_while_resuming(self):
        from test_stock_finance_local import filing, source
        sid, period = STOCKS[0], "2026-09-30"
        plan = dict(parts={"finance": {}}, issuer="合成公司", as_of=TODAY, max_requests=20)
        links = [dict(filing(period, TODAY, "19:00:00"), stock_id=sid)]
        tables = {"income": json.dumps([source(period, TODAY, 100)])}
        with (patch.object(self.lookup, "_plan", return_value=(plan,None)),
              patch.object(self.lookup, "_market") as market,
              patch.object(self.lookup, "_financial_tables", return_value=(tables,None))):
            market.return_value.remote.disclosures.return_value = (links, None)
            market.return_value.remote.editions = links
            market.return_value.remote.history_issue = None
            item, = self._wait(self._start(sid, ["finance"]))["items"]
            self.assertEqual(item["dates"], [])
            with self.lookup.store.db.read() as c:
                self.assertFalse(self.lookup.store.read(c, "api-finance:" + sid))
            self.moment = NOW.replace(hour=20)
            item, = self._wait(self._start(sid, ["finance"]))["items"]
            self.assertEqual(item["dates"], [period])

    def test_console_published_valuation_and_disclosure_time(self):
        from decimal import Decimal
        from test_stock_finance_local import filing, source
        from pmi.market_data.stock_lookup.exchange_capital import METHOD
        sid, store = STOCKS[0], self.lookup.store
        close, last = "2026-10-28", "2026-09-30"
        self.moment = datetime.fromisoformat(close + "T19:00:00+08:00")
        for local in (False, True):
            old = "2026-10-27" if local else last
            public = close if local else "2026-10-26"
            rows = [("2025-06-30","2025-08-20",30), ("2025-09-30","2025-10-20",70),
                    ("2025-12-31","2026-03-20",100), ("2026-06-30","2026-08-20",50 if local else 40),
                    (last, public, 80 if local else 100)]
            links = [dict(filing(p,d), stock_id=sid) for p,d,_ in rows]
            links[-1].pop("published_time")
            bars = [dict(date=d, open="11", high="11", low="11", close="11", volume="100", amount="1100")
                    for d in ("2026-10-26", "2026-10-27", close)]
            with store.transaction() as c:
                store.write(c,"api-job:"+sid,dict(as_of=old, materials=[]))
                store.write(c,"api-prices:"+sid,dict(data=dict(rows=bars,price_type="不复权")))
                for bar in bars:
                    store.write(c,"api-total-shares:"+sid+":"+bar["date"],dict(method=METHOD,stock_id=sid,
                                date=bar["date"],shares=105,proof="合成股本",sources=[{"object_id":"local"}]))
            tables = {"income":json.dumps([dict(source(*r), yysr=r[2]*2) for r in rows]),
                      "balance":json.dumps([dict(jzrq=p,plrq=d,gsmgdqsyhj=330 if p==last else 231) for p,d,_ in rows])}
            plan = dict(parts={"finance":{}},issuer="合成公司",as_of=close,max_requests=20)
            with (patch.object(self.lookup, "_plan", return_value=(plan,None)),
                  patch.object(self.lookup, "_market") as market,
                  patch.object(self.lookup, "_financial_tables", return_value=(tables,None))):
                market.return_value.remote.disclosures.return_value = (links, None)
                market.return_value.remote.editions = links
                market.return_value.remote.history_issue = None
                item, = self._wait(self._start(sid, ["finance"]))["items"]
                self.assertEqual(item["status"], "updated", item)
            page = self.lookup.research(sid)
            part = next(r for r in self.console.snapshot()["assets"] if r["id"] == sid)["materials"]["finance"]
            self.assertEqual(part["gaps"], [g["period"] for g in page["finance_gaps"]])
            self.assertIn("单季字段", part["issue"])
            profit = 110 if local else 130
            self.assertEqual(page["finance"][-1]["ttm_parent"], str(profit))
            for card, base in zip(page["valuation"]["items"], (profit, 330, profit*2)):
                self.assertEqual((card["published"], card["base"]), (public, str(base)))
                self.assertTrue(card["period"].endswith(last))
                self.assertEqual(Decimal(card["value"]), Decimal(1155)/base)
            self.assertIn("估算", page["valuation"]["items"][1]["proof"])
            with store.db.read() as c:
                self.assertEqual(store.read(c,"api-job:"+sid)["as_of"], old)
            for cutoff in (public, "2026-10-27" if local else public):
                previous = self.lookup.research(sid, as_of=cutoff)
                self.assertEqual(previous["valuation"]["items"][0]["base"], "120" if local else "110")
                self.assertEqual(previous["finance"][-1]["period"], "2026-06-30")
            if not local:
                # 两组样本的披露日期和数值不同，另起独立标的。
                sid = STOCKS[1]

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
        service = client.config.market_data._stock_lookup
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
        def price():
            return next(r for r in self.console.snapshot()["assets"] if r["id"] == sid)["materials"]["price"]
        self.assertIn(TODAY + " 总股本待补", price()["issue"])
        with self.lookup.store.transaction() as c:
            self.lookup.store.write(c, "api-finance-observations:"+sid, {"other":[{"observed":NOW.isoformat()}]})
        self.assertIn("总股本待补", price()["issue"])
        from pmi.market_data.stock_lookup.exchange_capital import METHOD
        with self.lookup.store.transaction() as c:
            self.lookup.store.write(c, f"api-total-shares:{sid}:{TODAY}", dict(stock_id=sid,method=METHOD,date=TODAY,
                                    shares=105,proof="合成股本",sources=[{"object_id":"local"}]))
        self.assertNotIn("总股本待补", price()["issue"])
        self.assertFalse(self.console.snapshot()["runs"][0]["retry"])

    def test_whole_fund_response_respects_dates_and_public_cutoff(self):
        class Provider:
            def collect(self, store, fund, job, rows, stop):
                pairs = [("2000-01-03", TODAY), (TODAY, "2026-12-04"), (TODAY, TODAY)]
                yield Batch([fact("daily", d, published, URL, {"nav": str(i+3)})
                             for i,(d,published) in enumerate(pairs)], b"{}"), ""
        self.lookup.etf_downloads.provider = Provider()
        sid = FUNDS[2]
        item, = self._wait(self._start(sid, ["nav"]))["items"]
        self.assertEqual(item["dates"], [TODAY])
        with self.lookup.store.db.read() as c:
            facts = read_facts(self.lookup.store, c, sid)
        self.assertEqual([r["data"]["nav"] for r in facts if r["data"].get("nav") != "2.1"
                          and "nav" in r["data"]], ["5"])

    def test_old_unbounded_attempt_requires_new_preview_before_retry(self):
        with patch.object(self.console, "_update_stock", side_effect=StockError("offline", "隔离中断")):
            token = self._start(STOCKS[0], ["finance"])
            self.assertTrue(self._wait(token)["retry"])
        key = f"console-item:{token}:{STOCKS[0]}:finance"
        with self.lookup.store.transaction() as c:
            old = self.lookup.store.read(c, key)
            del old["allowed_tables"]
            self.lookup.store.write(c, key, old)
        run, = self.console.snapshot()["runs"]
        self.assertFalse(run["retry"])
        self.assertIn("重新预览", run["items"][0]["note"])
        with self.assertRaisesRegex(StockError, "预览"):
            self.console.start(str(uuid4()), {"retry": token})
        self.assertEqual(len(self.console.snapshot()["runs"]), 1)

    def test_new_disclosure_cannot_expand_accepted_tables(self):
        sid = STOCKS[2]
        def finance(sid, token, plan, market, *, change):
            plan["disclosures"] = [dict(period_end="2024-12-31", published_at=TODAY, evidence=REPORT,
                                        stock_id=sid, title="年报更正（利润表）", kind="annual")]
            _, issue = self.lookup._financial_tables(sid, plan)
            change("finance", lambda c, job, part: part.update(note=issue, coverage="partial"))
        with (patch.object(self.lookup, "_plan", return_value=({"parts":{"finance":{}}, "max_requests":20},None)),
              patch.object(self.lookup, "_market"),
              patch.object(self.lookup, "update_finance", side_effect=finance),
              patch("pmi.market_data.stock_lookup.mairui_finance.MairuiClient.fetch", return_value=b"[]") as fetch):
            run = self._wait(self._start(sid, ["finance"]))
        self.assertEqual([call.args[1] for call in fetch.call_args_list], ["pershareindex", "dividends"])
        self.assertFalse(run["retry"])
        self.assertIn("重新预览", run["items"][0]["note"])

    def test_already_checked_after_preview_skips_table(self):
        sid, store = STOCKS[2], self.lookup.store
        plans = self.console.preview(sid, ["finance"])
        def finance(sid, token, plan, market, *, change):
            with store.transaction() as c:
                store.write(c, "api-mairui:"+sid+":pershareindex",
                            dict(requested=["2021-01-01", TODAY], windows=["[]"], checked=TODAY, click=NOW.isoformat()))
            self.lookup._financial_tables(sid, plan)
        with (patch.object(self.lookup, "_plan", return_value=({"parts":{"finance":{}}, "max_requests":20},None)),
              patch.object(self.lookup, "_market"),
              patch.object(self.lookup, "update_finance", side_effect=finance),
              patch("pmi.market_data.stock_lookup.mairui_finance.MairuiClient.fetch", return_value=b"[]") as fetch):
            token = str(uuid4())
            self.console.start(token,dict(asset=sid,kinds=["finance"],preview_id=plans["preview_id"]))
            self._wait(token)
            self.assertEqual([call.args[1] for call in fetch.call_args_list], ["dividends"])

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
        with store.transaction() as c:
            c.execute("SAVEPOINT remove_reference")
            c.execute("UPDATE etf_query_fact SET original_id=NULL WHERE fund=? AND kind='portfolio'", (sid,))
            with self.assertRaisesRegex(StorageError, "etf_query"):
                read_facts(store, c, sid)
            c.execute("ROLLBACK TO remove_reference")
            c.execute("RELEASE remove_reference")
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
