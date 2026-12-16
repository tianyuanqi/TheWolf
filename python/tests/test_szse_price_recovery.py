"""同主机断连、同日续单与两栏分界。正式传输入口使用隔离替身。"""
from http.client import RemoteDisconnected
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest import TestCase
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

from pmi.market_data import szse_archive
from pmi.market_data.etf_query.daily import sync
from pmi.market_data.etf_query.download import save_batch
from pmi.market_data.etf_query.official import OfficialSources, _sz_records
from pmi.market_data.stock_lookup.exchange_inputs import ExchangeInputs
from pmi.market_data.stock_lookup.market_sources import Material
from pmi.market_data.stock_lookup.price_segments import PriceGap
from pmi.market_data.stock_lookup.repository import StockRepository
from pmi.market_data.stock_lookup.sources import SourceRequests, StockError, StockSource, day, exchange_sessions
from pmi.market_data.stock_lookup.szse import ARCHIVE, CURRENT, HISTORY, SzseReports, read_szse_prices
from pmi.market_data.storage.database import canonical
from pmi.market_data.storage.originals import Originals
from sqlite_fixture import initialize
from test_stock_catalog_manual import quote_table


def stock_table(url, cutoff=None):
    q = parse_qs(urlsplit(url).query)
    first = q["txtBeginDate"][0]
    return quote_table(q["txtDMorJC"][0], first, q.get("txtEndDate", [first])[0],
                       q["CATALOGID"][0], boundary=cutoff)


class ShenzhenRecoveryTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store = StockRepository(initialize(Path(temp.name).resolve()))
        with self.store.transaction() as c:
            self.store.ensure_domain(c)
        self.stop = Event()
        self.clock = self.enterContext(patch("pmi.market_data.stock_lookup.sources.monotonic", return_value=100))
        self.enterContext(patch.object(SourceRequests, "wait"))
        self.transport = self.enterContext(patch("pmi.market_data.stock_lookup.sources.build_opener")).return_value.open
        self.transport.side_effect = RemoteDisconnected("isolated")
        self.meter = dict(requests=0, max_requests=100)
        self.sid = "003456.SZ"
        self.fund = dict(id="159000.SZ", code="159000", market="SZ", name="隔离基金")

    def inputs(self, sid):
        def change(kind, action):
            with self.store.transaction() as c:
                action(c, self.meter, {})
            return True
        plan = dict(market="SZ", stock_id=sid, as_of="2026-12-10", structured=True, max_requests=100)
        return ExchangeInputs(self.store, StockSource(self.store.db.root, hosts=("www.szse.cn",)), plan,
                              change, lambda: None, self.stop)

    def prices(self, inputs, first, last):
        return read_szse_prices(inputs, inputs.plan["stock_id"], day(last), Material(b"", {"price_from":first}))

    def etf(self, reserve):
        job = dict(start="2025-10-27", end="2026-12-10", clicked="2026-12-10", reserve=reserve)
        return list(OfficialSources().collect(self.store, self.fund, job, [], self.stop))

    def _moved_boundary(self, *, late):
        first, last, cutoff = "2025-10-30", "2025-12-05", "2025-11-28"
        requests, refused = [], []
        def send(req, **kwargs):
            q = parse_qs(urlsplit(req.full_url).query)
            catalog, start = q["CATALOGID"][0], q["txtBeginDate"][0]
            requests.append((catalog, start))
            boundary = cutoff if catalog == ARCHIVE and (not late or start != "2025-10-31") else None
            table, = stock_table(req.full_url, boundary)
            if catalog == CURRENT and start <= cutoff:
                refused.extend(r["jyrq"] for r in table["data"])
                table["error"] = "合成报表拒绝该日期"
                table["data"] = []
            return BytesIO(canonical([table]))
        self.transport.side_effect = send
        rows = json.loads(self.prices(self.inputs(self.sid), first, last))["rows"]
        self.assertEqual([row["date"] for row in rows], exchange_sessions("SZ", day(first), day(last)))
        self.assertEqual(requests[:2], [(CURRENT, "2025-12-01"), (ARCHIVE, "2025-10-31")])
        self.assertCountEqual([on for src, on in requests if src == ARCHIVE],
                              exchange_sessions("SZ", day(first), day(cutoff)))
        self.assertEqual(len(refused), 15 if late else 0)
        self.assertEqual(self.meter["requests"], len(requests))
        self.assertEqual(szse_archive.saved_boundary(self.store, "tab1"), day(cutoff))
        self.prices(self.inputs(self.sid), first, last)
        self.assertEqual(len(requests), 26 if late else 23)

    def test_requested_archive_day_identifies_new_boundary_before_rejected_weeks(self):
        self._moved_boundary(late=False)

    def test_late_boundary_recovers_three_rejected_weeks_and_paused_week_in_same_order(self):
        self._moved_boundary(late=True)

    def test_routing_never_fetches_a_probe_outside_selected_dates(self):
        first, last = "2025-10-30", "2025-12-05"
        allowed = ["2025-12-01", "2025-12-05"]
        material = Material(b"", dict(price_from=first, allowed_dates=allowed))
        self.transport.side_effect = lambda req, **kwargs: BytesIO(canonical(stock_table(req.full_url, None)))
        with self.assertRaises(PriceGap) as result:
            read_szse_prices(self.inputs(self.sid), self.sid, day(last), material)
        self.assertEqual([row["date"] for row in result.exception.preview["data"]["rows"]], allowed)
        queries = [parse_qs(urlsplit(call.args[0].full_url).query) for call in self.transport.call_args_list]
        self.assertEqual([q["txtBeginDate"][0] for q in queries], allowed[::-1])
        self.assertTrue(all(q["CATALOGID"] == [CURRENT] for q in queries))

    def test_only_rejected_week_without_older_gaps_uses_one_allowed_day_to_confirm_boundary(self):
        first, last = "2025-11-10", "2025-11-14"
        def response(req, **kwargs):
            table, = stock_table(req.full_url, None)
            if table["metadata"]["catalogid"] == CURRENT:
                table.update(error="已拒绝", data=[])
                if wrong_stock:
                    table["metadata"]["conditions"][0]["defaultValue"] = "000000"
            else:
                table, = stock_table(req.full_url, "2025-11-28")
            return BytesIO(canonical([table]))
        self.transport.side_effect = response
        wrong_stock = True
        with self.assertRaises(PriceGap):
            self.prices(self.inputs(self.sid), first, last)
        self.transport.assert_called_once()
        self.transport.reset_mock()
        wrong_stock = False
        result = self.prices(self.inputs(self.sid), first, last)
        self.assertEqual(len(json.loads(result)["rows"]), 5)
        self.assertEqual(self.transport.call_count, 6)
        self.assertEqual(szse_archive.saved_boundary(self.store, "tab1"), day("2025-11-28"))

    def test_crossing_week_rechecks_only_the_narrower_current_suffix(self):
        first, last, cutoff = "2025-11-10", "2025-11-14", "2025-11-12"
        seen = []
        def response(req, **kwargs):
            q = parse_qs(urlsplit(req.full_url).query)
            catalog, start = q["CATALOGID"][0], q["txtBeginDate"][0]
            end = q.get("txtEndDate", [start])[0]
            seen.append((catalog, start, end))
            table, = stock_table(req.full_url, cutoff if catalog == ARCHIVE else None)
            if catalog == CURRENT and start <= cutoff:
                table.update(error="已拒绝跨界查询", data=[])
            return BytesIO(canonical([table]))
        self.transport.side_effect = response
        result = self.prices(self.inputs(self.sid), first, last)
        self.assertEqual([r["date"] for r in json.loads(result)["rows"]],
                         exchange_sessions("SZ", day(first), day(last)))
        self.assertEqual([v for v in seen if v[0] == CURRENT],
                         [(CURRENT, first, last), (CURRENT, "2025-11-13", last)])
        self.assertCountEqual([start for cat, start, end in seen if cat == ARCHIVE],
                              exchange_sessions("SZ", day(first), day(cutoff)))
        self.assertEqual(len(seen), 5)

    def test_fifty_row_pages_are_complete_and_skip_the_obsolete_split_decision(self):
        inputs = self.inputs(self.sid)
        first, last = "2025-01-01", "2026-11-30"
        reader = SzseReports(self.sid, day(inputs.plan["as_of"]), inputs)
        locator = reader.index_url(self.sid, first, last, 1)
        inputs.remember_split("finance", locator, 439)
        seen = []
        def send(req, **kwargs):
            body = json.loads(req.data)
            page, size = body["pageNum"], body["pageSize"]
            self.assertEqual(body["seDate"], [first, last])
            self.assertEqual(size, 50)
            seen.append(page)
            rows = [dict(secCode=[self.sid[:6]], secName=["合成公司"], annId=n, publishTime=last,
                         title="合成公司2026年半年度报告" if n == 438 else "一般公告",
                         attachPath=f"/disc/disk03/finalpage/{last}/s{n}.pdf")
                    for n in range((page-1)*size, min(439, page*size))]
            return BytesIO(canonical(dict(announceCount=439, data=rows, pageSize=size, pageNum=page)))
        self.transport.side_effect = send
        for _ in range(2):
            row, = reader._window("finance", first, last)
            self.assertTrue(row["evidence"].endswith("s438.pdf"))
            self.assertEqual(reader.window_counts[first, last], 439)
            self.assertEqual(seen, list(range(1, 10)))
        self.assertEqual(len(inputs.stored(locator)), 9)
        self.assertNotIn("report_page_failures", self.meter)

    def test_legacy_announcement_pages_only_use_old_size_for_one_complete_cached_batch(self):
        inputs = self.inputs(self.sid)
        reader = SzseReports(self.sid, day(inputs.plan["as_of"]), inputs)
        first, last = "2026-01-01", "2026-11-30"
        urls = [reader.index_url(self.sid, first, last, n) for n in (1, 2)]
        rows = [dict(secCode=[self.sid[:6]], secName=["合成公司"], annId=i, publishTime=last,
                     title="合成公司2025年年度报告" if i == 100 else "公告",
                     attachPath=f"/disc/disk03/finalpage/{last}/s{i}.pdf") for i in range(101)]
        files = [(url, canonical(dict(announceCount=101, data=rows[n*100:(n+1)*100])))
                 for n, url in enumerate(urls)]
        inputs.save("finance", urls[0], files, "application/json")
        self.assertEqual(len(reader._window("finance", first, last)), 1)
        self.transport.assert_not_called()
        with self.assertRaises(StockError):
            reader.index_page(files[0][1], 1)

    def test_duplicate_or_changed_count_between_pages_cannot_publish(self):
        inputs = self.inputs(self.sid)
        first, last = "2026-01-01", "2026-11-30"
        reader = SzseReports(self.sid, day(inputs.plan["as_of"]), inputs)
        rows = [dict(secCode=[self.sid[:6]], secName=["合成公司"], annId=i, publishTime=last,
                     title="一般公告") for i in range(52)]
        for count, tail, reason in [(51, rows[:1], "重复公告"), (52, rows[50:], "总数发生变化")]:
            self.transport.side_effect = [BytesIO(canonical(dict(announceCount=51, data=rows[:50]))),
                                          BytesIO(canonical(dict(announceCount=count, data=tail)))]
            with self.assertRaisesRegex(StockError, reason):
                reader._window("finance", first, last)
            self.assertIsNone(inputs.stored(reader.index_url(self.sid, first, last, 1)))
        for page, size in ((2, 50), (1, 100), (True, 50)):
            raw = canonical(dict(announceCount=50, data=rows[:50], pageNum=page, pageSize=size))
            with self.assertRaisesRegex(StockError, "页号或页长"):
                reader.index_page(raw, 1)

    def test_disconnect_bounds_stock_and_other_orders_then_a_single_recovery_probe(self):
        stock = self.inputs(self.sid)
        with self.assertRaises(PriceGap) as first:
            self.prices(stock, "2025-10-27", "2026-12-10")
        self.assertEqual((self.transport.call_count, self.meter["requests"]), (5, 5))
        self.assertEqual(first.exception.preview["failed_ranges"][0]["code"], "stock_connection_paused")
        self.assertIn("2025-10-27", first.exception.preview["missing"])
        self.assertIn("2026-12-10", first.exception.preview["missing"])
        url = self.transport.call_args.args[0].full_url
        q = parse_qs(urlsplit(url).query)
        self.assertEqual((q["txtBeginDate"], q["txtEndDate"]), (["2026-12-07"], ["2026-12-10"]))

        other = self.inputs("001234.SZ")
        with self.assertRaises(PriceGap):
            self.prices(other, "2025-10-27", "2026-12-10")
        etf_meter = Mock()
        self.etf(etf_meter)
        etf_meter.assert_not_called()
        self.assertEqual((self.transport.call_count, self.meter["requests"]), (5, 5))
        self.assertEqual(stock.requests.run("independent.test", lambda: b"ok"), b"ok")

        self.clock.return_value += 61
        with SourceRequests.order():
            with self.assertRaises(StockError) as failed:
                self.inputs(self.sid).fetch("prices", url, 10000)
            self.assertIsNone(failed.exception.upstream_status)
            self.assertEqual(self.transport.call_count, 6)
            self.clock.return_value += 61
            with self.assertRaises(StockError):
                self.inputs(self.sid).fetch("capital", url, 10000)
            self.etf(etf_meter)
            etf_meter.assert_not_called()
            self.assertEqual(self.transport.call_count, 6)
        self.transport.side_effect = lambda req, **kw: BytesIO(canonical(stock_table(req.full_url)))
        raw = self.prices(other, "2026-11-30", "2026-12-10")
        self.assertEqual(json.loads(raw)["rows"][-1]["date"], "2026-12-10")
        self.assertEqual((self.transport.call_count, self.meter["requests"]), (8, 8))
        # 刚恢复的最近两段均已保存，再次点击没有行情请求。
        self.prices(self.inputs("001234.SZ"), "2026-11-30", "2026-12-10")
        self.assertEqual(self.transport.call_count, 8)

    def test_etf_outage_shares_one_host_budget_across_prices_notices_and_pcf(self):
        meter = Mock()
        result = self.etf(meter)
        self.assertEqual((self.transport.call_count, meter.call_count), (5, 5))
        self.assertTrue(all(c.args == ("www.szse.cn",) for c in meter.call_args_list))
        issues = [i for batch, _ in result for i in getattr(batch, "issues", ())]
        self.assertTrue(any(i["stage"] == "request" and "断连" in i["reason"] for i in issues))
        with self.assertRaises(PriceGap):
            self.prices(self.inputs(self.sid), "2025-10-27", "2026-12-10")
        self.assertEqual(self.meter["requests"], 0)

    def test_http_response_interrupts_connection_streak_and_expired_budget_prevents_probe(self):
        requests = self.inputs(self.sid).requests
        host = "www.szse.cn"
        drop = Mock(side_effect=RemoteDisconnected())
        reserve = Mock()

        def disconnect(count):
            for _ in range(count):
                with self.assertRaises(StockError) as caught:
                    requests.run(host, drop, attempts=1, reserve=reserve)
            return caught.exception

        self.assertFalse(disconnect(4).stops_source)
        with self.assertRaises(StockError) as server:
            requests.run(host, Mock(side_effect=HTTPError("", 503, "", {}, None)), attempts=1, reserve=reserve)
        self.assertEqual(server.exception.upstream_status, 503)
        self.assertFalse(disconnect(4).stops_source)
        self.assertEqual(requests.run(host, lambda: b"[]", reserve=reserve), b"[]")
        self.assertTrue(disconnect(5).stops_source)
        self.assertEqual((drop.call_count, reserve.call_count), (13, 15))
        self.clock.return_value += 61
        unsent = Mock()
        reserve.side_effect = StockError("stock_budget", "额度已用完")
        with self.assertRaises(StockError) as budget:
            requests.run(host, unsent, reserve=reserve)
        self.assertEqual(budget.exception.code, "stock_budget")
        self.stop.set()
        with self.assertRaises(InterruptedError):
            requests.run(host, unsent, reserve=reserve)
        unsent.assert_not_called()
        self.assertEqual(reserve.call_count, 16)

        self.stop.clear()
        stock = self.inputs(self.sid)
        change = stock._apply
        def cancel_before_accounting(kind, action):
            self.stop.set()
            return change(kind, action)
        stock._apply = cancel_before_accounting
        with self.assertRaises(InterruptedError):
            stock.fetch("prices", HISTORY, 10000)
        self.transport.assert_not_called()
        self.assertEqual(self.meter["requests"], 0)

    def test_disclosure_failure_does_not_pause_prices_or_capital(self):
        from pmi.market_data.stock_lookup.szse import ANNOUNCEMENTS
        with SourceRequests.order(), patch.object(SourceRequests, "wait") as wait:
            self.transport.side_effect = [TimeoutError() for _ in range(5)] + [BytesIO(b"price"), BytesIO(b"capital")]
            with self.assertRaisesRegex(StockError, "连续断连"):
                self.inputs(self.sid).fetch("finance", ANNOUNCEMENTS, 10000, json_body={})
            self.assertEqual(self.inputs(self.sid).fetch("prices", HISTORY, 1000), b"price")
            self.assertEqual(self.inputs(self.sid).fetch("capital", HISTORY, 1000, closing_shares=True), b"capital")
        self.assertEqual(self.meter["requests"], 7)
        self.assertEqual([a.args[0] for a in wait.call_args_list], [.5, 1, 2, 4])
        self.assertEqual([c.kwargs["timeout"] for c in self.transport.call_args_list], [10]*7)

    def test_server_retry_after_still_applies_to_other_channels(self):
        from pmi.market_data.stock_lookup.szse import ANNOUNCEMENTS
        with SourceRequests.order():
            self.transport.side_effect = HTTPError("", 429, "", {"Retry-After":"120"}, None)
            with self.assertRaises(StockError):
                self.inputs(self.sid).fetch("finance", ANNOUNCEMENTS, 10000, json_body={})
            with self.assertRaises(StockError):
                self.inputs(self.sid).fetch("prices", HISTORY, 1000)
        self.assertEqual((self.transport.call_count, self.meter["requests"]), (1, 1))

    def test_legacy_stock_boundary_and_changed_fund_boundary_have_separate_evidence(self):
        inputs = self.inputs(self.sid)
        historic = "2025-10-20"
        url = HISTORY + f"?SHOWTYPE=JSON&CATALOGID={ARCHIVE}&TABKEY=tab1&txtDMorJC={self.sid[:6]}&txtBeginDate={historic}"
        old = canonical(stock_table(url, "2025-11-28"))
        inputs.save("prices", url, [(url, old)], "application/json")
        self.assertEqual(szse_archive.saved_boundary(self.store, "tab1"), day("2025-11-28"))
        self.assertIsNone(szse_archive.saved_boundary(self.store, "tab2"))

        routes = []
        def response(req, **kw):
            q = parse_qs(urlsplit(req.full_url).query)
            catalog, first = q["CATALOGID"][0], q["txtBeginDate"][0]
            routes.append((catalog, first))
            # 交易所随后将分界提前，归档当天明确返回新的分界和零条行情。
            table = stock_table(req.full_url, "2025-11-14" if catalog == ARCHIVE else None)
            if catalog == ARCHIVE and first > "2025-11-14":
                table[0]["data"].clear()
                table[0]["metadata"]["recordcount"] = 0
            return BytesIO(canonical(table))
        self.transport.side_effect = response
        self.prices(inputs, "2025-11-24", "2025-11-25")
        self.assertEqual(routes, [(ARCHIVE, "2025-11-25"), (CURRENT, "2025-11-25"), (CURRENT, "2025-11-24")])
        self.assertEqual(szse_archive.saved_boundary(self.store, "tab1"), day("2025-11-14"))
        with self.store.db.read() as c:
            saved = self.store.read(c,"szse-archive:tab1")
        self.assertEqual(json.loads(Originals(self.store.db).get(saved["original"]))[0]["data"], [])

        on = "2025-11-25"
        def fund_table(locator):
            table = stock_table(locator, "2025-11-26")
            meta = table[0]["metadata"]
            meta["tabkey"] = "tab2"
            meta["cols"]["cjgs"] = "成交量(万份)"
            return canonical(table)
        route = szse_archive.ArchiveRoute(None)
        for batch, _ in _sz_records(fund_table,self.fund,ARCHIVE,on,on,"2026-12-10",route=route):
            with self.store.transaction() as c:
                save_batch(self.store,c,self.fund["id"],batch,list(batch),"2026-12-10")
        self.assertEqual(szse_archive.saved_boundary(self.store, "tab2"), day("2025-11-26"))
        self.assertEqual(szse_archive.saved_boundary(self.store, "tab1"), day("2025-11-14"))
        get = Mock(side_effect=fund_table)
        job = dict(end="2025-11-24", clicked="2026-12-10", wanted_dates={"2025-11-24"})
        batches = list(sync(self.store, self.fund, job, [], self.stop, get, "2025-11-24", "2025-11-24", {"price"}))
        self.assertEqual([r["date"] for batch, _ in batches for r in batch], ["2025-11-24"])
        query = parse_qs(urlsplit(get.call_args.args[0]).query)
        self.assertEqual((query["CATALOGID"], query["TABKEY"], get.call_count), ([ARCHIVE], ["tab2"], 1))
        with self.store.db.read() as c:
            original = self.store.read(c, inputs.key(url))["files"][0]["object_id"]
        self.assertEqual(Originals(self.store.db).get(original), old)

    def test_only_a_route_mismatch_probes_another_catalog(self):
        inputs = self.inputs(self.sid)
        def response(req, **kw):
            table, = stock_table(req.full_url, "2025-10-01")
            if mode == "empty":
                table["data"] = []
                table["metadata"]["recordcount"] = 0
                table["metadata"]["conditions"] = [c for c in table["metadata"]["conditions"] if c["name"] != "txtHistoryMaxDate"]
            else:
                table["data"][0]["zg"] = "1.00"
            return BytesIO(canonical([table]))
        self.transport.side_effect = response
        for mode in ("empty", "bad prices"):
            with self.assertRaises(PriceGap) as result:
                self.prices(inputs, "2025-11-03", "2025-11-06")
            self.assertIn("2025-11-03", result.exception.preview["missing"])
            self.assertEqual(self.transport.call_count, 1)
            self.assertEqual(parse_qs(urlsplit(self.transport.call_args.args[0].full_url).query)["CATALOGID"], [CURRENT])
            self.transport.reset_mock()
        self.assertIsNone(szse_archive.saved_boundary(self.store, "tab1"))

        def wrong_catalog(req, **kw):
            table, = stock_table(req.full_url)
            table["metadata"]["catalogid"] = ARCHIVE
            return BytesIO(canonical([table]))
        self.transport.side_effect = wrong_catalog
        with self.assertRaises(PriceGap) as result:
            self.prices(self.inputs("000789.SZ"), "2025-11-03", "2025-11-06")
        catalogs = [parse_qs(urlsplit(c.args[0].full_url).query)["CATALOGID"][0] for c in self.transport.call_args_list]
        self.assertEqual(catalogs, [CURRENT, ARCHIVE])
        self.assertEqual(result.exception.preview["missing"], ["2025-11-04", "2025-11-05", "2025-11-06"])
