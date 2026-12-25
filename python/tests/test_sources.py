"""纯合成响应。每条测试从独立临时空库开始，不启动服务。"""

import gzip
import json
import sqlite3
import tempfile
import unittest
from dataclasses import replace
from datetime import date, datetime
from http.client import IncompleteRead, RemoteDisconnected
from pathlib import Path
from unittest.mock import MagicMock, patch

from pmi.sources import core, exchange, https, mairui, run
from pmi.sources.calendar import sessions
from pmi.sources.fields import Invalid
from pmi.store import facts, initialize, jobs, quota, read, write
from pmi.store.database import BEIJING
from pmi.store.originals import read_original

A, B = date(2024, 1, 2), date(2024, 1, 3)
SID = "000012.SZ"
BAR = dict(t="2024-01-02 00:00:00", o="10.00", h="11", l=9, c=10, a="12345.67", v=12, sf=0, pc=5)
CERTS = (quota.Certificate("合成甲", 1), quota.Certificate("合成乙", 20))


class SourceCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        initialize(self.root)

    def fetch(self, req, data, *, expected="succeeded", **kwargs):
        body = data if isinstance(data, bytes) else json.dumps(data, ensure_ascii=False).encode()
        result = run(self.root, req, lambda *_: body, certificates=CERTS, **kwargs)
        self.assertEqual(result.status, expected, result)
        return result

    def rows(self, table, condition="1"):
        with read(self.root) as db:
            return [dict(r) for r in db.execute(f"SELECT * FROM {table} WHERE {condition}")]


