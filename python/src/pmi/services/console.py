"""单 SQL 缓存盘点、证书余量与更新记录。读取不创建任务、账本或目录。"""

import json
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from sqlite3 import Connection

from pmi.sources import exchange
from pmi.sources.mairui import FINANCE, NAV_SOURCE
from pmi.store import quota
from pmi.store.database import beijing

from .catalog import AVAILABILITY, CATALOG
from .common import days, due_quarters, history_start
from .runner import Receipt, receipt

INVENTORY = f"""
WITH facts(kind,market,code,part,stamp,fetched) AS (
    SELECT 'stock',market,code,'price',as_of_date,fetched_at FROM stock_daily_price
        WHERE sf=1 OR close IS NOT NULL
    UNION ALL SELECT 'stock',market,code,'capital',as_of_date,fetched_at FROM stock_capital
    UNION ALL SELECT 'stock',market,code,kind,as_of_date,fetched_at FROM stock_finance_fact
    UNION ALL SELECT 'stock',market,code,kind,as_of_date,fetched_at FROM stock_supplement
    UNION ALL SELECT 'etf',market,code,kind,as_of_date,fetched_at FROM etf_daily_fact
        WHERE kind!='nav' OR unit_nav IS NOT NULL
    UNION ALL SELECT 'etf',market,code,'cumulative_nav',as_of_date,fetched_at FROM etf_daily_fact
        WHERE kind='nav' AND cumulative_nav IS NOT NULL
    UNION ALL SELECT 'etf',market,code,kind,as_of_date,fetched_at FROM etf_report_fact
), coverage AS (
    SELECT kind,market,code,part,min(stamp) AS first,max(stamp) AS last,max(fetched) AS fetched,
           json_group_array(DISTINCT stamp) AS dates FROM facts GROUP BY kind,market,code,part
), catalog AS ({CATALOG}), availability AS ({AVAILABILITY}), universe AS (
    SELECT kind,market,code FROM catalog UNION SELECT kind,market,code FROM coverage
), requests AS (
    SELECT job_id,target,kind,status,reason,
           json_remove(scope,'$.pages','$.archive_date','$.available_from','$.notice_total','$.split_total') AS scope
    FROM jobs WHERE parent_id IS NOT NULL AND json_valid(scope)
), attempts AS (
    SELECT job_id,target,kind,scope,status,reason,
           row_number() OVER (PARTITION BY target,kind,scope ORDER BY job_id DESC) AS rn,
           max(CASE WHEN status IN ('succeeded','no_change') THEN json_extract(scope,'$.end') END)
               OVER (PARTITION BY target,kind ORDER BY job_id DESC ROWS BETWEEN UNBOUNDED PRECEDING
                     AND 1 PRECEDING) AS newer_end
    FROM requests
), pending AS (
    SELECT target, json_group_array(json_object('source',kind,'scope',scope,'status',status,'reason',reason)) AS items
    FROM attempts a WHERE rn=1 AND status NOT IN ('succeeded','no_change')
    AND (kind NOT IN ('mairui.hsstock.financial.capital','mairui.hscp.jnfh','mairui.jj.jjgk')
         OR newer_end IS NULL OR newer_end < json_extract(scope,'$.end'))
    AND (kind NOT IN ('sh.notices','sz.notices') OR NOT EXISTS (
        SELECT 1 FROM requests r WHERE r.target=a.target AND r.kind=a.kind AND r.job_id>a.job_id
        AND r.status IN ('succeeded','no_change')
        AND json_extract(r.scope,'$.page')=json_extract(a.scope,'$.page')
        AND json_extract(r.scope,'$.start')<=json_extract(a.scope,'$.start')
        AND json_extract(r.scope,'$.end')>=json_extract(a.scope,'$.end')))
    GROUP BY target
)
SELECT u.kind,u.code||'.'||u.market AS sid,c.name,coalesce(c.listed_on,a.first) AS available_from,
       EXISTS(SELECT 1 FROM flow_pool_members m WHERE m.market=u.market AND m.code=u.code) AS in_pool,
       v.part,v.first,v.last,v.fetched,v.dates,
       p.items,(SELECT value_json FROM user_prefs WHERE name='history_years') AS years
FROM universe u LEFT JOIN catalog c USING(kind,market,code)
LEFT JOIN coverage v USING(kind,market,code)
LEFT JOIN availability a ON a.target=u.code||'.'||u.market
LEFT JOIN pending p ON p.target=u.code||'.'||u.market ORDER BY u.kind,u.code,u.market
"""

_PARTS = {
    "mairui.hsstock.history": "price", "sse.yunhq": "price", exchange.SZ_CURRENT: "price",
    exchange.SZ_ARCHIVE: "price", "sse.JJGM_SEARCH_L": "shares", exchange.SZ_SHARES: "shares",
    NAV_SOURCE: "nav", **{"mairui.hsstock.financial." + key: key for key in FINANCE},
}


@dataclass(frozen=True)
class Gap:
    part: str
    dates: tuple[date, ...]
    reason: str
    status: str


@dataclass(frozen=True)
class Cache:
    sid: str
    kind: str
    name: str | None
    can_update: bool
    coverage: dict[str, tuple[date, date]]
    last_saved: str | None
    gaps: list[Gap]


