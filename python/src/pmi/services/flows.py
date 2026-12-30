"""用同一只读快照和当前名单回算观察池。日期、单位和选版复用总览及单只 ETF。"""

from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from sqlite3 import Connection

from pmi.sources.fields import symbol

from . import etf, overview, pools
from .common import DAY, FIRST, days, latest


@dataclass(frozen=True)
class FlowMemberDaily(etf.Daily):
    amt_ratio_20: Decimal | None
    ma20_amount_yuan: Decimal | None


@dataclass(frozen=True)
class PoolDaily:
    date: date
    flow_yuan: Decimal | None
    valid_flow: int
    total_count: int
    complete_flow: bool
    up_count: int
    down_count: int
    amount_yuan: Decimal | None
    market_yuan: Decimal | None
    share_of_market_pct: Decimal | None
    amt_ratio_20: Decimal | None
    share_ratio_20: Decimal | None


@dataclass(frozen=True)
class InstitutionSummary:
    avg_pct: Decimal | None
    min_pct: Decimal | None
    max_pct: Decimal | None
    period_label: str | None
    inc_count: int
    dec_count: int
    loaded: int
    total: int


def _compare(window: deque[Decimal], value: Decimal | None) -> tuple[Decimal | None, Decimal | None]:
    """先比较前 20 个交易日，再放入当日值。缺日重新计数，零均值不作分母。"""
    mean = sum(window) / 20 if len(window) == 20 else None
    ratio = value / mean if value is not None and mean is not None and mean > 0 else None
    if value is None:
        window.clear()
    else:
        window.append(value)
    return ratio, mean


def _aggregate(turnover: list[overview.Turnover], by_day: dict[date, list[etf.Daily]],
               count: int, first: date) -> list[PoolDaily]:
    """日柱允许部分有效。三市不齐只影响比重，日净申赎与成交额独立求和。"""
    amounts, shares = deque(maxlen=20), deque(maxlen=20)
    result = []
    for market in turnover:
        rows = by_day.get(market.date, ())
        flows = [r.flow_yuan for r in rows if r.flow_yuan is not None]
        traded = [r.amount_yuan for r in rows if r.amount_yuan is not None]
        amount = sum(traded) if traded else None
        total = market.total_yuan
        share = amount / total * 100 if amount is not None and total is not None and total > 0 else None
        amount_ratio, _ = _compare(amounts, amount)
        share_ratio, _ = _compare(shares, share)
        if market.date >= first:
            result.append(PoolDaily(
                market.date, sum(flows) if flows else None, len(flows), count, count > 0 and len(flows) == count,
                sum(v > 0 for v in flows), sum(v < 0 for v in flows), amount, total, share, amount_ratio, share_ratio))
    return result


def _streak(rows: list[PoolDaily]) -> int:
    """从基准日倒数同号日，遇零值或空缺即止。"""
    count = 0
    for row in reversed(rows):
        if not row.flow_yuan or count * row.flow_yuan < 0:
            break
        count += 1 if row.flow_yuan > 0 else -1
    return count


def _institutions(members: list[dict]) -> InstitutionSummary:
    """按已载的归并占比等权平均，机构份额仅在同一基金的相邻报告期内比较。"""
    reports = [r for m in members if (r := m["institution"]) and "institution" in r["values"]]
    values = [r["values"]["institution"] for r in reports]
    changes = [r["change_shares"] for r in reports if r["change_shares"] is not None]
    label = max(reports, key=lambda r: r["period"])["period_label"] if reports else None
    return InstitutionSummary(
        sum(values) / len(values) if values else None, min(values, default=None), max(values, default=None),
        label, sum(v > 0 for v in changes), sum(v < 0 for v in changes), len(values), len(members))


def _indices(db: Connection, first: date, last: date) -> dict[str, list[overview.DailyClose]]:
    """只读本地指数收盘，不因对照图缺数追加下载。"""
    result = {}
    for sid in overview.INDEX_ORDER:
        rows = db.execute("""SELECT as_of_date,close,published_at,version FROM index_daily_price
                             WHERE code=? AND market=? AND as_of_date BETWEEN ? AND ?
                             AND source='mairui.hsindex.history' ORDER BY as_of_date""",
                          (*symbol(sid), first.isoformat(), last.isoformat()))
        result[sid] = [overview.DailyClose(date.fromisoformat(row["as_of_date"]), Decimal(row["close"]))
                       for row in latest(rows, "as_of_date").values() if row["close"] is not None]
    return result


