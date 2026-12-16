"""在可信本地服务按实际交易日对齐行情，按可核实事件计算基金总收益。"""

from decimal import Decimal, InvalidOperation
from bisect import bisect_left, bisect_right
from collections import defaultdict
from datetime import date, timedelta
from itertools import groupby
from typing import Any

ONE = Decimal(1)
HUNDRED = Decimal(100)
MISSING_RETURN_SERIES = "缺单位净值及可用的分红再投资收益序列"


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


def date_issues(problems):
    gaps = []
    for issue, group in groupby(problems, key=lambda item: item[1]):
        dates = [day for day, _ in group]
        if issue:
            span = dates[0] if len(dates) == 1 else f"{dates[0]} 至 {dates[-1]}"
            gaps.append(span + " " + issue)
    return gaps


def _flow_totals(rows, calendar, estimates=False, listed=None):
    lookup = {r["date"]: r for r in rows}
    totals = []
    for n in (5, 20, 60):
        days = calendar[-n:]
        base = calendar[-n-1] if len(calendar) > n else None
        values, units, scopes, problems, estimated_days = [], set(), set(), [], []
        for on in days:
            row = lookup.get(on)
            if row and row["flow"] is not None:
                values.append(row["flow"])
                units.add(row["nav_currency"])
                scopes.add(row["share_scope"])
                if row.get("conversion_status") == "estimated":
                    estimated_days.append(on)
                problems.append((on, ""))
            else:
                problems.append((on, row["flow_issue"] if row else "缺日终份额和同日净值"))
        gaps = date_issues(problems)
        short = bool(listed and not base and days)
        if base is None:
            gaps.append(f"上市历史不足以计算完整 {n} 日" if short else f"缺 {n} 日窗口的前一交易日基准")
        if len(units) > 1:
            gaps.append("区间内有不同币种的净值")
        if len(scopes) > 1:
            gaps.append("区间内挂牌份额类别或统计范围不同")
        compatible = len(units) == 1 and len(scopes) == 1
        complete = bool(base and len(values) == n and compatible)
        value = sum(values) if complete or (estimates and values and compatible) else None
        totals.append(dict(days=n, value=value,
                           start=days[0] if days else None, end=days[-1] if days else None, base_date=base,
                           valid_days=len(values), gaps=gaps))
        if estimates:
            status = ("covered" if complete else "incompatible" if values and not compatible else
                      "history_incomplete" if short else "partial" if value is not None else "missing_input")
            totals[-1].update(status=status, estimated_dates=estimated_days,
                              currency=next(iter(units)) if compatible else None)
    return totals