@dataclass(frozen=True)
class Inventory:
    items: list[Cache]
    stocks: int
    etfs: int
    catalog_only: int
    pending: int
    size_bytes: int
    soft_limit_bytes: int = 150_000_000_000


def inventory(db: Connection, root: Path, last: date, *, query: str = "",
              kind: str | None = None, pending_only: bool = False) -> Inventory:
    """在一个快照内汇总事实、已知缺日、报告期和任务原因。纯目录行不展开多年日历。"""
    entries = defaultdict(list)
    for row in db.execute(INVENTORY):
        entries[row["sid"]].append(row)
    items = []
    stocks = etfs = catalog_only = pending = 0
    for sid, rows in entries.items():
        top = rows[0]
        cache = {r["part"]: (date.fromisoformat(r["first"]), date.fromisoformat(r["last"]))
                 for r in rows if r["part"]}
        latest = max((r["fetched"] for r in rows if r["fetched"]), default=None)
        stock = top["kind"] == "stock"
        gaps = []
        first = history_start(last, int(top["years"]))
        if top["available_from"]:
            first = max(first, date.fromisoformat(top["available_from"]))
        dates = {r["part"]: set(json.loads(r["dates"])) for r in rows if r["part"]}
        if not cache:
            catalog_only += 1
        else:
            stocks += int(stock)
            etfs += int(not stock)
            parts = ("price",) if stock else ("price", "shares", "nav", "cumulative_nav")
            for part in parts:
                saved = dates.get(part, set())
                missing = tuple(d for d in days(first, last) if d.isoformat() not in saved)
                if missing:
                    gaps.append(Gap(part, missing, "缺交易日数据", "incomplete"))
            if stock and "capital" not in dates:
                gaps.append(Gap("capital", (), "缺股本变动表", "incomplete"))
            if stock and dates.keys() & FINANCE.keys():
                for table in FINANCE:
                    missing = tuple(d for d in due_quarters(first, last) if d.isoformat() not in dates.get(table, set()))
                    if missing:
                        gaps.append(Gap(table, missing, "缺报告期数据", "incomplete"))
        for item in json.loads(top["items"] or "[]"):
            scope = json.loads(item["scope"])
            stamps = tuple(date.fromisoformat(scope[k]) for k in ("period", "date", "start", "end") if k in scope)
            source = item["source"]
            part = _PARTS.get(source)
            if part and stamps:
                # 跨窗口的后续下载可能已分段补齐。失败留在记录中，只展示仍缺的日期。
                expected = due_quarters(first, last) if part in FINANCE else days(first, last)
                saved = dates.get(part, set())
                stamps = tuple(d for d in expected if stamps[0] <= d <= stamps[-1] and d.isoformat() not in saved)
                if not stamps:
                    continue
            if source.endswith(".nav") and scope.get("date") and all(
                    scope["date"] in dates.get(k, set()) for k in ("nav", "cumulative_nav")):
                continue
            gaps.append(Gap(source, stamps, item["reason"] or "任务未完成", item["status"]))
        pending += int(bool(gaps))
        if kind and top["kind"] != kind or pending_only and not gaps:
            continue
        if query.strip().casefold() in (sid + (top["name"] or "")).casefold():
            can_update = bool(top["name"] or top["in_pool"])
            items.append(Cache(sid, top["kind"], top["name"], can_update, cache, latest, gaps))
    size = sum(path.stat().st_size for path in root.rglob("*") if path.is_file() and not path.is_symlink())
    return Inventory(items, stocks, etfs, catalog_only, pending, size)


@dataclass(frozen=True)
class Balance:
    alias: str
    account: str | None
    daily_limit: int
    used: int
    adjustment: int
    reserved: int
    remaining: int
    status: str


def balances(db: Connection, certificates: Sequence[quota.Certificate], accounts: Mapping[str, str],
             at: datetime) -> tuple[Balance, ...]:
    """空账本从零开始，按实际发送顺序标记当前可用证书。"""
    result = []
    active = False
    day = beijing(at).date()
    for cert in certificates:
        usage = quota.preview(db, cert, at=at)
        if cert.valid_until and cert.valid_until < day:
            status = "已到期"
        elif cert.valid_from and cert.valid_from > day:
            status = "未生效"
        elif not usage.remaining:
            status = "额度用尽"
        else:
            status = "备用" if active else "当前"
            active = True
        result.append(Balance(cert.alias, accounts.get(cert.alias), cert.daily_limit, usage.used,
                              usage.adjustment, usage.reserved, usage.remaining, status))
    return tuple(result)


def records(db: Connection) -> list[Receipt]:
    return [receipt(db, row[0]) for row in db.execute(
        "SELECT job_id FROM jobs WHERE kind='update' AND parent_id IS NULL ORDER BY job_id DESC")]


def details(db: Connection, parent: int) -> list[dict]:
    return [dict(row) for row in db.execute("""SELECT job_id,kind,target,scope,status,reason,completed,total,
        estimated_requests,sent_requests,cert_alias,retry_of,retryable,bypass_failure_cache,created_at,updated_at
        FROM jobs WHERE parent_id=? ORDER BY job_id""", (parent,))]
