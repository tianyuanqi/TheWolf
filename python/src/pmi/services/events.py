"""全市场共用的手工大事记。原始日期保持不变，读时对齐本地交易日历。"""

from dataclasses import dataclass
from datetime import date
from sqlite3 import Connection, Row
from typing import Literal
from urllib.parse import urlsplit

from pmi.sources.calendar import is_session

from .common import DAY

Tag = Literal["政策/会议", "汇金/官方", "监管规则", "市场观察", "其他"]


@dataclass(frozen=True)
class MarketEvent:
    event_id: int
    event_date: date
    tag: Tag
    title: str
    url: str | None
    note: str | None
    starred: bool
    created_at: str
    updated_at: str
    trading_date: date | None
    shifted: bool


@dataclass(frozen=True)
class EventList:
    events: list[MarketEvent]
    years: list[int]


def _event(row: Row) -> MarketEvent:
    day = date.fromisoformat(row["event_date"])
    on = day
    try:
        while not is_session(on):
            on += DAY
    except ValueError:
        # 超出已知交易日历的记录仍可查阅，不猜测开市日。
        on = None
    return MarketEvent(row["event_id"], day, row["tag"], row["title"], row["url"], row["note"],
                       bool(row["starred"]), row["created_at"], row["updated_at"], on, bool(on and day != on))


def _get(db: Connection, event_id: int) -> MarketEvent:
    row = db.execute("SELECT * FROM market_events WHERE event_id=?", (event_id,)).fetchone()
    if not row:
        raise ValueError("大事记不存在")
    return _event(row)


def query(db: Connection, year: int | None = None, tag: Tag | None = None, starred_only: bool = False) -> EventList:
    """筛选只作用于记录，年份导航保留所有有记录的年份。"""
    sql = "SELECT * FROM market_events WHERE 1"
    args = []
    if year is not None:
        sql += " AND event_date BETWEEN ? AND ?"
        args.extend((f"{year:04}-01-01", f"{year:04}-12-31"))
    if tag is not None:
        sql += " AND tag=?"
        args.append(tag)
    if starred_only:
        sql += " AND starred=1"
    rows = db.execute(sql + " ORDER BY event_date DESC,event_id DESC", args)
    years = db.execute("SELECT DISTINCT substr(event_date,1,4) AS year FROM market_events ORDER BY year DESC")
    return EventList([_event(row) for row in rows], [int(row[0]) for row in years])


def save(db: Connection, now: str, event_id: int | None = None, **changes) -> MarketEvent:
    """局部编辑保留未提供字段，链接和备注可显式清空。"""
    prior = _get(db, event_id) if event_id is not None else None
    fields = (vars(prior) if prior else {"tag": "政策/会议", "starred": False}) | changes
    title = (fields.get("title") or "").strip()
    if not title:
        raise ValueError("标题不能为空")
    if not fields.get("event_date") or not fields["tag"] or fields["starred"] is None:
        raise ValueError("请填写有效日期、来源类型和标星状态")
    url = (fields.get("url") or "").strip() or None
    if url:
        link = urlsplit(url)
        if not url.lower().startswith(("http://", "https://")) or not link.hostname or any(c.isspace() for c in url):
            raise ValueError("原文链接仅支持 http:// 或 https://")
    note = (fields.get("note") or "").strip() or None
    values = (fields["event_date"].isoformat(), fields["tag"], title, url, note, fields["starred"], now)
    if prior:
        db.execute("""UPDATE market_events SET event_date=?,tag=?,title=?,url=?,note=?,starred=?,updated_at=?
                      WHERE event_id=?""", (*values, event_id))
    else:
        event_id = db.execute("""INSERT INTO market_events(event_date,tag,title,url,note,starred,created_at,updated_at)
                                 VALUES (?,?,?,?,?,?,?,?)""", (*values, now)).lastrowid
    return _get(db, event_id)


def delete(db: Connection, event_id: int) -> MarketEvent:
    event = _get(db, event_id)
    db.execute("DELETE FROM market_events WHERE event_id=?", (event_id,))
    return event
