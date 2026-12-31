"""总览和个股共用的连续日线、周期线与均线。三市日报独立计算。"""

import json
from collections import deque
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, localcontext
from itertools import groupby
from sqlite3 import Connection, Row
from typing import Literal

from pmi.sources.fields import symbol
from pmi.sources.mairui import INDICES
from pmi.store import facts

from . import etf, pools
from .common import BJ_OPEN, DAY, FIRST, Evidence, days, decimal, latest

AVERAGES = (5, 10, 20, 30, 60, 120, 180, 250)
DEFAULT_AVERAGES = (5, 10, 20, 30, 250)
INDEX_ORDER = ("000001.SH", "399001.SZ", "399006.SZ", "000688.SH")
PercentileMode = Literal["1y", "3y", "anchor", "custom"]
Slot = Literal["low", "high"]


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
    from_date: date
    amount_averages: dict[int, Decimal | None]
    volume_averages: dict[int, Decimal | None]


@dataclass(frozen=True)
class Chart:
    bars: list[Bar]
    missing: list[date]
    suspended_on: date | None


@dataclass(frozen=True)
class IndexBar(Bar):
    pass


@dataclass(frozen=True)
class DailyClose:
    date: date
    close: Decimal


@dataclass(frozen=True)
class IndexChart(Chart):
    bars: list[IndexBar]
    latest_date: date | None
    daily_closes: list[DailyClose] | None
    day_change_pct: Decimal | None


class _RunningAverages:
    """精确十进制 O(1) 滑动均线窗口，缺值或重置时清零，与逐段求和结果逐位一致。"""

    def __init__(self):
        self._prefix: list[Decimal] = [Decimal(0)]

    def clear(self) -> None:
        self._prefix = [Decimal(0)]

    def push(self, value: Decimal | None, *, emit: bool = True) -> dict[int, Decimal | None]:
        if value is None:
            self._prefix = [Decimal(0)]
            return {n: None for n in AVERAGES} if emit else {}
        with localcontext() as ctx:
            ctx.prec = 38
            total = self._prefix[-1] + value
            self._prefix.append(total)
            if not emit:
                return {}
            count = len(self._prefix) - 1
            diffs = {n: total - self._prefix[count - n] for n in AVERAGES if count >= n}
        return {n: (diffs[n] / n if n in diffs else None) for n in AVERAGES}


def _period_key(period: str):
    if period == "day":
        return lambda d: d
    if period == "week":
        return lambda d: d.isocalendar()[:2]
    if period == "month":
        return lambda d: (d.year, d.month)
    raise ValueError("仅支持日、周、月线")


def _begin(first: date, period: str) -> date:
    """从周期首日检查，不能把月中或周中开始的缺段当成完整周期。"""
    if period == "week":
        return max(FIRST, first - timedelta(days=first.weekday()))
    if period == "month":
        return first.replace(day=1)
    return first


def _change(close: Decimal | None, base: Decimal | None) -> Decimal | None:
    return (close - base) * 100 / base if close is not None and base and base > 0 else None


def _total(rows: list[Row], field: str) -> Decimal | None:
    if all(row[field] is not None for row in rows):
        return sum((Decimal(row[field]) for row in rows), Decimal(0))
    return None


def _valid_price(row: Row | None) -> bool:
    return row is not None and all(row[k] is not None for k in ("open", "high", "low", "close"))