class PrimarySources(SourceCase):
    def test_catalogs_preserve_identity_original_and_reopen(self):
        stock, fund = mairui.catalog("stock"), mairui.catalog("etf")
        raw = b'[{"dm":"000012","jys":"sz","mc":"test"}]'
        self.fetch(stock, raw)
        initialize(self.root)
        self.fetch(stock, raw)
        self.fetch(fund, [dict(dm="510123.SH", jys="sh", mc="原名")])
        self.fetch(mairui.profile("510123.SH"), dict(qc="基金", glr="管理人", gzbd="标的", glfv="0.5%/年",
                                                    tgfl=None, bjjz="基准", fegm="100万份"))
        self.assertEqual(self.rows("stock_catalog")[0]["code"], "000012")
        self.assertEqual(len(self.rows("original_object")), 3)
        with read(self.root) as db:
            self.assertEqual(read_original(db, 1), raw)
        fund, = self.rows("etf_catalog")
        self.assertEqual((fund["name"], fund["manager"], fund["tracking_index"]), ("原名", "管理人", "标的"))
        self.assertEqual(len(self.rows("etf_report_fact")), 5)
        self.assertFalse(self.rows("etf_daily_fact"))

    def test_catalog_errors_and_beijing_disabled(self):
        for dm in ("000012.SH", "12", 12):
            self.fetch(mairui.catalog("stock"), [dict(dm=dm, jys="sz", mc="错")], expected="failed")
        self.assertFalse(self.rows("original_object"))
        for build in (mairui.stock_history, mairui.capital, mairui.nav):
            with self.assertRaisesRegex(Invalid, "北股"):
                build("920001.BJ", A, B)
        with self.assertRaises(Invalid):
            mairui.index_history("000300.SH", A, B)

    def test_catalog_accepts_either_market_field_and_skips_bj(self):
        for kind in ("stock", "etf"):
            req = mairui.catalog(kind)
            self.fetch(req, [dict(dm="000012.sz", mc="仅后缀"), dict(dm="920001.BJ", mc="暂关"),
                             dict(dm="920002", jys="bj", mc="暂关"), dict(dm="600012", jys="SH", mc="仅市场"),
                             dict(dm="600013.SH", jys="", mc="空市场")])
            rows = self.rows(kind + "_catalog")
            self.assertEqual({(r["code"], r["market"]) for r in rows},
                             {("000012", "SZ"), ("600012", "SH"), ("600013", "SH")})
            self.fetch(req, [dict(dm="000012", mc="缺市场")], expected="failed")
            self.fetch(req, [dict(dm="000012.SH", jys="SZ", mc="市场冲突")], expected="failed")

    def test_unadjusted_suspension_and_no_fake_close(self):
        req = mairui.stock_history(SID, A, B)
        self.assertIn("/000012.SZ/d/n?st=20240102&et=20240103", req.url)
        self.fetch(req, [BAR, dict(t="20240103", sf="1.0", v=0, a=0, c=10)])
        traded, paused = self.rows("stock_daily_price")
        self.assertEqual((traded["volume_lots"], traded["amount_yuan"], traded["previous_close"]), ("12", "12345.67", "5"))
        self.assertEqual((paused["sf"], paused["open"], paused["close"], paused["amount_yuan"]), (1, None, None, "0"))
        for bad in (dict(sf=1), dict(sf=2), dict(t="20240106"), dict(t="20240104"), dict(h=8),
                    dict(a=None), dict(dm="111111"), dict(volume_unit="股"), dict(v="-1"), dict(a="NaN")):
            self.fetch(req, [dict(BAR, **bad)], expected="failed")
        self.assertEqual(len(self.rows("original_object")), 1)

    def test_four_indices_calendar_and_units(self):
        self.assertEqual(sessions(date(2027, 2, 4), date(2027, 2, 15)), [date(2027, 2, 4), date(2027, 2, 15)])
        for sid in mairui.INDICES:
            req = mairui.index_history(sid, A, A)
            self.assertIn(f"/hsindex/history/{sid}/d?", req.url)
            self.fetch(req, [BAR])
        rows = self.rows("index_daily_price")
        self.assertEqual(len(rows), 4)
        self.assertEqual({(r["volume_unit"], r["amount_yuan"], r["open"]) for r in rows}, {("手", "12345.67", "10.00")})
        for data in ([BAR, BAR], [dict(BAR, a=0)], [dict(BAR, t="20240101")]):
            self.fetch(req, data, expected="failed")

    def test_pc_is_source_previous_close_and_not_derived(self):
        req = mairui.stock_history(SID, A, B)
        self.fetch(req, [dict(BAR, pc=None), dict(BAR, t=20240103, pc="9.9900", preclose="9.1")])
        first, last = self.rows("stock_daily_price")
        self.assertIsNone(first["previous_close"])
        self.assertEqual((first["close"], last["previous_close"]), ("10", "9.9900"))
        self.fetch(req, [dict(BAR, pc=None, preclose="9.11")])
        self.assertEqual(self.rows("stock_daily_price", "version=2")[0]["previous_close"], "9.11")
        idx = mairui.index_history("399001.SZ", A, B)
        self.fetch(idx, [dict(BAR, pc="10.01"), dict(BAR, t=20240103, pc="9.99")])
        with read(self.root) as db:
            ref = db.execute("SELECT original_id FROM index_daily_price LIMIT 1").fetchone()[0]
            self.assertEqual(json.loads(read_original(db, ref))[1]["pc"], "9.99")
        for request in (req, idx):
            result = self.fetch(request, [dict(BAR, pc="-1.5")], expected="failed")
            self.assertIn("前收", result.reason)

    def test_missing_historical_index_day_is_incomplete(self):
        req = mairui.index_history("000001.SH", A, B)
        result = self.fetch(req, [BAR], expected="incomplete")
        self.assertIn("2024-01-03", result.reason)
        self.assertFalse(self.rows("original_object"))
        self.fetch(req, [BAR, dict(BAR, t=20240103)], retry_of=result.job_id)
        self.assertEqual(len(self.rows("index_daily_price")), 2)

    @patch("pmi.sources.core.datetime")
    def test_intraday_row_is_excluded_and_history_is_reusable(self, clock):
        for req, table in ((mairui.stock_history(SID, A, B), "stock_daily_price"),
                           (mairui.index_history("000001.SH", A, B), "index_daily_price")):
            clock.now.return_value = datetime(2024, 1, 3, 14, 59, tzinfo=BEIJING)
            pending = self.fetch(req, [dict(t="2024-01-03", c=None), BAR], expected="not_published")
            self.assertEqual(pending.count, 1)
            self.assertIn("尚未收盘", pending.reason)
            self.assertEqual([r["as_of_date"] for r in self.rows(table)], [A.isoformat()])
            clock.now.return_value = datetime(2024, 1, 3, 15, tzinfo=BEIJING)
            self.fetch(req, [BAR, dict(BAR, t=20240103)], retry_of=pending.job_id)
            self.assertEqual(len(self.rows(table)), 2)

    @patch("pmi.sources.core.datetime")
    def test_unpublished_today_keeps_725_sessions_but_not_earlier_gaps(self, clock):
        first, today = date(2023, 12, 22), date(2026, 12, 22)
        clock.now.return_value = datetime(2026, 12, 22, 16, tzinfo=BEIJING)
        req = mairui.index_history("399006.SZ", first, today)
        bars = [dict(BAR, t=on.isoformat()) for on in sessions(first, today)[:-1]]
        missing = self.fetch(req, bars[1:], expected="incomplete")
        self.assertIn(first.isoformat(), missing.reason)
        self.assertFalse(self.rows("original_object"))
        pending = self.fetch(req, bars, expected="not_published", retry_of=missing.job_id)
        self.assertEqual(pending.count, 725)
        self.assertIn("尚未发布", pending.reason)
        initialize(self.root)
        self.assertEqual(len(self.rows("index_daily_price")), 725)
        self.assertEqual(len(self.rows("original_object")), 1)
        state = self.rows("jobs", f"job_id={pending.job_id}")[0]
        self.assertEqual((state["status"], state["retryable"]), ("not_published", 1))

    def test_capital_and_finance_filter_on_effective_date_and_period(self):
        req = mairui.capital(SID, A, B)
        self.fetch(req, [dict(bdrq=20231221, zgb=100), dict(bdrq=20240108, plrq=20240102, zgb=200)])
        self.assertEqual([r["total_shares"] for r in self.rows("stock_capital")], ["100"])
        req = mairui.finance(SID, "income", date(2024, 1, 1), date(2024, 6, 30))
        rows = [dict(jzrq=20231231, plrq=20240320, jlr=20), dict(jzrq=20240331, plrq=20240430, jlr=8),
                dict(jzrq=20240930, plrq=20241025, jlr=27)]
        self.fetch(req, rows)
        item, = self.rows("stock_finance_fact")
        self.assertEqual((item["as_of_date"], item["value"]), ("2024-03-31", "8"))
        with read(self.root) as db:
            self.assertEqual(json.loads(read_original(db, item["original_id"])), rows)
        self.fetch(req, rows[:1], expected="not_published")

    def test_capital_baseline_and_disclosure(self):
        req = mairui.capital(SID, A, B)
        self.assertIn("st=19900101", req.url)
        base = dict(bdrq=20231201, plrq="2023-12-05", zgb="1000.00", ysltag="880", xsltgf=20)
        self.fetch(req, [base, dict(base, bdrq=20240103, plrq="2024-01-02", zgb=1100)])
        first, last = self.rows("stock_capital")
        self.assertEqual((first["as_of_date"], first["published_at"], last["total_shares"]),
                         ("2023-12-01", "2023-12-05", "1100"))
        self.fetch(req, [dict(base, zgb=899)], expected="failed")
        self.fetch(req, [dict(base, zgb="1000.1")], expected="failed")

    def test_four_statements_out_of_order_versions_and_optional(self):
        period = date(2023, 12, 31)
        for table, k, unit in (("income", "yyzsr", "元"), ("pershareindex", "jqjzcsyl", "%"),
                               ("balance", "zczj", "元"), ("cashflow", "jyhdcsdxjlxj", "元")):
            req = mairui.finance(SID, table, period, B)
            self.fetch(req, [dict(jzrq=20231231, plrq="2024-04-03", **{k: "-12.3"}),
                             dict(jzrq=20231231, plrq="2024-03-01", **{k: "0"})])
            with read(self.root) as db:
                key = facts.FactKey("SZ", period, SID[:6], table, k)
                latest = facts.latest(db, facts.StockFinance, key, source=req.source)
                past = facts.latest(db, facts.StockFinance, key, source=req.source, cutoff=date(2024, 4, 1))
                self.assertEqual((latest["value"], latest["unit"], past["value"]), ("-12.3", unit, "0"))
        req = mairui.finance(SID, "income", period, B)
        self.fetch(req, [dict(jzrq=20231231, jbmgsy="--", jlr=0)])
        item, = self.rows("stock_finance_fact", "item='jbmgsy'")
        self.assertEqual((item["value"], item["published_at"], item["unit"]), (None, None, "元/股"))
        self.fetch(req, [dict(jzrq=20231231, plrq=20231230, jlr=5)], expected="failed")

    def test_dividend_dates_and_units(self):
        req = mairui.dividends(SID)
        self.fetch(req, [dict(rdate="2023-12-31", sdate=20240403, edate=20240506, cdate=20240507,
                              hdate=None, line="实施", give="0", change=None, send="1.2500")])
        items = {r["item"]: r for r in self.rows("stock_finance_fact")}
        self.assertEqual(items["line"]["text_value"], "实施")
        self.assertEqual(items["cdate"]["text_value"], "2024-05-07")
        self.assertEqual(items["edate"]["text_value"], "2024-05-06")
        self.assertEqual((items["send"]["unit"], items["send"]["value"]), ("元/10股", "1.2500"))
        self.assertIsNone(items["change"]["value"])

    def test_dividend_missing_period_and_early_proposal_are_local(self):
        req = mairui.dividends(SID)
        self.fetch(req, [dict(rdate=20231231, sdate=20231218, line="预案", send="1.25"),
                         dict(rdate="", sdate=20240205, cdate=20240301, line="实施"),
                         dict(sdate="2024-03-06 12:15:00", line="公告"),
                         dict(send="3.00"), dict(rdate="坏日期", line="无效")])
        states = {r["text_value"]: r for r in self.rows("stock_finance_fact", "item='line'")}
        self.assertEqual(set(states), {"预案", "实施", "公告"})
        self.assertEqual((states["预案"]["published_at"], states["预案"]["as_of_date"]), ("2023-12-18", "2023-12-31"))
        self.assertEqual((states["实施"]["kind"], states["实施"]["as_of_date"]), ("dividend_event", "2024-03-01"))
        self.assertEqual(states["公告"]["as_of_date"], "2024-03-06")
        self.assertEqual(len(self.rows("stock_finance_fact", "item='send'")), 1)
        self.fetch(req, [dict(send=3)], expected="failed")

    def test_nav_decimal_null_currency_and_dates(self):
        req = mairui.nav("159123.SZ", A, B)
        self.assertTrue(req.url.endswith("/jj/lsjz/159123?st=20240102&et=20240103"))
        self.fetch(req, b'[{"t":"2023-12-29","dwjz":1},{"t":"20240102","dwjz":1e-7,"ljjz":1.2000},'
                        b'{"jzrq":20240103,"dwjz":"1.012345678901234567890123456789","currency":"CNY"}]')
        first, last = self.rows("etf_daily_fact")
        self.assertEqual((first["unit_nav"], first["currency"], first["cumulative_nav"]), ("0.0000001", None, "1.2000"))
        self.assertEqual((last["currency"], last["unit_nav"]), ("CNY", "1.012345678901234567890123456789"))
        self.assertIsNone(last["published_at"])
        for bad in (dict(dwjz=0), dict(dwjz=None), dict(dwjz=1, jzrq=20240103)):
            self.fetch(req, [dict(t=20240102, **bad)], expected="failed")

    def test_charged_before_send_failure_and_manual_retry_after_restart(self):
        req = mairui.stock_history(SID, A, B)
        observed = []

        def transport(_, alias):
            observed.append((alias, sum(row["used"] for row in self.rows("quota_usage"))))
            raise TimeoutError("合成私密字段")

        failed = run(self.root, req, transport, certificates=CERTS)
        self.assertEqual(observed, [("合成甲", 1)])
        self.assertIn("超时", failed.reason)
        self.assertFalse(self.rows("original_object"))
        initialize(self.root)
        retry = self.fetch(req, [BAR], retry_of=failed.job_id)
        first, second = self.rows("jobs")
        self.assertEqual((first["status"], second["retry_of"], second["job_id"]), ("failed", first["job_id"], retry.job_id))
        self.assertEqual((second["cert_alias"], second["bypass_failure_cache"]), ("合成乙", 1))
        self.assertNotIn("合成私密字段", str(first))
        self.assertEqual(sum(r["used"] for r in self.rows("quota_usage")), 2)
        result = run(self.root, req, transport, certificates=CERTS[:1])
        self.assertEqual((result.status, len(observed)), ("quota_paused", 1))

    def test_errors_not_published_and_rollback(self):
        req = mairui.stock_history(SID, A, B)
        self.fetch(req, [], expected="not_published")
        for raw, reason in ((b"{", "JSON"), (b"", "空响应"), (b'{"code":403,"msg":"x"}', "403"),
                            ([BAR, dict(BAR, t=20240103, a=-2)], "成交额")):
            failed = self.fetch(req, raw, expected="failed")
            self.assertIn(reason, failed.reason)
        self.assertFalse(self.rows("original_object"))
        self.assertFalse(self.rows("stock_daily_price"))

    @patch("pmi.sources.core.HTTPSConnection")
    def test_no_redirect_or_credential_echo(self, connection):
        req = mairui.catalog("stock")
        response = connection.return_value.getresponse.return_value
        response.status = 302
        sender = lambda request, alias: https(request, alias, credential=lambda _: "synthetic-only")
        failed = run(self.root, req, sender, certificates=CERTS)
        self.assertIn("302", failed.reason)
        self.assertEqual(connection.return_value.request.call_count, 1)
        response.status = 200
        response.getheader.return_value = None
        response.read.return_value = b'[{"dm":"000012","jys":"sz","mc":"synthetic-only"}]'
        failed = run(self.root, req, sender, certificates=CERTS)
        self.assertIn("回显", failed.reason)
        self.assertNotIn("synthetic-only", str(self.rows("jobs")))
        self.assertFalse(self.rows("original_object"))


