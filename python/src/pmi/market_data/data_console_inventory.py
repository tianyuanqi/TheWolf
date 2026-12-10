"""数据控制台的本地目录与覆盖。没有资料的日期只由已有日历或披露证据确定。"""
from contextlib import nullcontext
from datetime import date
import os
import stat

from .etf_query.history import PRICE_FIELDS, checkpoints, trading_dates
from .etf_query.manager import BY_COMPANY, SOURCES as MANAGER_SOURCES
from .etf_query.nav_coverage import coverage as manager_coverage
from .etf_query import legacy
from .etf_query.download import RETRY_CODES, display_facts, issue_text, load_fact_rows, window
from .etf_query.identity import public_identity
from .stock_lookup.finance_results import current_reports, released_inputs
from .stock_lookup.peer_quotes import latest_closed
from .stock_lookup.price_update import saved_price_segments
from .stock_lookup.repository import DOMAIN
from .stock_lookup.sources import SHANGHAI, StockError, exchange_sessions, price_start
from .storage.documents import Documents

STOCK_KINDS = ("price", "finance")
ETF_KINDS = ("price", "shares", "nav", "holdings")
ETF_FIELDS = {"price": PRICE_FIELDS, "shares": ("shares",), "nav": ("nav",)}


def storage_bytes(roots):
    """盘点已配置的资料目录，略过链接，不重复计算硬链接及重叠的根。"""
    seen = set()
    pending = [root for root in roots if root]
    total = 0
    while pending:
        path = pending.pop()
        try:
            info = os.stat(path, follow_symlinks=False)
        except FileNotFoundError:
            continue
        identity = info.st_dev, info.st_ino
        if identity in seen:
            continue
        seen.add(identity)
        if stat.S_ISDIR(info.st_mode):
            with os.scandir(path) as entries:
                pending.extend(entry.path for entry in entries)
        elif stat.S_ISREG(info.st_mode):
            total += info.st_size
    return total


def keys(c, prefix):
    return [row[0] for row in c.execute(
        "SELECT key FROM state WHERE domain_id=? AND key GLOB ? ORDER BY key", (DOMAIN, prefix + "*"))]


def directory(store, c):
    catalog = store.catalog_data(c)
    aliases = catalog.get("aliases", {})
    stocks = {row["id"]: row for row in catalog["stocks"]}
    funds = dict(store.etf_catalog(c)[1])
    for sid, entry in legacy.members(c).items():
        funds.setdefault(sid, dict(entry, id=sid, code=sid[:6], market=sid[-2:], name=entry["name"]))
    stock_saved = {}
    for prefix in ("download:", "api-job:", "price-segment:", "api-prices:", "api-finance:", "api-f10-business:",
                   "api-business:", "api-total-shares:", "stock-peer:"):
        for key in keys(c, prefix):
            saved = key.removeprefix(prefix).split(":")[0]
            sid = aliases.get(saved, saved)
            stock_saved.setdefault(sid, set()).add(saved)
            if sid not in stocks and sid not in funds:
                record = store.read(c, "api-job:" + saved) or store.read(c, "download:" + saved) or {}
                stocks[sid] = record.get("stock") or {"id": sid, "name": sid}
    etf_saved = set(legacy.members(c))
    etf_saved.update(key.removeprefix("etf-job:") for key in keys(c, "etf-job:"))
    if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='etf_query_fact'").fetchone():
        etf_saved.update(row[0] for row in c.execute("SELECT DISTINCT fund FROM etf_query_fact"))
    for sid in etf_saved - funds.keys():
        funds[sid] = dict(id=sid, code=sid[:6], market=sid[-2:], name=sid)
    return stocks, funds, stock_saved, etf_saved


def material(observed=(), missing=(), issue=""):
    dates = sorted(set(observed))
    return dict(first=dates[0] if dates else None, last=dates[-1] if dates else None,
                gaps=sorted(set(missing)), issue=issue, count=len(dates))


