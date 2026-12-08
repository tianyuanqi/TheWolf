"""退役旧行情只改活动引用，同一事务准确回滚，可用于隔离恢复核对。"""
import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from pmi.market_data.stock_lookup import StockError, StockSource
from pmi.market_data.stock_lookup.repository import DOMAIN, StockRepository
from pmi.market_data.storage import StorageError
from pmi.market_data.storage.database import canonical, digest
from pmi.market_data.storage.originals import Originals
from sqlite_fixture import initialize

_SCRIPT = Path(__file__).resolve().parents[2] / "tools/migrations/retire_szse_chart.py"
_SPEC = importlib.util.spec_from_file_location("retire_szse_chart", _SCRIPT)
cleanup = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(cleanup)
OLD_URL = "https://www.szse.cn/api/market/ssjjhq/getHistoryData?code=002156"
NEW_URL = "https://www.szse.cn/api/report/ShowReport/data?CATALOGID=1815_stock_snapshot"


class RetireTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        db_root = self.root / "database"
        db_root.mkdir()
        self.store = StockRepository(initialize(db_root))
        self.originals = Originals(self.store.db)

    def test_old_url_is_rejected_and_current_report_is_allowed(self):
        source = StockSource(self.root, hosts=("www.szse.cn",))
        with self.assertRaisesRegex(StockError, "已停用"):
            source.check_url(OLD_URL)
        source.check_url(NEW_URL)

    def test_current_pointers_removed_and_recovery_rebuilds_only_these_pointers(self):
        def quote(c, sid, basis):
            row = {"date": "2026-12-01", "open": "10", "high": "11", "low": "9", "close": "10",
                   "volume": "100", "amount": "1000"}
            data = {"kind": "prices", "stock_id": sid, "turnover_basis": basis, "rows": [row]}
            version = self.originals.put(canonical(data))
            value = {"version": version, "data": data, "source": basis, "through": row["date"],
                     "calendar_checked": True, "values": []}
            ref = self.store.write(c, cleanup.QUOTE + sid, value)
            c.execute("INSERT INTO document_original VALUES (?,?)", (ref, version))
            return value

        with self.store.transaction() as c:
            self.store.ensure_domain(c)
            retired_key = cleanup.QUOTE + "002156.SZ"
            retired = quote(c, "002156.SZ", cleanup.DAY_K_BASIS)
            former = quote(c, "000858.SZ", cleanup.DAY_K_BASIS)
            current = quote(c, "000858.SZ", cleanup.REPORT_BASIS)
            finance = {"kind": "finance", "state": "ready"}
            for sid, old in (("002156.SZ", retired), ("000858.SZ", former)):
                self.store.write(c, cleanup.JOB + sid, dict(price_day="2026-12-01",
                    materials=[{"kind": "prices", "state": "ready", "object_id": old["version"]}, finance]))
            ref = self.originals.put(b'{"sample":true}')
            self.store.write(c, "report-input:old", {"files": [{"url": OLD_URL, "object_id": ref}]})
            self.store.write(c, "report-input:current", {"files": [{"url": NEW_URL, "object_id": ref}]})
            self.store.write(c, "price-gap:002156.SZ", {"base": retired["version"],
                "data": {"turnover_basis": cleanup.REPORT_BASIS}, "missing": ["2026-12-02"]})
            expected = digest(cleanup.candidates(self.store, c))

        recovery = self.root / "recovery.json"
        with self.assertRaisesRegex(StorageError, "plan_changed"):
            cleanup.apply(self.store, "0" * 64, recovery)
        self.assertFalse(recovery.exists())
        result = cleanup.apply(self.store, expected, recovery)
        self.assertEqual(result["active_quotes_removed"], 1)
        self.assertEqual(result["active_orders_rebound"], 2)
        self.assertEqual(result["retired_source_receipts_removed"], 1)
        state = json.loads(recovery.read_text())
        with self.store.db.read() as c:
            self.assertIsNone(self.store.read(c, retired_key))
            self.assertEqual(self.store.read(c, cleanup.QUOTE + "000858.SZ"), current)
            self.assertIsNone(self.store.read(c, "report-input:old"))
            self.assertIsNotNone(self.store.read(c, "report-input:current"))
            self.assertIsNone(self.store.read(c, "price-gap:002156.SZ")["base"])
            changed = self.store.read(c, cleanup.JOB + "002156.SZ")
            self.assertEqual(changed["materials"][0]["state"], "missing")
            self.assertEqual(changed["materials"][1], finance)
            changed = self.store.read(c, cleanup.JOB + "000858.SZ")
            self.assertEqual(changed["materials"][0]["object_id"], current["version"])
            for oid in state["originals"]:
                self.assertTrue(self.originals.get(oid))

        # 按恢复点逐项核对清理后的指针，再用同一个事务回接旧版本。
        with self.store.transaction() as c:
            self.assertEqual(state["store_id"], c.execute("SELECT store_id FROM store_identity").fetchone()[0])
            for key, expected_after in state["after"].items():
                actual = c.execute("SELECT revision FROM state WHERE domain_id=? AND key=?", (DOMAIN,key)).fetchone()
                self.assertEqual(actual[0] if actual else None, expected_after)
            for key, revision in state["before"].items():
                c.execute("INSERT INTO state VALUES(?,?,?) ON CONFLICT(domain_id,key) DO UPDATE SET revision=excluded.revision",
                          (DOMAIN,key,revision))
            self.assertEqual(digest(cleanup.candidates(self.store, c)), expected)
