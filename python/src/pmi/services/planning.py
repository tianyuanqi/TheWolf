"""只在本地规划更新。统一窗口、交易日和已确认请求范围，计划不含凭据或网络操作。"""

import json
from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import date
from sqlite3 import Connection

from pmi.sources import Request, disclosures, exchange, f10, mairui
from pmi.sources.fields import symbol
from pmi.sources.manager_tables import SOURCES

from . import catalog, etf
from .common import BJ_OPEN, DAY, days, due_quarters, gaps, latest, quarters


@dataclass(frozen=True)
class Work:
    kind: str
    target: str
    first: date
    last: date
    finance: bool = False
    business: bool = False
    peers: bool = False
    batch: bool = False
    daily: bool = False
    nav: bool = True


def _history(db: Connection, work: Work) -> list[Request]:
    """指数按连续缺段请求，三市日报逐市逐日核对。"""
    first, last = work.first, work.last
    requests = []
    for sid, base in mairui.INDICES.items():
        code, market = symbol(sid)
        saved = {date.fromisoformat(r[0]) for r in db.execute(
            "SELECT DISTINCT as_of_date FROM index_daily_price WHERE market=? AND code=? AND close IS NOT NULL",
            (market, code))}
        for a, b in gaps(days(max(first, base or first), last), saved):
            requests.append(mairui.index_history(sid, a, b))
    saved = {(r[0], date.fromisoformat(r[1])) for r in db.execute("SELECT market,as_of_date FROM market_turnover")}
    for on in reversed(days(first, last)):
        for market in ("SH", "SZ", "BJ"):
            if (market != "BJ" or on >= BJ_OPEN) and (market, on) not in saved:
                requests.append(exchange.turnover(market, on))
    return requests


def _successful(db: Connection, sid: str, source: str) -> list[dict]:
    return [json.loads(row[0]) for row in db.execute("""SELECT scope FROM jobs
            WHERE target=? AND kind=? AND status IN ('succeeded','no_change') AND json_valid(scope)""",
            (sid, source))]


def notice_requests(db: Connection, work: Work) -> list[Request]:
    """已验过的披露日期不重发。分页中断只续缺页，包括空回执的覆盖区间。"""
    sid = work.target
    fund = work.kind == "reports"
    category = "etf" if fund else "stock"
    history = _successful(db, sid, sid[-2:].lower() + ".notices")
    loaded = defaultdict(set)
    totals, pages, splits = {}, {}, {}
    children = set()
    for p in history:
        if p["kind"] != category:
            continue
        span = a, b = date.fromisoformat(p["start"]), date.fromisoformat(p["end"])
        if "split_total" in p:
            middle = a + (b - a) // 2
            splits[span] = (a, middle), (middle + DAY, b)
            children.update(splits[span])
            totals[span] = p["split_total"]
            continue
        # 旧版每页 100 条。已核实的页不再取，末页缺失时先取前半页核对总数。
        legacy = sid.endswith(".SZ") and "page_size" not in p
        page = p["page"]
        if legacy:
            loaded[span].update((2 * page - 1, 2 * page))
        else:
            loaded[span].add(page)
        if page == 1:
            count = p.get("pages", 1)
            pages[span] = 2 * count - 1 if legacy else count
        if "notice_total" in p:
            totals[span] = p["notice_total"]

    requests = []

    def schedule(span, depth=0, parent=None, sibling=None):
        a, b = span
        if a > work.last or b < work.first:
            return
        if span in splits:
            left, right = splits[span]
            schedule(left, depth + 1, totals[span], right)
            schedule(right, depth + 1, totals[span], left)
            return
        expected = totals.get(span)
        if sibling in totals:
            expected = parent - totals[sibling]
        count = pages.get(span, 1)
        if span in totals:
            count = (totals[span] + disclosures.SZ_PAGE_SIZE - 1) // disclosures.SZ_PAGE_SIZE
        for page in range(1, count + 1):
            if page not in loaded[span]:
                requests.append(disclosures.notices(sid, a, b, etf=fund, page=page, depth=depth,
                                                    expected_total=expected, parent_total=parent))

    start = work.first
    for a, b in sorted((pages.keys() | splits.keys()) - children):
        if a > work.last or b < work.first:
            continue
        if start < a:
            schedule((start, a - DAY))
        schedule((a, b))
        start = max(start, b + DAY)
    if start <= work.last:
        schedule((start, work.last))
    return requests


