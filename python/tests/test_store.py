"""新库隔离测试。所有数据库、备份及原件都在本次临时目录内。"""

import hashlib
import json
import sqlite3
import unittest
from contextlib import closing
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

from pmi.store import facts, initialize, read, write
from pmi.store.database import BEIJING, FILENAME
from pmi.store.originals import read_original, save_original

DAY = date(2026, 3, 31)
FETCHED = datetime(2026, 7, 1, 10, tzinfo=BEIJING)
SOURCE = "sample.primary"


class StoreTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "新库 #1"

    def test_explicit_initialization_only_and_exact_schema(self):
        for access in (read, write):
            with self.assertRaises(sqlite3.OperationalError), access(self.root):
                self.fail("缺库不能隐式创建")
        self.assertFalse(self.root.exists())
        db_id = initialize(self.root)
        with write(self.root) as db:
            db.execute("UPDATE user_prefs SET value_json = '5' WHERE name = 'history_years'")
        self.assertEqual(initialize(self.root), db_id)
        with read(self.root) as db:
            tables = {r[0] for r in db.execute("SELECT name FROM sqlite_schema WHERE type = 'table'")}
            self.assertEqual(tables, {
                "store_meta", "original_object", "jobs", "quota_usage", "user_prefs",
                "stock_catalog", "etf_catalog", "stock_daily_price", "stock_capital",
                "stock_finance_fact", "stock_supplement", "etf_daily_fact", "etf_report_fact",
                "index_daily_price", "market_turnover", "flow_pools", "flow_pool_members", "market_events",
            })
            self.assertEqual(db.execute("SELECT count(*) FROM store_meta").fetchone()[0], 1)
            indexed = {
                row[0] for row in db.execute(
                    """SELECT col.name FROM pragma_index_list('jobs') AS idx
                       JOIN pragma_index_info(idx.name) AS col ON col.seqno = 0"""
                )
            }
            self.assertTrue({"parent_id", "created_at"} <= indexed)
            self.assertEqual(db.execute("SELECT value_json FROM user_prefs").fetchone()[0], "5")
            self.assertEqual(db.execute("PRAGMA foreign_keys").fetchone()[0], 1)
            with self.assertRaises(sqlite3.OperationalError):
                db.execute("UPDATE user_prefs SET value_json = '3'")

    def test_reject_foreign_database_before_changing_journal_mode(self):
        self.root.mkdir()
        path = self.root / FILENAME
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("CREATE TABLE unrelated (n INTEGER)")
            db.execute("INSERT INTO unrelated VALUES (42)")
            mode = db.execute("PRAGMA journal_mode").fetchone()[0]
        with self.assertRaisesRegex(ValueError, "store_meta"):
            initialize(self.root)
        with closing(sqlite3.connect(path)) as db:
            self.assertEqual(db.execute("PRAGMA journal_mode").fetchone()[0], mode)
            self.assertEqual(db.execute("SELECT * FROM unrelated").fetchall(), [(42,)])
            self.assertEqual(db.execute("SELECT name FROM sqlite_schema").fetchall(), [("unrelated",)])

    def test_wal_read_during_write_and_consistent_online_backup(self):
        initialize(self.root)
        count = "SELECT count(*) FROM market_turnover"
        key = facts.FactKey("SH", DAY)
        with read(self.root) as first:
            self.assertEqual(first.execute("PRAGMA journal_mode").fetchone()[0], "wal")
            self.assertEqual(first.execute(count).fetchone()[0], 0)
            with write(self.root) as writer:
                ref = save_original(writer, source=SOURCE, fetched_at=FETCHED, body=b"10.00")
                facts.append(writer, key, facts.MarketTurnover(amount_yuan=Decimal("10.00")),
                             original=ref, published_at=DAY)
                with read(self.root) as concurrent:
                    self.assertEqual(concurrent.execute(count).fetchone()[0], 0)
            # 旧读事务仍保持原快照，新读事务和在线备份应看到 WAL 中已提交的完整分项。
            self.assertEqual(first.execute(count).fetchone()[0], 0)
            with read(self.root) as fresh, closing(sqlite3.connect(self.root / "copy.db")) as copy:
                self.assertEqual(fresh.execute(count).fetchone()[0], 1)
                fresh.backup(copy)
                copy.row_factory = sqlite3.Row
                self.assertEqual(copy.execute("PRAGMA integrity_check").fetchone()[0], "ok")
                self.assertEqual(copy.execute("PRAGMA foreign_key_check").fetchall(), [])
                row = facts.latest(copy, facts.MarketTurnover, key, source=SOURCE)
                self.assertEqual(row["amount_yuan"], "10.00")
                self.assertEqual(read_original(copy, row["original_id"]), b"10.00")

    def test_same_bytes_share_body_and_retain_each_acquisition(self):
        initialize(self.root)
        body = b'{"amount":"123.000"}\n'
        public = {"code": "000123", "lt": "d", "kind": "nav", "tab": 3}
        with write(self.root) as db:
            ref = save_original(db, source=SOURCE, fetched_at=FETCHED, body=body,
                                params={**public, "token": "discard", "licence": "discard"})
            other = save_original(db, source="sample.other", fetched_at=FETCHED, body=body,
                                  params={"page": 2})
            self.assertEqual(ref.original_id, other.original_id)
            with self.assertRaises(ValueError):
                save_original(db, source=SOURCE, fetched_at=FETCHED, body=b"   ")
            with self.assertRaises(ValueError):
                save_original(db, source="https://example.invalid/raw", fetched_at=FETCHED, body=body)
        with read(self.root) as db:
            row, = db.execute("SELECT * FROM original_object")
            self.assertEqual(row["sha256"], hashlib.sha256(body).hexdigest())
            self.assertEqual(json.loads(row["params_json"]), public)
            observation, = json.loads(row["other_fetches"])
            self.assertEqual(observation["source"], "sample.other")
            self.assertEqual(observation["params"], {"page": 2})
            self.assertEqual(read_original(db, ref.original_id), body)

    def test_decimal_text_null_zero_and_invalid_numbers(self):
        initialize(self.root)
        key = facts.FactKey("SZ", DAY, "000123")
        precise = "123456789012345678901234567890.0000000123456789000"
        with write(self.root) as db:
            ref = save_original(db, source=SOURCE, fetched_at=FETCHED, body=precise.encode())
            quote = facts.StockPrice(close=Decimal("2.3000"), low=Decimal("1E-7"), amount_yuan=Decimal(precise),
                                     volume_lots=Decimal(0), sf=0)
            facts.append(db, key, quote, original=ref, published_at=DAY)
            for invalid in (0.1, Decimal("NaN"), Decimal("Infinity")):
                with self.assertRaises(ValueError):
                    facts.append(db, key, facts.StockPrice(close=invalid), original=ref, published_at=DAY)
        with read(self.root) as db:
            row = facts.latest(db, facts.StockPrice, key, source=SOURCE)
            self.assertEqual(row["amount_yuan"], precise)
            self.assertEqual(row["low"], "0.0000001")
            self.assertEqual((row["close"], row["volume_lots"], row["open"]), ("2.3000", "0", None))
            self.assertEqual(row["code"], "000123")
            self.assertEqual(row["version"], 1)

    def test_append_corrections_and_replay_as_known_at_the_time(self):
        initialize(self.root)
        key = facts.FactKey("SZ", DAY, "000123", "income", "revenue")
        first_day = date(2026, 4, 20)
        corrected = datetime(2026, 5, 3, 2, 30, tzinfo=UTC)
        with write(self.root) as db:
            for version, value, published in [(1, "12.10", first_day), (2, "13.25", corrected),
                                               (3, "14.00", None)]:
                ref = save_original(db, source=SOURCE, fetched_at=FETCHED, body=value.encode())
                fact = facts.StockFinance(value=Decimal(value), unit="元",
                                          disclosure_url=f"https://example.invalid/v{version}")
                for _ in range(2):
                    self.assertEqual(facts.append(db, key, fact, original=ref, published_at=published), version)
        # 取回最初原件再重放，不得把它当成第四次更正。
        with write(self.root) as db:
            old = save_original(db, source=SOURCE, fetched_at=FETCHED, body=b"12.10")
            first = facts.StockFinance(value=Decimal("12.10"), unit="元",
                                       disclosure_url="https://example.invalid/v1")
            self.assertEqual(facts.append(db, key, first, original=old, published_at=first_day), 1)
        with read(self.root) as db:
            def at(cutoff):
                return facts.latest(db, facts.StockFinance, key, source=SOURCE, cutoff=cutoff)

            self.assertIsNone(at(DAY))
            self.assertIsNone(at(datetime(2026, 4, 20, 15, tzinfo=BEIJING)))
            self.assertEqual(at(datetime(2026, 4, 20, 15, 1, tzinfo=BEIJING))["value"], "12.10")
            self.assertEqual(at(first_day)["version"], 1)
            self.assertEqual(at(datetime(2026, 5, 3, 10, 29, tzinfo=BEIJING))["version"], 1)
            row = at(corrected)
            self.assertEqual((row["version"], row["value"]), (2, "13.25"))
            self.assertEqual(row["fetched_at"], FETCHED.isoformat())
            self.assertTrue(row["disclosure_url"].endswith("/v2"))
            self.assertEqual(read_original(db, row["original_id"]), b"13.25")
            self.assertEqual(at(FETCHED)["version"], 2)
            self.assertEqual(at(None)["version"], 2)
            self.assertEqual(db.execute("SELECT count(*) FROM stock_finance_fact").fetchone()[0], 3)

    def test_out_of_order_disclosure_and_equal_time_corrections(self):
        initialize(self.root)
        key = facts.FactKey("SZ", DAY, "000123", "income", "revenue")
        early = datetime(2026, 4, 20, 9, tzinfo=BEIJING)
        late = datetime(2026, 4, 20, 17, tzinfo=BEIJING)
        with write(self.root) as db:
            def put(value, published):
                ref = save_original(db, source=SOURCE, fetched_at=FETCHED, body=value.encode())
                facts.append(db, key, facts.StockFinance(value=Decimal(value), unit="元"),
                             original=ref, published_at=published)

            def latest(cutoff=None):
                return facts.latest(db, facts.StockFinance, key, source=SOURCE, cutoff=cutoff)

            put("20", late)
            put("10", early)
            self.assertEqual(latest()["value"], "20")
            self.assertEqual(latest(early)["value"], "10")
            self.assertEqual(latest(late)["value"], "20")
            self.assertEqual(latest(late.date())["value"], "20")
            put("21", late)
            put("30", None)
            self.assertEqual(latest()["value"], "21")
            self.assertEqual(latest(late)["version"], 3)

    def test_unknown_disclosures_only_fall_back_without_cutoff(self):
        initialize(self.root)
        key = facts.FactKey("SH", DAY)
        with write(self.root) as db:
            for value in ("1", "2"):
                ref = save_original(db, source=SOURCE, fetched_at=FETCHED, body=value.encode())
                facts.append(db, key, facts.MarketTurnover(amount_yuan=Decimal(value)),
                             original=ref, published_at=None)
            self.assertEqual(facts.latest(db, facts.MarketTurnover, key, source=SOURCE)["version"], 2)
            self.assertIsNone(facts.latest(db, facts.MarketTurnover, key, source=SOURCE, cutoff=FETCHED))

    def test_dividend_text_and_etf_currency_provenance(self):
        initialize(self.root)
        event = facts.FactKey("SZ", DAY, "000123", "dividend", "record_date")
        nav = facts.FactKey("SH", DAY, "500123", "nav")
        with write(self.root) as db:
            ref = save_original(db, source=SOURCE, fetched_at=FETCHED, body=b"2026-05-08")
            facts.append(db, event, facts.StockFinance(text_value="2026-05-08"), original=ref, published_at=DAY)
            row = facts.latest(db, facts.StockFinance, event, source=SOURCE)
            self.assertEqual((row["text_value"], row["value"], row["unit"]), ("2026-05-08", None, None))
            for version, data, currency in [
                (1, facts.EtfDaily(unit_nav=Decimal("1.20")), None),
                (2, facts.EtfDaily(unit_nav=Decimal("1.20"), currency="CNY"), "CNY"),
            ]:
                ref = save_original(db, source=SOURCE, fetched_at=FETCHED, body=f"1.20 {currency}".encode())
                facts.append(db, nav, data, original=ref, published_at=DAY)
                row = facts.latest(db, facts.EtfDaily, nav, source=SOURCE)
                self.assertEqual((row["version"], row["currency"]), (version, currency))

    def test_other_fact_keys_and_independent_etf_inputs(self):
        initialize(self.root)
        security = facts.FactKey("SH", DAY, "000123")
        nav = facts.FactKey("SH", DAY, "500123", "nav")
        shares = facts.FactKey("SH", DAY, "500123", "shares")
        rows = [
            (security, facts.StockCapital(total_shares=Decimal("12000"))),
            (security, facts.IndexPrice(close=Decimal("12.300"), volume=Decimal(10), volume_unit="手")),
            (facts.FactKey("SH", DAY, "000123", "product", "合成产品", "income"),
             facts.StockSupplement(value=Decimal("0.00"), unit="元", report_date=DAY)),
            (facts.FactKey("SH", DAY, "500123", "profile", "fund", "manager"),
             facts.EtfReport(text_value="合成管理人")),
            (nav, facts.EtfDaily(unit_nav=Decimal("1.2300"))),
            (shares, facts.EtfDaily(total_shares=Decimal("50000"))),
        ]
        with write(self.root) as db:
            ref = save_original(db, source=SOURCE, fetched_at=FETCHED, body=b"sample")
            for key, data in rows:
                self.assertEqual(facts.append(db, key, data, original=ref, published_at=DAY), 1)
                self.assertEqual(facts.latest(db, type(data), key, source=SOURCE)["original_id"], ref.original_id)
            other = save_original(db, source="sample.other", fetched_at=FETCHED, body=b"other")
            facts.append(db, nav, facts.EtfDaily(unit_nav=Decimal("1.21")), original=other, published_at=DAY)
            self.assertEqual(facts.latest(db, facts.EtfDaily, nav, source=SOURCE)["unit_nav"], "1.2300")
            self.assertEqual(facts.latest(db, facts.EtfDaily, shares, source=SOURCE)["total_shares"], "50000")
