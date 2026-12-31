"""按成交日复盘个股总市值、流通换手、高频看盘指标、锚点与估值。股本按实际生效日，财务按当时已披露数据。"""

import json
import zlib
from bisect import bisect_right
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from itertools import groupby
from sqlite3 import Connection, Row

from pmi.sources import fields
from pmi.sources.fields import symbol
from pmi.sources.mairui import FINANCE
from pmi.store import facts
from pmi.store.originals import read_original

from . import catalog, overview
from .common import DAY, FIRST, Evidence, days, decimal, latest
from .finance import DividendPlan, Reports, _is_implemented, _months_before, evidence, reports


@dataclass(frozen=True)
class Capital:
    shares: Decimal | None
    reason: str | None
    confirmation: str | None
    basis: Evidence | None
    tradable_shares: Decimal | None = None


@dataclass(frozen=True)
class Multiple:
    value: Decimal | None
    denominator: Decimal | None
    reason: str | None
    estimate: str | None = None


@dataclass(frozen=True)
class Valuation:
    date: date
    close: Decimal | None
    price_basis: Evidence | None
    capital: Capital
    market_cap: Decimal | None
    reason: str | None
    period: date | None
    pe_ttm: Multiple
    pb: Multiple
    ps: Multiple
    inputs: dict[date, dict[str, Evidence]]
    float_market_cap: Decimal | None = None
    float_ratio_pct: Decimal | None = None
    turnover_pct: Decimal | None = None


@dataclass(frozen=True)
class StockAnchors:
    low_date: date | None = None
    low_close: Decimal | None = None
    low_return_pct: Decimal | None = None
    high_date: date | None = None
    high_close: Decimal | None = None
    high_return_pct: Decimal | None = None


@dataclass(frozen=True)
class TurnoverPoint:
    date: date
    turnover_pct: Decimal | None
    ma20: Decimal | None


@dataclass(frozen=True)
class StockMetrics:
    latest_date: date | None = None
    close: Decimal | None = None
    change: Decimal | None = None
    change_pct: Decimal | None = None
    high: Decimal | None = None
    low: Decimal | None = None
    amp_pct: Decimal | None = None
    market_cap: Decimal | None = None
    float_market_cap: Decimal | None = None
    float_ratio_pct: Decimal | None = None
    total_shares: Decimal | None = None
    tradable_shares: Decimal | None = None
    capital_date: date | None = None
    capital_confirmation: str | None = None
    capital_reason: str | None = None
    amount_yuan: Decimal | None = None
    volume_lots: Decimal | None = None
    amount_ma20: Decimal | None = None
    amount_ratio_20d: Decimal | None = None
    turnover_pct: Decimal | None = None
    turnover_ma20: Decimal | None = None
    turnover_ratio_20d: Decimal | None = None
    turnover_sum_5d: Decimal | None = None
    return_5d_pct: Decimal | None = None
    return_20d_pct: Decimal | None = None
    return_60d_pct: Decimal | None = None
    has_recent_ex_dividend: bool = False
    year_high: Decimal | None = None
    year_low: Decimal | None = None
    year_position_pct: Decimal | None = None


def _bonus_days(rows: list[Row]) -> set[date]:
    """只看已实施且给出除权日或红股上市日的送转，与分红模块统一实施状态口径。"""
    events = defaultdict(dict)
    for row in latest(rows, "as_of_date", "kind", "item").values():
        if row["kind"] in ("dividends", "dividend_event"):
            events[row["kind"], row["as_of_date"]][row["item"]] = row
    result = set()
    for event in events.values():
        status = (event["line"]["text_value"] or "") if "line" in event else ""
        if any(decimal(event.get(k), "value") for k in ("give", "change")):
            for field in ("cdate", "hdate"):
                if field in event and event[field]["text_value"]:
                    on = date.fromisoformat(event[field]["text_value"][:10])
                    if _is_implemented(status, on):
                        result.add(on)
                    break
    return result