def _expected(work: Work, saved: set[date]) -> tuple[date, ...]:
    """控制台日常模式只接最近一段，历史模式才扫全窗口。"""
    dates = days(work.first, work.last)
    if not work.daily or not dates:
        return dates
    previous = max((d for d in saved if d <= work.last), default=None)
    if previous is None:
        return dates[-1:]
    return tuple(d for d in dates if d > previous)


def _stock(db: Connection, work: Work, infer: bool) -> list[Request]:
    sid = work.target
    code, market = symbol(sid)
    saved = {date.fromisoformat(r[0]) for r in db.execute("""SELECT DISTINCT as_of_date FROM stock_daily_price
             WHERE market=? AND code=? AND (sf=1 OR close IS NOT NULL)""", (market, code))}
    requests = [replace(mairui.stock_history(sid, a, b), expected_dates=days(a, b),
                        infer_start=infer and not saved)
                for a, b in gaps(_expected(work, saved), saved)]
    if (not work.batch or work.finance) and not any(p["end"] >= work.last.isoformat()
                                   for p in _successful(db, sid, "mairui.hsstock.financial.capital")):
        requests.append(replace(mairui.capital(sid, work.first, work.last), infer_start=infer and not saved))
    periods = quarters(work.first, work.last)
    if work.finance:
        due = due_quarters(work.first, work.last)
        tables = defaultdict(set)
        for row in db.execute("""SELECT DISTINCT kind,as_of_date FROM stock_finance_fact
                                 WHERE market=? AND code=?""", (market, code)):
            tables[row[0]].add(date.fromisoformat(row[1]))
        for table in mairui.FINANCE:
            expected = due[-1:] if work.daily else due
            for a, b in gaps(expected, tables[table]):
                # 首次整表可一并接收已提前发布的报告。未到期的空白不单独触发请求。
                if not work.daily and not tables[table]:
                    b = periods[-1]
                requests.append(mairui.finance(sid, table, a, b))
        if not any(p.get("end", "") >= work.last.isoformat() for p in _successful(db, sid, "mairui.hscp.jnfh")):
            requests.append(replace(mairui.dividends(sid), params={"end": work.last.isoformat()}))
        requests.extend(notice_requests(db, work))
    if work.business:
        covered = _dimensions(db, sid)
        for on in periods:
            if on.month in (6, 12) and not covered[on] and not any(
                    p["period"] == on.isoformat() for p in _successful(db, sid, "ths.business")):
                requests.append(f10.business(sid, on))
    if work.peers and not _industry(db, work):
        requests.append(f10.industry(sid))
    return requests


def _industry(db: Connection, work: Work):
    code, market = symbol(work.target)
    return db.execute("""SELECT item,as_of_date FROM stock_supplement WHERE market=? AND code=?
        AND kind='industry_members' AND as_of_date>=? ORDER BY fetched_at DESC LIMIT 1""",
                      (market, code, work.last.isoformat())).fetchone()


def _dimensions(db: Connection, sid: str) -> dict[date, set[str]]:
    code, market = symbol(sid)
    covered = defaultdict(set)
    for kind, stamp in db.execute("""SELECT DISTINCT kind,as_of_date FROM stock_supplement
            WHERE market=? AND code=? AND kind IN ('product','industry','region')""", (market, code)):
        covered[date.fromisoformat(stamp)].add(kind)
    return covered


def fund_days(db: Connection, sid: str) -> dict[str, set[date]]:
    code, market = symbol(sid)
    rows = db.execute("""SELECT * FROM etf_daily_fact WHERE market=? AND code=?
                         AND kind IN ('price','nav','shares')""", (market, code))
    coverage = defaultdict(set)
    for (stamp, kind, _), row in latest(rows, "as_of_date", "kind", "source").items():
        on = date.fromisoformat(stamp)
        if kind == "nav":
            if row["unit_nav"] is not None:
                coverage["nav"].add(on)
                if row["source"] == mairui.NAV_SOURCE:
                    coverage["primary"].add(on)
            if row["cumulative_nav"] is not None:
                coverage["acc"].add(on)
        elif row["close" if kind == "price" else "total_shares"] is not None:
            coverage[kind].add(on)
    return coverage


