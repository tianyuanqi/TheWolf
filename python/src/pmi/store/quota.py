"""单机多证书账本。按北京时间逐次计数，配置只传别名、限额和有效期。"""

import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime

from .database import BEIJING, beijing


@dataclass(frozen=True)
class Certificate:
    alias: str
    daily_limit: int
    valid_from: date | None = None
    valid_until: date | None = None

    def __post_init__(self) -> None:
        if not self.alias.strip() or self.daily_limit < 0:
            raise ValueError("证书需要别名和非负日限额")


@dataclass(frozen=True)
class Usage:
    used: int
    reserved: int
    adjustment: int
    remaining: int


def _day(at: datetime | None) -> date:
    return beijing(at or datetime.now(BEIJING)).date()


def preview(db: sqlite3.Connection, cert: Certificate, *, at: datetime | None = None) -> Usage:
    """只读本机记录。没有当天账本视作已用零次，有效期包含首尾两日。"""
    day = _day(at)
    row = db.execute(
        """SELECT used, reserved, adjustment FROM quota_usage
           WHERE cert_alias = ? AND beijing_date = ?""",
        (cert.alias, day.isoformat()),
    ).fetchone()
    used, reserved, adjustment = row or (0, 0, 0)
    remaining = max(0, cert.daily_limit - used - adjustment - reserved)
    if (cert.valid_from and day < cert.valid_from) or (cert.valid_until and day > cert.valid_until):
        remaining = 0
    return Usage(used, reserved, adjustment, remaining)


def _ensure_row(db: sqlite3.Connection, cert: Certificate, day: date) -> None:
    """首次写入才开账。更新限额和有效期时保留当日计数。"""
    db.execute(
        """INSERT INTO quota_usage (cert_alias, beijing_date, daily_limit, valid_from, valid_until)
           VALUES (?, ?, ?, ?, ?)
           ON CONFLICT(cert_alias, beijing_date) DO UPDATE SET
               daily_limit = excluded.daily_limit, valid_from = excluded.valid_from,
               valid_until = excluded.valid_until""",
        (cert.alias, day.isoformat(), cert.daily_limit,
         cert.valid_from.isoformat() if cert.valid_from else None,
         cert.valid_until.isoformat() if cert.valid_until else None),
    )


def calibrate(
    db: sqlite3.Connection, cert: Certificate, used: int, *, at: datetime | None = None
) -> None:
    """可选校准，只修正偏移量，不改动本机实际发送次数。"""
    if used < 0:
        raise ValueError("校准的已用次数不能为负数")
    day = _day(at)
    _ensure_row(db, cert, day)
    db.execute(
        """UPDATE quota_usage SET adjustment = ? - used
           WHERE cert_alias = ? AND beijing_date = ?""",
        (used, cert.alias, day.isoformat()),
    )


def release(db: sqlite3.Connection, job_id: int) -> None:
    """归还该分项尚未发送的一次预扣，已发送的次数不退。"""
    held = db.execute(
        """SELECT reserved_cert, reserved_date FROM jobs
           WHERE job_id = ? AND reserved_cert IS NOT NULL""",
        (job_id,),
    ).fetchone()
    if held:
        db.execute(
            """UPDATE quota_usage SET reserved = reserved - 1
               WHERE cert_alias = ? AND beijing_date = ?""",
            tuple(held),
        )
        db.execute("UPDATE jobs SET reserved_cert = NULL, reserved_date = NULL WHERE job_id = ?", (job_id,))


def reserve(
    db: sqlite3.Connection, job_id: int, certificates: Sequence[Certificate],
    *, at: datetime | None = None,
) -> str | None:
    """为运行中的分项预扣下一次请求。按配置顺序跳过到期或不足的证书。"""
    at = at or datetime.now(BEIJING)
    day = _day(at)
    if not db.execute("SELECT 1 FROM jobs WHERE job_id = ? AND status = 'running'", (job_id,)).fetchone():
        raise ValueError("只能为执行中的任务预扣额度")
    release(db, job_id)
    for cert in certificates:
        if preview(db, cert, at=at).remaining:
            _ensure_row(db, cert, day)
            db.execute(
                """UPDATE quota_usage SET reserved = reserved + 1
                   WHERE cert_alias = ? AND beijing_date = ?""",
                (cert.alias, day.isoformat()),
            )
            db.execute(
                "UPDATE jobs SET reserved_cert = ?, reserved_date = ? WHERE job_id = ?",
                (cert.alias, day.isoformat(), job_id),
            )
            return cert.alias
    return None


def record_send(
    db: sqlite3.Connection, job_id: int, certificates: Sequence[Certificate],
    *, at: datetime | None = None,
) -> str | None:
    """发送前单独提交记账事务。无可用证书返回 None，调用方不得发送。

    临发送重新按当天有效期与余额选择，避免跨日沿用昨天的预扣。
    """
    at = at or datetime.now(BEIJING)
    alias = reserve(db, job_id, certificates, at=at)
    if alias is None:
        return None
    db.execute(
        """UPDATE quota_usage SET reserved = reserved - 1, used = used + 1
           WHERE cert_alias = ? AND beijing_date = ?""",
        (alias, _day(at).isoformat()),
    )
    db.execute(
        """UPDATE jobs SET sent_requests = sent_requests + 1, cert_alias = ?, updated_at = ?,
               reserved_cert = NULL, reserved_date = NULL WHERE job_id = ?""",
        (alias, beijing(at).isoformat(), job_id),
    )
    return alias
