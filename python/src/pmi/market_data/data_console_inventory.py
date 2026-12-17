"""数据控制台的本地目录与覆盖。没有资料的日期只由已有日历或披露证据确定。"""
from pmi.market_data.history_config import history_years
from collections import Counter
from contextlib import nullcontext
from datetime import date, datetime
from itertools import islice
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
from .stock_lookup.price_update import (PRICE_BASES, price_calendar_evidence, price_segment_prefix,
                                        quote_basis, segment_history)
from .stock_lookup.repository import DOMAIN
from .stock_lookup.exchange_capital import capital_acquired, checked_capital, issued_figure
from .storage.originals import Originals
from .storage.database import StorageError, digest
from .stock_lookup.sources import SHANGHAI, StockError, exchange_sessions, price_start
from .storage.documents import Documents

INTEGRITY_PENDING = "ETF 本地资料完整性校验失败，请先核对原件和版本记录"
CALENDAR_PENDING = "已有本地资料，交易日历待核"
ETF_UNAVAILABLE = "已不在当前挂牌目录，保留本地资料，跳过更新"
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


def directory(store, c, refs):
    """用与后续盘点相同的一组指针定位已缓存标的、当前口径分段和最近股本。"""
    catalog = store.catalog_data(c)
    aliases = catalog.get("aliases", {})
    stocks = {row["id"]: row for row in catalog["stocks"]}
    listed = store.etf_catalog(c)[1]
    funds = dict(listed)
    members = legacy.members(c)
    for sid, entry in members.items():
        funds.setdefault(sid, dict(entry, id=sid, code=sid[:6], market=sid[-2:], name=entry["name"]))
    etf_saved = set(members)
    stock_saved, segments, capital = {}, {}, {}
    stock_keys = {"download", "api-job", "price-segment", "api-prices", "api-finance", "api-f10-business",
                  "api-business", "api-total-shares", "stock-peer"}
    for key, revision in refs.items():
        prefix, _, tail = key.partition(":")
        if prefix == "etf-job":
            etf_saved.add(tail)
        if prefix not in stock_keys:
            continue
        saved = tail.partition(":")[0]
        sid = aliases.get(saved, saved)
        if prefix == "price-segment" and key.startswith(price_segment_prefix(saved)):
            segments.setdefault(saved, []).append((key, revision))
        elif prefix == "api-total-shares":
            capital[saved] = max(capital.get(saved, ""), key.rsplit(":", 1)[-1])
        stock_saved.setdefault(sid, set()).add(saved)
        if sid not in stocks and sid not in funds:
            record = store.read(c, "api-job:" + saved) or store.read(c, "download:" + saved) or {}
            stocks[sid] = record.get("stock") or {"id": sid, "name": sid}
    if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='etf_query_fact'").fetchone():
        etf_saved.update(row[0] for row in c.execute("SELECT DISTINCT fund FROM etf_query_fact"))
    for sid in etf_saved - funds.keys():
        funds[sid] = dict(id=sid, code=sid[:6], market=sid[-2:], name=sid)
    return stocks, funds, stock_saved, etf_saved, etf_saved - listed.keys(), segments, capital


def _segment_coverage(c, refs: list[str]) -> dict:
    """取首段的日历凭据、实际交易日和分段保存时间。不能用区间两端推断中间已经齐备。"""
    days, stamps = set(), set()
    pending = iter(dict.fromkeys(refs))
    while group := tuple(islice(pending, 400)):
        marks = ",".join("?" for _ in group)
        expected, seen = {}, Counter()
        sql = f"""SELECT d.id,entries.atom,stamp.atom,day.atom
                  FROM document d
                  JOIN node_edge rows ON rows.parent=d.root AND rows.name='rows'
                  JOIN node entries ON entries.id=rows.child AND entries.kind='list'
                  LEFT JOIN node_edge at ON at.parent=d.root AND at.name='saved_at'
                  LEFT JOIN node stamp ON stamp.id=at.child
                  JOIN node_edge chunk ON chunk.parent=entries.id
                  JOIN node_edge item ON item.parent=chunk.child
                  JOIN node_edge dt ON dt.parent=item.child AND dt.name='date'
                  JOIN node day ON day.id=dt.child AND day.kind='str'
                  WHERE d.id IN ({marks})"""
        part_days, part_stamps = set(), set()
        for ref, count, stamp, on in c.execute(sql, group):
            expected[ref] = int(count)
            seen[ref] += 1
            part_days.add(on)
            if stamp:
                part_stamps.add(stamp)
        if expected.keys() == set(group) and expected == seen:
            days.update(part_days)
            stamps.update(part_stamps)
        else:
            # 旧结构或行数不符时，只采用原解码器的完整结果。
            for segment in Documents(c).get_many(list(group)).values():
                days.update(r["date"] for r in segment["rows"])
                if segment.get("saved_at"):
                    stamps.add(segment["saved_at"])
    return dict(days=sorted(days), stamps=sorted(stamps), origin=segment_history(c, refs[0]))