def _nav_step(on, item, prior, events, ratio, conversion_status, split_issue, coverage, risks, fixed_nav):
    """只在相邻同币种净值上复算，真实特殊事件的参数优先于普通日假设。"""
    nav = number(item.get("nav"), positive=True)
    prev = number(prior.get("nav"), positive=True)
    if nav is None or prev is None:
        return None, False, "缺当日单位净值" if nav is None else "缺前一交易日单位净值"
    if not item.get("nav_currency") or prior.get("nav_currency") != item["nav_currency"]:
        return None, False, "相邻净值的币种不同或待核"
    if item.get("share_scope") and prior.get("share_scope") and item["share_scope"] != prior["share_scope"]:
        return None, False, "相邻日期的份额类别或统计范围不同"
    if ratio is None:
        return None, False, split_issue
    verified = item.get("events_verified") is True
    income_verified = verified or item.get("income_verified") is True
    if risks and (not income_verified or item.get("income_checked_on", "") < risks):
        return None, False, "收益分配公告的除息日或实施条款待核"
    if any(e.get("type") not in ("dividend", "split", "split_plan", "minimum_lot_change", "split_cancel") for e in events):
        return None, False, "特殊收益事件的实施条款待核"
    dividends = [e for e in events if e.get("type") == "dividend"]
    reinvest = ONE
    estimated_price = False
    if dividends:
        if len({e["effective"] for e in dividends if "effective" in e}) > 1:
            return None, False, "两次净值之间有多次分红，缺各次再投资序列"
        units = {currency_code(e.get("currency") or "CNY") for e in dividends if e.get("per_unit") is not None}
        price_units = {currency_code(e.get("reinvest_currency") or item["nav_currency"]) for e in dividends if e.get("reinvest_nav") is not None}
        if units - {item["nav_currency"]} or price_units - {item["nav_currency"]}:
            return None, False, "分红金额、再投资价格与单位净值缺同币种依据"
        amounts = {number(e["per_unit"]) for e in dividends if e.get("per_unit") is not None}
        prices = {number(e["reinvest_nav"], positive=True) for e in dividends if e.get("reinvest_nav") is not None}
        if any(e.get("reinvest_at_ex_nav") is True for e in dividends):
            prices.add(nav)
        if len(amounts) != 1 or None in amounts or min(amounts) < 0:
            return None, False, "缺明确的每份分红金额或金额冲突"
        if ratio != ONE or any(e.get("type") == "split" for e in events):
            return None, False, "同日分红与折算的执行顺序待核"
        deferred = any(e.get("deferred_reinvestment") or e.get("reinvest_date", on) != on for e in dividends)
        if not prices and not fixed_nav and not deferred and all(e.get("effective", on) == on for e in dividends):
            prices.add(nav)
            estimated_price = True
        if len(prices) != 1 or None in prices or deferred:
            return None, False, "缺适用的分红再投资净值或再投资日期"
        reinvest += amounts.pop() / prices.pop()
    elif fixed_nav:
        return None, False, "缺固定净值基金的收益分配资料"
    documented = income_verified or any(r.get("income_reviewed") is True or r.get("total") == 0 for r in coverage)
    if not documented and not dividends and abs(nav * ratio / prev - ONE) >= Decimal("0.25"):
        return None, False, "可比净值显著跳变，缺解释该变动的事件资料"
    return nav * ratio * reinvest / prev, estimated_price or not documented or conversion_status == "estimated", None


def _price_checks(reviews: list[dict] | tuple) -> tuple[list[tuple[str, str]], list[dict]]:
    """合并已核完分红与折算的连续公告区间。单有索引、折算结论或估算不足以作证。"""
    checked = sorted((r["start"], r["end"]) for r in reviews
                     if r["basis"] == "notices" and r["status"] == "checked"
                     and not r.get("income_pending")
                     and r.get("income_reviewed", r.get("total") == 0) is True)
    spans = []
    for start, end in checked:
        if spans and (date.fromisoformat(start) - date.fromisoformat(spans[-1][1])).days <= 1:
            spans[-1] = (spans[-1][0], max(end, spans[-1][1]))
        else:
            spans.append((start, end))
    return spans, [r for r in reviews if r.get("risk")]


def _price_action(events: list[dict]) -> bool:
    """仅调整最小申赎单位或已取消折算，不改变每份场内价的基数。"""
    return any(e.get("type") not in ("minimum_lot_change", "split_cancel") for e in events)


def _price_reference(on: str, prior_date: str | None, item: dict, prior: dict, *,
                     action: bool, verified_one: bool, spans: list[tuple[str, str]],
                     risks: list[dict]) -> tuple[Decimal | None, str]:
    """优先采用当日交易所基数。仅在相邻收盘之间没有除息、折算或疑点时使用原始前收。"""
    reference = number(item.get("price_reference"), positive=True)
    previous = number(prior.get("close"), positive=True)
    same_currency = item.get("trade_currency") and item["trade_currency"] == prior.get("trade_currency")
    if reference is not None:
        if not action and reference == previous and same_currency:
            return reference, "较前收盘"
        return reference, f"较交易所参考价 {reference:f}"
    if action:
        return None, "缺交易所参考价"
    if not prior_date or previous is None:
        return None, "缺前一交易日收盘价"
    if not same_currency:
        return None, "两日场内价币种待核"
    first = (date.fromisoformat(prior_date) + timedelta(days=1)).isoformat()
    reviewed = item.get("events_verified") is True or any(start <= first and on <= end for start, end in spans)
    if not reviewed or not verified_one or any(r["start"] <= on and first <= r["end"] for r in risks):
        return None, "分红或折算待核"
    return previous, "较前收盘"


