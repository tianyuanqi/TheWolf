"""隔离检查 ETF 份额、个股日 K 和按顺序执行的盘后任务。"""
from contextlib import contextmanager
from dataclasses import replace
from datetime import datetime, timedelta
import json
from pathlib import Path
import tempfile
from time import time
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from etf_flow_fixture import configuration
from sqlite_fixture import initialize
from stock_market_fixture import put, report_pdf, seed
from test_stock_catalog_manual import quote_table
from pmi.market_data import MarketData
from pmi.market_data.after_close import run_after_close
from pmi.market_data.close_results import update_result
from pmi.market_data.etf_flow.budget import Budget, Grant
from pmi.market_data.etf_flow.model import Member, canonical
from pmi.market_data.etf_flow.options import Options
from pmi.market_data.etf_flow.runtime import Runtime
from pmi.market_data.etf_flow.sources import SHARES_QUERY, parse, request_for
from pmi.market_data.etf_flow.transport import Original
from pmi.market_data.index_catalog import OVERVIEW_IDS
from pmi.market_data.storage.database import digest
from pmi.market_data.storage.originals import Originals
from pmi.market_data.storage.etf_store import Store
from pmi.market_data.stock_lookup.sources import SHANGHAI, StockError, StockSource, day, exchange_sessions
from pmi.market_data.stock_lookup.price_update import price_fill_dates, publish_prices, update_stock_daily
from pmi.market_data.stock_lookup.structured_service import StructuredStockLookup
from pmi.market_data.stock_lookup.bse_reports import MAPPING
from pmi.market_data.stock_lookup.exchange_inputs import count_request
from pmi.market_data.stock_lookup.szse import ARCHIVE, CURRENT, DAY_K_BASIS, HISTORY, REPORT_BASIS


class CloseDataTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="wolf-close-rules-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.clock = datetime(2026, 11, 25, 16, tzinfo=SHANGHAI)

    def etf(self, listed, second_listed=None):
        root = self.root / "data"
        root.mkdir(mode=0o700)
        store = Store(root)
        store.initialize()
        config = configuration()
        members = config["pool_versions"][0]["members"]
        if second_listed:
            members.append(configuration("multiple")["pool_versions"][0]["members"][1])
        grant = dict(id="test-close", confirmed_at="2026-11-01T08:00:00+08:00", confirmation="隔离测试",
            expires_at="2026-11-30T23:00:00+08:00", members=[m["id"] for m in members], start="2023-11-01", end="2026-11-30",
            domains=["query.sse.com.cn"], max_requests=1000, max_bytes=4096000, response_limit=4096, interval_seconds=3, timeout_seconds=1)
        evidence = dict(format="etf-flow-evidence-v1", version="test-listing", confirmed_at=self.clock.isoformat(),
                        confirmation="隔离上市资料", sources=[], adjustments=[], disclosures=[], events=[], listings=[])
        with store.writer():
            Budget(store, Grant.parse(grant), lambda: self.clock).initialize()
            for member, on in zip(members, (listed, second_listed)):
                if on is None:
                    continue
                reference = store.put(canonical({"synthetic_listing": on, "member": member["id"]}))
                evidence["sources"].append(dict(object_id=reference, publisher="虚构交易所", channel="隔离测试",
                    url=member["basis"]["url"], retrieved_at=self.clock.isoformat(), published_at=None,
                    locator="模拟上市公告", original_unit="日", precision="日"))
                evidence["listings"].append(dict(member_id=member["id"], listed_on=on, source_id=reference))
        paths = [self.root / name for name in ("config.json", "evidence.json", "grant.json")]
        for path, value in zip(paths, (config, evidence, grant)):
            path.write_bytes(canonical(value))
            path.chmod(0o600)
        runtime = Runtime(Options(root, *paths, write_enabled=True), clock=lambda: self.clock)
        self.addCleanup(runtime.close)
        return runtime, members[0]

    def test_etf_three_year_plan(self):
        """已上市多年的 ETF，从近三年的首个交易日起只请求份额。"""
        runtime, _ = self.etf("2016-03-01")
        requests = runtime.plan(shares_only=True).requests
        self.assertEqual([r.start for r in requests], exchange_sessions("SH", day("2023-11-25"), day("2026-11-25")))
        self.assertTrue(all(r.kind == "shares" and r.start == r.end for r in requests))

    def test_fund_plan_follows_config_until_verified_listing(self):
        runtime, _ = self.etf("2018-04-03")
        for years in (3, 5, 10, 3):
            with self.subTest(years=years), patch("pmi.market_data.history_config.HISTORY_YEARS", years):
                plan = runtime.plan(shares_only=True)
                first = max("2018-04-03", f"{2026-years}-11-25")
                self.assertEqual([r.start for r in plan.requests],
                                 exchange_sessions("SH", day(first), self.clock.date()))
                self.assertTrue(all(r.kind == "shares" and r.start == r.end for r in plan.requests))

    def test_listing_from_local_report_and_unverified_listing(self):
        """从本地基金报告认出上市日；缺少可信上市资料时，零请求并记录原因。"""
        from types import SimpleNamespace
        runtime, member = self.etf(None)
        evidence = runtime.settings.evidence
        raw = report_pdf(["基金主代码 " + member["code"], "基金合同生效日 2026年11月9日", "上市日期 2026年11月24日"])
        report = SimpleNamespace(member_id=member["id"], report_date="2026-11-25", source_id="test-report")
        saved = replace(evidence, holder_reports=(report,))
        with patch.object(runtime.transport, "fetch", side_effect=AssertionError("不应联网")):
            self.assertIn("上市日", runtime.update_shares()["failure_reason"])
            self.assertIsNone(saved.report_listing(member["id"], "OTHER", lambda ref: raw))
            self.assertEqual(saved.report_listing(member["id"], member["code"], lambda ref: raw), "2026-11-24")

    def test_etf_existing_history_and_two_listing_dates(self):
        """两只 ETF 的上市日分别算；有一段旧份额的基金只补两头缺的日期。"""
        runtime, first = self.etf("2026-11-23", "2026-11-25")
        member = Member.parse(first)
        on = "2026-11-24"
        request = request_for(member, "shares", on, on)
        raw = canonical({"sqlId": SHARES_QUERY, "result": [{"STAT_DATE": on, "SEC_CODE": member.code, "TOT_VOL": "13.70"}]})
        with runtime.store.writer():
            runtime.cache.bind_configuration()
            ref = runtime.store.put(raw)
            rows = parse(member, request, raw, ref, self.clock.isoformat()).rows
            runtime.repository.publish(runtime.settings.config, runtime.settings.evidence, rows, end=on,
                selection_at=self.clock.isoformat(), operation_key=digest("old synthetic history"), expected=None)
        second = runtime.settings.config.pools[-1].members[1]
        plan = runtime.plan(shares_only=True)
        self.assertEqual([(r.member_id, r.start) for r in plan.network],
                         [(member.id, "2026-11-23"), (member.id, "2026-11-25"), (second.id, "2026-11-25")])

    def test_etf_first_repeat_and_failure(self):
        """新 ETF 从上市日取；重复运行零请求；来源出错保留旧份额，再只补一天。"""
        runtime, member = self.etf("2026-11-24")
        requests = []
        late = False
        def fetch(request, key):
            requests.append((request.kind, request.start))
            self.clock += timedelta(seconds=4)
            attempt = runtime.budget.charge(request, key)
            raw = canonical({"sqlId": SHARES_QUERY, "result": [] if late else [
                {"STAT_DATE": request.start, "SEC_CODE": member["code"], "TOT_VOL": "12.34"}]})
            obj = runtime.budget.settle(attempt, raw, True)
            receipt = runtime.store.put_json({"object_id": obj, "request_key": request.key, "code": None})
            return Original(request, attempt, obj, raw, self.clock.isoformat(), receipt)
        with patch.object(runtime.transport, "fetch", side_effect=fetch):
            dates = ["2026-11-24", "2026-11-25"]
            self.assertEqual(runtime.update_shares(), update_result(dates))
            old = runtime.store.current_id()
            self.assertEqual(runtime.update_shares(), update_result())
            self.assertEqual(requests, [("shares", d) for d in dates])
            self.clock += timedelta(days=1)
            late = True
            self.assertEqual(runtime.update_shares()["result"], "failed")
            self.assertEqual(runtime.store.current_id(), old)
            late = False
            self.assertEqual(runtime.update_shares(), update_result(["2026-11-26"]))
            self.assertEqual(requests[-2:], [("shares", "2026-11-26")] * 2)
            with runtime.store.database.read() as c:
                statuses = [r[0] for r in c.execute("SELECT result FROM data_update_record ORDER BY rowid")]
            self.assertEqual(statuses, ["success", "no_new_data", "failed", "success"])
            published = runtime.repository.load(runtime.store.current_id())
            self.assertEqual(published.manifest["end"], "2026-11-25")
            rows = published.inputs
            self.assertTrue(all(set(r.fields) == {"shares"} for r in rows))

    def stock_app(self):
        fixture = seed(self.root)
        fixture.close()
        src = self.root / "manual"
        put(src / "markets" / "manual.json", {"markets": ["SH", "SZ", "BJ"]})
        source = StockSource(src, hosts=("yunhq.sse.com.cn", "query.sse.com.cn", "www.sse.com.cn",
                                         "www.szse.cn", "www.bse.cn"))
        app = StructuredStockLookup(fixture.store.db, source, catalog_root=src)
        self.addCleanup(app.close)
        with app.store.transaction() as connection:
            app.store.ensure_domain(connection)
        return app

    def test_close_advance_accepts_only_identical_intraday_scope(self):
        app, sid = self.stock_app(), "001234.SZ"
        early, reason = app._plan(sid, now=self.clock.replace(hour=14))
        self.assertIsNone(reason)
        self.assertEqual(early["price_day"], "2026-11-24")
        with (patch("pmi.market_data.stock_lookup.structured_service.datetime", wraps=datetime) as clock,
              patch.object(app.pool, "submit") as submit):
            clock.now.return_value = self.clock
            with self.assertRaises(StockError) as raised:
                app.start(sid, "cost-change", app._plan_id(dict(early, max_requests=1)))
            self.assertEqual(raised.exception.code, "stock_plan_changed")
            submit.assert_not_called()
            app.start(sid, "close-change", app._plan_id(early))
            self.assertEqual(submit.call_args.args[-1]["price_day"], "2026-11-25")

    def test_publishing_price_rechecks_version_without_decoding_the_old_history(self):
        from pmi.market_data.stock_lookup.price_update import PriceUpdate
        store, sid = self.stock_app().store, "601232.SH"
        key = "api-prices:" + sid
        with store.transaction() as c:
            store.write(c, key, {"data": {"rows": [{"date": "2026-11-24"}]}})
            self.assertIsNone(store.published_price_version(c, sid))
            store.write(c, key, {"version": "old", "data": {"rows": [{"date": "2026-11-24"}]}})
            update = PriceUpdate({}, "old", (), None)
            with patch.object(store, "read", side_effect=AssertionError("不应解码旧行情")):
                publish_prices(store, c, sid, update)
                store.write(c, key, {"version": "changed"})
                with self.assertRaisesRegex(StockError, "刚刚更新"):
                    publish_prices(store, c, sid, update)
            self.assertEqual(store.read(c, key), {"version": "changed"})

    def test_shanghai_same_day_uses_one_retry_budget_for_an_empty_table_and_timeout(self):
        from pmi.market_data.stock_lookup.sources import SourceRequests
        app, sid, target = self.stock_app(), "601232.SH", "2026-11-25"
        document = self.root / "listing.json"
        document.write_text('{"synthetic_listing":"2026-11-25"}')
        listing = (day(target), "https://www.sse.com.cn/test/listing", document)
        empty = dict(code=sid[:6], begin=0, end=0, total=0, kline=[])
        rows = [[20261125, 10, 11, 9, 10, 200, 2000]]
        full = dict(code=sid[:6], begin=0, end=1, total=1, kline=rows)
        with (patch.object(StockSource, "read_url", side_effect=[canonical(empty), TimeoutError(), canonical(full)]) as request,
              patch("pmi.market_data.stock_lookup.listing.listing_for", return_value=listing),
              patch.object(SourceRequests, "wait") as wait):
            result = app.prepare_daily_price(sid, self.clock, window=(target, target), allowed_dates=[target])
        self.assertEqual(result.quote["through"], target)
        self.assertEqual(request.call_args_list, [request.call_args] * 3)
        self.assertEqual([c.args[0] for c in wait.call_args_list], [.5, 1.])

    def test_shanghai_saved_stock(self):
        """沪市新股首次从上市日取，整批盘后更新只请求次日，失败时原图不动。"""
        app = self.stock_app()
        sid = "601232.SH"
        document = self.root / "listing.json"
        document.write_text('{"synthetic_listing":"2026-11-24"}')
        listing = (day("2026-11-24"), "https://www.sse.com.cn/test/listing", document)
        calls = []
        late = False
        def fetch(url, limit):
            if urlsplit(url).hostname == "www.szse.cn":
                raise StockError("stock_input_invalid", "深交所本次缺少已发布报表")
            params = parse_qs(urlsplit(url).query)
            start, end = (datetime.strptime(params[k][0], "%Y%m%d").date() for k in ("begin", "end"))
            calls.append((str(start), str(end)))
            dates = [] if late else exchange_sessions("SH", start, end)
            rows = [[int(d.replace("-", "")), 10, 11, 9, 10, 200, 2000] for d in dates]
            return json.dumps(dict(code=sid[:6], begin=0, end=len(rows), total=len(rows), kline=rows)).encode()
        with patch.object(StockSource, "read_url", side_effect=fetch), patch(
            "pmi.market_data.stock_lookup.listing.listing_for", return_value=listing):
            first = app.prepare_daily_price(sid, self.clock)
            with app.store.transaction() as c:
                publish_prices(app.store, c, sid, first)
            self.assertEqual(calls, [("2026-11-24", "2026-11-25")])
            self.assertEqual(update_stock_daily(app, self.clock), update_result())
            self.clock += timedelta(days=1)
            late = True
            self.assertEqual(update_stock_daily(app, self.clock)["result"], "failed")
            self.assertEqual(app.research(sid)["prices"]["daily"][-1]["end"], "2026-11-25")
            late = False
            self.assertEqual(update_stock_daily(app, self.clock), update_result(["2026-11-26"]))
            self.assertEqual(calls[1:], [("2026-11-26", "2026-11-26")] * 2)
            self.assertEqual(app.research(sid)["prices"]["daily"][-1]["end"], "2026-11-26")
            # 同批加入一只有旧行情的深市股票，只允许沪市的单日请求。
            sz_sid = "001234.SZ"
            sz_prices = dict(first.quote["data"], stock_id=sz_sid, turnover_basis=DAY_K_BASIS)
            sz_quote = dict(first.quote, data=sz_prices, version=digest(sz_prices))
            with app.store.transaction() as c:
                app.store.write(c, "api-prices:" + sz_sid, sz_quote)
            self.clock += timedelta(days=1)
            mixed = update_stock_daily(app, self.clock)
            self.assertEqual(mixed["result"], "failed")
            self.assertIn(sz_sid, mixed["failure_reason"])
            self.assertEqual(mixed["updated_dates"], ["2026-11-27"])
            self.assertEqual(calls[-1], ("2026-11-27", "2026-11-27"))
            self.assertEqual(app.research(sid)["prices"]["daily"][-1]["end"], "2026-11-27")
            with app.store.db.read() as c:
                self.assertEqual(app.store.read(c, "api-prices:" + sz_sid), sz_quote)
                self.assertEqual(json.loads(c.execute("SELECT updated_dates FROM data_update_record ORDER BY rowid DESC LIMIT 1").fetchone()[0]),
                                 ["2026-11-27"])

    @contextmanager
    def _verified_wednesday(self):
        """周一已发布，周三目标日已核实，但周二还有缺口。"""
        from pmi.market_data.stock_lookup.exchange_capital import METHOD

        app, sid = self.stock_app(), "601232.SH"
        monday, tuesday, wednesday, thursday = (f"2026-11-{d}" for d in range(23, 27))
        document = self.root / "listing.json"
        put(document, {"listing": monday})
        listing = (day(monday), "https://www.sse.com.cn/test/listing", document)
        available = {monday: 9, wednesday: 10}

        def fetch(url, limit):
            params = parse_qs(urlsplit(url).query)
            start, end = (datetime.strptime(params[k][0], "%Y%m%d").date() for k in ("begin", "end"))
            rows = [[int(d.replace("-", "")), 10, 12, 9, available[d], 200, 2000]
                    for d in exchange_sessions("SH", start, end) if d in available]
            return canonical(dict(code=sid[:6], begin=0, end=len(rows), total=len(rows), kline=rows))

        def check_wednesday():
            view = app.research(sid)
            latest = view["prices"]["daily"][-1]
            self.assertEqual((latest["end"], latest["close"], latest["change"]), (wednesday, "10", None))
            self.assertEqual((view["valuation"]["date"], view["valuation"]["cap"]), (wednesday, "1234560"))
            for quick in (True, False):
                self.assertEqual(app.quotes([sid], quick=quick)["items"],
                                 [dict(id=sid, date=wednesday, close="10", change_pct=None)])
            self.assertEqual(app.research(sid, as_of=wednesday)["valuation"]["date"], monday)

        with (patch.object(StockSource, "read_url", side_effect=fetch),
              patch("pmi.market_data.stock_lookup.listing.listing_for", return_value=listing)):
            first = app.prepare_daily_price(sid, self.clock.replace(day=23))
            with app.store.transaction() as c:
                publish_prices(app.store, c, sid, first)
                for on, shares in ((monday, 100000), (wednesday, 123456), (thursday, 200000)):
                    app.store.write(c, f"api-total-shares:{sid}:{on}", dict(
                        method=METHOD, stock_id=sid, date=on, shares=shares, proof="合成股本",
                        sources=[dict(object_id="合成回执")]))
            with self.assertRaisesRegex(StockError, tuesday):
                app.prepare_daily_price(sid, self.clock)
            check_wednesday()
            yield app, sid, available, check_wednesday

    def test_intervening_history_cannot_hide_last_verified_target_close(self):
        """周五只拿到周四的历史行，保留周三的收盘与同日股本。补齐后使用已存周四行情。"""
        tuesday, thursday, friday = "2026-11-24", "2026-11-26", "2026-11-27"
        with self._verified_wednesday() as (app, sid, available, check_wednesday):
            self.clock += timedelta(days=2)
            available[thursday] = 11
            with self.assertRaisesRegex(StockError, friday):
                app.prepare_daily_price(sid, self.clock)
            with app.store.db.read() as c:
                gap = app.store.read(c, "price-gap:" + sid)
            self.assertEqual((gap["target"], gap["data"]["rows"][-1]["date"]), (friday, thursday))
            self.assertEqual(gap["missing"], [tuesday, friday])
            check_wednesday()
            available.update({tuesday: 10, friday: 12})
            updated = app.prepare_daily_price(sid, self.clock)
            with app.store.transaction() as c:
                publish_prices(app.store, c, sid, updated)
            rows = app.research(sid)["prices"]["daily"]
            self.assertEqual([(r["end"], r["close"]) for r in rows[-2:]], [(thursday, "11"), (friday, "12")])

    def test_previous_target_still_requires_matching_unambiguous_trades(self):
        from pmi.market_data.stock_lookup.price_update import checked_target

        monday, wednesday, friday = "2026-11-23", "2026-11-25", "2026-11-27"
        with self._verified_wednesday() as (app, sid, _, _), app.store.db.read() as c:
            progress = dict(app.store.read(c, "price-gap:" + sid), target=friday)
            data = progress["data"]
            first, wed = data["rows"]
            self.assertEqual(checked_target(c, progress, [sid], after=monday), wednesday)
            self.assertIsNone(checked_target(c, progress, [sid], after=wednesday))
            for reason, changed in (
                ("与原分段不符", dict(data, rows=[first, dict(wed, close="11")])),
                ("日期重复", dict(data, rows=[first, wed, wed])),
                ("有停牌依据", dict(data, suspensions=[dict(date=wednesday, evidence="合成停牌依据")])),
                ("零成交量", dict(data, rows=[first, dict(wed, volume="0")])),
                ("口径变化", dict(data, turnover_basis="other")),
            ):
                with self.subTest(reason=reason):
                    self.assertIsNone(checked_target(c, dict(progress, data=changed), [sid], after=monday))

    def test_later_order_cannot_hide_a_verified_close_before_history_is_complete(self):
        """周四重试、失败和恢复均按实际成交日选价和股本。"""
        tuesday, thursday = "2026-11-24", "2026-11-26"
        with self._verified_wednesday() as (app, sid, available, check_wednesday):
            self.clock += timedelta(days=1)
            for phase in ("downloading", "failed"):
                with self.subTest(phase=phase):
                    with app.store.transaction() as c:
                        app.store.write(c, "api-job:" + sid, dict(as_of=thursday, price_day=thursday,
                            request_id="next", lease=0, materials=[dict(kind="prices", state=phase,
                            coverage="partial", note="新收盘未取得")]))
                    if phase == "failed":
                        with self.assertRaisesRegex(StockError, thursday):
                            app.prepare_daily_price(sid, self.clock)
                    self.assertIn(f"目标收盘日 {thursday} 尚无已核实行情", app.details(sid)["reason"])
                    check_wednesday()
            # 分段已提交、缺口回执还没写入就中断时，也能用原分段核实周三的收盘。
            with app.store.transaction() as c:
                app.store.write(c, "price-gap:" + sid, None)
            check_wednesday()
            available.update({tuesday: 10, thursday: 11})
            updated = app.prepare_daily_price(sid, self.clock)
            with app.store.transaction() as c:
                publish_prices(app.store, c, sid, updated)
            result = app.research(sid)["valuation"]
            self.assertEqual((result["date"], result["cap"]), (thursday, "2200000"))

    def test_shanghai_keeps_first_day_after_three_year_boundary_moves(self):
        """沪市老股第一次取近三年；次日只取一天，三年前已存的第一天仍在库里。"""
        app = self.stock_app()
        sid = "601232.SH"
        self.clock = self.clock.replace(day=23)
        calls = []
        def fetch(url, limit):
            params = parse_qs(urlsplit(url).query)
            start, end = (datetime.strptime(params[k][0], "%Y%m%d").date() for k in ("begin", "end"))
            calls.append((str(start), str(end)))
            rows = [[int(on.replace("-", "")), 10, 11, 9, 10, 200, 2000] for on in exchange_sessions("SH", start, end)]
            return json.dumps(dict(code=sid[:6], begin=0, end=len(rows), total=len(rows), kline=rows)).encode()
        with patch.object(StockSource, "read_url", side_effect=fetch):
            first = app.prepare_daily_price(sid, self.clock)
            with app.store.transaction() as connection:
                publish_prices(app.store, connection, sid, first)
            self.clock += timedelta(days=1)
            self.assertEqual(update_stock_daily(app, self.clock), update_result(["2026-11-24"]))
        self.assertEqual(calls, [("2023-11-24", "2026-11-23"), ("2026-11-24", "2026-11-24")])
        with app.store.db.read() as connection:
            rows = app.store.read(connection, "api-prices:" + sid)["data"]["rows"]
        self.assertEqual(rows[:-1], first.quote["data"]["rows"])

    def old_prices(self, app, sid, basis, dates, listed, source):
        rows = [dict(date=on, open="10", high="10", low="10", close="10", volume="100", amount="1000") for on in dates]
        data = dict(stock_id=sid, kind="prices", price_type="不复权", currency="CNY", volume_unit="股", amount_unit="元", rows=rows)
        if listed:
            data.update(listed_on=listed, listing_evidence="https://example.invalid/isolated/listing")
        if basis:
            data["turnover_basis"] = basis
        with app.store.transaction() as conn:
            version = Originals(app.store.db).put(canonical(data))
            quote = dict(data=data, version=version, through=dates[-1], source=source)
            ref = app.store.write(conn, "api-prices:" + sid, quote)
            conn.execute("INSERT OR IGNORE INTO document_original VALUES (?,?)", (ref, version))
        return quote

    def test_console_plans_configured_history_only_after_listing_and_skips_cached_sessions(self):
        app = self.stock_app()
        sid, listed = "001234.SZ", "2019-03-01"
        cached = ["2024-02-01", "2026-11-25"]
        self.old_prices(app, sid, REPORT_BASIS, cached, listed, "深交所官网个股日行情")
        for years in (3, 5, 10, 3):
            with self.subTest(years=years), patch("pmi.market_data.history_config.HISTORY_YEARS", years), app.store.db.read() as c:
                start = max(listed, f"{2026-years}-11-26")
                expected = tuple(d for d in exchange_sessions("SZ", day(start), self.clock.date()) if d not in cached)
                history = price_fill_dates(app.store, c, sid, self.clock, "history")
                self.assertEqual(history, (start, "2026-11-25", expected, len(expected)))
                self.assertEqual(price_fill_dates(app.store, c, sid, self.clock, "daily")[2], ())

    def test_first_segment_sets_calendar_before_gap_summary_but_needs_evidence(self):
        app = self.stock_app()
        sid, listed, target = "001234.SZ", "2026-11-20", "2026-11-25"
        app.console.clock = lambda: self.clock
        key = f"price-segment:{sid}:{REPORT_BASIS}:{target}:{target}"
        history = dict(listed_on=listed, suspensions=[dict(date="2026-11-23", evidence="合成停牌公告")])
        for evidence in ({}, history, dict(history, listing_evidence="合成上市依据")):
            with self.subTest(evidence=evidence):
                segment = dict(first=listed, target=target, history=evidence, rows=[dict(date=target)])
                with app.store.transaction() as c:
                    app.store.write(c, key, segment)
                window, = app.console.preview(sid, ["price"], "history")["price_windows"]
                self.assertEqual("2026-11-23" in window["missing"], "suspensions" not in evidence)
                inventory = next(a for a in app.console.snapshot()["assets"] if a["id"] == sid)
                self.assertEqual(inventory["materials"]["price"]["gaps"], window["missing"])
                if "listing_evidence" not in evidence:
                    self.assertLess(window["first"], listed)
                    continue
                self.assertEqual((window["first"], window["missing"]), (listed, [listed, "2026-11-24"]))

    def test_only_current_gap_version_can_supply_listing_and_suspension(self):
        app = self.stock_app()
        sid, listed, target = "001234.SZ", "2026-11-20", "2026-11-25"
        app.console.clock = lambda: self.clock
        quote = self.old_prices(app, sid, REPORT_BASIS, [target], None, "深交所官网个股日行情")
        for base, basis in (("旧版", REPORT_BASIS), (quote["version"], DAY_K_BASIS),
                            (quote["version"], REPORT_BASIS)):
            with self.subTest(base=base, basis=basis):
                pending = dict(quote["data"], listed_on=listed, listing_evidence="合成上市凭据",
                               suspensions=[dict(date="2026-11-23", evidence="合成停牌凭据")], turnover_basis=basis)
                with app.store.transaction() as c:
                    app.store.write(c, "price-gap:" + sid, dict(base=base, data=pending, missing=[listed]))
                window, = app.console.preview(sid, ["price"], "history")["price_windows"]
                asset = next(a for a in app.console.snapshot()["assets"] if a["id"] == sid)
                self.assertEqual(asset["materials"]["price"]["gaps"], window["missing"])
                if base == quote["version"] and basis == REPORT_BASIS:
                    self.assertEqual((window["first"], window["missing"]), (listed, [listed, "2026-11-24"]))
                else:
                    self.assertLess(window["first"], listed)
                    self.assertIn("2026-11-23", window["missing"])

    def test_pending_summary_never_replaces_a_reusable_price_segment(self):
        app = self.stock_app()
        app.console.clock = lambda: self.clock
        sid = "001234.SZ"
        listed, gap, target = "2026-11-23", "2026-11-24", "2026-11-25"
        quote = self.old_prices(app, sid, REPORT_BASIS, [listed], listed, "深交所官网个股日行情")
        row = quote["data"]["rows"][0]

        def save_segment(c, basis, on):
            app.store.write(c, f"price-segment:{sid}:{basis}:{on}:{on}",
                            dict(first=listed, target=target, history={}, rows=[dict(row, date=on)]))

        def check(expected):
            asset = next(a for a in app.console.snapshot()["assets"] if a["id"] == sid)
            part = asset["materials"]["price"]
            history, = app.console.preview(sid, ["price"], "history")["price_windows"]
            daily, = app.console.preview(sid, ["price"], "daily")["price_windows"]
            self.assertEqual(history["missing"], expected)
            self.assertEqual((daily["missing"], daily["earlier"]), ([], len(expected)))
            self.assertEqual((part["gaps"], part["count"]), (expected, 3 - len(expected)))

        with app.store.transaction() as c:
            save_segment(c, REPORT_BASIS, target)
            save_segment(c, DAY_K_BASIS, gap)
        for basis in (DAY_K_BASIS, REPORT_BASIS):
            with self.subTest(basis=basis):
                # 旧来源的分段不可复用。即使摘要声称使用现行来源，也要有对应的已存行情。
                data = dict(quote["data"], turnover_basis=basis, rows=[row, dict(row, date=gap)])
                with app.store.transaction() as c:
                    app.store.write(c, "price-gap:" + sid, dict(base=quote["version"], data=data,
                                                               missing=[target], target=target))
                check([gap])
        with app.store.transaction() as c:
            save_segment(c, REPORT_BASIS, gap)
        check([])

    def test_old_receipt_dates_only_describe_legacy_inventory(self):
        from pmi.market_data.storage.documents import Documents

        app = self.stock_app()
        app.console.clock = lambda: self.clock
        sid, listed, gap, target = "001234.SZ", "2026-11-23", "2026-11-24", "2026-11-25"

        def prices():
            return next(a for a in app.console.snapshot()["assets"] if a["id"] == sid)["materials"]["price"]

        with app.store.transaction() as c:
            ref = Documents(c).put(dict(evidence=dict(dates=[listed, gap, target])))
            app.store.write(c, "download:" + sid, dict(receipts=dict(prices=ref), materials=[]))
        old = prices()
        self.assertEqual((old["count"], old["gaps"]), (3, []))
        self.old_prices(app, sid, REPORT_BASIS, [listed, target], listed, "深交所官网个股日行情")
        current = prices()
        history, = app.console.preview(sid, ["price"], "history")["price_windows"]
        self.assertEqual((current["count"], current["gaps"]), (2, [gap]))
        self.assertEqual(history["missing"], current["gaps"])

    def test_interrupted_prices_can_prove_calendar_but_not_coverage_without_segments(self):
        app = self.stock_app()
        app.console.clock = lambda: self.clock
        sid, listed, target = "001234.SZ", "2026-11-23", "2026-11-25"
        data = dict(stock_id=sid, kind="prices", price_type="不复权", currency="CNY", volume_unit="股",
                    amount_unit="元", turnover_basis=REPORT_BASIS, listed_on=listed, listing_evidence="合成上市凭据",
                    suspensions=[dict(date="2026-11-24", evidence="合成停牌凭据")],
                    rows=[dict(date=listed, open="10", high="10", low="10", close="10", volume="100", amount="1000")])
        with app.store.transaction() as c:
            part = dict(kind="prices", state="failed", note="合成中断")
            app.store.write(c, "api-job:" + sid, dict(price_day=target, materials=[part]))
            app.store.write(c, "price-gap:" + sid, dict(base=None, data=data, missing=[target], target=target))
        asset = next(a for a in app.console.snapshot()["assets"] if a["id"] == sid)
        self.assertTrue(asset["cached"])
        price = asset["materials"]["price"]
        self.assertEqual((price["count"], price["first"], price["last"]), (0, None, None))
        history, = app.console.preview(sid, ["price"], "history")["price_windows"]
        daily, = app.console.preview(sid, ["price"], "daily")["price_windows"]
        self.assertEqual(price["gaps"], [listed, target])
        self.assertEqual(history["missing"], price["gaps"])
        self.assertEqual((daily["missing"], daily["earlier"]), ([target], 1))

    def test_console_recent_window_starts_after_legacy_rows_and_reports_reused_days(self):
        app = self.stock_app()
        sid = "001234.SZ"
        listed = "2026-11-20"
        self.old_prices(app, sid, DAY_K_BASIS, ["2026-11-23"], listed, "深交所官网个股日 K")
        calls = []

        def fetch(url, limit):
            query = parse_qs(urlsplit(url).query)
            first, last = (query[key][0] for key in ("txtBeginDate", "txtEndDate"))
            self.assertEqual(query["CATALOGID"], [CURRENT])
            calls.append((first, last))
            return canonical(quote_table(sid[:6], first, last))

        with app.store.db.read() as conn:
            recent = price_fill_dates(app.store, conn, sid, self.clock, "daily")
            history = price_fill_dates(app.store, conn, sid, self.clock, "history")
        self.assertEqual(recent, ("2026-11-24", "2026-11-25", ("2026-11-24", "2026-11-25"), 4))
        self.assertEqual(history[2], ("2026-11-20", "2026-11-23", "2026-11-24", "2026-11-25"))
        with patch.object(StockSource, "read_url", side_effect=fetch):
            daily = app.prepare_daily_price(sid, self.clock, window=recent[:2])
            self.assertEqual(daily.added_days, recent[2])
            with app.store.transaction() as c:
                publish_prices(app.store, c, sid, daily)
            price = next(p for p in app.details(sid)["materials"] if p["kind"]=="prices")
            self.assertEqual(price["coverage"], "partial")
            self.assertIn("待补 2 个交易日", app.details(sid)["reason"])
            results = app.prepare_daily_price(sid, self.clock, window=history[:2])
            self.assertEqual(results.added_days, ("2026-11-20", "2026-11-23"))
            self.assertEqual(results.reused, 2)
        self.assertEqual(calls, [("2026-11-24", "2026-11-25"), ("2026-11-20", "2026-11-23")])
        self.assertEqual(results.quote["data"]["turnover_basis"], REPORT_BASIS)

    def test_shenzhen_resumes_after_interruption_without_mixing_old_prices(self):
        """深市换报表时保留旧图，第二天从中断处续传；同日再跑零请求。"""
        app = self.stock_app()
        sid, listed = "001234.SZ", "2026-11-16"
        document = self.root / "listing.json"
        put(document, {"listing": listed})
        old = self.old_prices(app, sid, DAY_K_BASIS, ["2026-11-24"], listed, "深交所官网个股日 K")
        calls = []
        fail = True
        def fetch(url, limit):
            q = parse_qs(urlsplit(url).query)
            start, end = q["txtBeginDate"][0], q["txtEndDate"][0]
            calls.append((start, end))
            data = quote_table(sid[:6], start, end)
            if fail and start > "2026-11-20":
                data[0]["data"][0]["zg"] = "1"
            return canonical(data)
        listing = (day(listed), "https://www.szse.cn/test/listing", document)
        with patch.object(StockSource, "read_url", side_effect=fetch), patch(
                "pmi.market_data.stock_lookup.listing.listing_for", return_value=listing):
            result = update_stock_daily(app, self.clock)
            self.assertEqual(result["result"], "failed")
            self.assertIn("高低价", result["failure_reason"])
            self.assertEqual(calls, [("2026-11-23", "2026-11-25"), (listed, "2026-11-20")])
            with app.store.db.read() as c:
                self.assertEqual(app.store.read(c, "api-prices:" + sid), old)
                pending = app.store.read(c, "price-gap:" + sid)
                self.assertEqual(pending["missing"], ["2026-11-23"])
            self.assertEqual(app.research(sid)["prices"]["daily"][0]["volume"], "100")
        resumed = StructuredStockLookup(app.store.db, app.source, catalog_root=app.catalog_root)
        self.addCleanup(resumed.close)
        self.clock += timedelta(days=1)
        fail = False
        with patch.object(StockSource, "read_url", side_effect=fetch):
            # 新服务只使用临时库里保存的分段和上市依据。
            all_days = exchange_sessions("SZ", day(listed), self.clock.date())
            self.assertEqual(update_stock_daily(resumed, self.clock), update_result(all_days))
            self.assertEqual(update_stock_daily(resumed, self.clock), update_result())
            view = resumed.research(sid)["prices"]
            self.assertEqual([(r["volume"], r["amount"]) for r in view["daily"]], [("32100.00", "293200.00")] * len(all_days))
            self.assertEqual(calls[2:], [("2026-11-26", "2026-11-26"), ("2026-11-23", "2026-11-23")])
            self.clock += timedelta(days=1)
            self.assertEqual(update_stock_daily(resumed, self.clock), update_result(["2026-11-27"]))
            self.assertEqual(calls[4:], [("2026-11-27", "2026-11-27")])
        with app.store.db.read() as c:
            self.assertIsNone(app.store.read(c, "price-gap:" + sid))
            self.assertEqual(app.store.read(c, "api-prices:" + sid)["data"]["turnover_basis"], REPORT_BASIS)
        self.assertEqual(json.loads(Originals(app.store.db).get(old["version"])), old["data"])

    def test_capital_precedes_older_gaps(self):
        app = self.stock_app()
        sid, target = "001234.SZ", "2026-11-25"
        self.old_prices(app, sid, REPORT_BASIS, ["2026-11-23", target], "2026-11-23", "深交所官网个股日行情")
        calls = []
        def fetch(url, limit):
            calls.append("旧段")
            raise StockError("stock_input_invalid", "模拟归档断开")
        def capital(sid, now, bar):
            calls.append(bar["date"])
        item = dict(asset=sid, run="synthetic", kind="price", price_window=dict(
                    first="2026-11-23", last=target, missing=["2026-11-24"]))
        with patch.object(StockSource, "read_url", side_effect=fetch), patch.object(app, "prepare_daily_capital", side_effect=capital):
            with self.assertRaisesRegex(StockError,"模拟归档断开"):
                app.console._update_stock_price(item, self.clock)
        self.assertEqual(calls, [target, "旧段"])

    def test_daily_saved_target_and_earlier_gap_remain_separate(self):
        app = self.stock_app()
        sid = "001234.SZ"
        self.old_prices(app, sid, None, ["2026-11-23", "2026-11-25"], "2026-11-23", "深交所官网个股日行情")
        target = "2026-11-26"
        item = dict(run="isolated", asset=sid, kind="price", price_window=dict(first=target,last=target,missing=[target]))
        def fetch(url, limit):
            query = parse_qs(urlsplit(url).query)
            self.assertEqual([query[k][0] for k in ("txtBeginDate","txtEndDate")], [target]*2)
            return canonical(quote_table(sid[:6],target,target))
        with (patch.object(StockSource,"read_url",side_effect=fetch) as send,
              patch.object(app,"prepare_daily_capital",return_value=None) as capital):
            app.console._update_stock_price(item, self.clock + timedelta(days=1))
        send.assert_called_once()
        capital.assert_called_once()
        self.assertEqual(item["dates"], [target])
        self.assertEqual(item["status"], "updated")
        self.assertIn("待发布", item["note"])
        with app.store.db.read() as c:
            self.assertEqual(app.store.read(c,"api-prices:"+sid)["through"], "2026-11-25")
            self.assertEqual(app.store.read(c,"price-gap:"+sid)["missing"], ["2026-11-24"])
        reason = app.details(sid)["reason"]
        self.assertIn(target,reason)
        self.assertIn("2026-11-25",reason)

    def test_checked_new_day_while_gap_remains_preserves_original_chart_for_replay(self):
        from pmi.market_data.stock_lookup.exchange_capital import METHOD
        app = self.stock_app()
        sid, published, missing, target = "001234.SZ", "2026-11-23", "2026-11-24", "2026-11-25"
        old = self.old_prices(app, sid, REPORT_BASIS, [published], published, "深交所官网个股日行情")
        old.update(calendar_checked=True, values=[])
        with app.store.transaction() as c:
            app.store.write(c, "api-prices:" + sid, old)
            app.store.write(c, "api-job:" + sid, dict(as_of=published, price_day=published, materials=[]))
            for on in [published, target]:
                app.store.write(c, f"api-total-shares:{sid}:{on}", dict(stock_id=sid, date=on, shares=100000,
                    sources=[dict(object_id="合成回执")], method=METHOD, proof="合成股本"))
        def read_during_save(bar):
            view = app.research(sid)
            self.assertEqual(view["valuation"]["date"], target)
            self.assertEqual(view["valuation"]["cap"], "920000.00")
            self.assertEqual(app.quotes([sid], quick=True)["items"][0]["date"], target)
            with app.store.db.read() as c:
                self.assertEqual(app.store.read(c, "api-job:" + sid)["price_day"], published)
                self.assertIsNone(app.store.read(c, "price-gap:" + sid))
        with patch.object(StockSource, "read_url", return_value=canonical(quote_table(sid[:6],target,target))):
            with self.assertRaisesRegex(StockError, missing):
                app.prepare_daily_price(sid, self.clock, window=(target,target), allowed_dates=[target],
                                        on_target=read_during_save)
        current = app.research(sid)
        self.assertEqual([r["end"] for r in current["prices"]["daily"]], [published, target])
        self.assertIsNone(current["prices"]["daily"][-1]["change"])
        self.assertEqual(current["valuation"]["cap"], "920000.00")
        self.assertIsNone(current["prices"]["version"])
        past = app.research(sid, as_of=target)
        self.assertEqual(past["prices"]["version"], old["version"])
        self.assertEqual((past["valuation"]["date"], past["valuation"]["cap"]), (published, "1000000"))
        with app.store.db.read() as c:
            self.assertEqual(app.store.read(c, "api-prices:" + sid), old)
            self.assertEqual(app.store.read(c, "price-gap:" + sid)["missing"], [missing])
        # 模拟未能写下缺日摘要就退出，且此前没有单股订单。
        with app.store.transaction() as c:
            c.execute("DELETE FROM state WHERE domain_id=? AND key IN (?,?)",
                      ("stock-lookup-v1", "price-gap:" + sid, "api-job:" + sid))
        reopened = StructuredStockLookup(app.store.db, app.source, catalog_root=app.catalog_root)
        self.addCleanup(reopened.close)
        self.assertEqual(reopened.research(sid)["valuation"]["cap"], "920000.00")
        self.assertEqual(reopened.quotes([sid], quick=True)["items"][0]["date"], target)
        self.assertEqual(reopened.research(sid, as_of=target)["valuation"]["date"], published)

    def test_console_interruption_after_share_commit_keeps_target_across_restart(self):
        app = self.stock_app()
        app.source = StockSource(app.source.root, hosts=(*app.source.hosts, "disc.static.szse.cn"))
        sid, old_day, target = "001234.SZ", "2026-11-16", "2026-11-25"
        old = self.old_prices(app, sid, REPORT_BASIS, [old_day], old_day, "深交所官网个股日行情")
        old.update(calendar_checked=True, values=[])
        with app.store.transaction() as c:
            app.store.write(c, "api-prices:" + sid, old)
        days = exchange_sessions("SZ", day("2026-11-17"), day(target))
        item = dict(run="isolated", asset=sid, kind="price",
                    price_window=dict(first=days[0], last=target, missing=days))
        def fetch(url, limit):
            q = parse_qs(urlsplit(url).query)
            if q.get("secCode") == [sid[:6]]:
                return canonical(dict(lastDate=target, data=[dict(now_zgb="2.00")]))
            if q["txtEndDate"][0] != target:
                raise InterruptedError("隔离中止")
            return canonical(quote_table(sid[:6], q["txtBeginDate"][0], target))
        with patch.object(StockSource, "read_url", side_effect=fetch):
            with self.assertRaises(InterruptedError):
                app.console._update_stock_price(item, self.clock)
        self.assertEqual(item["capital_saved"], target)
        reopened = StructuredStockLookup(app.store.db, app.source, catalog_root=app.catalog_root)
        self.addCleanup(reopened.close)
        with reopened.store.db.read() as c:
            self.assertIsNone(reopened.store.read(c, "price-gap:" + sid))
            self.assertIsNone(reopened.store.read(c, "api-job:" + sid))
            self.assertEqual(reopened.store.read(c, "api-prices:" + sid), old)
        current = reopened.research(sid)["valuation"]
        self.assertEqual((current["date"], current["cap"]), (target, "1840000000.00"))
        self.assertEqual(reopened.quotes([sid], quick=True)["items"][0]["date"], target)
        self.assertEqual(reopened.research(sid, as_of=target)["valuation"]["date"], old_day)

    def test_daily_never_contacts_older_gap(self):
        app = self.stock_app()
        sid = "001234.SZ"
        self.old_prices(app, sid, None, ["2026-11-23", "2026-11-25"], "2026-11-23", "深交所官网个股日行情")
        with app.store.db.read() as c:
            daily = price_fill_dates(app.store, c, sid, self.clock, "daily")
            history = price_fill_dates(app.store, c, sid, self.clock, "history")
        self.assertEqual(daily, ("2026-11-25", "2026-11-25", (), 1))
        def fetch(url, limit):
            query = parse_qs(urlsplit(url).query)
            self.assertEqual([query[k][0] for k in ("txtBeginDate", "txtEndDate")], ["2026-11-24"]*2)
            return canonical(quote_table(sid[:6], "2026-11-24", "2026-11-24"))
        with patch.object(StockSource, "read_url", side_effect=fetch) as send:
            daily_update = app.prepare_daily_price(sid, self.clock, window=daily[:2])
            send.assert_not_called()
            self.assertFalse(daily_update.days)
            full = app.prepare_daily_price(sid, self.clock, window=history[:2])
            self.assertEqual(full.added_days, ("2026-11-24",))
            send.assert_called_once()

    def test_shenzhen_reuses_legacy_report_and_checks_dates_before_latest(self):
        """同口径旧报表的最新日已在库，中间漏一天也只补那一天。"""
        app = self.stock_app()
        sid = "001234.SZ"
        self.old_prices(app, sid, None, ["2026-11-23", "2026-11-25"], "2026-11-23", "深交所官网个股日行情")
        late = True
        def fetch(url, limit):
            q = parse_qs(urlsplit(url).query)
            self.assertEqual([q[k][0] for k in ("txtBeginDate", "txtEndDate")], ["2026-11-24"] * 2)
            if late:
                raise StockError("stock_input_invalid", "缺日的报表尚未发布")
            return canonical(quote_table(sid[:6], "2026-11-24", "2026-11-24"))
        with patch.object(StockSource, "read_url", side_effect=fetch) as get:
            self.assertEqual(update_stock_daily(app, self.clock)["result"], "failed")
            for as_of in (None, "2026-11-25"):
                chart = app.research(sid, as_of=as_of)["prices"]
                self.assertIsNone(chart["daily"][-1]["change"])
                self.assertIsNone(chart["daily"][-1]["change_pct"])
                self.assertEqual((chart["weekly"], chart["monthly"]), ([], []))
            late = False
            self.assertEqual(update_stock_daily(app, self.clock), update_result(["2026-11-24"]))
            self.assertEqual(update_stock_daily(app, self.clock), update_result())
            self.assertEqual(get.call_count, 2)
            self.assertEqual(len(app.research(sid)["prices"]["weekly"]), 1)

    def test_shenzhen_reuses_rows_from_a_wider_saved_report(self):
        """早期订单的报表范围与本次不同，也能复用重叠的交易日。"""
        app = self.stock_app()
        sid, listed = "001234.SZ", "2026-11-23"
        doc = self.root / "listing.json"
        put(doc, {"listing": listed})
        self.old_prices(app, sid, DAY_K_BASIS, [listed], listed, "深交所官网个股日 K")
        prior = "2026-11-24"
        url = HISTORY + "?SHOWTYPE=JSON&CATALOGID=1815_stock_snapshot&TABKEY=tab1&txtDMorJC=001234&txtBeginDate=2026-11-20&txtEndDate=" + prior
        raw = canonical(quote_table(sid[:6], "2026-11-20", prior))
        with app.store.transaction() as conn:
            source = Originals(app.store.db).put(raw)
            app.store.write(conn, "exchange-usage:" + sid + ":" + prior, 1)
            key = "report-input:" + digest([sid, prior, "szse-periodic", url])
            ref = app.store.write(conn, key, dict(files=[dict(url=url, object_id=source)], reusable=False))
            conn.execute("INSERT INTO document_original VALUES (?,?)", (ref, source))
        def fetch(url, limit):
            q = parse_qs(urlsplit(url).query)
            self.assertEqual([q[k][0] for k in ("txtBeginDate", "txtEndDate")], ["2026-11-25"] * 2)
            return canonical(quote_table(sid[:6], "2026-11-25", "2026-11-25"))
        with patch.object(StockSource, "read_url", side_effect=fetch) as get, patch(
                "pmi.market_data.stock_lookup.listing.listing_for", return_value=(day(listed), "https://www.szse.cn/test/listing", doc)):
            self.assertEqual(update_stock_daily(app, self.clock), update_result([listed, prior, "2026-11-25"]))
            get.assert_called_once()

    def test_shenzhen_same_day_retry_starts_with_latest_gap_even_after_a_pause(self):
        app = self.stock_app()
        sid, listed, target = "001234.SZ", "2026-10-19", "2026-12-10"
        self.clock = self.clock.replace(month=12, day=10)
        document = self.root / "listing.json"
        put(document, {"listing": listed})
        calls = []
        broken = True

        def fetch(url, limit):
            query = parse_qs(urlsplit(url).query)
            first, last = (query[k][0] for k in ("txtBeginDate", "txtEndDate"))
            calls.append((first, last))
            if broken:
                return b"[]"
            return canonical(quote_table(sid[:6], first, last))

        with patch.object(StockSource, "read_url", side_effect=fetch), patch(
            "pmi.market_data.stock_lookup.listing.listing_for",
            return_value=(day(listed), "https://www.szse.cn/test/listing", document)
        ):
            with self.assertRaises(StockError):
                app.prepare_daily_price(sid, self.clock)
            with app.store.db.read() as c:
                gap = app.store.read(c, "price-gap:" + sid)
            self.assertTrue(any(r.get("paused") for r in gap["failed_ranges"]))
            self.assertIn(target, gap["missing"])
            self.assertEqual(calls[0], ("2026-12-07", target))
            broken = False
            calls.clear()
            update = app.prepare_daily_price(sid, self.clock, window=(listed, target))
            self.assertEqual(calls[0], ("2026-12-07", target))
            with app.store.transaction() as c:
                publish_prices(app.store, c, sid, update)
            calls.clear()
            app.prepare_daily_price(sid, self.clock)
            self.assertEqual(calls, [])
            app.prepare_daily_price(sid, self.clock + timedelta(days=1))
            self.assertEqual(calls, [("2026-12-11", "2026-12-11")])

    def test_shenzhen_routes_by_official_boundary(self):
        """官网调整归档分界后，老日期按天查归档，新日期按不超过五个自然日查现行表。"""
        app = self.stock_app()
        sid, boundary = "001234.SZ", "2025-11-04"
        # 只有该时点前后的行情缺失，从旧归档分界的后一日开始。
        listed = day("2025-11-03")
        document = self.root / "listing.json"
        put(document, {"listing": str(listed)})
        seen = []
        def fetch(url, limit):
            q = parse_qs(urlsplit(url).query)
            catalog, start = q["CATALOGID"][0], q["txtBeginDate"][0]
            end = q.get("txtEndDate", [start])[0]
            self.assertTrue(catalog == CURRENT and 0 <= (day(end) - day(start)).days <= 4 or catalog == ARCHIVE and end == start)
            seen.append((catalog, start, end))
            data = quote_table(sid[:6], start, end, catalog, boundary=boundary if catalog == ARCHIVE else None)
            rows = data[0]["data"]
            rows[:] = [r for r in rows if (r["jyrq"] <= boundary) == (catalog == ARCHIVE)]
            data[0]["metadata"]["recordcount"] = len(rows)
            return canonical(data)
        self.clock = self.clock.replace(year=2025, month=11, day=10)
        with patch.object(StockSource, "read_url", side_effect=fetch), patch(
                "pmi.market_data.stock_lookup.listing.listing_for", return_value=(listed, "https://www.szse.cn/test/listing", document)):
            price = app.prepare_daily_price(sid, self.clock)
            self.assertEqual(price.days, tuple(exchange_sessions("SZ", listed, self.clock.date())))
        self.assertEqual(seen, [(CURRENT, "2025-11-06", "2025-11-10"), (CURRENT, "2025-11-03", "2025-11-05"),
                                (ARCHIVE, "2025-11-03", "2025-11-03"), (ARCHIVE, "2025-11-04", "2025-11-04")])

    def test_shenzhen_bad_legacy_receipt_can_be_corrected(self):
        """旧报表有坏值或同日两份原件不一致，两次重试都能请求缺日，正确的旧行继续复用。"""
        app = self.stock_app()
        sid, start, end = "001234.SZ", "2026-11-23", "2026-11-25"
        old = self.old_prices(app, sid, DAY_K_BASIS, [start], start, "深交所官网个股日 K")
        originals = []
        with app.store.transaction() as c:
            app.store.write(c, "exchange-usage:" + sid + ":" + end, 2)
            for first in (start, "2026-11-24"):
                report = quote_table(sid[:6], first, end)
                for row in report[0]["data"]:
                    if row["jyrq"] == "2026-11-24":
                        row["zg"] = "1.00"
                    if row["jyrq"] == end and first != start:
                        row["cjgs"] = "5.00"
                raw = canonical(report)
                source = Originals(app.store.db).put(raw)
                originals.append((source, raw))
                url = HISTORY + "?SHOWTYPE=JSON&CATALOGID=1815_stock_snapshot&TABKEY=tab1&txtDMorJC=001234&txtBeginDate=" + first + "&txtEndDate=" + end
                key = "report-input:" + digest([sid, end, "szse-periodic", url])
                ref = app.store.write(c, key, dict(files=[dict(url=url, object_id=source)], reusable=first != start))
                c.execute("INSERT INTO document_original VALUES (?,?)", (ref, source))
        calls = []
        def fetch(url, limit):
            q = parse_qs(urlsplit(url).query)
            calls.append((q["txtBeginDate"][0], q["txtEndDate"][0]))
            if len(calls) == 1:
                raise StockError("stock_input_invalid", "官方更正还未取得")
            return canonical(quote_table(sid[:6], *calls[-1]))
        with patch.object(StockSource, "read_url", side_effect=fetch):
            self.assertEqual(update_stock_daily(app, self.clock)["result"], "failed")
            with app.store.db.read() as c:
                self.assertEqual(app.store.read(c, "api-prices:" + sid), old)
                self.assertEqual(app.store.read(c, "price-gap:" + sid)["missing"], ["2026-11-24", end])
            self.assertEqual(update_stock_daily(app, self.clock), update_result([start, "2026-11-24", end]))
            self.assertEqual(update_stock_daily(app, self.clock), update_result())
        self.assertEqual(calls, [("2026-11-24", end)] * 2)
        for ref, raw in originals:
            self.assertEqual(Originals(app.store.db).get(ref), raw)

    def test_shanghai_partial_chart_and_across_day_resume(self):
        """沪市首次缺一天先展示实际取得的日 K，第二天只补中间缺日和新增日期。"""
        app = self.stock_app()
        sid, listed = "601232.SH", "2026-11-23"
        document = self.root / "listing.json"
        put(document, {"listing": listed})
        windows = []
        def fetch(url, limit):
            q = parse_qs(urlsplit(url).query)
            start, end = (datetime.strptime(q[k][0], "%Y%m%d").date() for k in ("begin", "end"))
            windows.append((str(start), str(end)))
            rows = [[int(on.replace("-", "")), 10, 11, 9, 10, 100, 1000] for on in exchange_sessions("SH", start, end)
                    if len(windows) != 1 or on != "2026-11-24"]
            return canonical(dict(code=sid[:6], begin=0, end=len(rows), total=len(rows), kline=rows))
        with patch.object(StockSource, "read_url", side_effect=fetch), patch(
                "pmi.market_data.stock_lookup.listing.listing_for", return_value=(day(listed), "https://www.sse.com.cn/test/listing", document)):
            with self.assertRaisesRegex(StockError, "待补 1 天（2026-11-24）"):
                app.prepare_daily_price(sid, self.clock)
            detail = app.research(sid)
            self.assertEqual([r["end"] for r in detail["prices"]["daily"]], [listed, "2026-11-25"])
            self.assertIsNone(detail["prices"]["daily"][-1]["change"])
            # 日 K 的整段发布仍待补。同日收盘原值可用，股数和各估值分母各自判断。
            self.assertEqual((detail["valuation"]["date"], detail["valuation"]["close"]), ("2026-11-25", "10"))
            self.assertIsNone(detail["valuation"]["cap"])
            self.assertTrue(all(item["value"] is None for item in detail["valuation"]["items"]))
            with app.store.db.read() as c:
                self.assertIsNone(app.store.read(c, "api-prices:" + sid))
            # 模拟写完分段、还未记下失败提示时退出。盘后名单按实际行情判断。
            with app.store.transaction() as c:
                c.execute("DELETE FROM state WHERE domain_id=? AND key=?", ("stock-lookup-v1", "price-gap:" + sid))
            recovered = app.research(sid)
            self.assertEqual(recovered["prices"]["daily"], detail["prices"]["daily"])
            self.assertEqual(recovered["valuation"]["close"], "10")
            self.assertEqual(app.research(sid, as_of="2026-11-22")["prices"]["daily"], [])
            price = next(p for p in app.details(sid)["materials"] if p["kind"] == "prices")
            self.assertEqual((price["count"], price["coverage"]), (2, "partial"))
            with app.store.db.read() as c:
                self.assertIsNone(app.store.read(c, "api-prices:" + sid))
            self.clock += timedelta(days=1)
            self.assertEqual(update_stock_daily(app, self.clock), update_result(exchange_sessions("SH", day(listed), self.clock.date())))
            self.assertEqual(next(p["state"] for p in app.details(sid)["materials"] if p["kind"] == "prices"), "ready")
        self.assertEqual(windows, [(listed, "2026-11-25"), ("2026-11-26", "2026-11-26"), ("2026-11-24", "2026-11-24")])

    def test_beijing_first_download_and_following_gaps(self):
        """北市首单核对换码，续补带日期。旧响应不能冒充新收盘，已经保存的日子不覆盖。"""
        app = self.stock_app()
        sid, old = "920234.BJ", "830234"
        mapping = "<table><tr><th>序号</th><th>证券简称</th><th>上市日期</th><th>旧代码</th><th>新代码</th></tr>" \
                  "<tr><td>1</td><td>北地研究</td><td>2026/11/24</td><td>830234</td><td>920234</td></tr></table>"
        calls = []
        mismatch = True
        dates = ["20261123", "20261124", "20261125"]
        def fetch(url, limit, *, before_send=None):
            if before_send:
                before_send()
            calls.append(url)
            if url == MAPPING:
                return mapping.encode()
            self.assertIn("/920234.do", url)
            rows = [dict(jsrq=d, zqdm=old if d < "20261125" else sid[:6], jrkp=10, drzd=11, drzx=9, jrsp=10, cjl=233, cjje=2330)
                    for d in dates]
            if "20261127" in dates:
                rows[1]["jrsp"] = 11  # 随整段返回的历史变化不能改写已发布行情
            return b"wolfBars(" + canonical(dict(status=0, code="999999" if mismatch else sid[:6], data=rows)) + b");"
        with patch.object(StockSource, "read_exchange_browser", side_effect=fetch), patch.object(
                StockSource, "read_url", side_effect=AssertionError("不应访问其他来源")):
            with self.assertRaisesRegex(StockError, "证券代码"):
                app.prepare_daily_price(sid, self.clock)
            with app.store.db.read() as c:
                self.assertIsNone(app.store.read(c, "api-prices:" + sid))
            self.assertEqual(update_stock_daily(app, self.clock), update_result())
            self.assertEqual(len(calls), 2)  # 零条已核实行情的股票仍须由用户启动首单。
            mismatch = False
            first = app.prepare_daily_price(sid, self.clock)
            self.assertEqual(first.days, ("2026-11-24", "2026-11-25"))
            self.assertEqual(first.quote["data"]["previous_code"], old)
            with app.store.transaction() as c:
                publish_prices(app.store, c, sid, first)
            self.assertEqual(update_stock_daily(app, self.clock), update_result())
            self.clock += timedelta(days=2)
            self.assertEqual(update_stock_daily(app, self.clock)["result"], "failed")
            with app.store.db.read() as c:
                self.assertEqual(app.store.read(c, "price-gap:" + sid)["missing"], ["2026-11-26", "2026-11-27"])
                self.assertEqual(app.store.read(c, "api-prices:" + sid), first.quote)
            self.assertIn("begin=20261126&end=20261127", calls[-1])
            with app.store.transaction() as c:
                job = dict(as_of="2026-11-27", price_day="2026-11-27", request_id="old", lease=0,
                           materials=[dict(kind="prices", state="failed", coverage="partial", note="旧收盘尚未核实")])
                app.store.write(c, "api-job:" + sid, job)
            dates.extend(["20261126", "20261127", "20261130"])
            self.assertEqual(update_stock_daily(app, self.clock), update_result(["2026-11-26", "2026-11-27"]))
            self.assertEqual(update_stock_daily(app, self.clock), update_result())
            with app.store.db.read() as c:
                latest = app.store.read(c, "api-prices:" + sid)
                self.assertIsNone(app.store.read(c, "price-gap:" + sid))
                segment = app.store.read(c, "price-segment:" + sid + ":bse_day_k:2026-11-26:2026-11-27")
            self.assertEqual(latest["data"]["rows"][:2], first.quote["data"]["rows"])
            self.assertEqual([r["date"] for r in segment["rows"]], ["2026-11-26", "2026-11-27"])
            self.assertEqual(latest["data"]["rows"][2:], segment["rows"])
            self.assertEqual(app.research(sid)["prices"]["daily"][-1]["end"], "2026-11-27")
            detail = app.details(sid)
            self.assertIn("2026-11-27 已入库", detail["reason"])
            self.assertEqual(detail["materials"][0]["coverage"], "complete")
            self.assertNotIn("旧收盘尚未核实", str(detail))
            with app.store.db.read() as c:
                self.assertEqual(app.store.read(c, "api-job:" + sid), job)
        self.assertEqual(calls.count(MAPPING), 1)
        self.assertEqual(sum("begin=0&end=-1" in url for url in calls), 2)
        self.assertEqual(sum("begin=20261126&end=20261127" in url for url in calls), 2)
        self.assertEqual(len(calls), 5)

    def test_beijing_daily_only_then_replay_omitted_history(self):
        """单日预览只保存允许的日期，随后补历史须可重放随单返回的原件。"""
        app = self.stock_app()
        sid, first, target = "920234.BJ", "2026-11-23", "2026-11-25"
        old = self.old_prices(app, sid, "bse_day_k", [first], first, "北交所官网个股日 K")
        rows = [dict(jsrq=d, jrkp=10, drzd=11, drzx=9, jrsp=11, cjl=100, cjje=1050)
                for d in ("20261123", "20261124", "20261125")]
        raw = b"wolfBars(" + canonical(dict(status=0, data=rows)) + b")"
        def fetch(url, limit, *, before_send):
            self.assertIn("begin=20261125&end=20261125", url)
            before_send()
            return raw
        with patch.object(StockSource, "read_exchange_browser", side_effect=fetch) as request:
            with self.assertRaisesRegex(StockError, "待补 1 天（2026-11-24）"):
                app.prepare_daily_price(sid, self.clock, window=(target, target), allowed_dates=[target])
            request.assert_called_once()
        with app.store.db.read() as c:
            gap = app.store.read(c, "price-gap:" + sid)
            self.assertEqual([r["date"] for r in gap["data"]["rows"]], [first, target])
            self.assertEqual(app.store.read(c, "api-prices:" + sid), old)
        self.assertEqual(app.research(sid)["prices"]["daily"][-1]["close"], "11")
        with patch.object(StockSource, "read_exchange_browser", side_effect=AssertionError("已有同股原件")):
            update = app.prepare_daily_price(sid, self.clock)
            self.assertEqual(update.days, ("2026-11-24", target))
            self.assertEqual(update.quote["data"]["rows"][0], old["data"]["rows"][0])
            with app.store.transaction() as c:
                publish_prices(app.store, c, sid, update)
            self.assertEqual(app.prepare_daily_price(sid, self.clock).days, ())

    def test_beijing_legacy_uses_earlier_official_mapping(self):
        """老版北市行情没有保存上市日期，先从旧订单的官方对照表找回，再判断缺日。"""
        app = self.stock_app()
        sid, on = "920234.BJ", "2026-11-24"
        self.old_prices(app, sid, None, [on, "2026-11-25"], None, "北交所官网个股日 K")
        raw = ("<table><tr><th>序号</th><th>证券简称</th><th>上市日期</th><th>旧代码</th><th>新代码</th></tr>"
               "<tr><td>7</td><td>北地研究</td><td>2026/11/24</td><td>830234</td><td>920234</td></tr></table>").encode()
        with app.store.transaction() as c:
            ref = Originals(app.store.db).put(raw)
            app.store.write(c, "exchange-usage:" + sid + ":" + on, 1)
            key = "report-input:" + digest([sid, on, "bse-periodic", MAPPING])
            revision = app.store.write(c, key, dict(files=[dict(url=MAPPING,object_id=ref)], reusable=True))
            c.execute("INSERT INTO document_original VALUES (?,?)", (revision,ref))
        with patch.object(StockSource, "read_exchange_browser", side_effect=AssertionError("已有上市依据和行情")):
            self.assertEqual(update_stock_daily(app, self.clock), update_result())
            with app.store.db.read() as c:
                data = app.store.read(c, "api-prices:" + sid)["data"]
            self.assertEqual((data["listed_on"], data["previous_code"]), (on, "830234"))
            self.clock += timedelta(days=1)
        with patch.object(StockSource, "read_exchange_browser", return_value=b'wolfBars({"status":0,"data":[]})') as fetch:
            self.assertIn("待补 1 天（2026-11-26）", update_stock_daily(app, self.clock)["failure_reason"])
            fetch.assert_called_once()
            self.assertIn("begin=20261126&end=20261126", fetch.call_args.args[0])

    def test_sequence(self):
        """指数、ETF、个股依次各跑一次，ETF 失败后个股照常运行。"""
        calls = []
        def run(name):
            calls.append(name)
            if name == "etf":
                raise ValueError("隔离故障")
            return update_result()
        with patch.multiple(MarketData, update_index_daily=lambda _: run("index"),
                update_etf_shares=lambda _: run("etf"), update_stock_daily=lambda _: run("stock")):
            results = run_after_close(object.__new__(MarketData))
        self.assertEqual(calls, ["index", "etf", "stock"])
        self.assertEqual([r["result"] for r in results.values()], ["no_new_data", "failed", "no_new_data"])

    def test_manual_and_after_close_share_the_same_request_count(self):
        """个股页正在取行情时盘后不会重拉，两边共用额度，已花完不能再发请求。"""
        app = self.stock_app()
        sid, on = "601232.SH", self.clock.date().isoformat()
        meter = "exchange-usage:" + sid + ":" + on
        job = dict(request_id="manual", requests=1, max_requests=2, as_of=on, lease=int(time()) + 120,
                   materials=[dict(kind="prices", state="downloading")])
        with app.store.transaction() as c:
            app.store.write(c, "api-job:" + sid, job)
            app.store.write(c, meter, 2)
        with patch.object(StockSource, "read_url", side_effect=AssertionError("不应重复下载")) as get:
            with self.assertRaisesRegex(StockError, "正在下载"):
                app.prepare_daily_price(sid, self.clock)
            with self.assertRaisesRegex(StockError, "额度已用完"):
                app._update(sid, "manual", "prices", lambda conn, record, part: count_request(record, {"max_requests": 2}))
            get.assert_not_called()
        with app.store.db.read() as c:
            self.assertEqual(app.store.read(c, meter), 2)

    def test_unconfigured_sources_are_recorded_in_a_writable_database(self):
        """有可写工作库时，没配置来源的两个模块也各自记一条具体失败原因。"""
        database = initialize(self.root)
        market = MarketData(self.root, {OVERVIEW_IDS[0]: True})
        self.addCleanup(market.close_updates)
        for module in ("etf_shares", "stock_daily"):
            result = run_after_close(market, module)[module]
            self.assertEqual(result["result"], "failed")
            self.assertIn("没有开放", result["failure_reason"])
        with database.read() as connection:
            saved = connection.execute("SELECT module, result FROM data_update_record ORDER BY rowid").fetchall()
        self.assertEqual([tuple(row) for row in saved], [("etf_shares", "failed"), ("stock_daily", "failed")])


if __name__ == "__main__":
    unittest.main(verbosity=2)