def chart(db: Connection, sid: str, first: date, last: date, *, period: str = "day",
          stock: bool = False, focus: date | None = None, listed: date | None = None,
          show_from: date | None = None, prices: dict[tuple[str], Row] | None = None) -> Chart:
    """先按完整交易日历分组，再裁显示范围。停牌跳过，缺失则整段均线重新计数。"""
    code, market = symbol(sid)
    if not stock:
        if sid not in INDICES:
            raise ValueError("总览只支持四大指数")
        listed = INDICES[sid]
    key = _period_key(period)
    begin = max(_begin(first, period), listed or FIRST, FIRST)
    visible = show_from or first
    if prices is None:
        table = "stock_daily_price" if stock else "index_daily_price"
        source = "mairui.hsstock.history" if stock else "mairui.hsindex.history"
        rows = db.execute(f"""SELECT * FROM {table} WHERE market=? AND code=? AND source=?
                              AND as_of_date BETWEEN ? AND ?""",
                          (market, code, source, begin.isoformat(), last.isoformat()))
        prices = latest(rows, "as_of_date")
    bars, missing = [], []
    paused = None
    previous = None
    closes = _RunningAverages()
    amounts = _RunningAverages()
    volumes = _RunningAverages()
    last_unit = None
    sessions = days(begin, last)
    if not stock:
        # 未发布的尾部不参与分组，周期内部的真实缺口仍会中断均线。
        latest_date = next((on for on in reversed(sessions)
                            if on >= visible and _valid_price(prices.get((on.isoformat(),)))), None)
        if latest_date:
            sessions = days(begin, latest_date)
    for _, group in groupby(sessions, key):
        traded = []
        gap = False
        for on in group:
            row = prices.get((on.isoformat(),))
            if row and stock and row["sf"] == 1:
                if on == focus:
                    paused = on
            elif not _valid_price(row):
                gap = True
                if on >= visible:
                    missing.append(on)
            else:
                traded.append(row)
        if gap:
            closes.clear()
            amounts.clear()
            volumes.clear()
            previous = None
            continue
        if not traded:
            continue
        end = date.fromisoformat(traded[-1]["as_of_date"])
        emit = end >= visible
        close = Decimal(traded[-1]["close"])
        sma = closes.push(close, emit=emit)
        prev = decimal(traded[0], "previous_close") if stock else previous
        previous = close
        unit = "手" if stock else traded[0]["volume_unit"]
        if not stock and any(r["volume_unit"] != unit for r in traded):
            unit = None
        volume = _total(traded, "volume_lots" if stock else "volume") if unit else None
        amount = _total(traded, "amount_yuan")
        if last_unit != unit:
            volumes.clear()
        last_unit = unit
        volume_ma = volumes.push(volume, emit=emit)
        amount_ma = amounts.push(amount, emit=emit)
        if not emit:
            continue
        diff = close - prev if prev is not None else None
        start_on = date.fromisoformat(traded[0]["as_of_date"])
        fields = (
            end, Decimal(traded[0]["open"]), max(Decimal(r["high"]) for r in traded),
            min(Decimal(r["low"]) for r in traded), close, prev, diff,
            diff * 100 / prev if prev else None, volume, unit, amount, sma, tuple(Evidence.of(r) for r in traded))
        if stock:
            bars.append(Bar(*fields, start_on, amount_ma, volume_ma))
        else:
            bars.append(IndexBar(*fields, start_on, amount_ma, volume_ma))
    if stock:
        return Chart(bars, missing, paused)

    # 周/月视图仍用同一版日收盘绘制横卡，不把周涨幅、月涨幅当作日涨幅。
    def close_on(on: date) -> Decimal | None:
        row = prices.get((on.isoformat(),))
        return decimal(row, "close") if _valid_price(row) else None

    daily = None if period == "day" else [
        DailyClose(on, value) for on in sessions if on >= visible and (value := close_on(on)) is not None]
    change = _change(close_on(latest_date), close_on(sessions[-2])) if latest_date and len(sessions) >= 2 else None
    return IndexChart(bars, missing, None, latest_date, daily, change)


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


@dataclass(frozen=True)
class TurnoverBar:
    from_date: date
    date: date
    amount_yuan: Decimal | None
    amount_averages: dict[int, Decimal | None]


def turnover_bars(rows: list[Turnover], period: str, show_from: date) -> list[TurnoverBar]:
    """日历中每个交易日都有一行。周期内缺一市即留空，不拼凑周、月合计。"""
    key = _period_key(period)
    window = _RunningAverages()
    result = []
    for _, group in groupby(rows, lambda row: key(row.date)):
        block = list(group)
        values = [row.total_yuan for row in block]
        amount = sum(values) if None not in values else None
        emit = block[-1].date >= show_from
        averages = window.push(amount, emit=emit)
        if emit:
            result.append(TurnoverBar(block[0].date, block[-1].date, amount, averages))
    return result


