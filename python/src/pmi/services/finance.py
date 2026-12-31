"""股票财报、单季与同比及逐日股息率计算。报告期、公开时点、当前取得版本分别保留。"""

import calendar
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from sqlite3 import Connection, Row

from pmi.sources.disclosures import is_report
from pmi.sources.fields import symbol
from pmi.sources.mairui import FINANCE

from .common import Evidence, decimal, latest

AMOUNTS = {"revenue": "yyzsr", "parent": "gsmgsyzzdjlr", "adjusted": "jlrhfcjcx"}
RATIOS = {"roe", "gross_margin", "net_margin"}
PER_SHARE = {"roe": "jqjzcsyl", "eps": "jbmgsy", "cash_per_share": "mgjyhdxjl"}
NON_IMPLEMENTED = ("停止", "终止", "取消", "未通过", "不通过", "否决", "撤销",
                   "未获通过", "不实施", "未实施", "不分配", "预案", "待实施",
                   "拟实施", "提议", "董事会", "股东大会")
Report = dict[tuple[str, str], Row]
Reports = dict[date, Report]


@dataclass(frozen=True)
class DividendPlan:
    key: str
    kind: str
    as_of_date: date
    period_label: str
    send_per_10: Decimal | None
    give_per_10: Decimal | None
    change_per_10: Decimal | None
    reg_date: date | None
    ex_date: date | None
    list_date: date | None
    status: str | None
    implemented: bool
    published_at: str | None
    disclosure_url: str | None


@dataclass(frozen=True)
class DividendYieldPoint:
    date: date
    close: Decimal
    rolling_send_per_10: Decimal
    yield_pct: Decimal
    ex_events: tuple[str, ...] = ()


@dataclass(frozen=True)
class DividendSummary:
    plans: list[DividendPlan]
    yield_series: list[DividendYieldPoint]
    latest_yield_pct: Decimal | None
    latest_rolling_send_per_10: Decimal | None
    latest_date: date | None


def _months_before(on: date, months: int) -> date:
    total = on.year * 12 + (on.month - 1) - months
    year, month = divmod(total, 12)
    month += 1
    return date(year, month, min(on.day, calendar.monthrange(year, month)[1]))


def _period_label(kind: str, on: date) -> str:
    if kind == "dividends":
        suffix = {(3, 31): "一季报", (6, 30): "中报", (9, 30): "三季报", (12, 31): "年报"}.get((on.month, on.day))
        if suffix:
            return f"{on.year}{suffix}"
    return on.isoformat()


def _slot(kind: str, on: date) -> tuple[str, int]:
    if kind == "dividends":
        name = {(3, 31): "q1", (6, 30): "interim", (9, 30): "q3", (12, 31): "annual"}.get((on.month, on.day))
        if name:
            return name, 15
        return f"other:{on.isoformat()}", 12
    return f"event:{on.isoformat()}", 12


def _is_implemented(status: str | None, ex_date: date | None) -> bool:
    if ex_date is None:
        return False
    text = (status or "").strip()
    if any(word in text for word in NON_IMPLEMENTED):
        return False
    return text == "" or "实施" in text


def _iso_date(row: Row | None) -> date | None:
    if not row or not row["text_value"]:
        return None
    try:
        return date.fromisoformat(row["text_value"][:10])
    except ValueError:
        return None


def dividends(db: Connection, sid: str, *, rows: list[Row] | None = None) -> list[dict]:
    """分派按报告期或有据可查的事件日分别读取，保留每十股单位、事件日期与进度。"""
    if rows is None:
        code, market = symbol(sid)
        rows = db.execute("""SELECT * FROM stock_finance_fact WHERE market=? AND code=?
                             AND kind IN ('dividends','dividend_event') ORDER BY as_of_date DESC""", (market, code)).fetchall()
    else:
        rows = sorted((r for r in rows if r["kind"] in ("dividends", "dividend_event")),
                      key=lambda r: r["as_of_date"], reverse=True)
    return [dict(r) for r in latest(rows, "as_of_date", "kind", "item").values()]


