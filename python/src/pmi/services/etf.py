"""单只详情与观察池共用的日值、份额变动和定期报告读取。"""

import json
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from sqlite3 import Connection, Row

from pmi.sources import manager_tables
from pmi.sources.disclosures import is_report
from pmi.sources.fields import symbol
from pmi.sources.mairui import NAV_SOURCE
from pmi.store.database import DEFAULT_CORE_ETFS

from .common import DAY, FIRST, Evidence, days, decimal, latest
from .finance import _months_before

TRACKING = {"510050.SH": "上证50", "510300.SH": "沪深300", "510500.SH": "中证500", "512100.SH": "中证1000"}
WINDOWS = (5, 20, 60)
NAV_KINDS = (NAV_SOURCE, *(f"{key}.nav" for key in manager_tables.SOURCES))


@dataclass(frozen=True)
class Daily:
    date: date
    close: Decimal | None
    reference_price: Decimal | None
    volume_shares: Decimal | None
    amount_yuan: Decimal | None
    price_currency: str | None
    shares: Decimal | None
    unit_nav: Decimal | None
    cumulative_nav: Decimal | None
    nav_currency: str | None
    premium_pct: Decimal | None
    estimated_assets: Decimal | None
    raw_difference: Decimal | None
    ratio: Decimal | None
    comparable_difference: Decimal | None
    flow_yuan: Decimal | None
    reason: str | None
    dividend: Decimal | None
    inputs: dict[str, Evidence]


@dataclass(frozen=True)
class Total:
    amount_yuan: Decimal | None
    valid_days: int
    target_days: int


@dataclass(frozen=True)
class Performance:
    fund_pct: Decimal | None
    benchmark_pct: Decimal | None
    difference_pct: Decimal | None
    max_drawdown_pct: Decimal | None
    reason: str | None


@dataclass(frozen=True)
class PerfPoint:
    date: date
    return_pct: Decimal
    drawdown_pct: Decimal


@dataclass(frozen=True)
class PerformanceRange:
    key: str
    start: date | None
    end: date | None
    performance: Performance
    points: list[PerfPoint]


@dataclass(frozen=True)
class EtfConversion:
    date: date
    ratio: Decimal


@dataclass(frozen=True)
class EtfPoolRef:
    pool_id: int
    name: str
    is_home: bool


@dataclass(frozen=True)
class EtfSummary:
    cached: bool
    name: str
    short_name: str | None
    tracking_index: str | None
    listed: date | None
    latest_price_date: date | None
    latest_nav_date: date | None
    latest_shares_date: date | None
    latest_flow_date: date | None
    staggered: bool
    latest_close: Decimal | None
    latest_change_pct: Decimal | None
    latest_volume_shares: Decimal | None
    latest_amount_yuan: Decimal | None
    latest_amt_ratio_20: Decimal | None
    latest_ma20_amount_yuan: Decimal | None
    latest_unit_nav: Decimal | None
    latest_cumulative_nav: Decimal | None
    latest_premium_pct: Decimal | None
    latest_assets_yuan: Decimal | None
    latest_assets_shares: Decimal | None
    latest_nav_currency: str | None
    latest_shares: Decimal | None
    latest_flow_shares: Decimal | None
    latest_raw_diff: Decimal | None
    latest_comp_diff: Decimal | None
    latest_flow_yuan: Decimal | None
    latest_reason: str | None
    amount_ma20: list[Decimal | None]
    pools: list[EtfPoolRef]
    holding_sids: dict[str, str]
    notice_categories: dict[str, str]
    conversions: list[EtfConversion]
    nav_errors: dict[str, str]
    nav_unpublished: list[str]


def _currency(row: Row | None) -> str | None:
    """只在读取沪深挂牌事实时补人民币默认值。"""
    return (row["currency"] or "CNY") if row else None


def _nav(rows: list[Row]) -> tuple[Row | None, Row | None]:
    """逐字段麦蕊优先，管理人只补缺，不能合并币种不一致的净值。"""
    items = sorted(rows, key=lambda r: r["source"] == NAV_SOURCE, reverse=True)
    unit = next((r for r in items if r["unit_nav"] is not None), None)
    cumulative = next((r for r in items if r["cumulative_nav"] is not None
                       and (not unit or _currency(unit) == _currency(r))), None)
    return unit, cumulative


