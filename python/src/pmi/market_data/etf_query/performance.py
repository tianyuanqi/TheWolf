"""在可信本地服务按实际交易日对齐行情，按可核实事件计算基金总收益。"""

from decimal import Decimal, InvalidOperation
from bisect import bisect_left
from collections import defaultdict
from itertools import groupby
from typing import Any

ONE = Decimal(1)
HUNDRED = Decimal(100)


def currency_code(value) -> str | None:
    currencies = {
        "人民币": "CNY",
        "人民币元": "CNY",
        "RMB": "CNY",
        "港元": "HKD",
        "港币": "HKD",
        "美元": "USD",
        "日元": "JPY",
        "欧元": "EUR",
        "英镑": "GBP",
        "澳元": "AUD",
        "澳大利亚元": "AUD",
        "加拿大元": "CAD",
        "加元": "CAD",
        "新加坡元": "SGD",
        "瑞士法郎": "CHF",
    }
    if not isinstance(value, str):
        return None
    value = value.strip().upper()
    value = currencies.get(value, value)
    return value if len(value) == 3 and value.isascii() and value.isalpha() else None


def missing_currency(value) -> bool:
    return value is None or (isinstance(value, str) and value.strip().upper() in
                             ("", "-", "--", "—", "N/A", "NA", "NULL", "暂无", "未提供"))


def apply_currencies(daily: dict, profiles: list[tuple]) -> None:
    """沪深上市 ETF 的场内价和净值缺币种时使用人民币，只作用于本次查询。"""
    history = sorted(profiles, key=lambda row: row[:2])
    position = 0
    units = {"nav_currency": "CNY", "trade_currency": "CNY"}
    for day, record in sorted(daily.items()):
        while position < len(history) and history[position][0] <= day:
            data = history[position][2]
            for key, label in (("currency", "nav_currency"), ("trade_currency", "trade_currency")):
                if not missing_currency(data.get(key)):
                    units[label] = currency_code(data[key])
            position += 1
        for key, fallback in units.items():
            value = record.get(key)
            record[key] = fallback if missing_currency(value) else currency_code(value)
        if record.get("nav_currency_conflict"):
            record["nav_currency"] = None
        record["benchmark_currency"] = currency_code(record.get("benchmark_currency"))


def number(value: Any, *, positive: bool = False) -> Decimal | None:
    """解析有限的原精度数值，缺项和非法分母分别留空。"""
    if value is None or isinstance(value, bool):
        return None
    try:
        value = Decimal(str(value))
    except (ValueError, InvalidOperation):
        return None
    return value if value.is_finite() and (not positive or value > 0) else None


def percent(end: Decimal | None, start: Decimal | None) -> Decimal | None:
    if end is None or start is None or start <= 0:
        return None
    return (end / start - ONE) * HUNDRED


def _event_terms(
    events: list[dict], verified: bool, nav: Decimal | None
) -> tuple[Decimal | None, Decimal | None, tuple[Decimal, Decimal] | None]:
    """未知事件覆盖、歧义同日事件或缺参数时，仅阻断依赖该项的计算。"""
    if not verified:
        return None, None, None
    factor, tail, reinvest = ONE, Decimal(0), (ONE, ONE)
    if any(e.get("type") == "split" for e in events):
        events = [e for e in events if e.get("type") != "split_plan"]
    types = [e.get("type") for e in events]
    if len(types) != len(set(types)) or any(t not in {"split", "dividend"} for t in types):
        return None, None, None
    for event in events:
        if event["type"] == "split":
            factor = number(event.get("factor"), positive=True)
            tail = number(event.get("tail"))
        if event["type"] == "dividend":
            cash, price = number(event.get("per_unit")), number(event.get("reinvest_nav"), positive=True)
            if price is None and event.get("reinvest_at_ex_nav") is True:
                price = nav
            if cash is None or cash < 0 or price is None or event.get("deferred_reinvestment"):
                reinvest = None
            else:
                reinvest = (price + cash, price)
    if len(types) > 1:
        reinvest = None  # 分红与折算同日时须有已核实顺序，允许直接走官方总收益序列。
    return factor, tail, reinvest