def dividend_plans(db: Connection, sid: str, *, rows: list[Row] | None = None) -> list[DividendPlan]:
    """按报告期或事件日聚合为方案列表，明确标记是否属于已实施分红。"""
    if rows is None:
        code, market = symbol(sid)
        div_rows = db.execute("""SELECT * FROM stock_finance_fact WHERE market=? AND code=?
                                 AND kind IN ('dividends','dividend_event')""", (market, code))
    else:
        div_rows = (r for r in rows if r["kind"] in ("dividends", "dividend_event"))
    grouped: dict[tuple[str, str], dict[str, Row]] = defaultdict(dict)
    for row in latest(div_rows, "as_of_date", "kind", "item").values():
        grouped[row["kind"], row["as_of_date"]][row["item"]] = row
    plans = []
    for (kind, stamp), items in grouped.items():
        on = date.fromisoformat(stamp)
        ex_date = _iso_date(items.get("cdate"))
        reg_date = _iso_date(items.get("edate") or items.get("djr") or items.get("djdate"))
        list_date = _iso_date(items.get("hdate"))
        status = (items["line"]["text_value"] or "").strip() if "line" in items else None
        status = status or None
        pub = max((r["published_at"][:10] for r in items.values() if r["published_at"]), default=None)
        link = next((r["disclosure_url"] for r in items.values() if r["disclosure_url"]), None)
        plans.append(DividendPlan(
            key=f"{kind}:{stamp}", kind=kind, as_of_date=on, period_label=_period_label(kind, on),
            send_per_10=decimal(items.get("send"), "value"),
            give_per_10=decimal(items.get("give"), "value"),
            change_per_10=decimal(items.get("change"), "value"),
            reg_date=reg_date, ex_date=ex_date, list_date=list_date, status=status,
            implemented=_is_implemented(status, ex_date), published_at=pub, disclosure_url=link))
    plans.sort(key=lambda p: (p.ex_date or p.as_of_date, p.as_of_date, p.key), reverse=True)
    return plans