def _ratio(events: list[Row], suspected: bool, prior: Daily | None,
           shares: Decimal | None, nav: Decimal | None, currency: str | None) -> tuple[Decimal | None, str | None]:
    """已核实事件只跨相邻交易日应用一次。反向跳变沿用项目既有疑点判据。"""
    if events:
        factors = defaultdict(set)
        for event in events:
            factors[event["as_of_date"]].add(decimal(event, "conversion_ratio"))
        ratio = Decimal(1)
        for values in factors.values():
            if len(values) != 1 or None in values or min(values) <= 0:
                return None, "折算倍率缺失或冲突"
            ratio *= next(iter(values))
        return ratio, None
    if suspected:
        return None, "折算公告尚未核实生效日或倍率"
    if prior and prior.unit_nav and nav and prior.nav_currency == currency and prior.shares and shares is not None:
        n, s = nav / prior.unit_nav, shares / prior.shares
        if abs(n - 1) >= Decimal("0.25") and (n - 1) * (s - 1) < 0 and abs(n * s - 1) <= Decimal("0.15"):
            return None, "份额与净值反向跳变，折算倍率不明"
    return Decimal(1), None


def _pending(db: Connection, market: str, code: str) -> date | None:
    """只按已公开的折算公告识别未决事件，已核实原文按正式链接解除疑点。"""
    rows = db.execute("""SELECT kind, disclosure_url, text_value, published_at FROM etf_report_fact
                         WHERE market=? AND code=? AND kind IN ('notice','conversion')
                         AND published_at IS NOT NULL""", (market, code)).fetchall()
    resolved = {r["disclosure_url"] for r in rows if r["kind"] == "conversion"}
    return min((date.fromisoformat(r["published_at"][:10]) for r in rows if r["kind"] == "notice"
                and r["disclosure_url"] not in resolved and is_conversion(r["text_value"])), default=None)


def is_conversion(title: str) -> bool:
    return any(term in title for term in ("份额折算", "份额拆分", "份额合并", "基金折算"))


def series(db: Connection, sid: str, first: date, last: date) -> list[Daily]:
    """按所属日读取最新入库版本，不用旧日份额或净值填补当天。"""
    code, market = symbol(sid)
    listed = db.execute("SELECT listed_on FROM etf_catalog WHERE market=? AND code=?", (market, code)).fetchone()
    floor = date.fromisoformat(listed[0]) if listed and listed[0] else FIRST
    first = max(first, floor)
    before = days(max(floor, first - timedelta(days=31)), first - DAY)
    start = before[-1] if before else first
    rows = db.execute("""SELECT * FROM etf_daily_fact WHERE market=? AND code=?
                         AND as_of_date BETWEEN ? AND ?""", (market, code, start.isoformat(), last.isoformat()))
    facts = latest(rows, "as_of_date", "kind", "source")
    grouped = defaultdict(lambda: defaultdict(list))
    for (stamp, kind, _), row in facts.items():
        grouped[date.fromisoformat(stamp)][kind].append(row)
    pending = _pending(db, market, code)
    prior = None
    result = []
    for on in days(start, last):
        data = grouped[on]
        price = next(iter(data["price"]), None)
        share = next(iter(data["shares"]), None)
        unit, acc = _nav(data["nav"])
        close, shares, nav = decimal(price, "close"), decimal(share, "total_shares"), decimal(unit, "unit_nav")
        currency = _currency(unit or acc)
        premium = (close / nav - 1) * 100 if close is not None and nav and _currency(price) == currency else None
        assets = shares * nav if shares is not None and nav is not None else None
        # 周末生效的折算也只进入紧接着的第一个交易日。
        interval = days_between(prior.date, on) if prior else (on,)
        events = [r for day in interval for r in grouped[day]["conversion"]]
        dividends = [r for day in interval for r in grouped[day]["dividend"]]
        dividend = decimal(dividends[0], "dividend_per_share") if dividends else None
        factor, issue = _ratio(events, pending is not None and pending <= on, prior, shares, nav, currency)
        raw = comparable = flow = None
        if shares is not None and prior is not None and prior.shares is not None:
            raw = shares - prior.shares
            if factor is not None:
                comparable = shares - prior.shares * factor
                if nav is not None and currency == "CNY":
                    flow = comparable * nav
        inputs = {key: Evidence.of(row) for key, row in (
            ("price", price), ("shares", share), ("unit_nav", unit), ("cumulative_nav", acc)) if row}
        for r in events + dividends:
            inputs[r["kind"] + "." + r["as_of_date"]] = Evidence.of(r)
        if prior and "shares" in prior.inputs:
            inputs["previous_shares"] = prior.inputs["shares"]
        prior = Daily(on, close, decimal(price, "reference_price"), decimal(price, "volume_shares"),
                      decimal(price, "amount_yuan"), _currency(price), shares, nav, decimal(acc, "cumulative_nav"),
                      currency, premium, assets, raw, factor, comparable, flow,
                      issue, dividend, inputs)
        if on >= first:
            result.append(prior)
    return result