def daily_rows(dates, daily, events, calendar, reviews, *, estimates=False, fixed_nav=False, price_reviews=None):
    """按实际相邻交易日计算逐日原值、折溢价、规模和申赎。"""
    from .share_review import conversion

    rows = []
    # 公告区间按交易日索引一次。保留原顺序及所有跨日待核记录，避免每天重扫十年公告。
    by_session = defaultdict(list)
    exceptions = []
    for r in reviews:
        for pos in range(bisect_left(dates, r["start"]), bisect_right(dates, r["end"])):
            by_session[dates[pos]].append(r)
        if r.get("risk") or r.get("pending_from") or r.get("cancelled_plan"):
            exceptions.append(r)
    previous_dates = dict(zip(calendar[1:], calendar))
    price_spans, price_risks = _price_checks(reviews if price_reviews is None else price_reviews)
    price_actions = set()
    split_dates = defaultdict(list)
    for effective, entries in events.items():
        position = bisect_left(dates, effective)
        if position >= len(dates):
            continue
        trading_day = dates[position]
        prev_day = previous_dates.get(trading_day, dates[position-1] if position else None)
        if trading_day == effective or (prev_day and prev_day < effective):
            if _price_action(entries):
                price_actions.add(trading_day)
            split_dates[trading_day].extend(dict(e, effective=effective) for e in entries
                                            if estimates or e.get("type") in ("split", "split_plan"))
    previous: dict = {}
    for i, on in enumerate(dates):
        item = daily.get(on, {})
        close = number(item.get("close"), positive=True)
        nav = number(item.get("nav"), positive=True)
        nav_unit, trade_unit = item.get("nav_currency"), item.get("trade_currency")
        shares = number(item.get("shares"))
        if shares is not None and shares < 0:
            shares = None
        prior_date = previous_dates.get(on, dates[i-1] if i else None)
        prior = daily.get(prior_date, {})
        prior_shares = number(prior.get("shares"))
        if prior_shares is not None and prior_shares < 0:
            prior_shares = None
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
        nav_ratio = share_ratio = None
        prior_nav = number(prior.get("nav"), positive=True)
        if nav and prior_nav and item.get("nav_currency") == prior.get("nav_currency"):
            nav_ratio = nav / prior_nav
        if raw_delta is not None and prior_shares > 0:
            share_ratio = shares / prior_shares
        anomaly = (nav_ratio is not None and share_ratio is not None and abs(nav_ratio - ONE) >= Decimal("0.25")
                   and (nav_ratio - ONE) * (share_ratio - ONE) < 0 and abs(nav_ratio * share_ratio - ONE) <= Decimal("0.15"))
        all_events = [*split_dates[on], *day_events]
        applicable = by_session.get(on, ())
        ratio, status, review_issue = conversion(on, item, all_events, reviews, prior_date,
                                                estimates=estimates, anomaly=anomaly,
                                                applicable=applicable, exceptions=exceptions)
        delta = shares - ratio * prior_shares if raw_delta is not None and ratio is not None else None
        change_issue = raw_issue or review_issue or None
        nav_issue = "缺同日原始单位净值" if nav is None else ("净值币种待核" if not nav_unit else None)
        flow_issue = "、".join(filter(None, (change_issue, nav_issue))) or None
        ref, price_note = None, "缺同日场内收盘价"
        if close is not None:
            ref, price_note = _price_reference(
                on, prior_date, item, prior, action=on in price_actions or _price_action(day_events),
                verified_one=ratio == ONE and status == "verified" and not anomaly,
                spans=price_spans, risks=price_risks,
            )
        prev_nav = number(previous.get("nav"), positive=True)
        multiplier = None
        if (
            nav_unit
            and nav_unit == previous.get("nav_currency")
            and None not in (nav, prev_nav, factor, reinvest)
        ):
            multiplier = (nav * factor * reinvest[0]) / (prev_nav * reinvest[1])
        extra = {}
        if estimates:
            coverage = [r for r in applicable if r["basis"] == "notices" and r["status"] in ("checked", "unresolved", "indexed")]
            risks = max((r["start"] for r in exceptions if r.get("risk") == "income" and r["start"] <= on
                         and (on <= r["end"] or prior_date and prior_date < r["end"])), default="")
            multiplier, estimated, issue = _nav_step(on, item, prior, all_events, ratio, status, review_issue,
                                                       coverage, risks, fixed_nav)
            extra = dict(conversion_status=status, step_estimated=estimated, return_issue=issue)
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
                price_change_note=price_note,
                premium=percent(close, nav) if trade_unit and trade_unit == nav_unit else None,
                size=shares * nav if shares is not None and nav is not None and nav_unit and
                     (not estimates or item.get("share_unit") == "份" and item.get("share_scope")) else None,
                reported_size_cny=number(item.get("reported_size_cny")),
                trade_currency=trade_unit,
                nav_currency=nav_unit,
                share_scope=item.get("share_scope"),
                benchmark=number(item.get("benchmark"), positive=True),
                benchmark_currency=item.get("benchmark_currency"),
                benchmark_id=item.get("benchmark_id"),
                index=number(item.get("total_return_index"), positive=True),
                step=multiplier, **extra,
            )
        )
        previous = item
    return rows


