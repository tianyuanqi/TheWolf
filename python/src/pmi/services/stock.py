"""按成交日复盘个股总市值与估值。股本按实际生效日，财务按当时已披露数据。"""

from bisect import bisect_right
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from sqlite3 import Connection, Row

from pmi.sources.fields import symbol
from pmi.sources.mairui import FINANCE

from .common import Evidence, decimal, latest
from .finance import Reports, evidence, reports


@dataclass(frozen=True)
class Capital:
    shares: Decimal | None
    reason: str | None
    confirmation: str | None
    basis: Evidence | None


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


def _bonus_days(rows: list[Row]) -> set[date]:
    """只看已给出除权日或红股上市日的送转，不把现金分红视为股数变化。"""
    events = defaultdict(dict)
    for row in latest(rows, "as_of_date", "kind", "item").values():
        if row["kind"] in ("dividends", "dividend_event"):
            events[row["kind"], row["as_of_date"]][row["item"]] = row
    result = set()
    for event in events.values():
        status = (event["line"]["text_value"] or "") if "line" in event else ""
        if any(word in status for word in ("停止", "终止", "取消", "未通过", "不通过", "否决", "撤销",
                                           "未获通过", "不实施", "未实施", "预案", "待实施", "拟实施")):
            continue
        if any(decimal(event.get(k), "value") for k in ("give", "change")):
            for field in ("cdate", "hdate"):
                if field in event and event[field]["text_value"]:
                    result.add(date.fromisoformat(event[field]["text_value"]))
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
    values = {decimal(r, "total_shares") for r in candidates if r["published_at"] == row["published_at"]}
    if len(values) != 1:
        return Capital(None, "同一生效日和公告版本的总股本冲突", None, basis)
    shares = values.pop()
    if shares is None or shares <= 0:
        return Capital(None, "总股本缺失或非正", None, basis)
    if any(effective < event <= on for event in bonuses):
        return Capital(None, "送转尚未反映在股本变动表中", None, basis)
    note = None
    if not row["published_at"]:
        note = "股本公告日未知"
    elif row["published_at"][:10] >= on.isoformat():
        note = "事后公告确认"
    return Capital(shares, None, note, basis)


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


def valuations(db: Connection, sid: str, first: date, last: date) -> list[Valuation]:
    """一次读取区间内的依据。只有成交日产生市值，停牌日不出现在逐日明细中。"""
    code, market = symbol(sid)
    prices = latest(db.execute("""SELECT * FROM stock_daily_price WHERE market=? AND code=?
                    AND source='mairui.hsstock.history'
                    AND as_of_date BETWEEN ? AND ?""", (market, code, first.isoformat(), last.isoformat())),
                    "as_of_date")
    by_day = defaultdict(list)
    for row in db.execute("""SELECT * FROM stock_capital WHERE market=? AND code=?
                           AND source='mairui.hsstock.financial.capital'""", (market, code)):
        by_day[date.fromisoformat(row["as_of_date"])].append(row)
    changes = sorted(by_day)
    rows = db.execute("SELECT * FROM stock_finance_fact WHERE market=? AND code=?", (market, code)).fetchall()
    bonuses = _bonus_days(rows)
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
    for (stamp,), row in sorted(prices.items()):
        if row["sf"] == 1:
            continue
        on = date.fromisoformat(stamp)
        capital = _capital(on, changes, by_day, bonuses)
        price = decimal(row, "close")
        reason = "缺同日不复权收盘价" if price is None else capital.reason
        cap = price * capital.shares if reason is None else None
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
            _multiple(cap, reason, sales, "四季营业收入"), inputs))
    return output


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
    return {"business": business, "industry": head["item"] if head else None, "members": members,
            "as_of": head["as_of_date"] if head else None, "peers": peers}