def _finance_stamps(c, ref: str) -> set[str]:
    sql = """SELECT series.name, versions.atom, stamp.atom
             FROM document d
             JOIN node_edge series ON series.parent=d.root
             LEFT JOIN node versions ON versions.id=series.child AND versions.kind='list'
             LEFT JOIN node_edge chunk ON chunk.parent=versions.id
             LEFT JOIN node_edge item ON item.parent=chunk.child
             LEFT JOIN node_edge at ON at.parent=item.child AND at.name='observed'
             LEFT JOIN node stamp ON stamp.id=at.child AND stamp.kind='str'
             WHERE d.id=?"""
    stamps, expected, seen = set(), {}, Counter()
    for key, count, stamp in c.execute(sql, (ref,)):
        if count is None or not stamp:
            break
        expected[key] = int(count)
        seen[key] += 1
        stamps.add(stamp)
    else:
        if expected and expected == seen:
            return stamps
    # 空列表、旧记录缺字段或数量不符，沿用完整解码的检查。
    log = Documents(c).get(ref) or {}
    return {r["observed"] for versions in log.values() for r in versions if r.get("observed")}


class InventoryInputs:
    """在同一读点固定可变指针、月回执与旧观察池。只分批重读不可变文档和追加事实。"""

    def __init__(self, store, c, selected_sid=None, *, first_batch=False):
        self.db = store.db
        self._coverage = store.coverage
        self._documents = store.documents
        self.selected_sid = selected_sid
        self.disclosure_times: set[datetime] = set()
        self.refs = dict(c.execute("SELECT key,revision FROM state WHERE domain_id=?", (DOMAIN,)))
        (self.stocks, self.funds, self.stock_saved, self.etf_saved, self.unlisted_funds,
         self.segments, self.capital) = directory(store, c, self.refs)
        # 首屏只解码最靠前的候选资料。清单次序与全部核对完成后的排序一致。
        if first_batch:
            selected = sorted((self.stock_saved.keys() - self.funds.keys()) | self.etf_saved)[:4]
            self.stocks = {sid: self.stocks[sid] for sid in selected if sid not in self.funds}
            self.funds = {sid: self.funds[sid] for sid in selected if sid in self.funds}
            self.etf_saved.intersection_update(self.funds)
        self.through = 0
        if c.execute("SELECT 1 FROM sqlite_master WHERE name='etf_query_fact'").fetchone():
            self.through = c.execute("SELECT coalesce(max(ordinal),0) FROM etf_query_fact").fetchone()[0]
        # 旧池可证明本地留有该基金资料，不能证明单只表已经补齐。
        self.fund_inputs = {sid: (legacy.known(c, sid), checkpoints(c, sid))
                            for sid in self.etf_saved if not selected_sid or sid == selected_sid}

    def documents(self, refs):
        """只解码本批固定的内容标识，返回时释放本次短读。"""
        if not refs:
            return {}
        def load():
            with self.db.read(purpose="console_documents") as c:
                return Documents(c).get_many(refs)
        return self._documents.get(tuple(refs), load)

    def read(self, c, key):
        """与财务发布和额度读取共用接口，仅使用本次盘点的指针。"""
        ref = self.refs.get(key)
        return self.documents([ref])[ref] if ref else None

    def stock_batches(self, sids):
        """限制每次解码的资料量，避免在遍历全市场的过程中一直持有读锁。"""
        prefixes = ("api-prices:", "price-gap:", "api-job:", "download:", "api-links:",
                    "api-finance:", "api-f10-business:", "api-business:")
        pending = iter(sids)
        while group := tuple(islice(pending, 4)):
            # 把最新股本的凭据和本批其他文档一起读取，避免按股票追加查询。
            refs = {}
            for sid in group:
                for name in sorted(self.stock_saved.get(sid, ())):
                    for prefix in prefixes:
                        key = prefix + name
                        if key in self.refs:
                            refs[name, prefix] = self.refs[key]
                    if name in self.capital:
                        refs[name, "capital"] = self.refs[f"api-total-shares:{name}:{self.capital[name]}"]
            values = self.documents(list(refs.values()))
            for sid in group:
                yield sid, {name: {kind: values[ref] for (owner, kind), ref in refs.items() if owner == name}
                            for name in self.stock_saved.get(sid, ())}

    def finance_stamps(self, sid: str) -> set[str]:
        """逐版盘点入库时刻，不为时间戳反序列化每一版的财务明细。"""
        ref = self.refs.get("api-finance-observations:" + sid)
        if not ref:
            return set()

        def load():
            with self.db.read(purpose="console_documents") as c:
                return {"stamps": sorted(_finance_stamps(c, ref))}

        return set(self._documents.get(("finance-stamps", ref), load)["stamps"])

    def price_segments(self, sid):
        segments = self.segments.get(sid)
        if not segments:
            return {"days": (), "stamps": (), "origin": None}
        refs = [revision for _, revision in sorted(segments)]

        def load():
            with self.db.read(purpose="console_documents") as c:
                return _segment_coverage(c, refs)
        return self._documents.get(("segment-coverage", tuple(refs)), load)

    def fund_materials(self, sid, fund, moment):
        known, receipts = self.fund_inputs[sid]
        with self.db.read(purpose="console_fund") as c:
            load = load_fact_rows(self, c, sid, moment.date().isoformat(), through=self.through)
        job = self.read(None, "etf-job:" + sid) or {}
        saved = self.read(None, "etf-saved:" + sid)

        def calculate():
            materials, stamp, usable = _fund_coverage(fund, moment, load(), receipts, job, saved)
            return materials, stamp, usable or known

        if len(load.rows) < 500:
            return calculate()
        # 按证据和交易日边界复用，旧行更正、回执补齐和新订单都会使缓存失效。
        key = (sid, history_years(), moment.date(), moment.hour >= 15, load.version(),
               digest([fund, sorted(receipts.items()), job, saved, known]))
        return self._coverage.get(key, calculate)