def _capital(on: date, changes: list[date], by_day: dict[date, list[Row]], bonuses: set[date]) -> Capital:
    """取 bdrq 不晚于成交日的最近一组。相同 plrq 的冲突总股数不可强行选版。"""
    i = bisect_right(changes, on) - 1
    if i < 0:
        return Capital(None, "缺生效日不晚于当日的期初股本", None, None)
    effective = changes[i]
    candidates = by_day[effective]
    row = max(candidates, key=lambda r: (r["published_at"] or "", r["version"]))
    basis = Evidence.of(row)
    same_pub = [r for r in candidates if r["published_at"] == row["published_at"]]
    values = {decimal(r, "total_shares") for r in same_pub}
    if len(values) != 1:
        return Capital(None, "同一生效日和公告版本的总股本冲突", None, basis)
    shares = values.pop()
    if shares is None or shares <= 0:
        return Capital(None, "总股本缺失或非正", None, basis)
    if any(effective < event <= on for event in bonuses):
        return Capital(None, "送转尚未反映在股本变动表中", None, basis)
    tradable_set = {decimal(r, "tradable_a_shares") for r in same_pub}
    tradable = tradable_set.pop() if len(tradable_set) == 1 else None
    if tradable is not None and tradable <= 0:
        tradable = None
    note = None
    if not row["published_at"]:
        note = "股本公告日未知"
    elif row["published_at"][:10] >= on.isoformat():
        note = "事后公告确认"
    return Capital(shares, None, note, basis, tradable)


def _ttm(data: Reports, on: date, field: str) -> Decimal | None:
    """年报覆盖四季，其他期用上年全年加本年累计减上年同期。"""
    def amount(period):
        return decimal(data.get(period, {}).get(("income", field)), "value")

    current = amount(on)
    if on.month == 12 or current is None:
        return current
    annual = amount(date(on.year - 1, 12, 31))
    earlier = amount(on.replace(year=on.year - 1))
    if annual is None or earlier is None:
        return None
    return annual + current - earlier


def _equity(data: Reports, on: date) -> tuple[Decimal | None, str | None]:
    """普通股权益优先。只有合并归母权益时标注近似，库存股金额不得再次扣减。"""
    balance = data[on]

    def amount(item):
        return decimal(balance.get(("balance", item)), "value")

    direct = amount("equity")
    if direct is not None:
        return direct, None
    parent, other = amount("gsmgdqsyhj"), amount("other_equity")
    if parent is None:
        return None, None
    if other is not None:
        return (parent - other, None) if other >= 0 else (None, None)
    assets, liabilities = amount("zczj"), amount("fzhj")
    if (assets is not None and parent > assets) or (liabilities is not None and liabilities < 0):
        return None, None
    if any(decimal(r.get(("balance", "other_equity")), "value") for r in data.values()):
        return None, None
    return parent, "以合并归母权益近似普通股权益，未单列其他权益工具"


def _multiple(cap: Decimal | None, reason: str | None, base: Decimal | None, field: str,
              estimate: str | None = None) -> Multiple:
    if base is None:
        reason = "缺可用的" + field
    elif base == 0:
        reason = field + "为零"
    elif base < 0:
        reason = "近四季亏损" if field == "四季归母净利润" else field + "为负"
    return Multiple(cap / base if reason is None else None, base, reason, estimate)