def _flow_totals(rows, calendar):
    lookup = {r["date"]: r for r in rows}
    totals = []
    for n in (5, 20, 60):
        days = calendar[-n:]
        base = calendar[-n-1] if len(calendar) > n else None
        values, units, problems = [], set(), []
        for on in days:
            row = lookup.get(on)
            if row and row["flow"] is not None:
                values.append(row["flow"])
                units.add(row["nav_currency"])
                problems.append((on, ""))
            else:
                problems.append((on, row["flow_issue"] if row else "缺日终份额和同日净值"))
        gaps = []
        for issue, group in groupby(problems, key=lambda item: item[1]):
            dates = [day for day, _ in group]
            if issue:
                span = dates[0] if len(dates) == 1 else f"{dates[0]} 至 {dates[-1]}"
                gaps.append(span + " " + issue)
        if base is None:
            gaps.append(f"缺 {n} 日窗口的前一交易日基准")
        if len(units) > 1:
            gaps.append("区间内有不同币种的净值：" + "、".join(on for on in days if lookup.get(on, {}).get("flow") is not None
                            and lookup[on]["nav_currency"] != lookup[days[-1]].get("nav_currency")))
        totals.append(dict(days=n, value=sum(values) if base and len(values) == n and len(units) == 1 else None,
                           start=days[0] if days else None, end=days[-1] if days else None, base_date=base,
                           valid_days=len(values), gaps=gaps))
    return totals


def daily_rows(dates, daily, events, calendar, reviews):
    """按实际相邻交易日计算逐日原值、折溢价、规模和申赎。"""
    from .share_review import share_factor

    rows = []
    previous_dates = dict(zip(calendar[1:], calendar))
    split_dates = defaultdict(list)
    for effective, entries in events.items():
        position = bisect_left(dates, effective)
        if position >= len(dates):
            continue
        trading_day = dates[position]
        prev_day = dates[position-1] if position else previous_dates.get(trading_day)
        if trading_day == effective or (prev_day and prev_day < effective):
            split_dates[trading_day].extend(dict(e, effective=effective) for e in entries
                                            if e.get("type") in ("split", "split_plan"))
    previous: dict = {}
    for i, on in enumerate(dates):
        item = daily.get(on, {})
        close = number(item.get("close"), positive=True)
        nav = number(item.get("nav"), positive=True)
        nav_unit, trade_unit = item.get("nav_currency"), item.get("trade_currency")
        shares = number(item.get("shares"))
        prior_date = dates[i-1] if i else previous_dates.get(on)
        prior = daily.get(prior_date, {})
        prior_shares = number(prior.get("shares"))
        evidence = item.get("events_verified") is True
        day_events = item.get("verified_events", events.get(on, []))
        factor, tail, reinvest = _event_terms(day_events, evidence, nav)
        raw_issue = None
        if shares is None:
            raw_issue = "缺当日日终份额"
        elif prior_shares is None:
            raw_issue = "缺前一交易日" + (f"（{prior_date}）" if prior_date else "") + "日终份额"
        elif not all((item.get("share_unit"), prior.get("share_unit"), item.get("share_scope"), prior.get("share_scope"))):
            raw_issue = "份额单位或统计范围待核"
        elif (item["share_unit"] != "份" or prior["share_unit"] != "份" or item["share_scope"] != prior["share_scope"]):
            raw_issue = "两日份额的单位或统计范围不一致"
        raw_delta = None if raw_issue else shares - prior_shares
        ratio, review_issue = share_factor(on, item, [*split_dates[on], *day_events], reviews, prior_date)
        delta = shares - ratio * prior_shares if raw_delta is not None and ratio is not None else None
        change_issue = raw_issue or review_issue or None
        nav_issue = "缺同日原始单位净值" if nav is None else ("净值币种待核" if not nav_unit else None)
        flow_issue = "、".join(filter(None, (change_issue, nav_issue))) or None
        ref = number(item.get("price_reference"), positive=True)
        if (
            ref is None
            and evidence
            and not day_events
            and trade_unit
            and trade_unit == previous.get("trade_currency")
        ):
            ref = number(previous.get("close"), positive=True)
        prev_nav = number(previous.get("nav"), positive=True)
        multiplier = None
        if (
            nav_unit
            and nav_unit == previous.get("nav_currency")
            and None not in (nav, prev_nav, factor, reinvest)
        ):
            multiplier = (nav * factor * reinvest[0]) / (prev_nav * reinvest[1])
        rows.append(
            dict(
                date=on,
                open=number(item.get("open"), positive=True),
                high=number(item.get("high"), positive=True),
                low=number(item.get("low"), positive=True),
                close=close,
                nav=nav,
                cumulative_nav=number(item.get("cumulative_nav"), positive=True),
                shares=shares,
                amount=number(item.get("amount")),
                volume=number(item.get("volume")),
                raw_change=raw_delta, raw_issue=raw_issue, change_issue=change_issue, flow_issue=flow_issue,
                change=delta,
                flow=delta * nav if delta is not None and nav is not None and nav_unit else None,
                price_change=percent(close, ref),
                premium=percent(close, nav) if trade_unit and trade_unit == nav_unit else None,
                size=shares * nav if shares is not None and nav is not None and nav_unit else None,
                reported_size_cny=number(item.get("reported_size_cny")),
                trade_currency=trade_unit,
                nav_currency=nav_unit,
                benchmark=number(item.get("benchmark"), positive=True),
                benchmark_currency=item.get("benchmark_currency"),
                benchmark_id=item.get("benchmark_id"),
                index=number(item.get("total_return_index"), positive=True),
                step=multiplier,
            )
        )
        previous = item
    return rows


