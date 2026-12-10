"""ETF 的长历史窗口、逐月披露凭据和按交易所日历核对的日期。"""
from calendar import monthrange
from datetime import date, datetime, timedelta
import json

from ..etf_flow.calendar import trading_dates as recent_sessions
from ..index_history_calendar import SHANGHAI

# 两所休市通知及后来两次修订见数据源清单 R21b。2023 年起沿用原版本日历。
_CLOSURES = {
    2016: ("0101-0103", "0207-0213", "0402-0404", "0430-0502", "0609-0611", "0915-0917", "1001-1007"),
    2017: ("0101-0102", "0127-0202", "0402-0404", "0429-0501", "0528-0530", "1001-1008"),
    2018: ("0101-0101", "0215-0221", "0405-0407", "0429-0501", "0616-0618", "0922-0924", "1001-1007", "1231-1231"),
    2019: ("0101-0101", "0204-0210", "0405-0407", "0501-0504", "0607-0609", "0913-0915", "1001-1007"),
    2020: ("0101-0101", "0124-0202", "0404-0406", "0501-0505", "0625-0627", "1001-1008"),
    2021: ("0101-0103", "0211-0217", "0403-0405", "0501-0505", "0612-0614", "0919-0921", "1001-1007"),
    2022: ("0101-0103", "0131-0206", "0403-0405", "0430-0504", "0603-0605", "0910-0912", "1001-1007"),
}
DAY = timedelta(days=1)
PRICE_FIELDS = ("open", "high", "low", "close", "volume", "amount")
SEGMENTS = """CREATE TABLE IF NOT EXISTS etf_query_segment(
 fund TEXT NOT NULL, feed TEXT NOT NULL, first TEXT NOT NULL, last TEXT NOT NULL,
 checked_at TEXT NOT NULL, disclosed TEXT NOT NULL, PRIMARY KEY(fund,feed,first))"""


def window(clicked: datetime, established: str | None, saved_start: str | None = None) -> tuple[str, str]:
    if clicked.tzinfo is None or clicked.utcoffset() is None:
        raise ValueError("ETF 更新时刻缺时区")
    local = clicked.astimezone(SHANGHAI)
    last = local.date() if local.hour >= 15 else local.date() - DAY
    sessions = trading_dates((last - timedelta(days=21)).isoformat(), last.isoformat())
    end = date.fromisoformat(sessions[-1])
    year = end.year - 10
    start = end.replace(year=year, day=min(end.day, monthrange(year, end.month)[1])).isoformat()
    if saved_start:
        start = min(start, saved_start)
    return max(start, established or start), end.isoformat()


def trading_dates(start: str, end: str) -> tuple[str, ...]:
    if start > end:
        return ()
    if start >= "2023-01-01":
        return recent_sessions(start, end)
    left = date.fromisoformat(start)
    finish = min(date.fromisoformat(end), date(2022, 12, 31))
    days = []
    while left <= finish:
        if left.year not in _CLOSURES:
            from ..etf_flow.model import FlowError
            raise FlowError("etf_calendar_uncovered", 409)
        marker = left.strftime("%m%d")
        if left.weekday() < 5 and not any(span[:4] <= marker <= span[5:] for span in _CLOSURES[left.year]):
            days.append(left.isoformat())
        left += DAY
    if end >= "2023-01-01":
        days.extend(recent_sessions("2023-01-01", end))
    return tuple(days)


def months(start: str, end: str):
    """优先近月，单段包含起止日。成立至上市之前也能查询净值。"""
    first, cursor = date.fromisoformat(start), date.fromisoformat(end)
    while first <= cursor:
        left = max(first, cursor.replace(day=1))
        yield left.isoformat(), cursor.isoformat()
        cursor = left - DAY


def checkpoints(c, sid):
    if not c.execute("SELECT 1 FROM sqlite_master WHERE name='etf_query_segment'").fetchone():
        return {}
    if not c.execute("SELECT 1 FROM sqlite_master WHERE name='etf_query_gap'").fetchone():
        return {(feed, first): (last, checked, json.loads(keys), {}) for feed, first, last, checked, keys in
                c.execute("SELECT feed,first,last,checked_at,disclosed FROM etf_query_segment WHERE fund=?", (sid,))}
    def pending_fields(raw):
        pending = json.loads(raw) if raw else {}
        # 读旧版月账时一次转换历史键名。
        if "未取得披露记录" in pending:
            pending["no_disclosure"] = pending.pop("未取得披露记录")
        return pending
    return {(feed, first): (last, checked, json.loads(keys), pending_fields(pending))
            for feed, first, last, checked, keys, pending in c.execute("""
            SELECT s.feed, s.first, s.last, s.checked_at, s.disclosed, g.pending
            FROM etf_query_segment s LEFT JOIN etf_query_gap g USING(fund,feed,first)
            WHERE s.fund=?
            UNION ALL
            SELECT g.feed,g.first,'',g.checked_at,'{}',g.pending FROM etf_query_gap g
            WHERE g.fund=? AND NOT EXISTS (
                SELECT 1 FROM etf_query_segment s WHERE (s.fund,s.feed,s.first)=(g.fund,g.feed,g.first)
            )""", (sid,sid))}


def save_checkpoint(c, sid, checkpoint, stamp):
    feed, first, last, disclosed, pending = checkpoint
    c.execute(SEGMENTS)
    # 披露源此轮少返回一天时，旧凭据仍用于发现本地中间漏行。
    previous = c.execute("SELECT disclosed FROM etf_query_segment WHERE fund=? AND feed=? AND first=?",
                         (sid, feed, first)).fetchone()
    keys = json.loads(previous[0]) if previous else {}
    for field, dates in disclosed.items():
        keys[field] = sorted(set(keys.get(field, ())) | set(dates))
    failed = any(k.partition(":")[0] in ("request_failed", "mapping_missing") for k in pending)
    if not failed:
        c.execute("""INSERT INTO etf_query_segment VALUES(?,?,?,?,?,?)
            ON CONFLICT(fund,feed,first) DO UPDATE SET last=MAX(last,excluded.last),
            checked_at=excluded.checked_at,disclosed=excluded.disclosed""",
            (sid, feed, first, last, stamp, json.dumps(keys)))

    c.execute("""CREATE TABLE IF NOT EXISTS etf_query_gap(
        fund TEXT NOT NULL, feed TEXT NOT NULL, first TEXT NOT NULL, last TEXT NOT NULL,
        checked_at TEXT NOT NULL, pending TEXT NOT NULL, PRIMARY KEY(fund,feed,first))""")
    c.execute("""INSERT INTO etf_query_gap VALUES(?,?,?,?,?,?)
        ON CONFLICT(fund,feed,first) DO UPDATE SET last=excluded.last, checked_at=excluded.checked_at,
        pending=excluded.pending""", (sid,feed,first,last,stamp,json.dumps(pending,ensure_ascii=False)))


def needs_period(saved, feed, first, last, checked_day, fields_by_day, *, expected=(), required=()):
    prior = saved.get((feed, first))
    missing = any(not set(required) <= fields_by_day.get(on, set()) for on in expected)
    if feed in ("shares", "sz_price") and expected:
        return missing
    if not prior or prior[0] < last or prior[3]:
        return True
    if feed in ("notices", "reports") and (
        last >= (date.fromisoformat(checked_day) - timedelta(days=29)).isoformat()
        or (date.fromisoformat(checked_day) - date.fromisoformat(prior[1][:10])).days >= 30
    ):
        return True
    return missing or not prior[2] or any(field not in fields_by_day.get(on, set())
                                         for field, days in prior[2].items() for on in days)
