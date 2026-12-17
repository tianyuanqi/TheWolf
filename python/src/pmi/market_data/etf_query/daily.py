"""交易所行情、份额和净值，以及管理人正式净值的分段同步。"""
from functools import lru_cache
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
import json
from urllib.parse import parse_qs, urlencode, urlsplit

from ..etf_flow.sources import SHARES_QUERY
from ..stock_lookup.sources import StockError
from ..stock_lookup.sse_prices import FIELDS, price_rows, price_url
from ..index_history_calendar import TradingRange, missing_ranges
from ..szse_archive import ArchiveRoute, ReportRouteMismatch, saved_boundary
from . import manager
from .history import PRICE_FIELDS, months, needs_period, trading_dates
from .nav_coverage import failure, pending_fields, reported_days

from .receipts import SOURCE_ERRORS, Batch, _amount, _date, _params, _sse_list, fact
from .szse_daily import _sz_records, _sz_rows, saved_sz_price_references
from .daily_gaps import _dates_in_fields, _missing_windows
SSE_SCALE = "COMMON_JJZWZ_JJLB_JJXQ_JJGM_CKLSGM_L"


@lru_cache(maxsize=2048)
def kline_url(code):
    """仅为重放早期未设日期边界的原件识别旧 URL。"""
    query = urlencode(dict(begin=0, end=-1, period="day", select=",".join(FIELDS)))
    return f"https://yunhq.sse.com.cn:32042/v1/sh1/dayk/{code}?" + query


def kline_matches(url, sid, on=None):
    if url == kline_url(sid[:6]):
        return True
    query = parse_qs(urlsplit(url).query)
    try:
        first, last = (date.fromisoformat(query[key][0]) for key in ("begin", "end"))
    except (ValueError, KeyError, IndexError):
        return False
    return first <= last and (on is None or first.isoformat() <= on <= last.isoformat()) and url == price_url(sid, first, last)


def sh_prices(get, fund, end, clicked, wanted):
    wanted = frozenset(wanted)
    first, last = date.fromisoformat(min(wanted)), date.fromisoformat(max(wanted))
    url = price_url(fund["id"], first, last)
    raw = get(url)
    rows = price_rows(raw, fund["id"], first, last)
    result = []
    for row in rows:
        on = row.pop("date")
        if on > end or on < (fund.get("listed_on") or "") or on not in wanted:
            continue
        op, hi, lo, close, volume, amount = (Decimal(row[name]) for name in PRICE_FIELDS)
        if not (0 < lo <= min(op, close) <= max(op, close) <= hi and volume >= 0 and amount >= 0):
            continue
        result.append(fact("kline", on, clicked, url, dict(row, trade_currency="CNY"), first_seen=True))
    return Batch(result, raw)


def _share_rows(raw):
    doc = json.loads(raw)
    rows = doc["result"]
    if (doc.get("sqlId") != SHARES_QUERY or doc.get("actionErrors") or doc.get("fieldErrors")
            or not isinstance(rows, list) or len(rows) > 1):
        raise ValueError("上交所日终份额来源待核")
    return rows


def pending_shares(url, sid, job):
    """仅复查手动更新当天、单日、同一基金且返回合法空表的查询。错码错日交给原校验。"""
    on = job["end"]
    if job.get("slot") or on != job["clicked"][:10]:
        return None
    code = sid[:6]
    if sid.endswith(".SH") and url == _params(SHARES_QUERY, dict(SEC_CODE=code, STAT_DATE=on)):
        return lambda raw: not _share_rows(raw)
    if sid.endswith(".SZ") and "scsj_fund_jjgm" in url:
        params = parse_qs(urlsplit(url).query)
        expected = dict(CATALOGID="scsj_fund_jjgm", txtDm=code, txtStart=on, txtEnd=on, PAGENO="1")
        if all(params.get(k) == [v] for k, v in expected.items()):
            return lambda raw: not _sz_rows(raw, code, "scsj_fund_jjgm", 1)[1]
    return None