def calculate(dates: list[str], daily: dict, events: dict[str, list[dict]], window: int,
              *, flow_calendar=None, reviews=()) -> tuple[list, list, dict]:
    """图窗与累计额复用同一套逐日计算，历史缺口保持为空。"""
    calendar = dates if flow_calendar is None else flow_calendar
    rows = daily_rows(dates, daily, events, calendar, reviews)
    totals = _flow_totals(rows, calendar)
    visible = rows[-window:]
    performance = dict(fund=None, benchmark=None, difference=None, drawdown=None)
    if not visible:
        return [], totals, performance
    first = visible[0]
    base_index, base_benchmark = first["index"], first["benchmark"]
    identifiers = {r["benchmark_id"] for r in visible if r["benchmark"] is not None}
    benchmark_units = {r["benchmark_currency"] for r in visible if r["benchmark"] is not None}
    nav_units = {r["nav_currency"] for r in visible if r["nav"] is not None or r["index"] is not None}
    if len(identifiers) > 1 or len(benchmark_units) != 1 or None in benchmark_units:
        base_benchmark = None
    base_value = ONE if first["nav"] is not None or base_index is not None else None
    peak, max_loss, complete = ONE, Decimal(0), True
    prior_value = base_value
    for i, row in enumerate(visible):
        value = None
        if base_index is not None and row["index"] is not None:
            value = row["index"] / base_index
        elif i == 0:
            value = base_value
        elif prior_value is not None and row["step"] is not None:
            value = prior_value * row["step"]
        row["fund_return"] = percent(value, ONE)
        row["benchmark_return"] = percent(row["benchmark"], base_benchmark)
        if value is None:
            complete = False
        else:
            peak = max(peak, value)
            max_loss = max(max_loss, (ONE - value / peak) * HUNDRED)
        prior_value = value
        for key in ("step", "index", "benchmark", "benchmark_id", "benchmark_currency"):
            del row[key]
    end = visible[-1]
    if len(visible) >= 2:
        performance.update(
            fund=end["fund_return"], benchmark=end["benchmark_return"], drawdown=max_loss if complete else None
        )
        if nav_units == benchmark_units and None not in (performance["fund"], performance["benchmark"]):
            performance["difference"] = performance["fund"] - performance["benchmark"]
    return visible, totals, performance