def dividend_summary(db: Connection, sid: str, first: date, last: date, *,
                     plans: list[DividendPlan] | None = None,
                     prices: dict[tuple[str], Row] | None = None) -> DividendSummary:
    """按已批准的三条正式口径计算逐日股息率：
    1. 仅统计已实施税前现金分红（不含未实施预案）；
    2. 按报告期槽位滚动汇总（常规报告期不超过 15 个月，其他事件不超过 12 个月）；
    3. 存在已实施送转除权（cdate <= T）时，对除权日不晚于该送转除权日的历史派现按 1/(1+(送+转)/10) 折算，保持与不复权收盘价同股本口径。
    """
    plans = dividend_plans(db, sid) if plans is None else plans
    if prices is None:
        code, market = symbol(sid)
        rows = latest(db.execute("""SELECT as_of_date, close, sf, published_at, version FROM stock_daily_price
                                    WHERE market=? AND code=? AND source='mairui.hsstock.history'
                                    AND as_of_date BETWEEN ? AND ?""",
                                 (market, code, first.isoformat(), last.isoformat())), "as_of_date")
    else:
        lo, hi = first.isoformat(), last.isoformat()
        rows = {k: r for k, r in prices.items() if lo <= k[0] <= hi}
    traded: list[tuple[date, Decimal]] = []
    for (stamp,), row in sorted(rows.items()):
        if row["sf"] == 1:
            continue
        close = decimal(row, "close")
        if close is not None and close > 0:
            traded.append((date.fromisoformat(stamp), close))

    cash_plans = sorted(
        (p for p in plans if p.implemented and p.ex_date is not None and p.send_per_10 is not None and p.send_per_10 > 0),
        key=lambda p: (p.ex_date, p.as_of_date, p.key))
    if not cash_plans or not traded or not any(p.ex_date is not None and p.ex_date <= traded[-1][0] for p in cash_plans):
        return DividendSummary(plans=plans, yield_series=[],
                               latest_yield_pct=None, latest_rolling_send_per_10=None, latest_date=None)
    bonus_events: list[tuple[date, Decimal]] = []
    for p in plans:
        if not p.implemented or p.ex_date is None:
            continue
        give = p.give_per_10 or Decimal(0)
        change = p.change_per_10 or Decimal(0)
        if give >= 0 and change >= 0 and (give + change) > 0:
            bonus_events.append((p.ex_date, Decimal(1) + (give + change) / Decimal(10)))
    bonus_events.sort(key=lambda b: b[0])

    # 将窗口内的已实施现金分红除权日对齐到首个 >= ex_date 的有效交易日；遇停牌顺延时显式注明真实除息日
    ex_markers: dict[date, list[str]] = defaultdict(list)
    traded_dates = [on for on, _ in traded]
    win_start = traded_dates[0]
    from bisect import bisect_left
    for p in cash_plans:
        assert p.ex_date is not None
        if p.ex_date < win_start:
            continue
        idx = bisect_left(traded_dates, p.ex_date)
        if idx < len(traded_dates):
            hit = traded_dates[idx]
            label = p.period_label if hit == p.ex_date else f"{p.period_label}（除息日 {p.ex_date.isoformat()}，顺延标记）"
            ex_markers[hit].append(label)

    # 预计算每笔分红的槽位与到期截止日（含边界当天：T <= ex_date + expiry_months），避免逐日重算日历
    def _months_after(on: date, months: int) -> date:
        total = on.year * 12 + (on.month - 1) + months
        year, month = divmod(total, 12)
        month += 1
        return date(year, month, min(on.day, calendar.monthrange(year, month)[1]))

    plan_meta = []
    for p in cash_plans:
        assert p.ex_date is not None and p.send_per_10 is not None
        slot_key, expiry_months = _slot(p.kind, p.as_of_date)
        # 严格对齐需求：T 距 ex_date 不超过 expiry_months 个月（即 ex_date >= _months_before(T, expiry_months)）
        plan_meta.append((p.ex_date, slot_key, expiry_months, p.send_per_10))

    series: list[DividendYieldPoint] = []
    p_cursor = 0
    b_cursor = 0
    # active_slots[slot_key] = (ex_date, expiry_months, adjusted_send_per_10)
    active_slots: dict[str, tuple[date, int, Decimal]] = {}
    for on, close in traded:
        # 1. 新到达的已实施现金分红入槽（按发生顺序覆写同槽位，先按已生效至其 ex_date 的送转？不，新分红 ex_date 若与今日送转同日会在下方步骤 2 一起折算）
        while p_cursor < len(plan_meta) and plan_meta[p_cursor][0] <= on:
            ex_d, slot_key, exp_m, send_val = plan_meta[p_cursor]
            # 若此分红早于已处理过的历史送转，需补算这些历史送转的摊薄（常规按时间推进且同日送转在下方处理）
            dil = Decimal(1)
            for j in range(b_cursor):
                if ex_d <= bonus_events[j][0]:
                    dil *= bonus_events[j][1]
            active_slots[slot_key] = (ex_d, exp_m, send_val / dil)
            p_cursor += 1
        # 2. 新到达的已实施送转（b_date <= on）：对所有 ex_date <= b_date 的在槽派现做摊薄折算
        while b_cursor < len(bonus_events) and bonus_events[b_cursor][0] <= on:
            b_date, factor = bonus_events[b_cursor]
            for sk, (ex_d, exp_m, adj_send) in list(active_slots.items()):
                if ex_d <= b_date:
                    active_slots[sk] = (ex_d, exp_m, adj_send / factor)
            b_cursor += 1
        # 3. 清理超出有效期（ex_date < _months_before(on, exp_m)）的槽位，保留等于边界的当天
        rolling = Decimal(0)
        for sk, (ex_d, exp_m, adj_send) in list(active_slots.items()):
            if ex_d < _months_before(on, exp_m):
                del active_slots[sk]
            else:
                rolling += adj_send
        yield_pct = (rolling / Decimal(10)) / close * Decimal(100)
        series.append(DividendYieldPoint(on, close, rolling, yield_pct, tuple(ex_markers.get(on, ()))))

    latest_pt = series[-1] if series else None
    return DividendSummary(
        plans=plans, yield_series=series,
        latest_yield_pct=latest_pt.yield_pct if latest_pt else None,
        latest_rolling_send_per_10=latest_pt.rolling_send_per_10 if latest_pt else None,
        latest_date=latest_pt.date if latest_pt else None)


@dataclass(frozen=True)
class Indicator:
    value: Decimal | None
    unit: str
    reason: str | None
    yoy: Decimal | None
    yoy_unit: str
    yoy_reason: str | None


@dataclass(frozen=True)
class Trend:
    period: date
    metrics: dict[str, Indicator]
    inputs: dict[date, dict[str, Evidence]]
    links: tuple[str, ...]
    is_latest: bool
    published_at: str | None = None


def reports(rows: list[Row]) -> Reports:
    """在可用财报内逐指标选最新披露版。"""
    selected = latest(rows, "as_of_date", "kind", "item")
    result = {}
    for (stamp, kind, item), row in selected.items():
        if kind in FINANCE and stamp[5:] in ("03-31", "06-30", "09-30", "12-31"):
            result.setdefault(date.fromisoformat(stamp), {})[kind, item] = row
    return result


def evidence(data: Reports, periods: set[date]) -> dict[date, dict[str, Evidence]]:
    return {on: {f"{kind}.{item}": Evidence.of(row) for (kind, item), row in data[on].items()}
            for on in sorted(periods) if on in data}


def _previous(period: date) -> date:
    month = period.month - 3
    return date(period.year, month, 31 if month == 3 else 30)