def sz_boundary(db: Connection) -> date | None:
    """基金栏的分界由各基金共用，按取得顺序复用最新核实的回包。"""
    row = db.execute("""SELECT json_extract(scope,'$.archive_date') AS boundary FROM jobs
        WHERE kind IN (?,?) AND json_valid(scope) AND boundary IS NOT NULL
        ORDER BY job_id DESC LIMIT 1""", (exchange.SZ_CURRENT, exchange.SZ_ARCHIVE)).fetchone()
    return date.fromisoformat(row[0]) if row else None


def _resume_pages(db: Connection, work: Work, source: str, missing: set[date]) -> list[Request]:
    """保留首屏原始起止日。已写入第一页后缩短区间会改变第二页的内容。"""
    if not missing:
        return []
    sid = work.target
    history = _successful(db, sid, source)
    loaded = {(p["start"], p["end"], p["page"]) for p in history}
    requests = []
    for p in reversed(history):
        if p["page"] != 1 or p.get("pages", 1) <= 1:
            continue
        first, last = date.fromisoformat(p["start"]), date.fromisoformat(p["end"])
        if work.daily and last != work.last:
            continue
        dates = days(first, last)
        if missing.isdisjoint(dates):
            continue
        pending = [n for n in range(2, p["pages"] + 1) if (p["start"], p["end"], n) not in loaded]
        if pending:
            if source == exchange.SZ_SHARES:
                original = exchange.share_requests(sid, dates)[0]
            else:
                original = exchange.etf_history(sid, first, last, archive=source == exchange.SZ_ARCHIVE)
            requests.extend(exchange.next_page(original, n) for n in pending)
            missing.difference_update(dates)
    return requests


def _fund(db: Connection, work: Work, retry_nav: set[date], infer: bool) -> list[Request]:
    sid = work.target
    saved = fund_days(db, sid)
    requests = []
    if work.nav:
        # 辅源已填的值仍可展示。手动重试失败的主源时，只重查缺麦蕊原值的日期。
        retry_nav = {on for on in retry_nav if work.first <= on <= work.last}
        covered = saved["nav"] - (retry_nav - saved["primary"])
        expected = set(_expected(work, covered)) | retry_nav
        for a, b in gaps(sorted(expected), covered):
            requests.append(replace(mairui.nav(sid, a, b), expected_dates=days(a, b),
                                    infer_start=infer and not saved["nav"]))
        if not any(p.get("end", "") >= work.last.isoformat() for p in _successful(db, sid, "mairui.jj.jjgk")):
            requests.append(replace(mairui.profile(sid), params={"end": work.last.isoformat()},
                                    infer_start=infer and not saved["nav"]))
    sz = sid.endswith(".SZ")
    boundary = sz_boundary(db) if sz else None
    for part in ("price", "shares"):
        expected = _expected(work, saved[part])
        # 倒序分页的首屏可能已包含最新日，日常续单也要检查原窗口尚未入库的后页。
        missing = set(days(work.first, work.last)) - saved[part]
        if sz:
            sources = (exchange.SZ_CURRENT, exchange.SZ_ARCHIVE) if part == "price" else (exchange.SZ_SHARES,)
            for source in sources:
                requests.extend(_resume_pages(db, work, source, missing))
        for a, b in gaps(expected, set(expected) - missing):
            if part == "shares":
                requests.extend(exchange.share_requests(sid, days(a, b)))
            elif sz:
                requests.extend(exchange.sz_price_requests(sid, days(a, b), boundary))
            else:
                requests.append(replace(exchange.etf_history(sid, a, b), expected_dates=days(a, b),
                                        infer_start=infer and not saved["price"]))
    return requests


