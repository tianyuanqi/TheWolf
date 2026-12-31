"""旧库为在本次临时目录从版本 2 原始定义构造的 SQLite 文件。"""

import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from pmi.store import initialize, read, write
from pmi.store.database import FILENAME
from pmi.store.schema import SCHEMA_V2


class FlowSchemaTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def create_v2(self):
        with closing(sqlite3.connect(self.root / FILENAME)) as db, db:
            for statement in SCHEMA_V2:
                db.execute(statement)
            db.execute("INSERT INTO store_meta VALUES (1, 'existing', 2, 't', 'config')")
            db.execute("INSERT INTO user_prefs VALUES ('history_years', '5'), ('favorites','[]')")
            db.execute("""INSERT INTO jobs(kind,target,scope,status,total,estimated_requests,created_at,updated_at)
                          VALUES ('update','510300.SH','{}','succeeded',1,1,'a','b')""")
            db.execute("INSERT INTO original_object VALUES (1,'hash',x'1234','sample','{}','a','[]')")
            db.execute("""INSERT INTO etf_daily_fact(market,code,kind,close,as_of_date,source,version,fetched_at,original_id)
                          VALUES ('SH','510300','price','2.0000','2024-01-03','sample',1,'a',1)""")

    def assert_seed(self, db):
        self.assertEqual(db.execute("SELECT schema_version FROM store_meta").fetchone()[0], 3)
        self.assertEqual(db.execute("SELECT count(*) FROM sqlite_schema WHERE type='table'").fetchone()[0], 18)
        pool, = db.execute("SELECT * FROM flow_pools")
        self.assertEqual((pool["name"], pool["is_home"], pool["sort_order"]), ("国家队核心宽基", 1, 0))
        self.assertEqual({r[0] for r in db.execute("SELECT code||'.'||market FROM flow_pool_members WHERE pool_id=?",
                                                   (pool["pool_id"],))},
                         {"510050.SH", "510300.SH", "510500.SH", "512100.SH"})
        self.assertFalse(db.execute("PRAGMA foreign_key_check").fetchall())

    def test_upgrade_retains_all_tables_and_user_changes_on_reopen(self):
        self.create_v2()
        with read(self.root) as db:
            original = dict(db.execute("SELECT name,sql FROM sqlite_schema WHERE type='table'"))
            self.assertEqual(len(original), 15)
            saved = {name: list(db.execute(f"SELECT * FROM {name}")) for name in original if name != "store_meta"}
        self.assertEqual(initialize(self.root), "existing")
        with write(self.root) as db:
            self.assert_seed(db)
            self.assertEqual(tuple(db.execute("SELECT * FROM store_meta").fetchone()), (1, "existing", 3, "t", "config"))
            definitions = dict(db.execute("SELECT name,sql FROM sqlite_schema WHERE type='table'"))
            self.assertEqual(original, {name: definitions[name] for name in original})
            for name, rows in saved.items():
                self.assertEqual(list(db.execute(f"SELECT * FROM {name}")), rows)
            db.execute("UPDATE flow_pools SET name='自定义'")
            db.execute("DELETE FROM flow_pool_members WHERE code='510300'")
        self.assertEqual(initialize(self.root), "existing")
        with read(self.root) as db:
            self.assertEqual(db.execute("SELECT name FROM flow_pools").fetchone()[0], "自定义")
            self.assertEqual(db.execute("SELECT count(*) FROM flow_pool_members").fetchone()[0], 3)

    def test_failed_upgrade_is_atomic_and_other_versions_rejected(self):
        self.create_v2()
        with write(self.root) as db:
            db.execute("""CREATE TRIGGER block_version BEFORE UPDATE ON store_meta
                          BEGIN SELECT RAISE(ABORT, 'stop'); END""")
        with self.assertRaisesRegex(sqlite3.IntegrityError, "stop"):
            initialize(self.root)
        with write(self.root) as db:
            self.assertEqual(db.execute("SELECT schema_version FROM store_meta").fetchone()[0], 2)
            self.assertEqual(db.execute("SELECT count(*) FROM sqlite_schema WHERE type='table'").fetchone()[0], 15)
            db.execute("DROP TRIGGER block_version")
        for version in (1, 4):
            with write(self.root) as db:
                db.execute("UPDATE store_meta SET schema_version=?", (version,))
            with self.assertRaisesRegex(ValueError, "库结构版本不匹配"):
                initialize(self.root)

    def test_new_store_constraints_and_cascade_only_members(self):
        initialize(self.root)
        with write(self.root) as db:
            self.assert_seed(db)
            for name, home in (("国家队核心宽基", 0), ("重复首页", 1), ("  ", 0)):
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute("INSERT INTO flow_pools VALUES (2,?,?,1,'a','a')", (name, home))
            for title, tag, url in (("  ", "其他", None), ("记录", "非法", None), ("记录", "其他", "javascript:alert(1)")):
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute("INSERT INTO market_events VALUES (1,'2026-01-03',?,?,?,NULL,0,'a','a')",
                               (tag, title, url))
            db.execute("INSERT INTO flow_pools VALUES (2,'第二池',0,1,'a','a')")
            db.execute("INSERT INTO flow_pool_members VALUES (2,'SH','510300','a')")
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("INSERT INTO flow_pool_members VALUES (2,'SH','510300','b')")
            db.execute("DELETE FROM flow_pools WHERE pool_id=2")
            self.assert_seed(db)
