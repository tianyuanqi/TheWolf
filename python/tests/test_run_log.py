"""隔离验证日志脱敏、错误定位、轮换与同一任务的实发上限。"""
from contextlib import contextmanager
from io import BytesIO
from urllib.error import HTTPError, URLError
from pathlib import Path
import json
import logging
from tempfile import TemporaryDirectory
from threading import Event
from unittest import TestCase
from unittest.mock import Mock, patch
from uuid import uuid4

from pmi.market_data import run_log
from pmi.market_data.stock_lookup.exchange_capital import PublicationPending
from pmi.market_data.stock_lookup.exchange_inputs import ExchangeInputs
from pmi.market_data.stock_lookup.sources import SourceRequests, StockError, StockSource


class RuntimeLogTest(TestCase):
    @contextmanager
    def runtime(self):
        with TemporaryDirectory() as root:
            directory = Path(root).resolve() / "logs"
            logger = logging.getLogger("pmi.runtime")
            self.assertEqual(logger.handlers, [])
            try:
                run_log.configure(directory)
                yield directory / "backend.log"
            finally:
                for handler in list(logger.handlers):
                    logger.removeHandler(handler)
                    handler.close()

    def test_private_log_filters_arbitrary_text_and_resets_context(self):
        request = str(uuid4())
        with self.runtime() as path:
            with self.assertRaises(StockError):
                with run_log.operation("test", request=request, asset="000123.SZ", url="secret", token="secret"):
                    run_log.event("source.send", host="example.invalid/secret", attempt=1, code="secret/invalid")
                    raise PublicationPending("2026-12-01", "2026-12-02") from RuntimeError("secret")
            run_log.event("done")
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(path.parent.stat().st_mode & 0o777, 0o700)
            log = path.read_text()
            self.assertNotIn("secret", log)
            start, attempt, end, done = map(json.loads, log.splitlines())
            self.assertEqual((start["event"], attempt["request"]), ("job.start", request))
            self.assertEqual((end["state"], end["reported"], end["exception"], end["cause"]),
                             ("failed", "2026-12-01", "PublicationPending", "RuntimeError"))
            self.assertIn("elapsed_ms", end)
            self.assertNotIn("request", done)
            self.assertNotIn("asset", done)

    def test_known_index_codes_only_and_market_identity(self):
        with self.runtime() as path:
            run_log.event("prices.failed", error=ValueError("calendar_uncovered"))
            run_log.event("activity.failed", asset="cn-a-turnover", error=ValueError("private"))
            price, market = map(json.loads, path.read_text().splitlines())
            self.assertEqual(price["code"], "calendar_uncovered")
            self.assertEqual(market["asset"], "cn-a-turnover")
            self.assertNotIn("code", market)
            self.assertNotIn("private", path.read_text())

    def test_rollover_and_link_rejection(self):
        with self.runtime() as path:
            logging.getLogger("pmi.runtime").handlers[0].maxBytes = 128
            for _ in range(20):
                run_log.event("source.retry")
            self.assertEqual(len(list(path.parent.glob("backend.log*"))), 5)
            link = path.parent.parent / "link"
            link.symlink_to(path.parent)
            with self.assertRaises(ValueError):
                run_log.configure(link)

    def test_connect_and_read_errors_keep_the_network_cause_without_the_original_message(self):
        with TemporaryDirectory() as root, self.runtime() as path:
            source = StockSource(Path(root).resolve(), hosts=("transfers.invalid",))
            retries = SourceRequests()
            with (patch("pmi.market_data.stock_lookup.sources.build_opener") as opener,
                  patch.object(retries, "wait")):
                connect = opener.return_value.open
                response = connect.return_value.__enter__.return_value
                response.length = None
                connect.side_effect = [URLError(TimeoutError("secret")), connect.return_value, connect.return_value]
                response.read1.side_effect = [ConnectionResetError("secret"), b"ok", b""]
                value = retries.run("transfers.invalid", lambda: source.read_url("https://transfers.invalid/secret", 50))
            self.assertEqual(value, b"ok")
            log = path.read_text()
            self.assertNotIn("secret", log)
            events = [entry for entry in map(json.loads, log.splitlines()) if entry["event"] == "source.failed"]
            self.assertEqual([(e["stage"], e["cause"]) for e in events],
                             [("connect", "TimeoutError"), ("read", "ConnectionResetError")])

    def test_empty_http_body_stays_in_single_retry_loop(self):
        with TemporaryDirectory() as root:
            source = StockSource(Path(root).resolve(), hosts=("data.invalid",))
            retries = SourceRequests()
            with (patch("pmi.market_data.stock_lookup.sources.build_opener") as opener,
                  patch.object(retries, "wait") as wait):
                response = opener.return_value.open.return_value.__enter__.return_value
                response.status, response.length = 200, None
                response.read1.side_effect = [b"", b"ok", b""]
                value = retries.run("data.invalid", lambda: source.read_url("https://data.invalid/", 50))
                self.assertEqual(value, b"ok")
                self.assertEqual(wait.call_count, 1)
                self.assertEqual(opener.call_count, 2)

    def test_finance_empty_response_preserves_quota_and_log_privacy(self):
        from pmi.market_data.stock_lookup.mairui_finance import MairuiClient
        charge = Mock()
        client = MairuiClient("isolated-marker", charge)
        with (self.runtime() as path, patch.object(client.requests, "wait") as wait,
              patch.object(client.client, "open", side_effect=[
                  BytesIO(b"  "), BytesIO(b""), BytesIO(b"[]")]) as transport):
            self.assertEqual(client.fetch("001234.SZ", "income", "2025-01-01", "2025-12-31"), b"[]")
            self.assertEqual((transport.call_count, charge.call_count, wait.call_count), (3, 3, 2))
            log = path.read_text()
            self.assertNotIn("isolated-marker", log)
            self.assertNotIn("https", log)
            self.assertEqual(log.count('"event":"source.send"'), 3)
            self.assertEqual(log.count('"event":"source.failed"'), 2)
            self.assertIn('"attempt":3', log)
            for event in map(json.loads, log.splitlines()):
                self.assertEqual((event["asset"], event["kind"], event["first"], event["last"]),
                                 ("001234.SZ", "income", "2025-01-01", "2025-12-31"))

    def test_server_errors_spend_the_same_five_sends_and_stop_on_budget(self):
        policy = SourceRequests()
        retryable = [HTTPError("", code, "", {}, None) for code in (408, 502, 503, 504)]
        send = Mock(side_effect=[*retryable, b"received"])
        reserve = Mock()
        with patch.object(policy, "wait") as wait:
            self.assertEqual(policy.run("temporary.invalid", send, reserve=reserve), b"received")
            self.assertEqual((send.call_count, reserve.call_count, wait.call_count), (5, 5, 4))
            reserve.side_effect = [None, StockError("stock_budget", "额度已用完")]
            again = Mock(side_effect=HTTPError("", 500, "", {}, None))
            with self.assertRaisesRegex(StockError, "额度已用完"):
                policy.run("temporary.invalid", again, reserve=reserve)
            again.assert_called_once()

    def test_waiting_for_previous_order_is_interruptible(self):
        host = "timeout.invalid"
        stop = Event()
        retry = SourceRequests(stop)
        with self.runtime() as path, patch.object(retry, "wait"):
            with self.assertRaisesRegex(StockError, "连续断连"):
                retry.run(host, lambda: (_ for _ in ()).throw(TimeoutError()))
            later = SourceRequests(stop)
            with patch.object(stop, "wait", return_value=True):
                with self.assertRaises(InterruptedError):
                    later.run(host, lambda: self.fail("中断时不能再发请求"))
            self.assertIn("source.cooldown", path.read_text())
        SourceRequests._connections.pop((None, host), None)

    def test_rechecks_and_transport_retries_share_one_limit(self):
        sid = "001234.SZ"
        def change(_kind, callback):
            callback(None, dict(requests=0, max_requests=50), None)
            return True
        with (TemporaryDirectory() as root, SourceRequests.order(), patch.object(SourceRequests, "retry_deadline", return_value=0),
              patch.object(SourceRequests, "wait"), patch.object(StockSource, "read_url",
                  side_effect=[TimeoutError(), b"old", b"old", b"old", b"old"]) as send):
            from pmi.market_data.stock_lookup.repository import StockRepository
            from pmi.market_data.storage import Database
            store = StockRepository(Database(Path(root).resolve()))
            source = StockSource(store.db.root, hosts=("example.invalid",))
            def fetch():
                inputs = ExchangeInputs(store, source, dict(stock_id=sid, max_requests=50), change, lambda: None)
                return inputs.fetch("capital", "https://example.invalid/quote", 100, closing_shares=True)
            with self.runtime() as path, run_log.operation("console", kind="price", request=str(uuid4())):
                for _ in range(4):
                    self.assertEqual(fetch(), b"old")
                with self.assertRaisesRegex(StockError, "上限"):
                    fetch()
                run_log.event("item.checked")
                start, *events, end = map(json.loads, path.read_text().splitlines())
                self.assertEqual((start["kind"], end["kind"]), ("price", "price"))
                self.assertEqual({row["event"] for row in events},
                                 {"source.send", "source.failed", "source.retry", "source.received"})
                for row in events:
                    self.assertEqual((row["kind"], row["asset"], row["request"]), ("capital", sid, start["request"]))
            self.assertEqual(send.call_count, 5)
            self.assertEqual(SourceRequests.capital_remaining(sid), 0)
        self.assertEqual(SourceRequests.capital_remaining(sid), 5)