def _amount(data: Reports, period: date, field: str, quarter: bool) -> Decimal | None:
    """一季度即累计值，其余季度只能扣同一年度的上期累计金额。"""
    key = ("income", field)
    current = decimal(data.get(period, {}).get(key), "value")
    if not quarter or period.month == 3 or current is None:
        return current
    prior = decimal(data.get(_previous(period), {}).get(key), "value")
    return current - prior if prior is not None else None


def _values(data: Reports, period: date, quarter: bool, bank: bool) -> dict:
    report = data.get(period, {})
    values = {}
    for metric, field in AMOUNTS.items():
        value = _amount(data, period, field, quarter)
        values[metric] = (value, None if value is not None else "缺本期或同年上期累计金额")
    for metric, field in PER_SHARE.items():
        if quarter and period.month != 3:
            values[metric] = (None, "缺单季直报值或可比分母")
            continue
        value = decimal(report.get(("pershareindex", field)), "value")
        if metric == "eps" and value is None:
            value = decimal(report.get(("income", field)), "value")
        values[metric] = (value, None if value is not None else "缺报告原值")
    sales = _amount(data, period, "yysr", quarter)
    for metric, field, direct in (("gross_margin", "yycb", "xsmlv"), ("net_margin", "jlr", "xsjlv")):
        if bank and metric == "gross_margin":
            values[metric] = (None, "银行业不适用")
            continue
        amount = _amount(data, period, field, quarter)
        if sales and amount is not None:
            profit = sales - amount if metric == "gross_margin" else amount
            values[metric] = (profit * 100 / sales, None)
        elif sales == 0:
            values[metric] = (None, "营业收入为零")
        else:
            reported = None if quarter and period.month != 3 else decimal(
                report.get(("pershareindex", direct)), "value")
            values[metric] = (reported, None if reported is not None else "缺同口径分子或营业收入")
    return values


def _indicator(metric: str, current: tuple, prior: tuple) -> Indicator:
    value, reason = current
    previous = prior[0]
    ratio = metric in RATIOS
    yoy = issue = None
    if value is None or previous is None:
        issue = "本期或上年同期缺少可比值"
    elif ratio:
        yoy = value - previous
    elif previous <= 0:
        issue = "上年同期基数为零" if previous == 0 else "上年同期基数为负"
    else:
        yoy = (value - previous) * 100 / previous
    unit = "%" if ratio else ("元" if metric in AMOUNTS else "元/股")
    return Indicator(value, unit, reason, yoy, "百分点" if ratio else "%", issue)


def trends(db: Connection, sid: str, *, quarter: bool = False, annual: bool = False,
           industry: str | None = None, rows: list[Row] | None = None) -> list[Trend]:
    """年度模式保留最近一期。披露链接按公司、报告期和实际披露日关联。"""
    code, market = symbol(sid)
    if rows is None:
        rows = db.execute("SELECT * FROM stock_finance_fact WHERE market=? AND code=?", (market, code)).fetchall()
    data = reports(rows)
    notices = latest((r for r in rows if r["kind"] == "notice"), "as_of_date", "item")
    if industry is None:
        # 同花顺成员快照没有历史公告时间，只能在取得后使用。
        snapshot = db.execute("""SELECT item FROM stock_supplement WHERE market=? AND code=?
            AND kind='industry_members'
            ORDER BY fetched_at DESC LIMIT 1""", (market, code)).fetchone()
        industry = snapshot[0] if snapshot else ""
    values = {on: _values(data, on, quarter, "银行" in industry) for on in data}
    result = []
    for on in sorted(data):
        newest = on == max(data)
        if annual and on.month != 12 and not newest:
            continue
        year_ago = on.replace(year=on.year - 1)
        prior = values.get(year_ago, {})
        metrics = {k: _indicator(k, v, prior.get(k, (None, None))) for k, v in values[on].items()}
        dates = {r["published_at"][:10] for r in data[on].values() if r["published_at"]}
        links = {r["disclosure_url"] for r in data[on].values() if r["disclosure_url"]}
        links.update(r["disclosure_url"] for (stamp, _), r in notices.items()
                     if stamp == on.isoformat() and r["published_at"] and r["published_at"][:10] in dates
                     and is_report(r["text_value"]) and r["disclosure_url"])
        inputs = {on, year_ago}
        if quarter and on.month > 3:
            inputs.update({_previous(on), _previous(year_ago)})
        pub = max(dates, default=None)
        result.append(Trend(on, metrics, evidence(data, inputs), tuple(sorted(links)), newest, pub))
    return result