def stock_materials(store, c, sid, saved_ids, moment):
    rows = set()
    periods = set()
    known_reports = set()
    stamps = []
    price_data = {}
    price_missing = set()
    issues = {}
    extra = False
    today = moment.date().isoformat()
    for saved in sorted(saved_ids, key=lambda value: (value == sid, value)):
        quote = store.read(c, "api-prices:" + saved) or {}
        data = quote.get("data", {})
        rows.update(r["date"] for r in data.get("rows", ()))
        if data:
            price_data = data
        if data.get("rows") and quote.get("acquired"):
            stamps.append(quote["acquired"])
        progress = store.read(c, "price-gap:" + saved) or {}
        if progress and progress.get("base") == quote.get("version"):
            rows.update(r["date"] for r in progress["data"]["rows"])
            price_missing.update(progress["missing"])
        for segment in saved_price_segments(c, saved):
            rows.update(r["date"] for r in segment["rows"])
            if segment.get("saved_at"):
                stamps.append(segment["saved_at"])
        job = store.read(c, "api-job:" + saved) or {}
        old = store.read(c, "download:" + saved) or {}
        links = store.read(c, "api-links:" + saved) or []
        editions = store.read(c, "api-finance:" + saved) or []
        editions, links = released_inputs(editions, links, moment)
        known_reports.update(r["period_end"] for r in links)
        if editions:
            periods.update(end for end, report in current_reports(editions, links, today).items() if report.facts)
            log = store.read(c, "api-finance-observations:" + saved) or {}
            stamps.extend(r["observed"] for versions in log.values() for r in versions if r.get("observed"))
        for kind, ref in old.get("receipts", {}).items():
            evidence = Documents(c).get(ref).get("evidence", {})
            if kind == "prices":
                rows.update(evidence.get("dates") or ())
            if kind == "finance":
                periods.update(evidence.get("finance_versions", {}))
            if kind not in ("prices", "finance"):
                extra = True
        for part in (job or old).get("materials", ()):
            kind = {"prices": "price", "finance": "finance"}.get(part["kind"])
            if kind and part.get("state") == "failed" and part.get("note"):
                issues[kind] = part["note"]
            if kind is None and part.get("state") == "ready" and part.get("object_id"):
                extra = True
        extra |= any(store.read(c, k + saved) for k in ("api-f10-business:", "api-business:"))
        extra |= bool(keys(c, "api-total-shares:" + saved + ":"))
    if rows:
        target = date.fromisoformat(latest_closed(sid[-2:], moment))
        first = min(date.fromisoformat(min(rows)), target)
        if price_data.get("listed_on"):
            first = max(date.fromisoformat(price_data["listed_on"]), min(first, price_start(target)))
        dates = exchange_sessions(sid[-2:], first, target) or ()
        suspended = {r["date"] for r in price_data.get("suspensions", ()) if r.get("evidence")}
        price_missing.update(set(dates) - suspended)
    result = {"price": material(rows, price_missing - rows, issues.get("price", "")),
              "finance": material(periods, known_reports - periods, issues.get("finance", ""))}
    return result, last_saved(stamps), extra


def last_saved(stamps):
    from datetime import datetime
    return max((datetime.fromisoformat(stamp).astimezone(SHANGHAI).isoformat() for stamp in stamps), default=None)


def etf_materials(store, c, sid, fund, moment, *, facts=None, projected=None):
    today = moment.date().isoformat()
    with (store.db.read() if c is None else nullcontext(c)) as connection:
        if facts is None:
            load = load_fact_rows(store, connection, sid, today)
        receipts = checkpoints(connection, sid)
        job = store.read(connection, "etf-job:" + sid) or {}
        saved_at = store.read(connection, "etf-saved:" + sid)
    if facts is None:
        facts = load()
    projected = projected if projected is not None else display_facts(facts, sid, today)
    parts = etf_coverage_materials(fund, moment, facts, projected, job, receipts)
    usable = any(r["kind"] != "share_review" or r["data"].get("status") != "failed" for r in facts)
    return parts, saved_at, usable