def days_between(previous: date, current: date) -> list[date]:
    return [previous + DAY * i for i in range(1, (current - previous).days + 1)]


def totals(rows: list[Daily]) -> dict[int, Total]:
    """以最近 N 个交易日为固定窗口，缺日不前移，实际零额计有效日。"""
    result = {}
    for n in WINDOWS:
        values = [r.flow_yuan for r in rows[-n:] if r.flow_yuan is not None]
        result[n] = Total(sum(values) if values else None, len(values), n)
    return result


def performance(rows: list[Daily], *, benchmark: dict[date, Decimal] | None = None,
                benchmark_currency: str | None = None) -> Performance:
    """相邻同币种净值连乘，折算与每份分红在生效日计入。基准只在同区间比较。"""
    start, stop = 0, len(rows)
    while start < stop and rows[start].unit_nav is None:
        start += 1
    while stop > start and rows[stop - 1].unit_nav is None:
        stop -= 1
    rows = rows[start:stop]
    if len(rows) < 2 or not rows[0].unit_nav:
        return Performance(None, None, None, None, "缺区间起点或净值")
    if tuple(row.date for row in rows) != days(rows[0].date, rows[-1].date):
        return Performance(None, None, None, None, "区间内缺交易日")
    wealth = peak = Decimal(1)
    drawdown = Decimal(0)
    for prev, row in zip(rows, rows[1:]):
        if not row.unit_nav or row.nav_currency != prev.nav_currency or row.ratio is None:
            return Performance(None, None, None, None, "缺连续同币种净值或折算依据")
        wealth *= (row.unit_nav * row.ratio + (row.dividend or 0)) / prev.unit_nav
        peak = max(peak, wealth)
        drawdown = max(drawdown, 1 - wealth / peak)
    fund = (wealth - 1) * 100
    a, b = rows[0].date, rows[-1].date
    if benchmark and benchmark_currency == rows[0].nav_currency and benchmark.get(a) and benchmark.get(b):
        change = (benchmark[b] / benchmark[a] - 1) * 100
        return Performance(fund, change, fund - change, drawdown * 100, None)
    return Performance(fund, None, None, drawdown * 100, "缺同区间同币种基准")


def materials(db: Connection, sid: str) -> dict:
    """读取最新档案和各期已入库报告，按整份报告选版，避免将旧持仓混入更正后的名单。"""
    code, market = symbol(sid)
    rows = db.execute("""SELECT * FROM etf_report_fact WHERE market=? AND code=?
                         ORDER BY published_at DESC,as_of_date DESC,fetched_at DESC,version DESC""",
                      (market, code))
    result = {"profile": {}, "notices": [], "portfolio": {}, "holders": {}}
    for row in rows:
        kind, period = row["kind"], row["as_of_date"]
        if kind == "profile" and row["source"] == "mairui.jj.jjgk":
            result["profile"].setdefault(row["item"], dict(row))
            continue
        if kind == "notice":
            result["notices"].append(dict(row))
        elif kind in ("positions", "assets", "industries", "portfolio", "holders"):
            group = "holders" if kind == "holders" else "portfolio"
            batch = result[group].setdefault(period, [])
            if not batch or batch[0]["original_id"] == row["original_id"]:
                batch.append(dict(row))
    return result


