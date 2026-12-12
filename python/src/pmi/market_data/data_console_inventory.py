"""数据控制台的本地目录与覆盖。没有资料的日期只由已有日历或披露证据确定。"""
from contextlib import nullcontext
from datetime import date
from itertools import batched
import os
import stat

from .etf_flow.model import FlowError
from .etf_query.history import PRICE_FIELDS, checkpoints, trading_dates
from .etf_query.manager import BY_COMPANY, SOURCES as MANAGER_SOURCES
from .etf_query.nav_coverage import coverage as manager_coverage
from .etf_query import legacy
from .etf_query.fact_selection import display_facts
from .etf_query.download import RETRY_CODES, issue_text, load_fact_rows, window
from .etf_query.identity import public_identity
from .stock_lookup.finance_results import financial_gaps, missing_fields, published_finance, released_inputs
from .stock_lookup.peer_quotes import latest_closed
from .stock_lookup.price_update import PRICE_BASES, price_segment_prefix, quote_basis
from .stock_lookup.repository import DOMAIN
from .stock_lookup.exchange_capital import issued_figure
from .storage.originals import Originals
from .storage.database import StorageError
from .stock_lookup.sources import SHANGHAI, StockError, exchange_sessions, price_start
from .storage.documents import Documents

INTEGRITY_PENDING = "ETF 本地资料完整性校验失败，请先核对原件和版本记录"
CALENDAR_PENDING = "已有本地资料，交易日历待核"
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
    segments, capital = set(), set()
    for prefix in ("download:", "api-job:", "price-segment:", "api-prices:", "api-finance:", "api-f10-business:",
                   "api-business:", "api-total-shares:", "stock-peer:"):
        for key in keys(c, prefix):
            saved = key.removeprefix(prefix).split(":")[0]
            sid = aliases.get(saved, saved)
            if prefix == "price-segment:":
                segments.add(saved)
            elif prefix == "api-total-shares:":
                capital.add(saved)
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
    return stocks, funds, stock_saved, etf_saved, segments, capital


class InventoryInputs:
    """在同一读点固定可变指针、月回执与旧观察池。只分批重读不可变文档和追加事实。"""

    def __init__(self, store, c, selected_sid=None):
        self.db = store.db
        self.selected_sid = selected_sid
        (self.stocks, self.funds, self.stock_saved, self.etf_saved,
         self.segments, self.capital) = directory(store, c)
        self.refs = dict(c.execute("SELECT key,revision FROM state WHERE domain_id=?", (DOMAIN,)))
        self.through = 0
        if c.execute("SELECT 1 FROM sqlite_master WHERE name='etf_query_fact'").fetchone():
            self.through = c.execute("SELECT coalesce(max(ordinal),0) FROM etf_query_fact").fetchone()[0]
        self.fund_inputs = {sid: (legacy.facts(c, sid), checkpoints(c, sid))
                            for sid in self.etf_saved if not selected_sid or sid == selected_sid}

    def documents(self, refs):
        """只解码本批固定的内容标识，返回时释放本次短读。"""
        if not refs:
            return {}
        with self.db.read(purpose="console_documents") as c:
            return Documents(c).get_many(refs)

    def read(self, c, key):
        """与财务发布和额度读取共用接口，仅使用本次盘点的指针。"""
        ref = self.refs.get(key)
        return self.documents([ref])[ref] if ref else None

    def stock_batches(self, sids):
        """限制每次解码的资料量，避免在遍历全市场的过程中一直持有读锁。"""
        prefixes = ("api-prices:", "price-gap:", "api-job:", "download:", "api-links:",
                    "api-finance:", "api-f10-business:", "api-business:")
        for group in batched(sids, 4):
            keys = [prefix + name for sid in group for name in self.stock_saved.get(sid, ()) for prefix in prefixes]
            refs = {key: self.refs[key] for key in keys if key in self.refs}
            values = self.documents(list(refs.values()))
            for sid in group:
                yield sid, {name: {prefix: values[refs[prefix + name]] for prefix in prefixes if prefix + name in refs}
                            for name in self.stock_saved.get(sid, ())}

    def price_segments(self, sid):
        if sid not in self.segments:
            return ()
        prefix = price_segment_prefix(sid)
        return self.documents([ref for key, ref in self.refs.items() if key.startswith(prefix)]).values()

    def fund_materials(self, sid, fund, moment):
        old, receipts = self.fund_inputs[sid]
        with self.db.read(purpose="console_fund") as c:
            load = load_fact_rows(self, c, sid, moment.date().isoformat(), legacy_rows=old, through=self.through)
        return _fund_coverage(fund, moment, load(), receipts, self.read(None, "etf-job:" + sid) or {},
                              self.read(None, "etf-saved:" + sid))