def performance_window(rows, daily, estimates):
    """以窗口首日为基准计算收益与回撤，供页面及更新后的缺项检查共用。"""
    visible = [dict(row) for row in rows]
    performance = dict(fund=None, benchmark=None, difference=None, drawdown=None)
    if not visible:
        return [], performance
    first = visible[0]
    base_index, base_benchmark = first["index"], first["benchmark"]
    identifiers = {r["benchmark_id"] for r in visible if r["benchmark"] is not None}
    identifiers.update(daily[r["date"]]["expected_benchmark_id"] for r in visible
                       if "expected_benchmark_id" in daily.get(r["date"], {}))
    benchmark_units = {r["benchmark_currency"] for r in visible if r["benchmark"] is not None}
    nav_units = {r["nav_currency"] for r in visible if r["nav"] is not None or r["index"] is not None}
    if len(identifiers) > 1 or len(benchmark_units) != 1 or None in benchmark_units:
        base_benchmark = None
    base_value = ONE if first["nav"] is not None or base_index is not None else None
    peak, max_loss, complete = ONE, Decimal(0), True
    prior_value = base_value
    prior_index, prior_unit = None, None
    estimated_path = estimated_drawdown = False
    for i, row in enumerate(visible):
        value = None
        if base_index is not None and row["index"] is not None:
            if row["nav_currency"] and row["nav_currency"] == first["nav_currency"]:
                value = row["index"] / base_index
            estimated_path = False
        elif i == 0:
            value = base_value
        elif (estimates and prior_value is not None and row["index"] is not None and prior_index is not None
              and row["nav_currency"] and row["nav_currency"] == prior_unit):
            value = prior_value * row["index"] / prior_index
        elif prior_value is not None and row["step"] is not None:
            value = prior_value * row["step"]
            estimated_path = estimated_path or row.get("step_estimated", False)
        row["fund_return"] = percent(value, ONE)
        row["benchmark_return"] = percent(row["benchmark"], base_benchmark)
        if value is None:
            complete = False
        else:
            peak = max(peak, value)
            max_loss = max(max_loss, (ONE - value / peak) * HUNDRED)
            estimated_drawdown = estimated_drawdown or estimated_path
        prior_value = value
        prior_index, prior_unit = row["index"], row["nav_currency"]
        if estimates:
            row["return_estimated"] = value is not None and estimated_path
            if value is not None:
                row["return_issue"] = None
            elif i == 0:
                row["return_issue"] = "缺区间起点净值或再投资收益序列"
        for key in ("step", "step_estimated", "share_scope", "index", "benchmark", "benchmark_id", "benchmark_currency"):
            row.pop(key, None)
    end = visible[-1]
    if len(visible) >= 2:
        performance.update(
            fund=end["fund_return"], benchmark=end["benchmark_return"], drawdown=max_loss if complete else None
        )
        if nav_units == benchmark_units and None not in (performance["fund"], performance["benchmark"]):
            performance["difference"] = performance["fund"] - performance["benchmark"]
        if estimates:
            performance.update(fund_estimated=performance["fund"] is not None and estimated_path,
                               drawdown_estimated=complete and estimated_drawdown)
    return visible, performance