def sh_share(get, code, on, observed):
    url = _params(SHARES_QUERY, dict(SEC_CODE=code, STAT_DATE=on))
    raw = get(url)
    facts = []
    for row in _share_rows(raw):
        value = _amount(row.get("TOT_VOL"), 10000)
        if row.get("SEC_CODE") != code or _date(row["STAT_DATE"]) != on or value is None:
            raise ValueError("上交所份额身份、日期或单位待核")
        facts.append(fact("daily", on, observed, url, {"shares": value}, first_seen=True))
    return Batch(facts, raw)


def sh_scale(get, code, first, last, observed):
    params = dict(FUND_CODE=code, START_DATE=first.replace("-", ""), END_DATE=last.replace("-", ""))
    seen = set()
    for url, raw, rows in _sse_list(get, SSE_SCALE, params):
        facts = Batch([], raw)
        for row in rows:
            on = _date(row["TRADE_DATE"])
            value = _amount(row.get("SCALE"), 100_000_000)
            if row["FUND_CODE"] != code or on in seen or not first <= on <= last:
                raise ValueError("上交所规模的基金或日期待核")
            seen.add(on)
            if value is None:
                facts.problem("scale", url, on, on, "上交所规模金额待核")
                continue
            facts.append(fact("daily", on, observed, url, {"reported_size_cny":value}, first_seen=True))
        yield facts, ""