def material(observed=(), missing=(), issue=""):
    dates = sorted(set(observed))
    return dict(first=dates[0] if dates else None, last=dates[-1] if dates else None,
                gaps=sorted(set(missing)), issue=issue, count=len(dates))


def stock_materials(store: InventoryInputs, sid, moment, materials):
    rows = set()
    periods = set()
    known_reports = set()
    stamps = []
    price_data = {}
    price_missing = set()
    issues = {}
    extra = False
    today = moment.date().isoformat()
    for saved in sorted(materials, key=lambda value: (value == sid, value)):
        entry = materials[saved]
        quote = entry.get("api-prices:") or {}
        data = quote.get("data", {})
        if not data.get("stock_id") or quote_basis(quote) == PRICE_BASES[sid[-2:]]:
            rows.update(r["date"] for r in data.get("rows", ()))
        elif data.get("rows"):
            extra = True
            issues["price"] = "保留旧来源行情，现行口径待补"
        if data:
            price_data = data
        if data.get("rows") and quote.get("acquired"):
            stamps.append(quote["acquired"])
        progress = entry.get("price-gap:") or {}
        if progress and progress.get("base") == quote.get("version"):
            rows.update(r["date"] for r in progress["data"]["rows"])
            price_missing.update(progress["missing"])
        for segment in store.price_segments(saved):
            rows.update(r["date"] for r in segment["rows"])
            if segment.get("saved_at"):
                stamps.append(segment["saved_at"])
        job = entry.get("api-job:") or {}
        old = entry.get("download:") or {}
        links = entry.get("api-links:") or []
        editions = entry.get("api-finance:") or []
        editions, links = released_inputs(editions, links, moment)
        known_reports.update(r["period_end"] for r in links)
        if editions or links:
            reports, result, cutoff = published_finance(store, None, saved, editions, links, fallback=today)
            periods.update(end for end, report in reports.items() if report.facts)
            gaps = financial_gaps(reports, cutoff, price_data.get("listed_on"))
            known_reports.update(gaps)
            if result:
                first = f"{date.fromisoformat(cutoff).year-5}-01-01"
                absent = missing_fields([r for r in result["history"] if r["period"] >= first],
                                        {p: r.data.get("inapplicable", {}) for p, r in reports.items()})
                if absent:
                    issues["finance"] = f"{len(gaps)} 个报告期缺数据，{absent} 项累计或单季字段待补"
            elif reports:
                issues["finance"] = "旧版财务字段覆盖待核"
            if any(not r.facts for r in reports.values()):
                issues["finance"] = "；".join(filter(None, (issues.get("finance"), "已披露或更正的版本待核")))
            log = store.read(None, "api-finance-observations:" + saved) or {}
            stamps.extend(r["observed"] for versions in log.values() for r in versions if r.get("observed"))
        for kind, ref in old.get("receipts", {}).items():
            evidence = store.documents([ref])[ref].get("evidence", {})
            if kind == "prices":
                rows.update(evidence.get("dates") or ())
            if kind == "finance":
                periods.update(evidence.get("finance_versions", {}))
            if kind not in ("prices", "finance"):
                extra = True
        for part in (job or old).get("materials", ()):
            target = job.get("price_day")
            if (part["kind"] == "capital" and target and part.get("state") == "failed"
                    and part.get("source") in ("所属交易所总股数", "所属交易所 A 股总股本")):
                capital = store.read(None, f"api-total-shares:{saved}:{target}")
                if issued_figure(capital, saved, target, read_original=Originals(store.db).get).value is None:
                    issues["price"] = f'{target} 总股本待补 · {part.get("note") or "缺同日依据"}'
            kind = {"prices": "price", "finance": "finance"}.get(part["kind"])
            if kind and (kind != "finance" or not editions) and part.get("state") == "failed" and part.get("note"):
                issues[kind] = "；".join(filter(None, (issues.get(kind), part["note"])))
            if kind is None and part.get("state") == "ready" and part.get("object_id"):
                extra = True
        extra |= bool(entry.get("api-f10-business:") or entry.get("api-business:") or saved in store.capital)
    if rows:
        try:
            target = date.fromisoformat(latest_closed(sid[-2:], moment))
        except StockError:
            target = None
    if rows and target:
        first = price_start(target) if price_data.get("stock_id") else min(date.fromisoformat(min(rows)), target)
        if price_data.get("listed_on") and price_data.get("listing_evidence"):
            first = max(date.fromisoformat(price_data["listed_on"]), min(first, price_start(target)))
        dates = exchange_sessions(sid[-2:], first, target)
        if dates is None:
            issues["price"] = CALENDAR_PENDING
            dates = ()
        suspended = {r["date"] for r in price_data.get("suspensions", ()) if r.get("evidence")}
        price_missing.update(set(dates) - suspended)
    elif rows:
        issues["price"] = CALENDAR_PENDING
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
    return _fund_coverage(fund, moment, facts, receipts, job, saved_at, projected)


