"""股票财报、单季与同比计算。报告期、公开时点、当前取得版本分别保留。"""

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
Report = dict[tuple[str, str], Row]
Reports = dict[date, Report]


def dividends(db: Connection, sid: str) -> list[dict]:
    """分派按报告期或有据可查的事件日分别读取，保留每十股单位、事件日期与进度。"""
    code, market = symbol(sid)
    rows = db.execute("""SELECT * FROM stock_finance_fact WHERE market=? AND code=?
                         AND kind IN ('dividends','dividend_event') ORDER BY as_of_date DESC""", (market, code))
    return [dict(r) for r in latest(rows, "as_of_date", "kind", "item").values()]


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
           industry: str | None = None) -> list[Trend]:
    """年度模式保留最近一期。披露链接按公司、报告期和实际披露日关联。"""
    code, market = symbol(sid)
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
        result.append(Trend(on, metrics, evidence(data, inputs), tuple(sorted(links)), newest))
    return result