class RequestHandling(SourceCase):
    @staticmethod
    def send(req, alias):
        return https(req, alias, credential=lambda _: "synthetic")

    @staticmethod
    def connection(*, closing=False):
        conn = MagicMock()
        response = conn.getresponse.return_value
        response.status = 200
        response.getheader.return_value = None
        response.will_close = closing
        response.read.return_value = b"ok"
        return conn

    @patch("pmi.sources.core.HTTPSConnection")
    def test_keep_alive_separates_hosts_ports_and_tasks(self, connect):
        first, other, port, fresh = [self.connection() for _ in range(4)]
        connect.side_effect = [first, other, port, fresh]
        req = exchange.turnover("SZ", A)
        with core.https_session():
            https(req, None)
            https(exchange.turnover("BJ", A), None)
            https(replace(req, url="https://www.szse.cn:8443/test"), None)
            https(replace(req, url="https://www.szse.cn:443/other"), None)
            self.assertEqual(connect.call_count, 3)
            self.assertEqual(first.request.call_count, 2)
            for conn in (first, other, port):
                conn.close.assert_not_called()
        for conn in (first, other, port):
            conn.close.assert_called_once()
        with self.assertRaises(InterruptedError), core.https_session():
            https(req, None)
            raise InterruptedError
        fresh.request.assert_called_once()
        fresh.close.assert_called_once()

    @patch("pmi.sources.core.HTTPSConnection")
    def test_keep_alive_drops_closed_or_broken_connection_without_retry(self, connect):
        closed, stale, fresh = self.connection(closing=True), self.connection(), self.connection()
        connect.side_effect = [closed, stale, fresh]
        req = exchange.turnover("SZ", A)
        with core.https_session():
            https(req, None)
            closed.close.assert_called_once()
            https(req, None)
            stale.getresponse.side_effect = RemoteDisconnected()
            with self.assertRaises(RemoteDisconnected):
                https(req, None)
            self.assertEqual(stale.request.call_count, 2)
            stale.close.assert_called_once()
            self.assertEqual(connect.call_count, 2)
            https(req, None)
            fresh.request.assert_called_once()
        fresh.close.assert_called_once()

    @patch("pmi.sources.core.HTTPSConnection")
    def test_gzip_checks_wire_length_then_limits_decoded_body(self, connection):
        req = mairui.catalog("stock")
        response = connection.return_value.getresponse.return_value
        response.status = 200
        headers = {"Content-Encoding": "GZip"}
        response.getheader.side_effect = headers.get
        body = b'[{"dm":"000012.SZ","mc":"test"}]' + b" " * 4096
        compressed = gzip.compress(body)
        response.read.return_value = compressed
        headers["Content-Length"] = str(len(compressed) + 1)
        wrong = run(self.root, req, self.send, certificates=CERTS)
        self.assertIn("Content-Length", wrong.reason)
        del headers["Content-Length"]
        for broken in (compressed[:-1], b"bad gzip", compressed[:-8] + b"0" * 8):
            response.read.return_value = broken
            failed = run(self.root, req, self.send, certificates=CERTS)
            self.assertIn("gzip", failed.reason)
        with patch.object(core, "MAX_RESPONSE_BYTES", len(body)):
            for oversized in (gzip.compress(body + b" "), compressed + gzip.compress(b" ")):
                response.read.return_value = oversized
                failed = run(self.root, req, self.send, certificates=CERTS)
                self.assertIn("上限", failed.reason)
            self.assertFalse(self.rows("original_object"))
            self.assertFalse(self.rows("stock_catalog"))
            response.read.return_value = compressed
            headers["Content-Length"] = str(len(compressed))
            result = run(self.root, req, self.send, certificates=CERTS)
        self.assertEqual(result.status, "succeeded")
        self.assertEqual(connection.return_value.request.call_args.args[3]["Accept-Encoding"], "identity")
        with read(self.root) as db:
            self.assertEqual(read_original(db, 1), body)

    @patch("pmi.sources.core.HTTPSConnection")
    def test_length_and_bounded_reads(self, connection):
        req = mairui.catalog("stock")
        response = connection.return_value.getresponse.return_value
        response.status = 200
        body = b'[{"dm":"000012.SZ","mc":"test"}]'
        response.getheader.return_value = str(core.MAX_RESPONSE_BYTES + 1)
        result = run(self.root, req, self.send, certificates=CERTS)
        self.assertIn("上限", result.reason)
        response.read.assert_not_called()

        response.getheader.return_value = None
        response.read.return_value = body
        with patch.object(core, "MAX_RESPONSE_BYTES", len(body) - 1):
            result = run(self.root, req, self.send, certificates=CERTS)
            self.assertIn("上限", result.reason)
            response.read.assert_called_once_with(len(body))

        # 即使收到的前半段恰好是合法 JSON，也不能当作完整目录入池。
        response.getheader.return_value = str(len(body) + 1)
        result = run(self.root, req, self.send, certificates=CERTS)
        self.assertIn("Content-Length", result.reason)
        response.read.side_effect = IncompleteRead(body)
        result = run(self.root, req, self.send, certificates=CERTS)
        self.assertIn("截断", result.reason)
        self.assertFalse(self.rows("original_object"))
        self.assertFalse(self.rows("stock_catalog"))

        response.read.side_effect = None
        response.getheader.return_value = str(len(body))
        result = run(self.root, req, self.send, certificates=CERTS, retry_of=result.job_id)
        self.assertEqual(result.status, "succeeded")
        self.assertEqual(len(self.rows("original_object")), 1)

    @patch("pmi.sources.core.HTTPSConnection")
    def test_retry_after_is_visible_and_never_auto_retried(self, connection):
        req = mairui.nav("159123.SZ", A, B)
        response = connection.return_value.getresponse.return_value
        for status, header in ((429, "120"), (503, "Wed, 21 Oct 2026 07:28:00 GMT")):
            response.status = status
            response.getheader.return_value = header
            result = run(self.root, req, self.send, certificates=CERTS)
            self.assertEqual(result.status, "failed")
            response.getheader.assert_called_with("Retry-After")
            self.assertIn(str(status), result.reason)
            self.assertIn("Retry-After", result.reason)
            self.assertIn(header, result.reason)
            self.assertEqual(self.rows("jobs", f"job_id={result.job_id}")[0]["reason"], result.reason)
        response.getheader.return_value = "unsafe-header"
        result = run(self.root, req, self.send, certificates=CERTS)
        self.assertNotIn("unsafe-header", result.reason)
        self.assertNotIn("Retry-After", result.reason)
        self.assertEqual(connection.return_value.request.call_count, 3)
        self.assertEqual(sum(r["used"] for r in self.rows("quota_usage")), 3)
        response.read.assert_not_called()
        self.assertFalse(self.rows("original_object"))

    def test_second_database_error_does_not_replace_first_reason(self):
        req = mairui.catalog("stock")
        db_error = sqlite3.OperationalError("storage full")
        db_error.sqlite_errorname = "SQLITE_FULL"
        with patch("pmi.sources.core.jobs.finish", side_effect=sqlite3.OperationalError("secondary")):
            result = self.fetch(req, b"{", expected="failed")
            self.assertIn("JSON", result.reason)
            self.assertIn("状态未能写入", result.reason)
            with patch("pmi.sources.core.save_original", side_effect=db_error):
                failed = self.fetch(req, [dict(dm="000012.SZ", mc="合成")], expected="failed")
            self.assertIn("SQLITE_FULL", failed.reason)
            self.assertNotIn("secondary", failed.reason)
        self.assertFalse(self.rows("original_object"))
        self.assertEqual(sum(r["used"] for r in self.rows("quota_usage")), 2)
        with write(self.root) as db:
            self.assertEqual(jobs.recover_interrupted(db), 2)
        self.assertEqual({r["status"] for r in self.rows("jobs")}, {"incomplete"})