def material(observed=(), missing=(), issue=""):
    dates = sorted(set(observed))
    return dict(first=dates[0] if dates else None, last=dates[-1] if dates else None,
                gaps=sorted(set(missing)), issue=issue, count=len(dates))


def stock_materials(store: InventoryInputs, sid, moment, materials):
    """按实存日值盘点股票。只有旧清单时保留其日期，不能用旧回执替现行行情补缺。"""
    rows = set()
    legacy_rows = set()
    legacy_missing = set()
    periods = set()
    known_reports = set()
    stamps = []
    price_data = {}
    structured_prices = False
    listed, suspended = None, set()
    issues = {}
    extra = False
    today = moment.date().isoformat()
    for saved in sorted(materials, key=lambda value: (value == sid, value)):
        entry = materials[saved]
        quote = entry.get("api-prices:") or {}
        data = quote.get("data", {})
        basis = quote_basis(quote)
        structured_prices |= bool(data.get("stock_id") or basis)
        if not data.get("stock_id") and not basis:
            legacy_rows.update(r["date"] for r in data.get("rows", ()))
        elif basis == PRICE_BASES[sid[-2:]]:
            rows.update(r["date"] for r in data.get("rows", ()))
        elif data.get("rows"):
            extra = True
            issues["price"] = "保留旧来源行情，现行口径待补"
        if data:
            price_data = data
        if data.get("rows") and quote.get("acquired"):
            stamps.append(quote["acquired"])
        latest_capital = entry.get("capital")
        if latest_capital and checked_capital(latest_capital, saved, store.capital[saved]):
            stamp = capital_acquired(latest_capital)
            if stamp:
                stamps.append(stamp)
        segments = store.price_segments(saved)
        structured_prices |= segments["origin"] is not None
        progress = entry.get("price-gap:") or {}
        if progress and progress.get("base") == quote.get("version"):
            pending = progress["data"]
            if data.keys() == pending.keys() == {"rows"} and not quote.get("source") and not progress.get("source"):
                # 只有发布和补缺都只存日值的旧清单，才沿用原盘点方式。
                legacy_rows.update(r["date"] for r in pending["rows"])
                legacy_missing.update(progress["missing"])
            elif pending.get("rows"):
                # 未完成摘要只表明有缓存，实际日期由同口径的发布行情和分段提供。
                structured_prices = True
                extra = True
        first_listed, excluded = price_calendar_evidence(saved, quote, progress, segments["origin"])
        listed = first_listed or listed
        suspended.update(excluded)
        rows.update(segments["days"])
        stamps.extend(segments["stamps"])
        job = entry.get("api-job:") or {}
        old = entry.get("download:") or {}
        links = entry.get("api-links:") or []
        editions = entry.get("api-finance:") or []
        # 已入库的同日公告也可能在稍后的时刻才可见，到点即重新盘点。
        for link in links:
            if link["published_at"] == today and link.get("published_time"):
                try:
                    at = datetime.fromisoformat(link["published_time"])
                except (ValueError, TypeError):
                    continue
                if at.tzinfo is not None:
                    store.disclosure_times.add(at)
        editions, links = released_inputs(editions, links, moment)
        known_reports.update(r["period_end"] for r in links)
        if editions or links:
            reports, result, cutoff = published_finance(store, None, saved, editions, links, fallback=today)
            periods.update(end for end, report in reports.items() if report.facts)
            gaps = financial_gaps(reports, cutoff, price_data.get("listed_on"))
            known_reports.update(gaps)
            if result:
                first = f"{date.fromisoformat(cutoff).year - history_years()}-01-01"
                absent = missing_fields([r for r in result["history"] if r["period"] >= first],
                                        {p: r.data.get("inapplicable", {}) for p, r in reports.items()})
                if absent:
                    issues["finance"] = f"{len(gaps)} 个报告期缺数据，{absent} 项累计或单季字段待补"
            elif reports:
                issues["finance"] = "旧版财务字段覆盖待核"
            if any(not r.facts for r in reports.values()):
                issues["finance"] = "；".join(filter(None, (issues.get("finance"), "已披露或更正的版本待核")))
            stamps.extend(store.finance_stamps(saved))
        for kind, ref in old.get("receipts", {}).items():
            evidence = store.documents([ref])[ref].get("evidence", {})
            if kind == "prices":
                legacy_rows.update(evidence.get("dates") or ())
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
                    note = f'{target} 总股本待补 · {part.get("note") or "缺同日依据"}'
                    issues["price"] = "；".join(filter(None, (issues.get("price"), note)))
            kind = {"prices": "price", "finance": "finance"}.get(part["kind"])
            if kind and (kind != "finance" or not editions) and part.get("state") == "failed" and part.get("note"):
                # 单股旧单可能先失败，控制台随后已发布同口径新行情。缺日仍由下方交易日历逐条核对。
                repaired = (kind == "price" and target and quote.get("calendar_checked")
                            and quote.get("through", "") >= target and data.get("rows")
                            and quote_basis(quote) == PRICE_BASES[sid[-2:]]
                            and not (progress and progress.get("base") == quote.get("version")))
                if not repaired:
                    issues[kind] = "；".join(filter(None, (issues.get(kind), part["note"])))
            if kind is None and part.get("state") == "ready" and part.get("object_id"):
                extra = True
        extra |= bool(entry.get("api-f10-business:") or entry.get("api-business:") or saved in store.capital)
    if not structured_prices:
        rows.update(legacy_rows)
    price_missing = set() if structured_prices else legacy_missing
    has_prices = bool(rows) or structured_prices
    if has_prices:
        try:
            target = date.fromisoformat(latest_closed(sid[-2:], moment))
        except StockError:
            target = None
    if has_prices and target:
        first = price_start(target)
        if listed:
            first = max(first, date.fromisoformat(listed))
        elif not structured_prices:
            # 旧格式只有日值，盘点沿用实际覆盖。现行分段不能以首条行情代替上市凭据。
            first = max(first, min(date.fromisoformat(min(rows)), target))
        # 保留旧记录的实际覆盖。缩短年限后不再把历史任务的范围外缺日列入新单。
        price_missing = {on for on in price_missing if str(first) <= on <= str(target) and on not in suspended}
        dates = exchange_sessions(sid[-2:], first, target)
        if dates is None:
            issues["price"] = CALENDAR_PENDING
            dates = ()
        price_missing.update(set(dates) - suspended)
    elif has_prices:
        issues["price"] = CALENDAR_PENDING
    result = {"price": material(rows, price_missing - rows, issues.get("price", "")),
              "finance": material(periods, known_reports - periods, issues.get("finance", ""))}
    return result, last_saved(stamps), extra


