"""主任务和分项共用一张表。每次明确重试有新编号，保留原失败原因。"""

import sqlite3
from datetime import datetime
from typing import Literal

from .database import BEIJING
from .quota import release

Outcome = Literal[
    "succeeded", "no_change", "failed", "not_published", "incomplete",
    "partial", "quota_paused", "unconfirmed",
]
USER_CANCELLED = "用户手动取消"


def _now() -> str:
    return datetime.now(BEIJING).isoformat()


def enqueue(
    db: sqlite3.Connection,
    *,
    kind: str,
    target: str,
    scope: str,
    parent_id: int | None = None,
    total: int = 1,
    estimated_requests: int = 0,
) -> int:
    """把任务或分项放入同一队列，不写按日禁重标记。"""
    now = _now()
    return db.execute(
        """INSERT INTO jobs (kind, target, scope, parent_id, total, estimated_requests,
                             created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?) RETURNING job_id""",
        (kind, target, scope, parent_id, total, estimated_requests, now, now),
    ).fetchone()[0]


def start(db: sqlite3.Connection, job_id: int) -> None:
    """领取一个排队任务，已被领取或已结束的任务不可再次启动。"""
    changed = db.execute(
        "UPDATE jobs SET status = 'running', updated_at = ? WHERE job_id = ? AND status = 'queued'",
        (_now(), job_id),
    )
    if not changed.rowcount:
        raise ValueError("任务不在排队中")


def requeue(db: sqlite3.Connection, job_id: int) -> None:
    """父单沿用原号，刷新入队时间以区分取消前后的两次排队。"""
    db.execute("""UPDATE jobs SET status='queued',retryable=0,reason=NULL,updated_at=?
                  WHERE job_id=? AND kind='update'""", (_now(), job_id))


def cancel(db: sqlite3.Connection, job_id: int, completed: int, total: int, *, pending=False) -> None:
    """沿用 v2 的可续办未完成状态，按固定原因区分主动取消。请求在途时不开放重试。"""
    changed = db.execute("""UPDATE jobs SET status=?,reason=?,completed=?,total=?,retryable=?,updated_at=?
        WHERE job_id=? AND kind='update' AND status IN ('queued','running')""",
        ("running" if pending else "incomplete", USER_CANCELLED, completed, total, not pending, _now(), job_id))
    if not changed.rowcount:
        raise ValueError("只能取消排队中或运行中的更新")


def progress(db: sqlite3.Connection, job_id: int, completed: int) -> None:
    """与本次已完成的数据一起提交进度。"""
    changed = db.execute(
        "UPDATE jobs SET completed = ?, updated_at = ? WHERE job_id = ? AND status = 'running'",
        (completed, _now(), job_id),
    )
    if not changed.rowcount:
        raise ValueError("任务未在执行中")


def finish(
    db: sqlite3.Connection, job_id: int, status: Outcome, *, reason: str | None = None
) -> None:
    """登记分项结果。未知结果需先查明，明确失败可立即重试。"""
    if status in ("queued", "running"):
        raise ValueError("请填写任务处理结果")
    if status == "failed" and not (reason and reason.strip()):
        raise ValueError("明确失败必须记录原因")
    success = status in ("succeeded", "no_change")
    retryable = status in ("failed", "incomplete", "quota_paused", "not_published")
    row = db.execute(
        """UPDATE jobs SET status = ?, reason = ?, updated_at = ?,
               completed = CASE WHEN ? THEN total ELSE completed END,
               retryable = ? AND NOT EXISTS (SELECT 1 FROM jobs WHERE parent_id = ?)
           WHERE job_id = ? AND status IN ('running', 'unconfirmed')
           RETURNING parent_id, retry_of""",
        (status, reason, _now(), success, retryable, job_id, job_id),
    ).fetchone()
    if row is None:
        raise ValueError("任务没有正在处理或待确认的结果")
    release(db, job_id)
    if success and row["parent_id"] is not None and row["retry_of"] is not None:
        refresh_parent(db, row["parent_id"])


def refresh_parent(db: sqlite3.Connection, parent_id: int) -> None:
    """每个分项只看最后一次尝试，已补入和无新增均算完成。"""
    items, completed = db.execute(
        """SELECT count(*), count(*) FILTER (WHERE status IN ('succeeded', 'no_change'))
           FROM jobs AS child
           WHERE child.parent_id = ?
             AND NOT EXISTS (SELECT 1 FROM jobs WHERE retry_of = child.job_id)""",
        (parent_id,),
    ).fetchone()
    if not items:
        return

    # 运行中的父单还可能从公告发现 PDF 或后续页，由执行者在最后统一结算。
    # 尚未入队的计划分项也占总数，避免中断时把已入队的部分当成全单。
    db.execute(
        """UPDATE jobs SET completed = :done, total = max(total, :items),
               status = CASE WHEN :done = max(total, :items) THEN 'succeeded' ELSE status END,
               reason = CASE WHEN :done = max(total, :items) THEN NULL ELSE reason END,
               updated_at = :now
           WHERE job_id = :parent AND status <> 'running'""",
        {"done": completed, "items": items, "now": _now(), "parent": parent_id},
    )


def recover_interrupted(db: sqlite3.Connection) -> int:
    """单机服务启动、领取新任务前调用。保留已提交进度和实发次数，不自动重发。"""
    interrupted = db.execute("SELECT job_id FROM jobs WHERE status = 'running'").fetchall()
    for (job_id,) in interrupted:
        finish(db, job_id, "incomplete", reason="服务中断，任务未完成")
    # 只有运行中的分项能持有预扣。启动恢复后，账本中未关联分项的残留也应释放。
    db.execute("UPDATE quota_usage SET reserved = 0 WHERE reserved > 0")
    for (job_id,) in interrupted:
        refresh_parent(db, job_id)
    return len(interrupted)


def retry(db: sqlite3.Connection, job_id: int) -> int:
    """只复制未完成分项的原范围，重试任务显式跳过失败缓存。"""
    now = _now()
    row = db.execute(
        """INSERT INTO jobs (retry_of, parent_id, kind, target, scope, total, completed,
                             estimated_requests, created_at, updated_at)
           SELECT job_id, parent_id, kind, target, scope, total, completed,
                  estimated_requests, ?, ?
           FROM jobs WHERE job_id = ? AND retryable = 1 RETURNING job_id""",
        (now, now, job_id),
    ).fetchone()
    if not row:
        raise ValueError("本项没有可重试的未完成任务")
    db.execute("UPDATE jobs SET retryable = 0 WHERE job_id = ?", (job_id,))
    return row[0]