def valuations(db: Connection, sid: str, first: date, last: date, *,
               prices: dict[tuple[str], Row] | None = None,
               by_day: dict[date, list[Row]] | None = None,
               finance_rows: list[Row] | None = None,
               bonuses: set[date] | None = None) -> list[Valuation]:
    """一次读取区间内的依据。只有成交日产生市值，停牌日不出现在逐日明细中。"""
    code, market = symbol(sid)
    if prices is None:
        prices = latest(db.execute("""SELECT * FROM stock_daily_price WHERE market=? AND code=?
                        AND source='mairui.hsstock.history'
                        AND as_of_date BETWEEN ? AND ?""", (market, code, first.isoformat(), last.isoformat())),
                        "as_of_date")
    else:
        lo, hi = first.isoformat(), last.isoformat()
        prices = {k: r for k, r in prices.items() if lo <= k[0] <= hi}
    if by_day is None:
        by_day = defaultdict(list)
        for row in db.execute("""SELECT * FROM stock_capital WHERE market=? AND code=?
                               AND source='mairui.hsstock.financial.capital'""", (market, code)):
            by_day[date.fromisoformat(row["as_of_date"])].append(row)
    changes = sorted(by_day)
    rows = db.execute("SELECT * FROM stock_finance_fact WHERE market=? AND code=?", (market, code)).fetchall() if finance_rows is None else finance_rows
    bonuses = _bonus_days(rows) if bonuses is None else bonuses
    # 只在有新披露时重算财务分母，避免逐交易日重扫整套报表。
    def public_time(row):
        # 库内时刻均为北京时间。只有日期的财报，收盘后才算公开。
        stamp = row["published_at"]
        return stamp if len(stamp) > 10 else stamp + "T15:00:00.000001+08:00"

    statements = sorted((r for r in rows if r["kind"] in FINANCE and r["published_at"]), key=public_time)
    cursor = 0
    period = None
    income = sales = equity = estimate = None
    inputs = {}
    output = []
    cap_cache: dict[tuple[int, bool, bool], Capital] = {}
    for (stamp,), row in sorted(prices.items()):
        if row["sf"] == 1:
            continue
        on = date.fromisoformat(stamp)
        idx = bisect_right(changes, on) - 1
        eff = changes[idx] if idx >= 0 else None
        has_bonus = bool(eff is not None and any(eff < d <= on for d in bonuses))
        late_pub = False
        if idx >= 0:
            cands = by_day[eff]
            top = max(cands, key=lambda r: (r["published_at"] or "", r["version"]))
            late_pub = bool(top["published_at"] and top["published_at"][:10] >= stamp)
        ckey = (idx, has_bonus, late_pub)
        capital = cap_cache.get(ckey)
        if capital is None:
            capital = _capital(on, changes, by_day, bonuses)
            cap_cache[ckey] = capital
        price = decimal(row, "close")
        reason = "缺同日不复权收盘价" if price is None else capital.reason
        cap = price * capital.shares if reason is None else None
        float_cap = price * capital.tradable_shares if reason is None and capital.tradable_shares else None
        float_ratio = (capital.tradable_shares * 100 / capital.shares
                       if reason is None and capital.tradable_shares and capital.shares else None)
        lots = decimal(row, "volume_lots")
        turnover = (lots * Decimal(100) * Decimal(100) / capital.tradable_shares
                    if reason is None and lots is not None and capital.tradable_shares else None)
        cutoff = stamp + "T15:00:00.000000+08:00"
        start = cursor
        while cursor < len(statements) and public_time(statements[cursor]) <= cutoff:
            cursor += 1
        if cursor != start:
            data = reports(statements[:cursor])
            period = max(data, default=None)
            if period:
                bases = {period}
                if period.month != 12:
                    bases.update({period.replace(year=period.year - 1), date(period.year - 1, 12, 31)})
                income = _ttm(data, period, "gsmgsyzzdjlr")
                sales = _ttm(data, period, "yysr")
                equity, estimate = _equity(data, period)
                inputs = evidence(data, bases)
        output.append(Valuation(
            on, price, Evidence.of(row), capital, cap, reason, period,
            _multiple(cap, reason, income, "四季归母净利润"),
            _multiple(cap, reason, equity, "期末普通股权益", estimate),
            _multiple(cap, reason, sales, "四季营业收入"), inputs,
            float_cap, float_ratio, turnover))
    return output


def _anchor_prefs(db: Connection) -> dict[str, dict[str, str | None]]:
    row = db.execute("SELECT value_json FROM user_prefs WHERE name='stock_anchors'").fetchone()
    return json.loads(row[0]) if row else {}


def save_anchors(db: Connection, sid: str, slot: overview.Slot, on: date | None) -> None:
    """单只个股独立持久化起点/高点交易日，空库无预填。"""
    item = catalog.lookup(db, sid)
    if item.kind != "stock":
        raise ValueError("个股锚点仅适用于股票")
    if slot not in ("low", "high"):
        raise ValueError("请选择起点或高点")
    prefs = _anchor_prefs(db)
    entry = prefs.setdefault(sid, {"low": None, "high": None})
    entry[slot] = on.isoformat() if on else None
    if entry["low"] is None and entry["high"] is None:
        prefs.pop(sid, None)
    db.execute("""INSERT INTO user_prefs VALUES ('stock_anchors',?)
                  ON CONFLICT(name) DO UPDATE SET value_json=excluded.value_json""", (json.dumps(prefs),))