def etf_coverage_materials(fund, moment, facts, projected, job, receipts, *, nav_coverage=None):
    start, end = window(moment, None, job.get("start"))
    daily = {}
    portfolios = set()
    reports = set()
    established = fund.get("established")
    listed = fund.get("listed_on")
    for row in projected:
        values = row["data"]
        if row["kind"] == "daily":
            daily.setdefault(row["date"], {}).update(values)
        elif row["kind"] == "portfolio":
            portfolios.add(row["date"])
        elif row["kind"] == "notice" and values.get("type") == "定期报告":
            reports.add(row["date"])
        elif row["kind"] == "profile":
            established = values.get("established") or established
            listed = values.get("listed") or listed
    result = {}
    calendars = {}
    for kind, columns in ETF_FIELDS.items():
        observed = {on for on, fields in daily.items() if any(fields.get(k) is not None for k in columns)}
        complete = {on for on, fields in daily.items() if all(fields.get(k) is not None for k in columns)}
        inception = established if kind == "nav" else listed
        first = max(inception or start, start)
        if kind == "nav":
            reported = {d for (feed,_), (_,_,fields,_) in receipts.items()
                        if feed == "1833" or feed in MANAGER_SOURCES for d in fields.get("nav", ())}
            source = BY_COMPANY.get(fund.get("manager"))
            if source:
                for (feed, _), (_, _, _, pending) in receipts.items():
                    if feed == source.key:
                        reported.update(pending.get("history_incomplete:nav", ()))
            missing = {d for d in reported - complete if first <= d <= end}
            if first <= end and end not in complete:
                missing.add(end)
            issue = ""
            if missing or end not in complete:
                nav = nav_coverage[2] if nav_coverage and nav_coverage[:2] == (first, end) else next(
                    r for r in manager_coverage(fund, receipts, facts, first, end) if r.kind == "nav")
                issue = "管理人单位净值 · " + nav.description()
        else:
            if first not in calendars:
                calendars[first] = set(trading_dates(first, end))
            missing = calendars[first] - complete
            issue = ""
        result[kind] = material(observed, missing, issue)
    result["holdings"] = material(portfolios, reports - portfolios)
    attempts = (job.get("result") or {}).get("issues", ())
    fields = {"sz_price": "price", "kline": "price", "exchange_nav": "nav", "manager_nav": "nav",
              "reports": "holdings", "notices": "holdings", "portfolio": "holdings"}
    # 每个有缺口的栏目只列一条最近失败。已发布的记录继续决定覆盖与缓存状态。
    latest = {}
    for attempt in attempts:
        kind = fields.get(attempt["kind"], attempt["kind"])
        if kind in result and attempt["code"] in RETRY_CODES:
            if kind not in latest or attempt["last"] >= latest[kind]["last"]:
                latest[kind] = attempt
    for kind, attempt in latest.items():
        part = result[kind]
        if part["gaps"] or not part["count"]:
            part["issue"] = "；".join(filter(None, (part["issue"], "最近尝试 · " + issue_text(attempt))))
    return result


def inventory(store, c, moment, *, selected_sid=None):
    with (store.db.read() if c is None else nullcontext(c)) as connection:
        stocks, funds, stock_saved, etf_saved = directory(store, connection)
    assets = []
    for kind, directory_rows in (("stock", stocks), ("etf", funds)):
        for sid, row in directory_rows.items():
            if selected_sid and sid != selected_sid or kind == "stock" and sid in funds:
                continue
            name = (public_identity(row) if kind == "etf" else row).get("name") or sid
            asset = dict(id=sid, name=name, kind=kind, saved_at=None, cached=False, materials={})
            if sid in (stock_saved if kind == "stock" else etf_saved):
                try:
                    if kind == "etf":
                        materials, saved_at, extra = etf_materials(store, c, sid, row, moment)
                    else:
                        with (store.db.read() if c is None else nullcontext(c)) as connection:
                            materials, saved_at, extra = stock_materials(store, connection, sid, stock_saved[sid], moment)
                    cached = extra or any(value["count"] for value in materials.values())
                    asset.update(cached=cached, saved_at=saved_at, materials=materials)
                except (StockError, ValueError):
                    asset["materials"] = {"price": material(issue="本地覆盖暂无法核对")}
            assets.append(asset)
    return sorted(assets, key=lambda asset: (not asset["cached"], asset["id"]))
