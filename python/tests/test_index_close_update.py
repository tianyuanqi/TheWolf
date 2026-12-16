"""用临时工作库体验指数盘后补数。所有行情现场生成，不联网。"""
from contextlib import redirect_stdout
from dataclasses import replace
from datetime import datetime
from io import StringIO
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from pmi.market_data import MarketData
from pmi.market_data.after_close import main
from pmi.market_data.index_catalog import OVERVIEW_IDS, get_index
from pmi.market_data.index_history_calendar import closed_window, missing_ranges
from pmi.market_data.index_series_contract import build_manifest
from pmi.market_data.storage import Database, index_store
from pmi.market_data.storage.validation import check_price
from pmi.market_data.storage.views import Views
from pmi.market_data.index_calculations import FORMULA_VERSION
from sqlite_fixture import initialize, price_writer
from test_index_series_contract import WINDOW, NOW, originals
from pmi.market_data.index_history_calendar import overview_window
from overview_history_fixture import price_response, price_items
from test_index_series_runtime import state
from test_index_series_api import SeriesClient


class CloseUpdateTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="wolf-index-close-")
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        initialize(self.root)
        self.db = Database(self.root)
        self.indices = OVERVIEW_IDS[:2]
        self.market = MarketData(self.root, dict.fromkeys(self.indices, True))
        self.addCleanup(self.market.close_updates)
        self.calls = []
        self.bad = None
        self.clock = datetime.fromisoformat("2026-10-28T16:00:00+08:00")
        clock = patch("pmi.market_data.datetime")
        self.mock_clock = clock.start()
        self.addCleanup(clock.stop)
        source = patch("pmi.market_data.index_series_update.fetch_bounded", side_effect=self.fetch)
        source.start()
        self.addCleanup(source.stop)

    def seed(self, codes):
        with price_writer(self.root):
            for code in codes:
                index = get_index(code)
                window = overview_window(NOW, code, include_close=False)
                items = price_items(index, window)
                index_store.publish(self.root, index, window, build_manifest(index, window, items), items, state(index, code))

    def fetch(self, root, index, source, span, job, **kwargs):
        self.calls.append((index.index_id, source, span.dates))
        original = price_response(index, source, span, self.clock.isoformat())
        if self.bad == index.index_id:
            doc = json.loads(original.content)
            doc["data"]["picupdata"][0][4] = 80
            return replace(original, content=json.dumps(doc).encode())
        return original

    def run_update(self):
        self.mock_clock.now.return_value = self.clock
        self.calls.clear()
        return self.market.update_index_daily()

    def records(self):
        with self.db.read() as connection:
            return [(status, json.loads(days), reason) for status, days, reason in connection.execute(
                "SELECT result, updated_dates, failure_reason FROM data_update_record WHERE module='index_daily' ORDER BY rowid")]

    def test_first_run(self):
        """空库第一次备齐三年供画图，同一条手动命令再跑就不下载。"""
        index = get_index(self.indices[0])
        window = closed_window(self.clock)
        self.mock_clock.now.return_value = self.clock
        with tempfile.TemporaryDirectory(prefix="wolf-close-command-") as folder:
            base = Path(folder).resolve()
            config = base / "config.json"
            config.write_text(json.dumps({"python": sys.executable, "data_root": str(self.root),
                "runtime_base": str(base), "index": {"write_ids": [index.index_id], "startup_ids": [],
                                                    "max_attempts": 2, "max_bytes": 2 * 1024 * 1024}}))
            with patch.object(sys, "argv", ["after_close", "--config", str(config)]):
                for expected in ("success", "no_new_data"):
                    output = StringIO()
                    self.calls.clear()
                    with redirect_stdout(output):
                        self.assertEqual(main(), 0)
                    first_run = expected == "success"
                    self.assertEqual(json.loads(output.getvalue()), {"updated_dates": list(window.dates) if first_run else [],
                                                                     "result": expected, "failure_reason": None})
                    self.assertEqual(self.calls, [(index.index_id, "sse", window.dates)] if first_run else [])

    def test_legacy_snapshot_stays_replayable_and_new_prices_are_official(self):
        index = get_index(self.indices[0])
        with price_writer(self.root):
            pair = originals(index)
            index_store.publish(self.root, index, WINDOW, build_manifest(index, WINDOW, pair), pair, state(index))
        old = self.market.read_daily(index.index_id)["snapshot"]
        self.assertEqual(self.run_update()["result"], "success")
        self.assertEqual([source for _, source, _ in self.calls], ["sse", "cnindex", "szse"])
        self.assertEqual(self.market.read_daily(index.index_id)["snapshot"]["verification"]["mode"], "official_only")
        with self.db.read() as connection:
            check_price(self.db, connection, old["snapshot_id"])
        self.assertEqual(self.run_update()["result"], "no_new_data")
        self.assertFalse(self.calls)

    def test_increment(self):
        """已有三年行情，收盘只补今天；再运行一次，不再请求来源。"""
        self.seed(self.indices)
        old = self.market.read_daily(self.indices[0])["snapshot"]
        # 模拟现存旧库，还没有这次增加的更新记录表。
        with self.db.writer(), self.db.transaction() as connection:
            connection.execute("DROP TABLE data_update_record")
        result = self.run_update()
        self.assertEqual(result, {"updated_dates": ["2026-10-28"], "result": "success", "failure_reason": None})
        self.assertEqual(self.calls, [(code, code.split(":")[0], ("2026-10-28",)) for code in self.indices])
        with patch.object(index_store, "read_snapshot", side_effect=AssertionError("日期已齐不应再读价格")):
            self.assertEqual(self.run_update(), {"updated_dates": [], "result": "no_new_data", "failure_reason": None})
        self.assertEqual(self.calls, [])
        self.assertEqual(self.records(), [("success", ["2026-10-28"], None), ("no_new_data", [], None)])
        sid = self.indices[0]
        snapshot = self.market.read_daily(sid)["snapshot"]
        self.assertEqual(snapshot["bars"][:-1], old["bars"])
        self.assertEqual(self.market.read_daily(sid, old["snapshot_id"])["snapshot"], old)
        self.assertEqual(len(snapshot["evidence"]), 2)
        for evidence in snapshot["evidence"]:
            inspected = self.market.read_evidence(sid, snapshot["snapshot_id"], evidence["object_id"])
            self.assertEqual(inspected["evidence"]["rows"], evidence["rows"])
        with self.db.read() as connection:
            check_price(self.db, connection, snapshot["snapshot_id"])
        overview = Views(self.db).price_overview(sid, snapshot["snapshot_id"], snapshot["observation_id"], FORMULA_VERSION)
        self.assertEqual(overview["summary"]["trade_date"], "2026-10-28")
        self.clock = datetime.fromisoformat("2026-10-30T16:00:00+08:00")
        self.assertEqual(self.run_update()["updated_dates"], ["2026-10-29", "2026-10-30"])
        self.assertEqual({r[2] for r in self.calls}, {("2026-10-29", "2026-10-30")})
        current = self.market.read_daily(sid)["snapshot"]
        with self.db.read() as c:
            check_price(self.db, c, current["snapshot_id"])
        self.assertEqual(current["bars"][0]["trade_date"], closed_window(self.clock).start)

    def test_failed_batch(self):
        """官方价格高低关系错误，旧行情全部保留；修好来源后仍只补缺的日子。"""
        self.seed(self.indices)
        old = [self.market.read_daily(code)["snapshot"]["snapshot_id"] for code in self.indices]
        self.bad = self.indices[-1]
        failed = self.run_update()
        self.assertEqual((failed["result"], failed["updated_dates"]), ("failed", []))
        self.assertIn("未通过核对", failed["failure_reason"])
        self.assertEqual([self.market.read_daily(code)["snapshot"]["snapshot_id"] for code in self.indices], old)
        self.assertEqual(self.records(), [("failed", [], failed["failure_reason"])])
        self.bad = None
        self.assertEqual(self.run_update()["result"], "success")
        self.assertEqual({r[2] for r in self.calls}, {("2026-10-28",)})

    def test_rollback(self):
        """第二个指数保存失败，第一个指数也保留原版，失败原因单独记下。"""
        self.seed(self.indices)
        publish = index_store.publish
        def interrupted(root, index, *args, **kwargs):
            if index.index_id == self.indices[-1]:
                raise OSError("synthetic")
            return publish(root, index, *args, **kwargs)
        with patch.object(index_store, "publish", interrupted):
            self.assertEqual(self.run_update()["result"], "failed")
        self.assertEqual([self.market.latest_date(code) for code in self.indices], [WINDOW.end] * 2)
        self.assertEqual([row[0] for row in self.records()], ["failed"])

    def test_calendar(self):
        """盘中只看上一个收盘日，周末跳过，已有日期不夹在下载请求里。"""
        self.seed(self.indices)
        self.clock = self.clock.replace(hour=14, minute=59)
        self.assertEqual(self.run_update()["result"], "no_new_data")
        self.assertFalse(self.calls)
        self.clock = self.clock.replace(hour=15, minute=0)
        self.assertEqual(self.run_update()["updated_dates"], ["2026-10-28"])
        saturday = closed_window(datetime.fromisoformat("2026-10-31T16:00:00+08:00"))
        self.assertEqual(saturday.end, "2026-10-30")
        holes = {"2026-10-26", "2026-10-28", "2026-10-29"}
        self.assertEqual([s.dates for s in missing_ranges(saturday, set(saturday.dates)-holes)],
                         [("2026-10-26",), ("2026-10-28", "2026-10-29")])

    def test_page_update(self):
        """行情页的原有更新按钮也只补缺日，随后整批更新会跳过已补的指数。"""
        self.seed(self.indices)
        self.mock_clock.now.return_value = self.clock
        client = SeriesClient(self.root, self.indices)
        self.addCleanup(client.app.state.updates.close)
        code = self.indices[0]
        self.assertEqual(client.post(code, "from-page").status, 202)
        self.assertEqual(client.finish(code, "from-page")["business_status"]["added_dates"], ["2026-10-28"])
        self.assertEqual(client.request("/api/index-series/" + code).status, 200)
        self.calls.clear()
        with patch.object(index_store, "read_snapshot", side_effect=AssertionError("日期已齐不应再读价格")):
            self.assertEqual(client.post(code, "repeat-page").status, 202)
            second = client.finish(code, "repeat-page")
        self.assertEqual(second["business_status"]["result"], "unchanged")
        self.assertEqual(self.calls, [])
        self.assertEqual(self.run_update()["updated_dates"], ["2026-10-28"])
        self.assertEqual({call[0] for call in self.calls}, {self.indices[1]})
        self.assertEqual([r[0] for r in self.records()], ["success", "no_new_data", "success"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
