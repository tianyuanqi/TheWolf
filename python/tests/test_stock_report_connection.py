"""真实 HTTP/1.1 解析器配内存套接字，禁止向交易所发包。"""
from http.client import HTTPSConnection
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from pmi.market_data.stock_lookup.sources import SourceRequests, StockError, StockSource, report_connection
from pmi.market_data.stock_lookup.szse import HISTORY


def reply(body=b"ok", *, status=b"200 OK", headers=b"", length=None):
    size = len(body) if length is None else length
    return b"HTTP/1.1 " + status + b"\r\n" + headers + b"Content-Length: %d\r\n\r\n" % size + body


class ReportConnectionTest(TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.source = StockSource(Path(directory).resolve(), hosts=("www.szse.cn",))
        self.enterContext(patch("urllib.request.getproxies", return_value={}))
        self.sockets, self.responses = [], []
        def connect(connection):
            sock = Mock()
            sock.makefile.side_effect = lambda *args, **kwargs: BytesIO(self.responses.pop(0))
            self.sockets.append(sock)
            connection.sock = sock
        self.enterContext(patch.object(HTTPSConnection, "connect", connect))

    def test_same_scope_reuses_only_authenticated_report_host_and_drops_at_end(self):
        self.responses = [reply() for _ in range(5)]
        with report_connection(HISTORY):
            for index in range(3):
                self.assertEqual(self.source.read_url(HISTORY + f"?part={index}", 10), b"ok")
            self.assertEqual(len(self.sockets), 1)
            sock, = self.sockets
            self.assertEqual(sock.sendall.call_count, 3)
            for sent in sock.sendall.call_args_list:
                data = sent.args[0].lower()
                self.assertNotIn(b"connection: close", data)
                self.assertIn(b"referer: https://www.szse.cn/", data)
                self.assertIn(b"accept-encoding: identity", data)
            self.source.read_url("https://www.szse.cn/another", 10)
            self.assertEqual(len(self.sockets), 2)
            sock.close.assert_not_called()
            with self.assertRaises(StockError):
                self.source.read_url(HISTORY.replace("www.szse.cn", "example.invalid"), 10)
        sock.close.assert_called_once()
        with report_connection(HISTORY):
            self.assertEqual(self.source.read_url(HISTORY, 10), b"ok")
        self.assertEqual(len(self.sockets), 3)

    def test_explicit_close_truncation_and_retry_remain_metered(self):
        self.responses = [reply(headers=b"Connection: close\r\n"), reply(length=5), reply()]
        meter = Mock()
        requests = SourceRequests()
        def fetch():
            return requests.run("isolated-stock", lambda: self.source.read_url(HISTORY, 10), reserve=meter)
        with report_connection(HISTORY), patch.object(requests, "wait") as wait:
            self.assertEqual(fetch(), b"ok")
            self.assertEqual(fetch(), b"ok")
            wait.assert_called_once_with(.5)
        self.assertEqual((meter.call_count, len(self.sockets)), (3, 3))

    def test_oversize_empty_redirect_and_limit_drop_connection_without_unmetered_attempts(self):
        self.responses = [reply(b"oversize"), reply(b""), reply(status=b"302 Found", headers=b"Location: https://example.invalid\r\n"),
                          reply(status=b"429 Too Many Requests", headers=b"Retry-After: 120\r\n"), reply()]
        with report_connection(HISTORY):
            for reason in ("超过允许", "空响应", "302", "429"):
                with self.assertRaisesRegex(StockError, reason) as caught:
                    self.source.read_url(HISTORY, 3)
                self.sockets[-1].close.assert_called_once()
            self.assertEqual(caught.exception.retry_after, 120)
            self.assertEqual(self.source.read_url(HISTORY, 3), b"ok")
        self.assertEqual(len(self.sockets), 5)

    def test_proxy_flows_through_standard_handler(self):
        with patch("urllib.request.getproxies", return_value={"https":"http://localhost:3200"}), \
                patch("urllib.request.proxy_bypass", return_value=False), \
                patch("urllib.request.HTTPSHandler.https_open", side_effect=TimeoutError()) as standard, \
                report_connection(HISTORY):
            with self.assertRaises(StockError) as caught:
                self.source.read_url(HISTORY, 10)
        self.assertTrue(caught.exception.connection_failure)
        standard.assert_called_once()
        self.assertFalse(self.sockets)