def last_saved(stamps):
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
        start, end = window(moment, None)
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
        first = max(start, established or start)
        if kind != "nav":
            first = max(first, listed or first)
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
    if end:
        reports = {d for d in reports if max(start, established or start) <= d <= end}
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


def inventory(store: InventoryInputs, moment, *, stop=None):
    """按本次盘点固定的版本计算，避免慢计算跨越其他请求的提交。"""
    stocks, funds, selected_sid = store.stocks, store.funds, store.selected_sid
    # 将有资料的股票连续分组，同一批的完整文档也供首次打开清单复用。
    ids = (sid for sid in sorted(stocks, key=lambda sid: (sid not in store.stock_saved, sid))
           if sid not in funds and (not selected_sid or sid == selected_sid))
    fund_ids = ((sid, None) for sid in funds if not selected_sid or sid == selected_sid)
    assets = []
    for kind, directory_rows, batches in (("stock", stocks, store.stock_batches(ids)),
                                           ("etf", funds, fund_ids)):
        for sid, batch in batches:
            if stop is not None and stop.is_set():
                return []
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
                if sid in store.unlisted_funds:
                    for part in asset["materials"].values():
                        part["issue"] = "；".join(filter(None, (ETF_UNAVAILABLE, part["issue"])))
            assets.append(asset)
    return sorted(assets, key=lambda asset: (not asset["cached"], asset["id"]))
