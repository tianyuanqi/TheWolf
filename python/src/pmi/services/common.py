"""所有页面共用北京收盘日、历史窗口、交易日缺段与版本依据。"""

from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from functools import lru_cache
from sqlite3 import Connection, Row

from pmi.sources.calendar import is_session, sessions
from pmi.store.database import beijing

BJ_OPEN = date(2021, 11, 15)
FIRST = date(2016, 1, 1)
DAY = timedelta(days=1)


def closed_day(at: datetime) -> date:
    """盘中不把今天当成完整日线。"""
    at = beijing(at)
    on = at.date() if at.hour >= 15 else at.date() - DAY
    while not is_session(on):
        on -= DAY
    return on


def history_start(last: date, years: int) -> date:
    """按周年取窗口，闰日回退到当年二月末。"""
    if type(years) is not int or years not in (3, 5, 10):
        raise ValueError("历史年限只支持 3、5、10 年")
    try:
        first = last.replace(year=last.year - years)
    except ValueError:
        first = last.replace(year=last.year - years, day=28)
    return max(FIRST, first)


def years(db: Connection) -> int:
    return int(db.execute("SELECT value_json FROM user_prefs WHERE name='history_years'").fetchone()[0])


@lru_cache(maxsize=128)
def days(first: date, last: date) -> tuple[date, ...]:
    return tuple(sessions(first, last)) if first <= last else ()


def gaps(expected: Sequence[date], saved: set[date]) -> Iterator[tuple[date, date]]:
    """只合并连续的缺日，绝不跨过已经有数据的交易日。"""
    first = None
    for on in expected:
        if on not in saved:
            first = first or on
        elif first is not None:
            yield first, previous
            first = None
        previous = on
    if first is not None:
        yield first, previous


def quarters(first: date, last: date) -> list[date]:
    return [on for year in range(first.year, last.year + 1) for month in (3, 6, 9, 12)
            if first <= (on := date(year, month, 30 if month in (6, 9) else 31)) <= last]


def due_quarters(first: date, last: date) -> list[date]:
    """披露截止日当天仍可披露，过期才检查缺口。年报和次年一季报同在四月底截止。"""
    deadlines = {3: (4, 30), 6: (8, 31), 9: (10, 31), 12: (4, 30)}
    return [on for on in quarters(first, last)
            if date(on.year + (on.month == 12), *deadlines[on.month]) < last]


def latest(rows: Iterable[Row], *keys: str) -> dict[tuple, Row]:
    """批量按事实身份取版，排序与 store.facts.latest 一致。多来源时另行选源。"""
    result = {}
    for row in rows:
        key = tuple(row[k] for k in keys)
        old = result.get(key)
        if old is None or (row["published_at"] or "", row["version"]) > (
                old["published_at"] or "", old["version"]):
            result[key] = row
    return result


@dataclass(frozen=True)
class Evidence:
    date: date
    source: str
    version: int
    published_at: str | None
    fetched_at: str
    original_id: int

    @classmethod
    def of(cls, row: Row) -> "Evidence":
        return cls(date.fromisoformat(row["as_of_date"]), row["source"], row["version"],
                   row["published_at"], row["fetched_at"], row["original_id"])


def decimal(row: Row | None, key: str) -> Decimal | None:
    return Decimal(row[key]) if row is not None and row[key] is not None else None