def latest_traded_date(db: Connection, sid: str, first: date, last: date) -> date | None:
    """读取区间内最新有效交易日（排除停牌及空收盘，按最新版本去重）。"""
    code, market = symbol(sid)
    rows = latest(db.execute("""SELECT as_of_date, close, sf, published_at, version FROM stock_daily_price
                                WHERE market=? AND code=? AND source='mairui.hsstock.history'
                                AND as_of_date BETWEEN ? AND ?""",
                             (market, code, first.isoformat(), last.isoformat())), "as_of_date")
    valid = [date.fromisoformat(stamp) for (stamp,), row in rows.items()
             if row["sf"] != 1 and row["close"] is not None]
    return max(valid, default=None)


def anchors(db: Connection, sid: str, current_as_of: date | None) -> StockAnchors:
    """严格按所选日和最新成交日不复权收盘价计算锚点涨跌，停牌日或缺日留空不借相邻日。"""
    entry = _anchor_prefs(db).get(sid)
    if not entry:
        return StockAnchors()
    code, market = symbol(sid)

    def close_on(on: date | None) -> Decimal | None:
        if not on or not current_as_of or on > current_as_of:
            return None
        row = facts.latest(db, facts.StockPrice, facts.FactKey(market, on, code),
                           source="mairui.hsstock.history")
        if not row or row["sf"] == 1:
            return None
        close = decimal(row, "close")
        return close if close is not None and close > 0 else None

    def delta(cur: Decimal | None, base: Decimal | None) -> Decimal | None:
        return (cur - base) * 100 / base if cur is not None and base and base > 0 else None

    current = close_on(current_as_of)
    low = date.fromisoformat(entry["low"]) if entry.get("low") else None
    high = date.fromisoformat(entry["high"]) if entry.get("high") else None
    low_close, high_close = close_on(low), close_on(high)
    return StockAnchors(low, low_close, delta(current, low_close), high, high_close, delta(current, high_close))


def turnover_series(db: Connection, sid: str, first: date, last: date, *,
                    period: str = "day", listed: date | None = None,
                    show_from: date | None = None,
                    prices: dict[tuple[str], Row] | None = None,
                    by_day: dict[date, list[Row]] | None = None,
                    bonuses: set[date] | None = None) -> list[TurnoverPoint]:
    """与个股 K 线同周期、同缺口重置规则计算流通换手率及 20 周期均换手。"""
    code, market = symbol(sid)
    key = overview._period_key(period)
    begin = max(overview._begin(first, period), listed or FIRST, FIRST)
    visible = show_from or first
    if prices is None:
        prices = latest(db.execute("""SELECT * FROM stock_daily_price WHERE market=? AND code=?
                        AND source='mairui.hsstock.history' AND as_of_date BETWEEN ? AND ?""",
                        (market, code, begin.isoformat(), last.isoformat())), "as_of_date")
    if by_day is None:
        by_day = defaultdict(list)
        for row in db.execute("""SELECT * FROM stock_capital WHERE market=? AND code=?
                               AND source='mairui.hsstock.financial.capital'""", (market, code)):
            by_day[date.fromisoformat(row["as_of_date"])].append(row)
    changes = sorted(by_day)
    if bonuses is None:
        bonuses = _bonus_days(db.execute("SELECT * FROM stock_finance_fact WHERE market=? AND code=?", (market, code)).fetchall())

    window: deque[Decimal] = deque(maxlen=20)
    win_sum = Decimal(0)
    points: list[TurnoverPoint] = []
    cap_cache: dict[tuple[int, bool], Capital] = {}
    for _, group in groupby(days(begin, last), key):
        traded = []
        gap = False
        for on in group:
            row = prices.get((on.isoformat(),))
            if row and row["sf"] == 1:
                continue
            if not overview._valid_price(row):
                gap = True
            else:
                traded.append(row)
        if gap:
            window.clear()
            win_sum = Decimal(0)
            continue
        if not traded:
            continue
        end = date.fromisoformat(traded[-1]["as_of_date"])
        day_turns: list[Decimal | None] = []
        for row in traded:
            on = date.fromisoformat(row["as_of_date"])
            idx = bisect_right(changes, on) - 1
            eff = changes[idx] if idx >= 0 else None
            has_bonus = bool(eff is not None and any(eff < d <= on for d in bonuses))
            cap = cap_cache.get((idx, has_bonus))
            if cap is None:
                cap = _capital(on, changes, by_day, bonuses)
                cap_cache[(idx, has_bonus)] = cap
            lots = decimal(row, "volume_lots")
            day_turns.append(
                lots * Decimal(100) * Decimal(100) / cap.tradable_shares
                if cap.reason is None and lots is not None and cap.tradable_shares else None)
        value = sum(day_turns, Decimal(0)) if day_turns and None not in day_turns else None
        if value is None:
            window.clear()
            win_sum = Decimal(0)
            ma20 = None
        else:
            if len(window) == 20:
                win_sum -= window[0]
            window.append(value)
            win_sum += value
            ma20 = win_sum / 20 if len(window) == 20 else None
        if end >= visible:
            points.append(TurnoverPoint(end, value, ma20))
    return points


