"""精简 R3 主线。合成发送端没有网络回退，所有库仅存在于独立临时目录。"""

import json
import subprocess
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from pmi.services import Services, console
from pmi.sources import exchange
from pmi.sources.calendar import sessions
from pmi.store import jobs, quota, read, write
from pmi.store.database import BEIJING

CORE_POOL = ("510050.SH", "510300.SH", "510500.SH", "512100.SH")
STOCK = "000012.SZ"
ETF = "510123.SH"
A, B, C = date(2024, 1, 2), date(2024, 1, 3), date(2024, 1, 4)
CERTS = (quota.Certificate("甲", 2), quota.Certificate("乙", 100))


def bar(on, price=10):
    return dict(t=str(on), o=price, h=price, l=price, c=price, a="123.456", v=1, sf=0, pc="9.8")


def interval(req):
    return sessions(date.fromisoformat(req.params["start"]), date.fromisoformat(req.params["end"]))


class Isolated(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.at = datetime(2024, 1, 3, 18, tzinfo=BEIJING)
        self.calls = []
        self.responses = {}
        self.unexpected = []
        self.net = patch("socket.socket.connect", side_effect=AssertionError("测试禁止联网")).start()
        self.addCleanup(patch.stopall)
        self.app = self.start()

    def tearDown(self):
        self.net.assert_not_called()
        self.assertFalse(self.unexpected, self.unexpected)

    def start(self, certs=CERTS, *, wait=lambda wake, seconds: wake.is_set()):
        return Services(self.root, self.send, certs, clock=lambda: self.at, accounts={"甲": "合成账户"}, wait=wait)

    def send(self, req, alias):
        self.calls.append((req.source, req.target, req.params, alias))
        if req.source in self.responses:
            response = self.responses[req.source]
            if isinstance(response, BaseException):
                raise response
            payload = response(req) if callable(response) else response
        else:
            payload = self.reply(req)
        return payload if isinstance(payload, bytes) else json.dumps(payload).encode()

    def reply(self, req):
        if req.source == "mairui.hslt.list":
            return [dict(dm=STOCK, mc="示例科技", py="SLKJ", ssrq=str(A)),
                    dict(dm="920001.BJ", mc="北股"), dict(dm="600123.SH", mc="仅目录", ssrq=str(A))]
        if req.source == "mairui.fd.list.etf":
            return [dict(dm=sid, mc="合成基金" + sid[:6], py="HCJJ", ssrq=str(A))
                    for sid in (ETF, "510050.SH", "510300.SH", "510500.SH", "512100.SH", "159123.SZ")]
        if req.source in ("mairui.hsstock.history", "mairui.hsindex.history"):
            return [bar(on) for on in interval(req)]
        if req.source == "mairui.hsstock.financial.capital":
            return [dict(bdrq="20231229", plrq="20240102", zgb=1000)]
        if req.source == "mairui.jj.lsjz":
            return [dict(jzrq=str(on), dwjz=2, ljjz=3) for on in interval(req)]
        if req.source == "mairui.jj.jjgk":
            return dict(qc="合成", glr="合成管理人", gzbd="合成基准")
        if req.source == "sse.yunhq":
            data = [[str(on), 2, 3, 1, "2.10", 30, 60] for on in interval(req)]
            return dict(code=req.target[:6], begin=0, end=len(data), total=len(data), kline=data)
        if req.source == "sse.JJGM_SEARCH_L":
            on = req.params["date"]
            return dict(sqlId=exchange.SCALE, result=[dict(SEC_CODE=req.target[:6], STAT_DATE=on,
                                                          TOT_VOL=10 if on == str(A) else 12)])
        self.unexpected.append(req.source)
        raise AssertionError(req.source)

    @property
    def sources(self):
        return [call[0] for call in self.calls]


class Workflow(Isolated):
    def test_cancelled_queue_slot_cannot_start_a_later_retry(self):
        old = self.app.enqueue(self.app.preview_catalog("stock"))
        self.assertEqual(self.app.cancel(old.job_id).status, "cancelled")
        other = self.app.enqueue(self.app.preview_catalog("etf"))
        retry = self.app.enqueue_retry(old.job_id)
        for ticket in (old, other, retry):
            self.app.run_queued(ticket.job_id, ticket.updated_at)
        self.assertEqual(self.sources, ["mairui.fd.list.etf", "mairui.hslt.list"])

    def test_empty_catalog_failure_manual_retry_increment_restart(self):
        app = self.app
        self.assertEqual((app.search(), app.records(), app.inventory().items, app.preview_batch().count),
                         ([], [], [], 0))
        self.assertEqual([b.used for b in app.balances()], [0, 0])
        self.assertFalse(self.calls)
        self.assertEqual(app.update_catalog().status, "succeeded")
        for term in ("00001", "科技", "lkj"):
            self.assertEqual([x.sid for x in app.search(term)], [STOCK])
        self.assertEqual(len(app.search("hcjj")), 6)
        self.assertFalse(app.search("920001"))
        with self.assertRaisesRegex(ValueError, "北股"):
            app.update("920001.BJ")
        app.favorite(STOCK)
        app.visit(STOCK)
        app.visit(STOCK)
        self.assertEqual(app.inventory().catalog_only, 8)
        preview = app.preview(STOCK)
        self.assertEqual((preview.count, preview.estimated_requests), (1, 2))
        self.assertEqual([b.remaining for b in preview.balances], [0, 100])
        self.assertEqual(len(self.calls), 2)
        source = "mairui.hsstock.financial.capital"
        self.responses[source] = TimeoutError()
        failed = app.execute(preview)
        self.assertEqual((failed.status, failed.completed, failed.sent_requests), ("partial", 1, 2))
        self.assertIn("超时", failed.reason)
        self.assertEqual(app.watchlist()[0].traded_on, B)
        self.assertTrue(app.inventory().pending)
        del self.responses[source]
        self.calls.clear()
        done = app.retry(failed.job_id)
        self.assertEqual((done.status, done.completed, done.sent_requests), ("succeeded", 2, 3))
        self.assertEqual(self.sources, [source])
        self.assertEqual(app.details(done.job_id)[-1]["bypass_failure_cache"], 1)
        self.assertEqual([b.used for b in app.balances()], [2, 3])
        self.assertEqual(app.inventory().pending, 0)
        self.assertEqual(app.execute(preview).status, "no_change")
        self.assertEqual(self.sources, [source])
        self.at += timedelta(days=1)
        self.assertEqual([b.used for b in app.balances()], [0, 0])
        self.calls.clear()
        self.assertEqual(app.update(STOCK).sent_requests, 2)
        self.assertEqual(self.calls[0][2], {"start": str(C), "end": str(C)})
        self.assertEqual([c[3] for c in self.calls], ["甲", "甲"])
        self.calls.clear()
        reopened = self.start()
        self.assertEqual(reopened.db_id, app.db_id)
        self.assertEqual(reopened.watchlist("recent"), reopened.watchlist())
        self.assertEqual(reopened.watchlist()[0].traded_on, C)
        self.assertEqual(reopened.stock_detail(STOCK)["valuations"][-1].market_cap, 10000)
        self.assertEqual(reopened.update(STOCK).status, "no_change")
        self.assertEqual(reopened.records()[0].sent_requests, 0)
        reopened.favorite(STOCK, False)
        self.assertFalse(reopened.watchlist())
        self.assertFalse(self.calls)

    def test_failed_catalog_preserves_existing_and_retries_one(self):
        self.app.update_catalog()
        self.responses["mairui.hslt.list"] = b"bad json"
        failed = self.app.update_catalog()
        self.assertIn("JSON", failed.reason)
        self.assertEqual(self.app.search("SLKJ")[0].sid, STOCK)
        self.responses.clear()
        self.calls.clear()
        self.assertEqual(self.app.retry(failed.job_id).status, "succeeded")
        self.assertEqual(self.sources, ["mairui.hslt.list"])

    def test_quota_calibration_and_beijing_midnight(self):
        app = self.app
        app.update_catalog("stock")
        app.calibrate("甲", 2)
        self.assertEqual((app.balances()[0].used, app.balances()[0].adjustment), (1, 1))
        self.assertEqual(app.balances()[1].status, "当前")
        app.calibrate("乙", 100)
        paused = app.update(STOCK)
        self.assertEqual((paused.status, paused.sent_requests), ("quota_paused", 0))
        self.at = datetime(2024, 1, 3, 16, 0, tzinfo=timezone.utc)
        self.assertEqual(app.balances()[0].remaining, 2)
        self.assertEqual(app.retry(paused.job_id).sent_requests, 2)
        self.assertEqual(self.calls[-2][2]["end"], str(B))

    def test_restart_recovers_sent_and_unsent_without_auto_run(self):
        app = self.app
        app.update_catalog("stock")
        self.responses["mairui.hsstock.financial.capital"] = KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt):
            app.update(STOCK)
        parent = app.records()[0].job_id
        with write(self.root) as db:
            job = jobs.enqueue(db, kind="synthetic", target="test", scope="{}")
            jobs.start(db, job)
            quota.reserve(db, job, CERTS, at=self.at)
        self.calls.clear()
        self.responses.clear()
        reopened = self.start()
        self.assertEqual(reopened.recovered, 3)
        self.assertEqual(reopened.records()[0].status, "incomplete")
        self.assertEqual(sum(b.reserved for b in reopened.balances()), 0)
        self.assertEqual(sum(b.used for b in reopened.balances()), 3)
        self.assertFalse(self.calls)
        self.assertEqual(reopened.retry(parent).status, "succeeded")
        self.assertEqual(self.sources, ["mairui.hsstock.financial.capital"])

    def test_single_sql_inventory_batch_and_explicit_history(self):
        self.app.update_catalog()
        self.app.update(STOCK)
        self.app.update(ETF)
        self.at += timedelta(days=1)
        statements = []
        with read(self.root) as db:
            db.set_trace_callback(statements.append)
            cache = console.inventory(db, self.root, C)
            db.set_trace_callback(None)
        self.assertEqual(len(statements), 1)
        self.assertEqual((cache.stocks, cache.etfs, cache.catalog_only, cache.pending), (1, 1, 6, 2))
        item, = self.app.inventory(query="科技", pending_only=True).items
        self.assertEqual(item.coverage["price"], (A, B))
        self.assertEqual(item.gaps[0].dates, (C,))
        self.calls.clear()
        plan = self.app.preview_batch()
        self.assertCountEqual(plan.targets, (STOCK, ETF))
        self.assertEqual(plan.estimated_requests, 3)
        self.assertEqual(self.app.preview_batch(nav=False).estimated_requests, 1)
        self.assertFalse(self.calls)
        self.assertEqual(self.app.execute(plan).status, "succeeded")
        self.assertCountEqual(self.sources, ("mairui.hsstock.history", "sse.yunhq", "sse.JJGM_SEARCH_L",
                                            "mairui.jj.lsjz", "mairui.jj.jjgk"))
        self.assertEqual(self.app.etf_detail(ETF)["rows"][-1].unit_nav, 2)
        self.assertEqual(self.app.inventory().pending, 0)
        self.assertEqual(self.app.preview_batch(history=True).estimated_requests, 0)
        self.assertEqual(self.app.preview_batch().estimated_requests, 0)
        with read(self.root) as db:
            self.assertEqual(self.app.window(db)[0], date(2021, 1, 4))
        for n in (5, 10):
            self.app.set_years(n)
            with read(self.root) as db:
                self.assertEqual(self.app.window(db)[0].year, max(2016, 2024 - n))
        with self.assertRaises(ValueError):
            self.app.set_years(4)

    def test_process_reopens_and_imports_without_old_package(self):
        self.app.update_catalog("stock")
        self.app.update(STOCK)
        code = """
import sys
from datetime import datetime
from pathlib import Path
sys.path.insert(0, sys.argv[1])
sys.modules['pmi.market_data'] = None
from pmi.services import Services
from pmi.store.database import BEIJING
def forbid(*args):
    raise AssertionError('unexpected send')
s=Services(Path(sys.argv[2]), forbid, clock=lambda:datetime(2024,1,3,18,tzinfo=BEIJING))
assert s.db_id == sys.argv[3]
assert s.preview('000012.SZ').estimated_requests == 0
assert s.update('000012.SZ').status == 'no_change'
assert len(s.stock_detail('000012.SZ')['chart'].bars) == 2
"""
        src = Path(__file__).resolve().parents[1] / "src"
        subprocess.run([sys.executable, "-I", "-B", "-c", code, str(src), str(self.root), self.app.db_id], check=True)