def institution(holders: dict) -> dict | None:
    """使用报告已归并的机构份额，联接基金不再加第二次。"""
    periods = sorted((p for p in holders if p.endswith(("06-30", "12-31"))), reverse=True)
    if not periods:
        return None
    current = periods[0]
    d = date.fromisoformat(current)
    previous = f"{d.year}-06-30" if d.month == 12 else f"{d.year - 1}-12-31"
    batch = holders[current]
    scope = batch[0]["item"]
    def extract(period):
        return {r["metric"]: Decimal(r["value"]) for r in holders.get(period, [])
                if r["item"] == scope and r["value"] is not None}

    values, prior = extract(current), extract(previous)
    change = ratio = delta = None
    if "institution_shares" in values and "institution_shares" in prior:
        change = values["institution_shares"] - prior["institution_shares"]
        if prior["institution_shares"] > 0:
            ratio = change * 100 / prior["institution_shares"]
    if "institution" in values and "institution" in prior:
        delta = values["institution"] - prior["institution"]
    return {"period": current, "scope": scope, "values": values, "change_shares": change,
            "pct_delta": delta, "change_ratio_pct": ratio, "period_label": str(d.year) + ("中报" if d.month == 6 else "年报"),
            "basis": batch[0]["disclosure_url"]}


def pool_totals(complete: list[Decimal | None], windows: tuple[int, ...] = WINDOWS) -> dict[int, Total]:
    """首页和观察池共用。只有固定窗口内全员全日有效才发布池累计金额。"""
    result = {}
    for n in windows:
        values = [value for value in complete[-n:] if value is not None]
        result[n] = Total(sum(values) if len(values) == n else None, len(values), n)
    return result


def performance_curve(rows: list[Daily], *, range_key: str = "all") -> PerformanceRange:
    """按与 performance() 相同的连续同币种净值与折算规则输出累计收益与动态回撤序列。"""
    end_date = next((r.date for r in reversed(rows) if r.unit_nav is not None), None)
    if end_date is None:
        return PerformanceRange(range_key, None, None, Performance(None, None, None, None, "缺区间起点或净值"), [])
    months = {"3m": 3, "6m": 6, "1y": 12}.get(range_key)
    subset = [r for r in rows if r.date >= _months_before(end_date, months)] if months else list(rows)
    start, stop = 0, len(subset)
    while start < stop and subset[start].unit_nav is None:
        start += 1
    while stop > start and subset[stop - 1].unit_nav is None:
        stop -= 1
    subset = subset[start:stop]
    perf = performance(subset)
    if not subset:
        return PerformanceRange(range_key, None, None, perf, [])
    if perf.fund_pct is None:
        return PerformanceRange(range_key, subset[0].date, subset[-1].date, perf, [])
    wealth = peak = Decimal(1)
    points = [PerfPoint(subset[0].date, Decimal(0), Decimal(0))]
    for prev, row in zip(subset, subset[1:]):
        assert row.unit_nav and prev.unit_nav and row.ratio is not None
        wealth *= (row.unit_nav * row.ratio + (row.dividend or 0)) / prev.unit_nav
        peak = max(peak, wealth)
        dd = (wealth / peak - 1) * 100
        points.append(PerfPoint(row.date, (wealth - 1) * 100, dd))
    return PerformanceRange(range_key, subset[0].date, subset[-1].date, perf, points)


def performance_ranges(rows: list[Daily]) -> dict[str, PerformanceRange]:
    return {key: performance_curve(rows, range_key=key) for key in ("3m", "6m", "1y", "all")}


def notice_category(title: str | None) -> str:
    text = title or ""
    if is_report(text):
        return "report"
    if is_conversion(text) or any(word in text for word in ("分红", "收益分配", "除息")):
        return "event"
    return "other"


