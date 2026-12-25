"""独立路径、WAL 和短事务。模块不读取服务配置，也不启动任务。"""

import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from .schema import SCHEMA, SCHEMA_VERSION

BEIJING = timezone(timedelta(hours=8))
FILENAME = "thewolf-v1.sqlite3"


def beijing(value: datetime) -> datetime:
    """以北京时间保存和比较时刻，不猜测无时区时间。"""
    if value.utcoffset() is None:
        raise ValueError("时刻必须带时区")
    return value.astimezone(BEIJING)


def _connect(root: Path, mode: str) -> sqlite3.Connection:
    """仅初始化用 rwc，日常读写只打开指定目录的已有库。"""
    uri = (root / FILENAME).absolute().as_uri()
    db = sqlite3.connect(f"{uri}?mode={mode}", uri=True, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


def initialize(root: Path, *, config_digest: str | None = None) -> str:
    """显式初始化空库，重复调用保留库 ID、偏好和全部历史。"""
    root.mkdir(parents=True, exist_ok=True)
    with closing(_connect(root, "rwc")) as db, db:
        # 切到 WAL 会改变库文件，先确认非空库属于本模块。
        if db.execute("SELECT 1 FROM sqlite_schema LIMIT 1").fetchone():
            meta_table = db.execute(
                "SELECT 1 FROM sqlite_schema WHERE type = 'table' AND name = 'store_meta'"
            ).fetchone()
            if not meta_table:
                raise ValueError("非空数据库缺少 store_meta，无法确认库身份，已停止初始化")
        if db.execute("PRAGMA journal_mode = WAL").fetchone()[0] != "wal":
            raise RuntimeError("无法启用 SQLite WAL")
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM sqlite_schema WHERE type = 'table'").fetchone():
            meta = db.execute("SELECT db_id, schema_version FROM store_meta").fetchone()
            if not meta or meta["schema_version"] != SCHEMA_VERSION:
                raise ValueError("库结构版本不匹配")
            return meta["db_id"]

        for statement in SCHEMA:
            db.execute(statement)
        db_id = uuid4().hex
        db.execute(
            "INSERT INTO store_meta VALUES (1, ?, ?, ?, ?)",
            (db_id, SCHEMA_VERSION, datetime.now(BEIJING).isoformat(), config_digest),
        )
        db.execute("INSERT INTO user_prefs VALUES ('history_years', '3')")
        return db_id


@contextmanager
def read(root: Path) -> Iterator[sqlite3.Connection]:
    """打开只读快照，缺库时不创建文件或目录。"""
    with closing(_connect(root, "ro")) as db, db:
        db.execute("BEGIN")
        yield db


@contextmanager
def write(root: Path) -> Iterator[sqlite3.Connection]:
    """在同一短事务内完成一个分项，异常则整项回滚。"""
    with closing(_connect(root, "rw")) as db, db:
        db.execute("BEGIN IMMEDIATE")
        yield db