def calculate(dates: list[str], daily: dict, events: dict[str, list[dict]], window: int,
              *, flow_calendar=None, reviews=(), estimates=False, listed=None, fixed_nav=False, latest_rows=None,
              price_reviews=None) -> tuple[list, list, dict]:
    calendar = dates if flow_calendar is None else flow_calendar
    rows = daily_rows(dates, daily, events, calendar, reviews, estimates=estimates, fixed_nav=fixed_nav,
                      price_reviews=price_reviews)
    totals = _flow_totals(rows, calendar, estimates, listed)
    visible, performance = performance_window(rows[-window:], daily, estimates)
    if latest_rows is None or not visible:
        return visible, totals, performance

    for label, field in (("quote", "close"), ("shares", "shares"), ("flow", "flow")):
        last = next((r for r in reversed(rows) if r[field] is not None), None)
        if last:
            snapshot = performance_window([last], daily, estimates)[0][0]
            latest_rows[label] = dict(snapshot, fund_return=None, benchmark_return=None)

    # 保留所选窗口的小计，另列最近足日数的同币种、同份额窗口。
    pending = {total["days"]: total for total in totals if total.get("status") != "covered"}
    run, last_basis = 0, None
    ends = {}
    for pos, row in enumerate(rows):
        basis = (row["nav_currency"], row["share_scope"])
        run = (run + 1 if basis == last_basis else 1) if row["flow"] is not None else 0
        last_basis = basis
        for n in pending:
            if run >= n:
                ends[n] = pos + 1
    for n, end in ends.items():
        span = rows[end-n:end]
        pending[n]["latest_complete"] = dict(start=span[0]["date"], end=span[-1]["date"],
            value=sum(r["flow"] for r in span), currency=span[-1]["nav_currency"],
            estimated=any(r.get("conversion_status") == "estimated" for r in span))

    # 逐项选择完整窗口。收益差始终在同一个窗口内计算，不能直接减两张不同日期的卡。
    periods = {}
    keys = ("fund", "benchmark", "difference", "drawdown")
    def use(values, first, last):
        for key in keys:
            if key in periods or values[key] is None:
                continue
            performance[key] = values[key]
            periods[key] = dict(start=first, end=last)
            if key in ("fund", "difference", "drawdown"):
                flag = "drawdown_estimated" if key == "drawdown" else "fund_estimated"
                performance[key + "_estimated"] = values.get(flag, False)
    use(dict(performance), visible[0]["date"], visible[-1]["date"])
    latest_benchmark = next((daily[r["date"]]["expected_benchmark_id"] for r in reversed(rows)
                             if "expected_benchmark_id" in daily.get(r["date"], {})), None)
    for end in range(len(rows)-1, window-1, -1):
        last, first = rows[end-1], rows[end-window]
        fund_inputs = all(r["index"] is not None or r["nav"] is not None for r in (first, last))
        bench_inputs = all(r["benchmark"] is not None and
                           (not latest_benchmark or r["benchmark_id"] == latest_benchmark) for r in (first, last))
        if len(periods) == len(keys):
            break
        if not ((fund_inputs and ("fund" not in periods or "drawdown" not in periods))
                or bench_inputs and "benchmark" not in periods
                or fund_inputs and bench_inputs and "difference" not in periods):
            continue
        _, values = performance_window(rows[end-window:end], daily, estimates)
        if not bench_inputs:
            values.update(benchmark=None, difference=None)
        use(values, first["date"], last["date"])
    performance["periods"] = periods
    return visible, totals, performance
