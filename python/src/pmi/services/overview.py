"""总览和个股共用的连续日线、周期线与均线。三市日报独立计算。"""

from collections import deque
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from itertools import groupby
from sqlite3 import Connection, Row

from pmi.sources.fields import symbol
from pmi.sources.mairui import INDICES

from .common import BJ_OPEN, FIRST, Evidence, days, decimal, latest

AVERAGES = (5, 10, 20, 30, 60, 120, 180, 250)
DEFAULT_AVERAGES = (5, 10, 20, 30, 250)


@dataclass(frozen=True)
class Bar:
    date: date
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    previous_close: Decimal | None
    change: Decimal | None
    change_pct: Decimal | None
    volume: Decimal | None
    volume_unit: str | None
    amount_yuan: Decimal | None
    averages: dict[int, Decimal | None]
    inputs: tuple[Evidence, ...]


@dataclass(frozen=True)
class Chart:
    bars: list[Bar]
    missing: list[date]
    suspended_on: date | None


def _total(rows: list[Row], field: str) -> Decimal | None:
    if all(row[field] is not None for row in rows):
        return sum((Decimal(row[field]) for row in rows), Decimal(0))
    return None


def chart(db: Connection, sid: str, first: date, last: date, *, period: str = "day",
          stock: bool = False, focus: date | None = None, listed: date | None = None,
          show_from: date | None = None) -> Chart:
    """先按完整交易日历分组，再裁显示范围。停牌跳过，缺失则整段均线重新计数。"""
    code, market = symbol(sid)
    if not stock:
        if sid not in INDICES:
            raise ValueError("总览只支持四大指数")
        listed = INDICES[sid]
    key = {"day": lambda d: d, "week": lambda d: d.isocalendar()[:2],
           "month": lambda d: (d.year, d.month)}.get(period)
    if not key:
        raise ValueError("仅支持日、周、月线")
    # 起点落在周中或月中时，不能把半周或半月当成完整历史周期。
    begin = first
    if period == "week":
        begin -= timedelta(days=first.weekday())
    if period == "month":
        begin = first.replace(day=1)
    begin = max(begin, listed or FIRST, FIRST)
    table = "stock_daily_price" if stock else "index_daily_price"
    source = "mairui.hsstock.history" if stock else "mairui.hsindex.history"
    rows = db.execute(f"""SELECT * FROM {table} WHERE market=? AND code=? AND source=?
                          AND as_of_date BETWEEN ? AND ?""",
                      (market, code, source, begin.isoformat(), last.isoformat()))
    prices = latest(rows, "as_of_date")
    result = Chart([], [], None)
    paused = None
    previous = None
    closes = deque(maxlen=max(AVERAGES))
    for _, group in groupby(days(begin, last), key):
        traded = []
        gap = False
        for on in group:
            row = prices.get((on.isoformat(),))
            if row and stock and row["sf"] == 1:
                if on == focus:
                    paused = on
            elif not row or any(row[k] is None for k in ("open", "high", "low", "close")):
                gap = True
                if on >= (show_from or first):
                    result.missing.append(on)
            else:
                traded.append(row)
        if gap:
            closes.clear()
            previous = None
            continue
        if not traded:
            continue
        end = date.fromisoformat(traded[-1]["as_of_date"])
        close = Decimal(traded[-1]["close"])
        closes.append(close)
        prev = decimal(traded[0], "previous_close") if stock else previous
        previous = close
        if end < (show_from or first):
            continue
        values = list(closes)
        sma = {n: sum(values[-n:]) / n if len(values) >= n else None for n in AVERAGES}
        unit = "手" if stock else traded[0]["volume_unit"]
        if not stock and any(r["volume_unit"] != unit for r in traded):
            unit = None
        volume = _total(traded, "volume_lots" if stock else "volume") if unit else None
        diff = close - prev if prev is not None else None
        result.bars.append(Bar(
            end, Decimal(traded[0]["open"]), max(Decimal(r["high"]) for r in traded),
            min(Decimal(r["low"]) for r in traded), close, prev, diff,
            diff * 100 / prev if prev else None, volume, unit, _total(traded, "amount_yuan"),
            sma, tuple(Evidence.of(r) for r in traded)))
    return Chart(result.bars, result.missing, paused)


@dataclass(frozen=True)
class Turnover:
    date: date
    amounts: dict[str, Decimal | None]
    total_yuan: Decimal | None
    inputs: dict[str, Evidence]


def turnover(db: Connection, first: date, last: date) -> list[Turnover]:
    """北交所开市前只合计沪深。开市后缺任一市则合计留空，零成交有效。"""
    rows = latest(db.execute("SELECT * FROM market_turnover WHERE as_of_date BETWEEN ? AND ?",
                             (first.isoformat(), last.isoformat())), "as_of_date", "market")
    result = []
    for on in days(first, last):
        markets = ("SH", "SZ", "BJ") if on >= BJ_OPEN else ("SH", "SZ")
        daily = {m: rows.get((on.isoformat(), m)) for m in markets}
        amounts = {m: decimal(r, "amount_yuan") for m, r in daily.items()}
        total = None if None in amounts.values() else sum(amounts.values())
        result.append(Turnover(on, amounts, total, {m: Evidence.of(r) for m, r in daily.items() if r}))
    return result
