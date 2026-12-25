"""用合成回包贯穿空库、失败、重试和重启，不加载现有服务及其配置。"""

import sqlite3
import unittest
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

from pmi.store import facts, initialize, jobs, quota, read, write
from pmi.store.originals import read_original, save_original

NOW = datetime(2026, 12, 24, 15, 59, tzinfo=UTC)  # 北京时间 23:59
TOMORROW = NOW + timedelta(minutes=1)
DAY = date(2026, 12, 24)
CERT = quota.Certificate("合成甲", 3)


def job(db, job_id):
    return db.execute("SELECT * FROM jobs WHERE job_id = ?", (job_id,)).fetchone()


def running(db, kind="price", **options):
    job_id = jobs.enqueue(db, kind=kind, target="SZ.000123", scope=DAY.isoformat(), **options)
    jobs.start(db, job_id)
    return job_id


class StoreJobTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db_id = initialize(self.root)

    def test_empty_store_download_failure_retry_and_restart(self):
        with read(self.root) as db:
            self.assertEqual(quota.preview(db, CERT, at=NOW), quota.Usage(0, 0, 0, 3))
            self.assertEqual(db.execute("SELECT count(*) FROM quota_usage").fetchone()[0], 0)
        with write(self.root) as db:
            parent = running(db, "download", total=2)
            catalog = running(db, "catalog", parent_id=parent, estimated_requests=1)
            self.assertEqual(quota.record_send(db, catalog, [CERT], at=NOW), CERT.alias)
        with write(self.root) as db:
            ref = save_original(db, source="sample.catalog", fetched_at=NOW, body=b"000123")
            db.execute(
                """INSERT INTO stock_catalog (market, code, name, source, batch_id, updated_at, original_id)
                   VALUES ('SZ', '000123', '合成公司', ?, '1', ?, ?)""",
                (ref.source, ref.fetched_at.isoformat(), ref.original_id),
            )
            jobs.finish(db, catalog, "succeeded")
            jobs.progress(db, parent, 1)
            failed = running(db, parent_id=parent, estimated_requests=1)
            self.assertEqual(quota.record_send(db, failed, [CERT], at=NOW), CERT.alias)
        with write(self.root) as db:
            jobs.finish(db, failed, "failed", reason="合成来源响应超时")
            jobs.finish(db, parent, "partial")
        self.assertEqual(initialize(self.root), self.db_id)
        with write(self.root) as db:
            self.assertEqual(job(db, parent)["completed"], 1)
            self.assertEqual(job(db, failed)["retryable"], 1)
            self.assertEqual(job(db, failed)["reason"], "合成来源响应超时")
            self.assertEqual(db.execute("SELECT code FROM stock_catalog").fetchone()[0], "000123")
            self.assertEqual(db.execute("SELECT count(*) FROM original_object").fetchone()[0], 1)
            with self.assertRaises(ValueError):
                jobs.retry(db, catalog)
            again = jobs.retry(db, failed)
            retry = job(db, again)
            self.assertEqual(retry["retry_of"], failed)
            self.assertEqual(retry["parent_id"], parent)
            self.assertEqual(retry["scope"], DAY.isoformat())
            self.assertEqual(retry["bypass_failure_cache"], 1)
            self.assertEqual(retry["sent_requests"], 0)
            jobs.start(db, again)
            self.assertEqual(quota.record_send(db, again, [CERT], at=NOW), CERT.alias)
        key = facts.FactKey("SZ", DAY, "000123")
        with write(self.root) as db:
            ref = save_original(db, source="sample.price", fetched_at=NOW, body=b"3.400")
            facts.append(db, key, facts.StockPrice(close=Decimal("3.400")), original=ref, published_at=DAY)
            jobs.finish(db, again, "succeeded")
        self.assertEqual(initialize(self.root), self.db_id)
        with read(self.root) as db:
            row = facts.latest(db, facts.StockPrice, key, source="sample.price")
            self.assertEqual(row["close"], "3.400")
            self.assertEqual(read_original(db, row["original_id"]), b"3.400")
            self.assertEqual(job(db, again)["status"], "succeeded")
            self.assertEqual(job(db, parent)["status"], "succeeded")
            self.assertEqual(job(db, parent)["completed"], 2)
            self.assertEqual(job(db, failed)["reason"], "合成来源响应超时")
            self.assertEqual(job(db, failed)["retryable"], 0)
            self.assertEqual(quota.preview(db, CERT, at=NOW).used, 3)
            self.assertEqual(db.execute("SELECT sum(sent_requests) FROM jobs").fetchone()[0], 3)

    def test_parent_counts_each_retry_chain_once(self):
        with write(self.root) as db:
            parent = running(db, "download", total=3)
            a, b, c = [running(db, parent_id=parent) for _ in range(3)]
            jobs.finish(db, a, "no_change")
            jobs.finish(db, b, "failed", reason="合成请求超时")
            jobs.finish(db, c, "incomplete")
            jobs.finish(db, parent, "partial", reason="仍有分项未完成")
            jobs.refresh_parent(db, parent)
            self.assertEqual(job(db, parent)["completed"], 1)
            for result in ("failed", "succeeded"):
                b = jobs.retry(db, b)
                jobs.start(db, b)
                jobs.finish(db, b, result, reason="合成请求超时" if result == "failed" else None)
            self.assertEqual(job(db, parent)["completed"], 2)
            self.assertEqual(job(db, parent)["status"], "partial")
            retry = jobs.retry(db, c)
            jobs.start(db, retry)
            jobs.finish(db, retry, "no_change")
            jobs.refresh_parent(db, parent)
            row = job(db, parent)
            self.assertEqual((row["completed"], row["total"], row["status"]), (3, 3, "succeeded"))
            self.assertIsNone(row["reason"])

    def test_recover_interrupted_releases_only_unspent_quota_once(self):
        orphan = quota.Certificate("合成遗留预扣", 5)
        with write(self.root) as db:
            done, interrupted = running(db), running(db, total=2)
            jobs.finish(db, done, "succeeded")
            queued = jobs.enqueue(db, kind="daily", target="SZ", scope="day")
            quota.record_send(db, interrupted, [CERT], at=NOW)
            jobs.progress(db, interrupted, 1)
            quota.reserve(db, interrupted, [CERT], at=NOW)
            self.assertEqual(quota.preview(db, CERT, at=NOW), quota.Usage(1, 1, 0, 1))
            quota.calibrate(db, orphan, 2, at=NOW)
            db.execute("UPDATE quota_usage SET reserved = 1 WHERE cert_alias = ?", (orphan.alias,))
        self.assertEqual(initialize(self.root), self.db_id)
        with write(self.root) as db:
            self.assertEqual(jobs.recover_interrupted(db), 1)
            self.assertEqual(jobs.recover_interrupted(db), 0)
            row = job(db, interrupted)
            self.assertEqual((row["status"], row["completed"], row["retryable"]), ("incomplete", 1, 1))
            self.assertTrue(row["reason"])
            self.assertEqual((row["reserved_cert"], row["reserved_date"]), (None, None))
            self.assertEqual((row["sent_requests"], row["cert_alias"]), (1, CERT.alias))
            self.assertEqual(quota.preview(db, CERT, at=NOW), quota.Usage(1, 0, 0, 2))
            self.assertEqual(quota.preview(db, orphan, at=NOW), quota.Usage(0, 0, 2, 3))
            self.assertEqual(job(db, done)["status"], "succeeded")
            self.assertEqual(job(db, queued)["status"], "queued")
            retry = jobs.retry(db, interrupted)
            self.assertEqual(job(db, retry)["completed"], 1)
            self.assertIsNone(job(db, retry)["cert_alias"])

    def test_rollback_discards_only_uncommitted_item_and_preserves_charge(self):
        with write(self.root) as db:
            main = running(db, "main")
            save_original(db, source="sample.main", fetched_at=NOW, body=b"main")
            jobs.finish(db, main, "succeeded")
            extra = running(db, "extra")
            quota.record_send(db, extra, [CERT], at=NOW)
        with self.assertRaises(sqlite3.IntegrityError), write(self.root) as db:
            ref = save_original(db, source="sample.extra", fetched_at=NOW, body=b"extra")
            facts.append(db, facts.FactKey("SZ", DAY), facts.MarketTurnover(amount_yuan=Decimal(1)),
                         original=ref, published_at=DAY)
            jobs.finish(db, extra, "succeeded")
            db.execute("INSERT INTO user_prefs VALUES ('history_years', '10')")
        with read(self.root) as db:
            self.assertEqual(job(db, main)["status"], "succeeded")
            self.assertEqual(job(db, extra)["status"], "running")
            self.assertEqual(quota.preview(db, CERT, at=NOW).used, 1)
            self.assertEqual(db.execute("SELECT source FROM original_object").fetchall()[0][0], "sample.main")
            self.assertEqual(db.execute("SELECT count(*) FROM original_object").fetchone()[0], 1)
            self.assertEqual(db.execute("SELECT count(*) FROM market_turnover").fetchone()[0], 0)

    def test_statuses_and_repeated_manual_retry(self):
        with write(self.root) as db:
            pending = running(db)
            with self.assertRaises(ValueError):
                jobs.start(db, pending)
            with self.assertRaises(ValueError):
                jobs.finish(db, pending, "failed")
            jobs.finish(db, pending, "unconfirmed")
            with self.assertRaises(ValueError):
                jobs.retry(db, pending)
            jobs.finish(db, pending, "failed", reason="合成请求失败")
            for outcome in ("failed", "not_published", "incomplete", "quota_paused", "no_change"):
                pending = jobs.retry(db, pending)
                jobs.start(db, pending)
                jobs.finish(db, pending, outcome, reason="合成来源拒绝" if outcome == "failed" else None)
                self.assertEqual(job(db, pending)["status"], outcome)
            with self.assertRaises(ValueError):
                jobs.retry(db, pending)
            self.assertEqual(db.execute("SELECT count(*) FROM quota_usage").fetchone()[0], 0)

    def test_reservations_switch_limits_expiry_and_beijing_midnight(self):
        expired = quota.Certificate("已过期", 10, valid_until=DAY - timedelta(days=1))
        first = quota.Certificate("当日有效", 1, valid_until=DAY)
        second = quota.Certificate("合成乙", 1)
        certs = [expired, first, second]
        with write(self.root) as db:
            a, b = running(db), running(db)
            self.assertEqual(quota.reserve(db, a, certs, at=NOW), first.alias)
            self.assertEqual(quota.preview(db, first, at=NOW), quota.Usage(0, 1, 0, 0))
            self.assertEqual(quota.record_send(db, b, certs, at=NOW), second.alias)
            self.assertIsNone(quota.record_send(db, b, certs, at=NOW))
            self.assertEqual(job(db, b)["sent_requests"], 1)
            self.assertEqual(quota.preview(db, second, at=TOMORROW), quota.Usage(0, 0, 0, 1))
            self.assertEqual(quota.record_send(db, a, certs, at=TOMORROW), second.alias)
            self.assertEqual(quota.preview(db, first, at=NOW).reserved, 0)
            self.assertEqual(quota.preview(db, second, at=NOW).used, 1)
            self.assertEqual(quota.preview(db, second, at=TOMORROW).used, 1)
            self.assertEqual(quota.preview(db, expired, at=NOW).used, 0)

    def test_optional_calibration_and_unspent_reservation(self):
        with write(self.root) as db:
            item = running(db)
            self.assertEqual(quota.record_send(db, item, [CERT], at=NOW), CERT.alias)
            quota.calibrate(db, CERT, 2, at=NOW)
            self.assertEqual(quota.preview(db, CERT, at=NOW), quota.Usage(1, 0, 1, 1))
            self.assertEqual(quota.reserve(db, item, [CERT], at=NOW), CERT.alias)
            jobs.finish(db, item, "incomplete")
            self.assertEqual(quota.preview(db, CERT, at=NOW), quota.Usage(1, 0, 1, 1))
            self.assertEqual(quota.preview(db, CERT, at=TOMORROW), quota.Usage(0, 0, 0, 3))

    def test_last_sent_alias_survives_reservation_and_switch(self):
        first = quota.Certificate("合成限一次", 1)
        certs = [first, CERT]
        with write(self.root) as db:
            item = running(db)
            quota.reserve(db, item, certs, at=NOW)
            self.assertIsNone(job(db, item)["cert_alias"])
            quota.record_send(db, item, certs, at=NOW)
            self.assertEqual(job(db, item)["cert_alias"], first.alias)
            quota.reserve(db, item, certs, at=NOW)
            self.assertEqual(job(db, item)["cert_alias"], first.alias)
            quota.record_send(db, item, certs, at=NOW)
            jobs.finish(db, item, "succeeded")
            self.assertEqual(job(db, item)["cert_alias"], CERT.alias)
            self.assertEqual(job(db, item)["sent_requests"], 2)

    def test_negative_calibration_does_not_open_or_modify_ledger(self):
        with write(self.root) as db:
            with self.assertRaises(ValueError):
                quota.calibrate(db, CERT, -1, at=NOW)
            self.assertEqual(db.execute("SELECT count(*) FROM quota_usage").fetchone()[0], 0)
            quota.calibrate(db, CERT, 2, at=NOW)
            with self.assertRaises(ValueError):
                quota.calibrate(db, CERT, -1, at=NOW)
            self.assertEqual(quota.preview(db, CERT, at=NOW), quota.Usage(0, 0, 2, 1))