def metrics(db: Connection, sid: str, first: date, last: date, vals: list[Valuation],
            plans: list[DividendPlan], *, listed: date | None = None,
            prices: dict[tuple[str], Row] | None = None,
            price_floor: date | None = None,
            by_day: dict[date, list[Row]] | None = None,
            bonuses: set[date] | None = None) -> StockMetrics:
    """计算顶部 6 格高频看盘指标。停牌跳过不算缺口；窗口内真实缺日时对应滚动项留空。"""
    if not vals:
        return StockMetrics()
    code, market = symbol(sid)
    latest_val = vals[-1]
    latest_date = latest_val.date
    # 预读至少近 1 年日线用于 1 年高低点、60 日涨跌与前 20 日均量额/换手。
    year_floor = _months_before(latest_date, 12)
    prior_days = days(max(listed or FIRST, FIRST), latest_date)
    pre_start = min(first, year_floor, prior_days[-260] if len(prior_days) >= 260 else (prior_days[0] if prior_days else first))
    pre_start = max(pre_start, listed or FIRST, FIRST)
    if prices is None or (price_floor is not None and pre_start < price_floor):
        prices = latest(db.execute("""SELECT * FROM stock_daily_price WHERE market=? AND code=?
                        AND source='mairui.hsstock.history' AND as_of_date BETWEEN ? AND ?""",
                        (market, code, pre_start.isoformat(), latest_date.isoformat())), "as_of_date")
    val_by_date = {v.date: v for v in vals}
    if by_day is None:
        by_day = defaultdict(list)
        for row in db.execute("""SELECT * FROM stock_capital WHERE market=? AND code=?
                               AND source='mairui.hsstock.financial.capital'""", (market, code)):
            by_day[date.fromisoformat(row["as_of_date"])].append(row)
    changes = sorted(by_day)
    if bonuses is None:
        bonuses = _bonus_days(db.execute("SELECT * FROM stock_finance_fact WHERE market=? AND code=?", (market, code)).fetchall())

    def day_turnover(on: date, row: Row) -> Decimal | None:
        if on in val_by_date:
            return val_by_date[on].turnover_pct
        cap = _capital(on, changes, by_day, bonuses)
        lots = decimal(row, "volume_lots")
        return (lots * Decimal(100) * Decimal(100) / cap.tradable_shares
                if cap.reason is None and lots is not None and cap.tradable_shares else None)

    # 切出截至 latest_date 的末段无缺日有效交易序列，同时收集近 1 年内全部有效交易日用于 1 年高低水位
    contiguous: list[tuple[date, Row, Decimal | None]] = []
    year_rows: list[Row] = []
    for on in days(pre_start, latest_date):
        row = prices.get((on.isoformat(),))
        if row and row["sf"] == 1:
            continue
        if not overview._valid_price(row):
            contiguous.clear()
            continue
        assert row is not None
        contiguous.append((on, row, day_turnover(on, row)))
        if on >= year_floor:
            year_rows.append(row)

    last_row = prices.get((latest_date.isoformat(),))
    close = decimal(last_row, "close") if last_row else latest_val.close
    high = decimal(last_row, "high") if last_row else None
    low = decimal(last_row, "low") if last_row else None
    prev = decimal(last_row, "previous_close") if last_row else None
    diff = close - prev if close is not None and prev is not None else None
    chg_pct = diff * 100 / prev if diff is not None and prev and prev > 0 else None
    amp_pct = (high - low) * 100 / prev if high is not None and low is not None and prev and prev > 0 else None
    amt = decimal(last_row, "amount_yuan") if last_row else None
    lots = decimal(last_row, "volume_lots") if last_row else None

    amt_ma20 = amt_ratio = None
    turn_ma20 = turn_ratio = None
    turn_sum5 = None
    ret5 = ret20 = ret60 = None
    has_ex_60 = False

    if contiguous and contiguous[-1][0] == latest_date:
        if len(contiguous) >= 21:
            prior20_amts = [decimal(r, "amount_yuan") for _, r, _ in contiguous[-21:-1]]
            if None not in prior20_amts:
                amt_ma20 = sum(prior20_amts, Decimal(0)) / 20
                if amt is not None and amt_ma20 > 0:
                    amt_ratio = amt / amt_ma20
            prior20_turns = [t for _, _, t in contiguous[-21:-1]]
            if None not in prior20_turns:
                turn_ma20 = sum(prior20_turns, Decimal(0)) / 20
                if latest_val.turnover_pct is not None and turn_ma20 > 0:
                    turn_ratio = latest_val.turnover_pct / turn_ma20
        if len(contiguous) >= 5:
            last5_turns = [t for _, _, t in contiguous[-5:]]
            if None not in last5_turns:
                turn_sum5 = sum(last5_turns, Decimal(0))

        def trail_ret(n: int) -> tuple[Decimal | None, date | None]:
            if len(contiguous) <= n or close is None:
                return None, None
            base_date, base_row, _ = contiguous[-1 - n]
            base_close = decimal(base_row, "close")
            if base_close is None or base_close <= 0:
                return None, base_date
            return (close - base_close) * 100 / base_close, base_date

        ret5, d5 = trail_ret(5)
        ret20, d20 = trail_ret(20)
        ret60, d60 = trail_ret(60)
        ex_floor = d60 or d20 or d5
        if ex_floor is not None:
            has_ex_60 = any(
                p.implemented and p.ex_date is not None and ex_floor < p.ex_date <= latest_date
                and ((p.send_per_10 or 0) > 0 or (p.give_per_10 or 0) > 0 or (p.change_per_10 or 0) > 0)
                for p in plans)

    yr_high = max((Decimal(r["high"]) for r in year_rows), default=None) if year_rows else None
    yr_low = min((Decimal(r["low"]) for r in year_rows), default=None) if year_rows else None
    yr_pos = None
    if close is not None and yr_high is not None and yr_low is not None and yr_high > yr_low:
        raw_pos = (close - yr_low) * 100 / (yr_high - yr_low)
        yr_pos = max(Decimal(0), min(Decimal(100), raw_pos))

    return StockMetrics(
        latest_date=latest_date, close=close, change=diff, change_pct=chg_pct,
        high=high, low=low, amp_pct=amp_pct,
        market_cap=latest_val.market_cap, float_market_cap=latest_val.float_market_cap,
        float_ratio_pct=latest_val.float_ratio_pct,
        total_shares=latest_val.capital.shares, tradable_shares=latest_val.capital.tradable_shares,
        capital_date=latest_val.capital.basis.date if latest_val.capital.basis else None,
        capital_confirmation=latest_val.capital.confirmation,
        capital_reason=latest_val.reason,
        amount_yuan=amt, volume_lots=lots, amount_ma20=amt_ma20, amount_ratio_20d=amt_ratio,
        turnover_pct=latest_val.turnover_pct, turnover_ma20=turn_ma20,
        turnover_ratio_20d=turn_ratio, turnover_sum_5d=turn_sum5,
        return_5d_pct=ret5, return_20d_pct=ret20, return_60d_pct=ret60,
        has_recent_ex_dividend=has_ex_60,
        year_high=yr_high, year_low=yr_low, year_position_pct=yr_pos)