def day_change_pct(db: Connection, sid: str, prev_date: date, cur_date: date,
                   prev_close: Decimal, cur_close: Decimal) -> Decimal | None:
    """与单只详情共用同一可比性口径：仅在相邻交易日且无折算/待核折算/反向跳变时返回日涨跌幅。"""
    if prev_close <= 0 or len(days(prev_date, cur_date)) != 2:
        return None
    pair = series(db, sid, prev_date, cur_date)
    if len(pair) < 2 or pair[-1].date != cur_date or pair[-2].date != prev_date:
        return None
    cur = pair[-1]
    if cur.ratio not in (None, Decimal(1)) or cur.reason:
        return None
    return (cur_close - prev_close) * 100 / prev_close


def _nav_statuses(db: Connection, sid: str, missing_dates: list[date]) -> tuple[dict[str, str], list[str]]:
    """缺日按来源分别取最后一次尝试。任何来源失败时优先展示原因，主源排在最前。"""
    if not missing_dates:
        return {}, []
    placeholders = ",".join("?" for _ in NAV_KINDS)
    nav_jobs = db.execute(f"""SELECT kind, status, reason, scope FROM jobs
                              WHERE target=? AND kind IN ({placeholders})
                              ORDER BY job_id DESC""", (sid, *NAV_KINDS))
    by_source = {kind: [] for kind in NAV_KINDS}
    for row in nav_jobs:
        try:
            sc = json.loads(row["scope"] or "{}")
        except json.JSONDecodeError:
            continue
        start = sc.get("start") or sc.get("date")
        end = sc.get("end") or sc.get("date")
        if start and end:
            by_source[row["kind"]].append((start[:10], end[:10], row["status"], row["reason"]))
    errors: dict[str, str] = {}
    unpublished: list[str] = []
    for on in missing_dates:
        stamp = on.isoformat()
        reasons = []
        not_published = False
        for attempts in by_source.values():
            for start, end, status, reason in attempts:
                if not start <= stamp <= end:
                    continue
                if status in ("failed", "incomplete", "cancelled", "quota_paused"):
                    reasons.append(reason or "净值获取失败")
                elif status == "not_published":
                    not_published = True
                break
        if reasons:
            errors[stamp] = "；".join(dict.fromkeys(reasons))
        elif not_published:
            unpublished.append(stamp)
    return errors, unpublished