def sync(store, fund, job, old, stop, get, start, listed, selections):
    from .history import checkpoints
    from .identity import money_market
    sid, code = fund["id"], fund["code"]
    end, observed = job["end"], job["clicked"][:10]
    wanted = job.get("wanted_dates")
    source = manager.for_company(fund.get("manager"))
    with store.db.read() as c:
        saved = checkpoints(c, sid)
        product = manager.cached_product(store, c, source, sid) if "nav" in selections else None
    if "price" in selections and sid.endswith(".SH") and wanted != set():
        covered = {r["date"] for r in old if r["kind"] == "kline" and all(r["data"].get(field) is not None for field in PRICE_FIELDS)}
        sessions = trading_dates(listed, end)
        calendar = TradingRange(tuple(on for on in sessions if wanted is None or on in wanted))
        def price_windows():
            # 首单先保存整份响应内的有效行，再按交易日补其中的空洞。
            if not covered and wanted is None and calendar.dates:
                yield None
            for gap in reversed(missing_ranges(calendar, covered)):
                for right in range(len(gap.dates), 0, -60):
                    yield gap.dates[max(0, right-60):right]
        consecutive = 0
        resumed = False
        for dates in price_windows():
            if stop.is_set():
                raise InterruptedError
            first, last = (dates[0], dates[-1]) if dates else (listed, end)
            try:
                prices = sh_prices(get, fund, end, observed, dates or calendar.dates)
                covered.update(r["date"] for r in prices)
                yield prices, ""
                consecutive = 0
                missing = sorted(set(dates or ()) - covered)
                if missing:
                    yield Batch([], None).problem("price", "上交所日 K", missing[0], missing[-1],
                        f"{len(missing)} 个交易日缺有效日 K", code="not_published", stage="coverage")
            except InterruptedError:
                raise
            except SOURCE_ERRORS as error:
                consecutive += 1
                permanent = isinstance(error, StockError) and not error.transient
                stop_prices = isinstance(error, StockError) and (error.stops_source or permanent and (
                    not dates or error.upstream_status in (400, 404)))
                if dates or permanent or stop_prices or not isinstance(error, (StockError, OSError)):
                    yield Batch([], None).problem("price", "上交所日 K", first, last, "上交所日 K 待补", error=error)
                if stop_prices:
                    break
                if consecutive >= 3:
                    if resumed or job.get("slot"):
                        yield [], "上交所日 K 连续失败，行情缺日留待续传"
                        break
                    resumed = True
                    yield [], "上交所日 K 连续失败，继续补查尚未尝试的行情区间"

    # 净值按实际披露日期审计。价格、份额可以另按上市后的交易日发现本地内缺。
    feeds = []
    def failed_period(state, first, last, attempted_first, attempted_last):
        receipt = Batch([], None)
        prior = saved.get((source.key, first))
        pending = {key: dates for key, dates in prior[3].items()
                   if key in manager.NAV_FIELDS or key.startswith("history_incomplete:")} if prior else {}
        pending.update(failure(source, sid, state, attempted_first, attempted_last))
        receipt.checkpoint = (source.key, first, last, {}, pending)
        return receipt

    if "nav" in selections and start <= end:
        if sid.endswith(".SZ"):
            feeds.append(("1833", ("nav",), "exchange_nav"))
        if source and not money_market(fund):
            feeds.append((source.key, source.fields(sid), "manager_nav"))
        else:
            yield Batch([], None).problem("nav", "管理人官网", start, end,
                "该份额类型的管理人历史净值来源未接入", code="source_not_connected", stage="mapping")
    if "price" in selections and sid.endswith(".SZ"):
        feeds.append(("sz_price", PRICE_FIELDS, "daily"))
    if "shares" in selections:
        feeds.append(("shares", ("shares",), "daily"))
    if "scale" in selections and sid.endswith(".SH"):
        feeds.append(("sh_scale", ("reported_size_cny",), "daily"))
    existing = defaultdict(lambda: defaultdict(set))
    for row in old:
        if row["kind"] == "manager_nav" and (not source or not source.matches(row["source"], sid)):
            continue
        fields = existing[row["kind"]][row["date"]]
        if row["kind"] == "daily" and "close" in row["data"]:
            fields.discard("price_reference")
        fields.update(k for k,v in row["data"].items() if v is not None)
    if "price" in selections and sid.endswith(".SZ"):
        missing_refs = {on for on, fields in existing["daily"].items()
                        if listed <= on <= end and "close" in fields and "price_reference" not in fields
                        and (wanted is None or on in wanted)}
        yield from saved_sz_price_references(store, sid, missing_refs, cutoff=observed)

    def checked():
        if stop.is_set():
            raise InterruptedError

    cached = product is not None

    def verify_product():
        nonlocal product, cached
        url = source.identity_page(code)
        raw = get(url)
        product = source.parse_identity(raw, code)
        receipt = Batch([], raw)
        receipt.mapping = dict(source=source.key, url=url, product=product)
        cached = False
        return receipt

    route = None

    def read_period(feed, left, right, days):
        nonlocal product, cached
        if source and feed == source.key:
            if product is None:
                if source.identity_page:
                    yield verify_product(), ""
                else:
                    product = source.product(get, sid)
            try:
                for batch, note in manager.nav_pages(get, feed, code, left, right, observed, product):
                    if cached and not batch.disclosure_dates:
                        previous = product
                        yield verify_product(), ""
                        if product != previous:
                            yield from manager.nav_pages(get, feed, code, left, right, observed, product)
                            return
                    yield batch, note
            except manager.ProductMismatch:
                if not cached:
                    raise
                previous = product
                yield verify_product(), ""
                if previous == product:
                    raise
                yield from manager.nav_pages(get, feed, code, left, right, observed, product)
        elif feed == "sh_scale":
            yield from sh_scale(get, code, left, right, observed)
        elif feed == "1833":
            yield from _sz_records(get, fund, feed, left, right, observed)
        elif feed == "shares" and sid.endswith(".SZ"):
            # 只有当日这一项仍未发布时，单独复核最后一天。单日空表由同一请求的重试处理。
            remaining = set(days)
            valid = True
            for batch, note in _sz_records(get, fund, "scsj_fund_jjgm", left, right, observed):
                valid = valid and not batch.issues
                remaining.difference_update(r["date"] for r in batch if r["data"].get("shares") is not None)
                yield batch, note
            if valid and not job.get("slot") and left < right == observed and remaining == {right}:
                checked()
                yield from _sz_records(get, fund, "scsj_fund_jjgm", right, right, observed)
        elif feed == "shares":
            yield sh_share(get, code, left, observed), ""
        else:
            catalog = route.catalog(right)
            missing = set(days)
            mismatch = None
            try:
                for batch, note in _sz_records(get, fund, catalog, left, right, observed, route=route):
                    missing.difference_update(r["date"] for r in batch)
                    if batch.issues:
                        missing.difference_update(i["first"] for i in batch.issues)
                    yield batch, note
            except ReportRouteMismatch as error:
                mismatch = error
            for other, group in route.alternate(catalog, days, sorted(missing), mismatch=bool(mismatch)):
                mismatch = None
                yield from _sz_records(get, fund, other, group[0], group[-1], observed, route=route)
            if mismatch:
                raise mismatch

    def requests_for(feed, gaps):
        nonlocal route
        for gap in reversed(gaps):
            dates = gap.dates
            if feed == "shares" and sid.endswith(".SH"):
                yield from ((on,) for on in reversed(dates))
            elif feed == "sz_price":
                if route is None:
                    route = ArchiveRoute(saved_boundary(store, "tab2"))
                for _, group in route.groups(dates):
                    yield group
            else:
                yield dates

    nav_days = {r["date"] for r in old if r["kind"] in ("manager_nav","exchange_nav","daily")
                and r["data"].get("nav") is not None}
    failures = defaultdict(int)
    deferred = []
    probes = set()
    attempted = defaultdict(set)
    blocked = set()
    def periods():
        for first, last in months(start, end):
            for entry in feeds:
                yield first, last, entry, False
        # 其他栏目完成后，给暂缓来源一次机会补尚未尝试的区间。
        if job.get("slot"):
            return
        for first, last, entry in deferred:
            yield first, last, entry, True

    for month_first, month_last, entry, resuming in periods():
        feed, required, kind = entry
        checked()
        if feed in blocked:
            continue
        if failures[feed] >= 3 and not resuming:
            deferred.append((month_first, month_last, entry))
            continue
        session_feed = feed in ("shares", "sz_price")
        left = max(month_first, listed) if session_feed else month_first
        if left > month_last:
            continue
        days = trading_dates(left, month_last) if session_feed else ()
        if wanted is not None:
            days = [on for on in days if on in wanted]
        if session_feed and not days:
            continue
        known = existing[kind]
        if kind == "manager_nav":
            yield from manager.saved_fields(store, source, sid, known, left, month_last, observed)
        prior = saved.get((feed, left))
        expected_days = reported_days(prior) if kind == "manager_nav" else days
        if not needs_period(saved, feed, left, month_last, observed, known, expected=expected_days, required=required):
            continue
        runs = _missing_windows(left, month_last, days, required, known, prior)
        tried = attempted[(feed, left)]
        disclosed = defaultdict(set)
        reported_dates = set()
        failed = resuming and bool(tried)
        for dates in requests_for(feed, runs):
            checked()
            request_first, request_last = dates[0], dates[-1]
            if (request_first, request_last) in tried:
                continue
            if feed in blocked or failures[feed] >= 3 and (not resuming or feed in probes):
                if feed not in blocked and not resuming:
                    deferred.append((month_first, month_last, entry))
                failed = True
                break
            if failures[feed] >= 3:
                probes.add(feed)
            tried.add((request_first, request_last))
            try:
                for batch, note in read_period(feed, request_first, request_last, dates):
                    if kind in ("manager_nav", "exchange_nav"):
                        nav_days.update(r["date"] for r in batch if r["data"].get("nav") is not None)
                    if kind == "manager_nav":
                        reported_dates.update(getattr(batch, "disclosure_dates", ()))
                    for field, found in _dates_in_fields(batch, required).items():
                        disclosed[field].update(found)
                        for on in found:
                            known[on].add(field)
                    yield batch, note
                failures[feed] = 0
            except InterruptedError:
                raise
            except SOURCE_ERRORS as error:
                failed = True
                failures[feed] += 1
                labels = {"shares":"份额", "1833":"深交所单位净值", "sz_price":"深交所行情",
                          "sh_scale":"上交所人民币规模"}
                label = source.label + "净值" if kind == "manager_nav" else labels[feed]
                mapping = isinstance(error, manager.MappingMissing)
                state = "mapping_missing" if mapping else "request_failed"
                receipt = failed_period(state, left, month_last, request_first, request_last) if kind == "manager_nav" else Batch([], None)
                reason = "产品映射缺失" if mapping else "请求失败或响应未通过核对"
                locator, first, last = getattr(error, "requested_period", (feed, request_first, request_last))
                yield receipt.problem(kind if kind != "daily" else feed, locator, first, last,
                    f"{first} 至 {last} {label}{reason}", error=error, code=state,
                    stage="mapping" if mapping else None)
                if mapping or isinstance(error, StockError) and error.stops_source:
                    blocked.add(feed)
                if failures[feed] == 3:
                    yield [], f"{label}连续三段失败，已存日期保留，余下区间待补"
        if failed:
            continue
        if wanted is not None and session_feed:
            # 控制台单日补缺不推进整月检查点，但空表和字段缺项必须留下可追溯回执。
            missing = [on for on in days if not set(required) <= known.get(on, set())]
            if missing:
                label = "日终份额" if feed == "shares" else "日行情"
                yield Batch([], None).problem("shares" if feed == "shares" else "price", feed,
                    missing[0], missing[-1], f"交易所未返回 {len(missing)} 个交易日的完整{label}，最近缺 {missing[-1]}",
                    code="not_published" if missing == [observed] else "history_incomplete", stage="coverage")
        if wanted is None:
            receipt = Batch([], None)
            expected = {field: days for field in required} if session_feed else {}
            for on, fields in known.items():
                if left <= on <= month_last:
                    for field in fields.intersection(required):
                        disclosed[field].add(on)
            if prior:
                for field, dates in prior[2].items():
                    expected[field] = set(expected.get(field, ())) | set(dates)
            if kind == "exchange_nav":
                for field in required:
                    expected[field] = set(expected.get(field, ())) | set(disclosed.get("nav", ()))
            pending = {}
            for field, dates in expected.items():
                missing = sorted(d for d in dates if d not in disclosed.get(field, ())
                                 and field not in known.get(d, set()))
                if missing:
                    pending[field] = missing
            if kind == "manager_nav":
                pending = pending_fields(source, sid, left, month_last, end, observed,
                                         reported_dates, disclosed, known, prior)
                for field in required:
                    disclosed.setdefault(field, set())
            elif feed == "sh_scale":
                # 官网可报告整个区间为空。记住已查区间，按月回查新披露。
                disclosed.setdefault("reported_size_cny", set())
            elif not session_feed and not disclosed:
                pending["no_disclosure"] = [left, month_last]
            elif kind == "exchange_nav" and month_last == end and end not in disclosed.get("nav", ()):
                pending["not_published:nav"] = [end]
            for key, dates in pending.items():
                state, _, field = key.partition(":")
                field = field or (required[0] if key == "no_disclosure" else key)
                issue_code = "not_published" if state in ("no_disclosure", "not_published") else "history_incomplete"
                label = manager.DATA_TYPES.get(field, field)
                receipt.problem(field, feed, min(dates), max(dates), f"{label}在本次检查中尚有缺项",
                                code=issue_code, stage="coverage")
            receipt.checkpoint = (feed, left, month_last, disclosed, pending)
            yield receipt, ""
    # 近期列表仅补当前尚未返回的净值，从不登记成历史区间的检查凭据。
    if "nav" in selections and sid.endswith(".SZ") and end not in nav_days:
        left = max(start, (date.fromisoformat(end) - timedelta(days=29)).isoformat())
        try:
            yield from _sz_records(get, fund, "fund_jjjz", left, end, observed)
        except InterruptedError:
            raise
        except SOURCE_ERRORS as error:
            yield Batch([], None).problem("nav", "深交所近期净值", left, end, "深交所近期净值待补", error=error)