@dataclass(frozen=True)
class TurnoverPercentile:
    effective_mode: PercentileMode
    start: date | None
    end: date | None
    sample_days: int = 0
    as_of: date | None = None
    today_yuan: Decimal | None = None
    percentile: Decimal | None = None
    p80_yuan: Decimal | None = None
    p20_yuan: Decimal | None = None
    avg_yuan: Decimal | None = None
    max_yuan: Decimal | None = None
    max_date: date | None = None
    min_yuan: Decimal | None = None
    min_date: date | None = None
    ratio_20d: Decimal | None = None


def turnover_percentile(rows: list[Turnover], mode: PercentileMode = "1y", *,
                        anchor: date | None = None, start: date | None = None,
                        end: date | None = None, show_from: date = FIRST) -> TurnoverPercentile:
    """分位仅含窗口内完整日。较前 20 日均排除当日，预读区只用于补足比较基数。"""
    if mode == "custom":
        if start is None or end is None:
            raise ValueError("请选择起止日期")
        if start > end:
            raise ValueError("起始日期不能晚于结束日期")
    else:
        end = next((r.date for r in reversed(rows) if r.date >= show_from and r.total_yuan is not None), None)
        if mode == "anchor" and (not anchor or not end or anchor > end):
            mode = "1y"
        if not end:
            return TurnoverPercentile(mode, None, None)
        if mode == "anchor":
            start = anchor
        else:
            year = end.year - (3 if mode == "3y" else 1)
            try:
                start = end.replace(year=year)
            except ValueError:
                start = end.replace(year=year, day=28)
    start = max(start, show_from)
    sample = [r for r in rows if start <= r.date <= end and r.total_yuan is not None]
    if not sample:
        return TurnoverPercentile(mode, start, end)
    current = sample[-1]
    values = sorted(r.total_yuan for r in sample)
    n = len(values)
    rank = sum(v <= current.total_yuan for v in values)
    maximum = next(r.date for r in reversed(sample) if r.total_yuan == values[-1])
    minimum = next(r.date for r in reversed(sample) if r.total_yuan == values[0])
    prior = [r for r in rows if r.date < current.date][-20:]
    ratio = None
    if (len(prior) == 20 and all(r.total_yuan is not None for r in prior)
            and tuple(r.date for r in prior) == days(prior[0].date, current.date - DAY)):
        avg20 = sum(r.total_yuan for r in prior) / 20
        if avg20 > 0:
            ratio = current.total_yuan / avg20
    return TurnoverPercentile(
        mode, start, end, n, current.date, current.total_yuan, Decimal(rank) * 100 / n,
        values[(n - 1) * 4 // 5], values[(n - 1) // 5], sum(values) / n,
        values[-1], maximum, values[0], minimum, ratio)


@dataclass(frozen=True)
class IndexAnchors:
    low_date: date | None
    low_close: Decimal | None
    low_return_pct: Decimal | None
    high_date: date | None
    high_close: Decimal | None
    high_return_pct: Decimal | None


@dataclass(frozen=True)
class Anchors:
    sync: bool
    items: dict[str, IndexAnchors]


def _preferences(db: Connection) -> dict:
    row = db.execute("SELECT value_json FROM user_prefs WHERE name='overview_anchors'").fetchone()
    if row:
        return json.loads(row[0])
    return {"sync": True, "items": {sid: {"low": None, "high": None} for sid in INDEX_ORDER}}


def save_anchors(db: Connection, *, sync: bool, sid: str | None = None,
                 slot: Slot | None = None, date: date | None = None) -> None:
    """只持久化选择。切换同步开关本身不会覆盖各指数已有的日期。"""
    prefs = _preferences(db)
    prefs["sync"] = sync
    if slot is not None:
        if sid not in INDEX_ORDER or slot not in ("low", "high"):
            raise ValueError("请选择四大指数的起点或高点")
        for target in INDEX_ORDER if sync else (sid,):
            prefs["items"][target][slot] = date.isoformat() if date else None
    db.execute("""INSERT INTO user_prefs VALUES ('overview_anchors',?)
                  ON CONFLICT(name) DO UPDATE SET value_json=excluded.value_json""", (json.dumps(prefs),))


def anchors(db: Connection, as_of: dict[str, date | None]) -> Anchors:
    """严格按所选日与最新收盘日分别取版，包括窗口外的锚点，不借相邻交易日。"""
    prefs = _preferences(db)
    items = {}
    for sid in INDEX_ORDER:
        code, market = symbol(sid)
        current_as_of = as_of[sid]

        def close_on(on: date | None) -> Decimal | None:
            if not on or not current_as_of or on > current_as_of:
                return None
            row = facts.latest(db, facts.IndexPrice, facts.FactKey(market, on, code),
                               source="mairui.hsindex.history")
            close = decimal(row, "close")
            return close if close is not None and close > 0 else None

        current = close_on(current_as_of)
        entry = prefs["items"][sid]
        low = date.fromisoformat(entry["low"]) if entry["low"] else None
        high = date.fromisoformat(entry["high"]) if entry["high"] else None
        low_close, high_close = close_on(low), close_on(high)
        items[sid] = IndexAnchors(low, low_close, _change(current, low_close),
                                  high, high_close, _change(current, high_close))
    return Anchors(prefs["sync"], items)


@dataclass(frozen=True)
class OverviewPoolMember:
    sid: str
    name: str
    tracking_index: str
    flow_yuan: Decimal | None
    status: str


@dataclass(frozen=True)
class OverviewFlowPoint:
    date: date
    amount_yuan: Decimal | None


@dataclass(frozen=True)
class NationalTeam:
    pool_id: str
    pool_name: str
    as_of: date | None
    member_count: int
    valid_count: int
    day_yuan: Decimal | None
    totals: dict[int, etf.Total]
    members: list[OverviewPoolMember]
    other_yuan: Decimal | None
    daily: list[OverviewFlowPoint]


def home_pool(db: Connection) -> pools.FlowPool:
    return pools.select(pools.pools(db), None)


def home_members(db: Connection) -> tuple[str, ...]:
    """总览读取和更新共用此绑定，不从目录或缓存推断成员。"""
    return home_pool(db).members


def _member(db: Connection, sid: str, row: etf.Daily | None) -> OverviewPoolMember:
    code, market = symbol(sid)
    catalog = db.execute("""SELECT coalesce(short_name, name), tracking_index FROM etf_catalog
                            WHERE market=? AND code=?""", (market, code)).fetchone()
    tracking = (catalog and catalog[1]) or etf.TRACKING.get(sid) or (catalog and catalog[0]) or code
    name = (catalog and catalog[0]) or tracking
    value = row.flow_yuan if row else None
    status = "有效" if value is not None else (row and row.reason) or "缺可比份额差或当日人民币净值"
    return OverviewPoolMember(sid, name, tracking, value, status)


def national_team(db: Connection, first: date, last: date, period: str, *,
                  chart_last: date | None = None) -> NationalTeam:
    """右栏截至最后有净申赎的交易日，同轴柱则跟随主图，尾部未发布留空。"""
    begin = _begin(first, period)
    pool = home_pool(db)
    series = {sid: etf.series(db, sid, begin, last) for sid in pool.members}
    flows = {on: [] for on in days(begin, last)}
    for rows in series.values():
        for row in rows:
            if row.flow_yuan is not None:
                flows[row.date].append(row.flow_yuan)

    team_as_of = next((on for on in reversed(flows) if on >= first and flows[on]), None)
    amounts = flows[team_as_of] if team_as_of else []
    members = []
    for sid, rows in series.items():
        current = next((r for r in reversed(rows) if r.date == team_as_of), None)
        members.append(_member(db, sid, current))
    count = len(members)
    complete = {on: sum(values) if values and len(values) == count else None for on, values in flows.items()}
    history = [value for on, value in complete.items() if team_as_of and first <= on <= team_as_of]
    totals = etf.pool_totals(history, (5, 20))
    if chart_last is None:
        chart_last = _header_date(index_dates(db, first, last))
    daily = []
    for _, group in groupby(days(begin, chart_last or team_as_of or last), _period_key(period)):
        block = list(group)
        on = block[-1]
        if on < first:
            continue
        if period == "day":
            value = sum(flows[on]) if flows[on] else None
        else:
            values = [complete[d] for d in block]
            value = sum(values) if None not in values else None
        daily.append(OverviewFlowPoint(on, value))

    other = None
    if count > 4:
        members.sort(key=lambda m: abs(m.flow_yuan) if m.flow_yuan is not None else -1, reverse=True)
        rest = [m.flow_yuan for m in members[4:]]
        if None not in rest:
            other = sum(rest)
    return NationalTeam(str(pool.pool_id), pool.name, team_as_of, count, len(amounts),
                        sum(amounts) if amounts else None, totals, members, other, daily)


def index_dates(db: Connection, first: date, last: date) -> dict[str, date | None]:
    """四指数分别取窗口内最新且开高低收齐全的日线。"""
    dates = {}
    for sid in INDEX_ORDER:
        stamp = db.execute("""SELECT max(as_of_date) FROM index_daily_price
                WHERE code=? AND market=? AND as_of_date BETWEEN ? AND ? AND source='mairui.hsindex.history'
                AND open IS NOT NULL AND high IS NOT NULL AND low IS NOT NULL AND close IS NOT NULL""",
                           (*symbol(sid), first.isoformat(), last.isoformat())).fetchone()[0]
        dates[sid] = date.fromisoformat(stamp) if stamp else None
    return dates


def _header_date(dates: dict[str, date | None]) -> date | None:
    return max((d for d in dates.values() if d), default=None)


def timestamps(db: Connection, first: date, last: date, *,
               dates: dict[str, date | None] | None = None) -> tuple[date | None, str | None]:
    """页头收盘日只看指数，取得时间涵盖总览展示的三类数据。"""
    if dates is None:
        dates = index_dates(db, first, last)
    span = (first.isoformat(), last.isoformat())
    records = [db.execute("""SELECT max(fetched_at) FROM market_turnover
                             WHERE as_of_date BETWEEN ? AND ?""", span).fetchone()]
    for sid in INDEX_ORDER:
        records.append(db.execute("""SELECT max(fetched_at) FROM index_daily_price
                WHERE code=? AND market=? AND as_of_date BETWEEN ? AND ? AND source='mairui.hsindex.history'""",
                                  (*symbol(sid), *span)).fetchone())
    for sid in home_members(db):
        records.append(db.execute("""SELECT max(fetched_at) FROM etf_daily_fact
                WHERE code=? AND market=? AND as_of_date BETWEEN ? AND ? AND kind IN ('price','shares','nav')""",
                                  (*symbol(sid), *span)).fetchone())
    return _header_date(dates), max((r[0] for r in records if r[0]), default=None)


def market(db: Connection, first: date, last: date, period: str, pct_mode: PercentileMode,
           pct_anchor_sid: str | None, pct_start: date | None, pct_end: date | None) -> dict:
    """同一只读快照内完成全部计算。窗口前最多预读 250 个交易日，不扩展下载范围。"""
    sid = pct_anchor_sid or INDEX_ORDER[0]
    if sid not in INDEX_ORDER:
        raise ValueError("总览只支持四大指数")
    dates = index_dates(db, first, last)
    as_of, updated_at = timestamps(db, first, last, dates=dates)
    saved = anchors(db, dates)
    prior = days(FIRST, first - DAY)
    begin = prior[-250] if len(prior) >= 250 else FIRST
    # 预读边界不在周期首日时，从下一个完整周期开始。
    if len(prior) > 250:
        key = _period_key(period)
        begin = next((d for d in prior[-250:] if key(d) != key(prior[-251])), first)
    rows = turnover(db, begin, last)
    turnover_latest = next((r.date for r in reversed(rows) if r.date >= first and r.inputs), None)
    chart_last = as_of or turnover_latest or last
    chart_rows = [r for r in rows if r.date <= chart_last]
    pct = turnover_percentile(rows, pct_mode, anchor=saved.items[sid].low_date,
                              start=pct_start, end=pct_end, show_from=first)
    return {
        "as_of": as_of, "updated_at": updated_at,
        "indices": {code: chart(db, code, begin, dates[code] or last, period=period, show_from=first)
                    for code in INDEX_ORDER},
        "turnover": [r for r in chart_rows if r.date >= first],
        "turnover_bars": turnover_bars(chart_rows, period, first),
        "turnover_percentile": pct, "anchors": saved,
        "national_team": national_team(db, first, last, period, chart_last=as_of),
    }