def summary(db: Connection, sid: str, rows: list[Daily], mat: dict,
            pool_refs: list[EtfPoolRef], holding_sids: dict[str, str]) -> EtfSummary:
    """汇总单只 ETF 顶栏错峰日期、20 日均额倍数、观察池反查与公告分类。"""
    code, market = symbol(sid)
    cat = db.execute("SELECT name, short_name, tracking_index, listed_on FROM etf_catalog WHERE market=? AND code=?",
                     (market, code)).fetchone()
    prof = mat["profile"]
    name = (cat and cat["name"]) or prof.get("qc", {}).get("text_value") or sid
    short = (cat and cat["short_name"]) or prof.get("jc", {}).get("text_value")
    tracking = (cat and cat["tracking_index"]) or prof.get("gzbd", {}).get("text_value") or TRACKING.get(sid)
    listed = date.fromisoformat(cat["listed_on"]) if cat and cat["listed_on"] else None
    cached = bool(prof or any(r.unit_nav is not None or r.shares is not None or r.close is not None for r in rows))

    # 计算与 rows 等长的 20 日均成交额（不含当日，与大资金动向一致）
    win: deque[Decimal] = deque(maxlen=20)
    ma20_list: list[Decimal | None] = []
    ratios: list[Decimal | None] = []
    for row in rows:
        mean = sum(win) / 20 if len(win) == 20 else None
        ratio = row.amount_yuan / mean if row.amount_yuan is not None and mean is not None and mean > 0 else None
        ma20_list.append(mean)
        ratios.append(ratio)
        if row.amount_yuan is None:
            win.clear()
        else:
            win.append(row.amount_yuan)

    price_idx = next((i for i in range(len(rows) - 1, -1, -1) if rows[i].close is not None), None)
    nav_idx = next((i for i in range(len(rows) - 1, -1, -1) if rows[i].unit_nav is not None), None)
    shares_idx = next((i for i in range(len(rows) - 1, -1, -1) if rows[i].shares is not None), None)
    flow_idx = next((i for i in range(len(rows) - 1, -1, -1) if rows[i].flow_yuan is not None), None)
    price_row = rows[price_idx] if price_idx is not None else None
    nav_row = rows[nav_idx] if nav_idx is not None else None
    shares_row = rows[shares_idx] if shares_idx is not None else None
    flow_row = rows[flow_idx] if flow_idx is not None else None

    # 仅相对紧邻前一交易日计算日涨跌幅，绝不跨缺日或未对齐折算日桥接
    change_pct = None
    if price_idx is not None and price_idx > 0 and price_row and price_row.close is not None:
        prev_row = rows[price_idx - 1]
        if (len(days(prev_row.date, price_row.date)) == 2
                and prev_row.close is not None and prev_row.close > 0
                and price_row.ratio in (None, Decimal(1)) and not price_row.reason):
            change_pct = (price_row.close - prev_row.close) * 100 / prev_row.close

    staggered = bool(price_row and (
        (nav_row and price_row.date != nav_row.date)
        or (shares_row and price_row.date != shares_row.date)
    ))
    after_flow = rows[flow_idx + 1:] if flow_idx is not None else rows
    latest_reason = next((r.reason for r in reversed(after_flow) if r.reason), None)
    notice_cats = {n["disclosure_url"]: notice_category(n.get("text_value"))
                   for n in mat["notices"] if n.get("disclosure_url")}
    conversions = [EtfConversion(r.date, r.ratio) for r in rows if r.ratio is not None and r.ratio != 1]
    missing_nav_dates = [r.date for r in rows if r.unit_nav is None and (r.close is not None or r.shares is not None)]
    nav_errors, nav_unpublished = _nav_statuses(db, sid, missing_nav_dates)
    raw_row = shares_row if (latest_reason and shares_row and shares_row.raw_difference is not None) else (flow_row or shares_row)

    return EtfSummary(
        cached=cached, name=name, short_name=short, tracking_index=tracking, listed=listed,
        latest_price_date=price_row.date if price_row else None,
        latest_nav_date=nav_row.date if nav_row else None,
        latest_shares_date=shares_row.date if shares_row else None,
        latest_flow_date=flow_row.date if flow_row else None,
        staggered=staggered,
        latest_close=price_row.close if price_row else None,
        latest_change_pct=change_pct,
        latest_volume_shares=price_row.volume_shares if price_row else None,
        latest_amount_yuan=price_row.amount_yuan if price_row else None,
        latest_amt_ratio_20=ratios[price_idx] if price_idx is not None else None,
        latest_ma20_amount_yuan=ma20_list[price_idx] if price_idx is not None else None,
        latest_unit_nav=nav_row.unit_nav if nav_row else None,
        latest_cumulative_nav=nav_row.cumulative_nav if nav_row else None,
        latest_premium_pct=nav_row.premium_pct if nav_row else None,
        latest_assets_yuan=nav_row.estimated_assets if nav_row else None,
        latest_assets_shares=nav_row.shares if nav_row else None,
        latest_nav_currency=nav_row.nav_currency if nav_row else None,
        latest_shares=shares_row.shares if shares_row else None,
        latest_flow_shares=flow_row.shares if flow_row else None,
        latest_raw_diff=raw_row.raw_difference if raw_row else None,
        latest_comp_diff=flow_row.comparable_difference if flow_row else None,
        latest_flow_yuan=flow_row.flow_yuan if flow_row else None,
        latest_reason=latest_reason,
        amount_ma20=ma20_list, pools=pool_refs, holding_sids=holding_sids,
        notice_categories=notice_cats, conversions=conversions,
        nav_errors=nav_errors, nav_unpublished=nav_unpublished)