def _same_period(raw_value: object, target: date) -> bool:
    try:
        return fields.day(raw_value, "经营报告期", optional=True) == target
    except fields.Invalid:
        return False


def _raw_ratios_from_original(db: Connection, original_id: int, source: str,
                              target: date) -> dict[tuple[str, str], Decimal]:
    """按入库时的报告期规则，提取原件中各维度、分项的原始占比。"""
    try:
        doc = fields.decode(read_original(db, original_id))
    except (LookupError, ValueError, zlib.error):
        return {}
    found: dict[tuple[str, str], Decimal] = {}

    def collect(kind: str, name: str, raw: object) -> None:
        try:
            value = fields.number(raw, "经营占比", signed=True, optional=True)
        except fields.Invalid:
            return
        if value is not None:
            found[kind, name] = value

    if source == "ths.business" and isinstance(doc, dict):
        kind_map = {"product": "product", "industry": "industry", "area": "region"}
        for group in doc.get("data") or ():
            kind = kind_map.get(group.get("analysis_type")) if isinstance(group, dict) else None
            if not kind:
                continue
            for frame in group.get("time_operate_index_item_list") or ():
                if not isinstance(frame, dict) or not _same_period(frame.get("time"), target):
                    continue
                for item in frame.get("product_index_item_list") or ():
                    if not isinstance(item, dict) or str(item.get("level")) != "1":
                        continue
                    name = str(item.get("product_name") or "").strip()
                    for m in item.get("index_analysis_list") or ():
                        if isinstance(m, dict) and m.get("index_id") == "income":
                            collect(kind, name, m.get("account"))
    elif source == "eastmoney.business":
        em_rows = doc.get("zygcfx") if isinstance(doc, dict) else doc
        kind_map = {"1": "industry", "2": "product", "3": "region"}
        for item in em_rows or ():
            kind = kind_map.get(str(item.get("MAINOP_TYPE"))) if isinstance(item, dict) else None
            if not kind or not _same_period(item.get("REPORT_DATE"), target):
                continue
            collect(kind, str(item.get("ITEM_NAME") or "").strip(), item.get("MBI_RATIO"))
    return found


