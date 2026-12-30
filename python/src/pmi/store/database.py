"""独立路径、WAL 和短事务。模块不读取服务配置，也不启动任务。"""

import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from .schema import FLOW_SCHEMA, SCHEMA, SCHEMA_VERSION

BEIJING = timezone(timedelta(hours=8))
FILENAME = "thewolf-v1.sqlite3"
DEFAULT_CORE_ETFS = ("510300.SH", "510050.SH", "510500.SH", "512100.SH")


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


def _seed_default_flow_pool(db: sqlite3.Connection, now: str) -> None:
    """只在空池表写入默认组合，成员无需提前下载目录。"""
    if db.execute("SELECT 1 FROM flow_pools LIMIT 1").fetchone():
        return
    pool_id = db.execute("""INSERT INTO flow_pools(name, is_home, created_at, updated_at)
                            VALUES ('国家队核心宽基', 1, ?, ?)""", (now, now)).lastrowid
    db.executemany("INSERT INTO flow_pool_members VALUES (?, ?, ?, ?)",
                   [(pool_id, sid[-2:], sid[:6], now) for sid in DEFAULT_CORE_ETFS])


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
        now = datetime.now(BEIJING).isoformat()
        if db.execute("SELECT 1 FROM sqlite_schema WHERE type = 'table'").fetchone():
            meta = db.execute("SELECT db_id, schema_version FROM store_meta WHERE singleton = 1").fetchone()
            if not meta or meta["schema_version"] not in (2, SCHEMA_VERSION):
                raise ValueError("库结构版本不匹配")
            if meta["schema_version"] == 2:
                # 逐条执行，建表、播种和版本号一起提交或回滚。
                for statement in FLOW_SCHEMA:
                    db.execute(statement)
                _seed_default_flow_pool(db, now)
                db.execute("UPDATE store_meta SET schema_version = ? WHERE singleton = 1", (SCHEMA_VERSION,))
            return meta["db_id"]

        for statement in SCHEMA:
            db.execute(statement)
        db_id = uuid4().hex
        db.execute(
            "INSERT INTO store_meta VALUES (1, ?, ?, ?, ?)",
            (db_id, SCHEMA_VERSION, now, config_digest),
        )
        db.execute("INSERT INTO user_prefs VALUES ('history_years', '3')")
        _seed_default_flow_pool(db, now)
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