def requests_for(db: Connection, work: Work, *, retry_nav: set[date] | None = None) -> list[Request]:
    """预览和执行都重查本地覆盖。待取得档案、成员或公告后才能决定的补充项另行规划。"""
    if work.kind == "catalog":
        return [mairui.catalog(work.target)]
    if work.kind == "overview":
        return _history(db, work)
    if work.kind == "reports" and work.target in etf.POOL:
        return notice_requests(db, work)
    # 观察池有固定身份，空库无需先下载全市场目录。
    pool = work.kind == "etf" and work.target in etf.POOL
    item = catalog.find(db, work.target) if pool else catalog.lookup(db, work.target)
    if item and item.kind != ("etf" if work.kind == "reports" else work.kind):
        raise ValueError("标的类别与目录不符")
    start = catalog.available_from(db, item) if item else catalog.coverage_start(db, work.target)
    if start:
        work = replace(work, first=max(start, work.first))
    if work.first > work.last:
        return []
    if work.kind == "reports":
        return notice_requests(db, work)
    infer = not work.daily and not (item and item.listed)
    return _stock(db, work, infer) if work.kind == "stock" else _fund(db, work, retry_nav or set(), infer)


def manager_gaps(db: Connection, work: Work) -> tuple[str | None, list[date], bool]:
    """主源落库后重新核对两项净值。嘉实产品编号仅在需要补缺时查询。"""
    sid = work.target
    code, market = symbol(sid)
    manager = db.execute("""SELECT text_value FROM etf_report_fact WHERE market=? AND code=?
        AND kind='profile' AND item='glr' AND source='mairui.jj.jjgk'
        ORDER BY as_of_date DESC,version DESC LIMIT 1""", (market, code)).fetchone()
    manager = manager[0] if manager else None
    name = next((k for k, source in SOURCES.items() if manager and source.label in manager), None)
    if not name:
        return None, [], False
    saved = fund_days(db, sid)
    item = catalog.find(db, sid)
    listed = catalog.available_from(db, item) if item else catalog.coverage_start(db, sid)
    first = max(work.first, listed or work.first)
    dates = days(first, work.last)
    if work.daily:
        dates = dates[-1:]
    missing = [d for d in dates if d not in saved["nav"] or d not in saved["acc"]]
    product = bool(missing and name == "harvest" and not _successful(db, sid, "harvest.product"))
    return name, missing, product


def supplements(db: Connection, work: Work) -> list[Request]:
    """取齐前置事实后才建补充请求。没有前置事实时，相关项单独留缺。"""
    sid = work.target
    code, market = symbol(sid)
    requests = []
    if work.peers and (industry := _industry(db, work)):
        name = industry["item"].split(" / ")[-1]
        metrics = {r[0] for r in db.execute("""SELECT DISTINCT metric FROM stock_supplement
            WHERE market=? AND code=? AND kind='peers' AND as_of_date=? AND instr(batch_id,?)=1""",
                                          (market, code, industry["as_of_date"], name + "/"))}
        requests.extend(f10.peers(sid, name, metric) for metric in f10.METRICS if metric not in metrics)
    if work.business:
        covered = _dimensions(db, sid)
        for on in quarters(work.first, work.last):
            if on.month in (6, 12) and len(covered[on]) < 3 and not any(
                    p["period"] == on.isoformat() for p in _successful(db, sid, "eastmoney.business")):
                requests.append(f10.business(sid, on, eastmoney=True))
    if work.kind == "reports":
        sources = (market.lower() + ".etf.report", market.lower() + ".etf.conversion")
        saved = {p["url"] for source in sources for p in _successful(db, sid, source)}
        rows = db.execute("""SELECT * FROM etf_report_fact WHERE market=? AND code=? AND kind='notice'
            AND substr(published_at,1,10) BETWEEN ? AND ? ORDER BY published_at DESC""",
                          (market, code, work.first.isoformat(), work.last.isoformat()))
        for row in rows:
            title, url = row["text_value"], row["disclosure_url"]
            if url in saved:
                continue
            published = date.fromisoformat(row["published_at"][:10])
            period = date.fromisoformat(row["as_of_date"])
            if etf.is_conversion(title):
                requests.append(disclosures.conversion(sid, published, url))
            elif period < published and disclosures.is_report(title):
                requests.append(disclosures.report(sid, period, published, url))
            saved.add(url)
    return requests