def _fund_coverage(fund, moment, facts, receipts, job, saved_at, projected=None):
    if projected is None:
        projected = display_facts(facts, fund["id"], moment.date().isoformat())
    parts = etf_coverage_materials(fund, moment, facts, projected, job, receipts)
    usable = any(r["kind"] != "share_review" or r["data"].get("status") != "failed" for r in facts)
    return parts, saved_at, usable


def etf_coverage_materials(fund, moment, facts, projected, job, receipts, *, nav_coverage=None):
    try:
        start, end = window(moment, None, job.get("start"))
    except FlowError as error:
        if error.code != "etf_calendar_uncovered":
            raise
        start = end = None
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
        if not end:
            result[kind] = material(observed, issue=CALENDAR_PENDING)
            continue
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


def inventory(store: InventoryInputs, moment):
    """按本次盘点固定的版本计算，避免慢计算跨越其他请求的提交。"""
    stocks, funds, selected_sid = store.stocks, store.funds, store.selected_sid
    ids = (sid for sid in stocks if sid not in funds and (not selected_sid or sid == selected_sid))
    fund_ids = ((sid, None) for sid in funds if not selected_sid or sid == selected_sid)
    assets = []
    for kind, directory_rows, batches in (("stock", stocks, store.stock_batches(ids)),
                                           ("etf", funds, fund_ids)):
        for sid, batch in batches:
            row = directory_rows[sid]
            name = (public_identity(row) if kind == "etf" else row).get("name") or sid
            asset = dict(id=sid, name=name, kind=kind, saved_at=None, cached=False, materials={})
            if sid in (store.stock_saved if kind == "stock" else store.etf_saved):
                try:
                    if kind == "etf":
                        materials, saved_at, extra = store.fund_materials(sid, row, moment)
                    else:
                        materials, saved_at, extra = stock_materials(store, sid, moment, batch)
                    cached = extra or any(value["count"] for value in materials.values())
                    asset.update(cached=cached, saved_at=saved_at, materials=materials)
                except StorageError as error:
                    if kind != "etf" or not str(error).startswith("storage_etf_query_"):
                        raise
                    asset.update(cached=True, materials={key: material(issue=INTEGRITY_PENDING) for key in ETF_KINDS})
                except (StockError, ValueError):
                    asset["materials"] = {"price": material(issue="本地覆盖暂无法核对")}
            assets.append(asset)
    return sorted(assets, key=lambda asset: (not asset["cached"], asset["id"]))