def _member(db: Connection, sid: str, rows: list[etf.Daily], first: date, as_of: date | None,
            cached: bool) -> dict:
    code, market = symbol(sid)
    catalog = db.execute("SELECT * FROM etf_catalog WHERE market=? AND code=?", (market, code)).fetchone()
    materials = etf.materials(db, sid)
    profile = materials["profile"]
    name = (catalog and catalog["name"]) or profile.get("qc", {}).get("text_value")
    short = (catalog and catalog["short_name"]) or profile.get("jc", {}).get("text_value")
    tracking = (catalog and catalog["tracking_index"]) or profile.get("gzbd", {}).get("text_value") or etf.TRACKING.get(sid)
    visible = []
    amounts = deque(maxlen=20)
    for row in rows:
        ratio, mean = _compare(amounts, row.amount_yuan)
        if row.date >= first:
            visible.append(FlowMemberDaily(**vars(row), amt_ratio_20=ratio, ma20_amount_yuan=mean))
    history = [r for r in visible if as_of and r.date <= as_of]
    assets = history[-1].estimated_assets if history and history[-1].date == as_of else None
    return {
        "sid": sid, "code": code, "market": market, "name": name or short or tracking or code,
        "short_name": short or name or tracking or code, "tracking_index": tracking, "cached": cached,
        "latest_assets_yuan": assets, "totals": etf.totals(history),
        "institution": etf.institution(materials["holders"]), "rows": visible,
    }


def workbench(db: Connection, first: date, last: date, pool_id: int | None = None) -> dict:
    """先用 25 个交易日预热均额，再以池内最新有效净申赎日锚定全部摘要。"""
    items = pools.pools(db)
    active = pools.select(items, pool_id)
    prior = days(FIRST, first - DAY)
    start = prior[-25] if len(prior) >= 25 else FIRST
    fetched = []
    by_day = defaultdict(list)
    series = {}
    for sid in active.members:
        stamps = db.execute("""SELECT
            (SELECT max(fetched_at) FROM etf_daily_fact WHERE code=? AND market=?),
            (SELECT max(fetched_at) FROM etf_report_fact WHERE code=? AND market=?),
            EXISTS(SELECT 1 FROM etf_daily_fact WHERE code=? AND market=? AND kind IN ('price','shares','nav'))""",
                            symbol(sid) * 3).fetchone()
        fetched.extend(s for s in stamps[:2] if s)
        series[sid] = etf.series(db, sid, start, last) if stamps[2] else []
        for row in series[sid]:
            by_day[row.date].append(row)
    daily = _aggregate(overview.turnover(db, start, last), by_day, len(active.members), first)
    as_of = next((r.date for r in reversed(daily) if r.flow_yuan is not None), None)
    if as_of is None:
        as_of = next((r.date for r in reversed(daily) if any(
            m.close is not None or m.shares is not None or m.unit_nav is not None or m.cumulative_nav is not None
            or m.amount_yuan is not None for m in by_day.get(r.date, ()))), None)
    history = [r for r in daily if as_of and r.date <= as_of]
    members = [_member(db, sid, rows, first, as_of, bool(rows)) for sid, rows in series.items()]
    members.sort(key=lambda m: (not m["cached"], m["latest_assets_yuan"] is None, -(m["latest_assets_yuan"] or 0)))
    assets = [m["latest_assets_yuan"] for m in members if m["latest_assets_yuan"] is not None]
    summary = {
        "streak": _streak(history), "total_assets_yuan": sum(assets) if assets else None,
        "pool_totals": etf.pool_totals([r.flow_yuan if r.complete_flow else None for r in history]),
        "inst_summary": _institutions(members),
    }
    return {
        "pools": items, "active_pool_id": active.pool_id, "as_of": as_of, "updated_at": max(fetched, default=None),
        "summary": summary, "daily": daily, "members": members, "ref_indices": _indices(db, first, last),
    }