def _normalize_business_ratios(db: Connection, business: dict) -> None:
    """仅当留底原件证实数据库存放的是旧版未乘 100 的原始小数时换算为百分数，绝不按数值大小猜测。"""
    for stamp, dims in business.items():
        target = date.fromisoformat(stamp)
        originals = {}
        for kind in ("product", "industry", "region"):
            for row in dims.get(kind, ()):
                if row["metric"] != "ratio" or row["value"] is None:
                    continue
                key = row["original_id"], row["source"]
                if key not in originals:
                    originals[key] = _raw_ratios_from_original(db, *key, target)
                raw = originals[key].get((kind, row["item"]))
                if raw and raw == Decimal(row["value"]):
                    row["value"] = format(raw * 100, "f")


def supplements(db: Connection, sid: str) -> dict:
    """经营三维按期分开。同行只取同一快照日、同一行业的各指标最近批次。"""
    code, market = symbol(sid)
    rows = db.execute("""SELECT * FROM stock_supplement WHERE market=? AND code=?
                         ORDER BY fetched_at DESC,version DESC""",
                      (market, code)).fetchall()
    business = {}
    members, peers = [], {}
    head = next((r for r in rows if r["kind"] == "industry_members"), None)
    for row in rows:
        kind, stamp = row["kind"], row["as_of_date"]
        if kind in ("product", "industry", "region", "introduction"):
            dims = business.setdefault(stamp, {})
            # 同维度不拼两个来源的行，东财只补同花顺缺的维度。
            if kind not in dims or (row["source"] == "ths.business" and dims[kind][0]["source"] != row["source"]):
                dims[kind] = []
            if not dims[kind] or dims[kind][0]["original_id"] == row["original_id"]:
                dims[kind].append(dict(row))
        elif head and stamp == head["as_of_date"]:
            if kind == "industry_members" and row["original_id"] == head["original_id"]:
                members.append(row["metric"])
            if kind == "peers" and row["batch_id"].split("/")[0] == head["item"].split(" / ")[-1]:
                group = peers.setdefault(row["metric"].split(".")[0], [])
                if not group or group[0]["batch_id"] == row["batch_id"]:
                    group.append(dict(row))
    _normalize_business_ratios(db, business)
    peer_sids = {r["item"] for batch in peers.values() for r in batch if "." in r["item"]}
    peer_names = catalog.names_by_sid(db, sorted(peer_sids))
    return {"business": business, "industry": head["item"] if head else None, "members": members,
            "as_of": head["as_of_date"] if head else None, "peers": peers, "peer_names": peer_names}
