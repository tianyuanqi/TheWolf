"""单只详情与观察池共用的日值、份额变动和定期报告读取。"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from sqlite3 import Connection, Row

from pmi.sources.fields import symbol
from pmi.sources.mairui import NAV_SOURCE

from .common import DAY, FIRST, Evidence, days, decimal, latest

POOL = ("510050.SH", "510300.SH", "510500.SH", "512100.SH")
WINDOWS = (5, 20, 60)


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
    change = None
    if "institution_shares" in values and "institution_shares" in prior:
        change = values["institution_shares"] - prior["institution_shares"]
    return {"period": current, "scope": scope, "values": values, "change_shares": change,
            "basis": batch[0]["disclosure_url"]}


def pool(db: Connection, first: date, last: date, *, focus: date | None = None,
         sids: tuple[str, ...] | None = None) -> dict:
    """观察池不查目录或自选。成员和详情走相同查询，只累计当日有效成员。"""
    members = {}
    amounts = []
    for sid in POOL if sids is None else sids:
        rows = series(db, sid, first, last)
        holders = materials(db, sid)["holders"]
        window = [row for row in rows if row.date <= focus] if focus else rows
        if focus and (not window or window[-1].date != focus):
            window = []
        members[sid] = {"rows": rows, "totals": totals(window), "institution": institution(holders)}
        if window and window[-1].flow_yuan is not None:
            amounts.append(window[-1].flow_yuan)
    return {"members": members, "amount_yuan": sum(amounts) if amounts else None, "valid_members": len(amounts)}
