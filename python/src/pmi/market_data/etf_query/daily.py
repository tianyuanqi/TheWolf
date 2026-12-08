"""交易所行情、份额和净值，以及管理人正式净值的分段同步。"""
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
import json
from urllib.parse import urlencode

from ..etf_flow.sources import SHARES_QUERY
from ..stock_lookup.sources import StockError
from ..stock_lookup.sse_prices import FIELDS, price_rows
from ..stock_lookup.szse import ARCHIVE, ARCHIVE_END, CURRENT, CURRENT_QUERY_DAYS
from . import manager
from .history import PRICE_FIELDS, months, needs_period, trading_dates
from .nav_coverage import failure, pending_fields, reported_days

SOURCE_ERRORS = (StockError, ValueError, KeyError, IndexError, TypeError, OSError)
SSE_SCALE = "COMMON_JJZWZ_JJLB_JJXQ_JJGM_CKLSGM_L"


def kline_url(code):
    query = urlencode(dict(begin=0, end=-1, period="day", select=",".join(FIELDS)))
    return f"https://yunhq.sse.com.cn:32042/v1/sh1/dayk/{code}?" + query


def sh_prices(get, fund, end, clicked, wanted=None):
    from .official import Batch, fact
    url = kline_url(fund["code"])
    raw = get(url)
    reply = json.loads(raw, parse_float=Decimal)
    if reply.get("begin") != 0 or reply.get("end") != reply.get("total"):
        raise ValueError("上交所只返回了部分日 K")
    rows = price_rows(raw, fund["id"], date.min, date.fromisoformat(clicked))
    result = []
    for row in rows:
        on = row.pop("date")
        if on > end or on < (fund.get("listed_on") or "") or wanted is not None and on not in wanted:
            continue
        op, hi, lo, close, volume, amount = (Decimal(row[name]) for name in PRICE_FIELDS)
        if not (0 < lo <= min(op, close) <= max(op, close) <= hi and volume >= 0 and amount >= 0):
            raise ValueError("上交所日 K 高低价或成交量额待核")
        result.append(fact("kline", on, clicked, url, dict(row, trade_currency="CNY"), first_seen=True))
    return Batch(result, raw)


def sh_share(get, code, on, observed):
    from .official import Batch, _amount, _date, _params, fact
    url = _params(SHARES_QUERY, dict(SEC_CODE=code, STAT_DATE=on))
    raw = get(url)
    doc = json.loads(raw)
    rows = doc["result"]
    if (doc.get("sqlId") != SHARES_QUERY or doc.get("actionErrors") or doc.get("fieldErrors")
            or not isinstance(rows, list) or len(rows) > 1):
        raise ValueError("上交所日终份额来源待核")
    facts = []
    for row in rows:
        value = _amount(row.get("TOT_VOL"), 10000)
        if row.get("SEC_CODE") != code or _date(row["STAT_DATE"]) != on or value is None:
            raise ValueError("上交所份额身份、日期或单位待核")
        facts.append(fact("daily", on, observed, url, {"shares": value}, first_seen=True))
    return Batch(facts, raw)


def sh_scale(get, code, first, last, observed):
    from .official import Batch, _amount, _date, _sse_list, fact
    params = dict(FUND_CODE=code, START_DATE=first.replace("-", ""), END_DATE=last.replace("-", ""))
    seen = set()
    for url, raw, rows in _sse_list(get, SSE_SCALE, params):
        facts = []
        for row in rows:
            on = _date(row["TRADE_DATE"])
            value = _amount(row["SCALE"], 100_000_000)
            if row["FUND_CODE"] != code or on in seen or not first <= on <= last or value is None:
                raise ValueError("上交所规模的基金、日期或金额待核")
            seen.add(on)
            facts.append(fact("daily", on, observed, url, {"reported_size_cny":value}, first_seen=True))
        yield Batch(facts, raw), ""


def _dates_in_fields(batch, fields):
    disclosed = defaultdict(set)
    for row in batch:
        for field in fields:
            if row["data"].get(field) is not None:
                disclosed[field].add(row["date"])
    return disclosed


def sync(store, fund, job, old, stop, get, start, listed, selections):
    from .history import checkpoints
    from .official import Batch, _sz_records
    sid, code = fund["id"], fund["code"]
    end, observed = job["end"], job["clicked"][:10]
    wanted = job.get("wanted_dates")
    with store.db.read() as c:
        saved = checkpoints(c, sid)
    if "price" in selections and sid.endswith(".SH") and wanted != set():
        try:
            prices = sh_prices(get, fund, end, observed, wanted)
            if wanted is None:
                covered = {r["date"] for r in prices}
                missing = sorted(set(trading_dates(listed,end)) - covered)
                prices.checkpoint = ("sh_kline", listed, end, {"close":covered},
                                     {"缺日 K":missing} if missing else {})
            yield prices, ""
        except InterruptedError:
            raise
        except SOURCE_ERRORS:
            yield [], "上交所完整日 K 待补"

    # 净值按实际披露日期审计。价格、份额可以另按上市后的交易日发现本地内缺。
    source = manager.BY_COMPANY.get(fund.get("manager"))
    feeds = []
    product = None
    def failed_period(state, first, last):
        receipt = Batch([], None)
        prior = saved.get((source.key, first))
        pending = {key: dates for key, dates in prior[3].items()
                   if key in manager.NAV_FIELDS or key.startswith("history_incomplete:")} if prior else {}
        pending.update(failure(source, sid, state, first, last))
        receipt.checkpoint = (source.key, first, last, {}, pending)
        return receipt

    if "nav" in selections and start <= end:
        if sid.endswith(".SZ"):
            feeds.append(("1833", ("nav",), "exchange_nav"))
        if source:
            try:
                product = source.product(get, sid)
                feeds.append((source.key, source.fields(sid), "manager_nav"))
            except InterruptedError:
                raise
            except manager.MappingMissing:
                yield failed_period("mapping_missing", *next(months(start, end))), f"{source.label}净值产品映射缺失"
            except SOURCE_ERRORS:
                yield failed_period("request_failed", *next(months(start, end))), f"{source.label}产品页请求失败"
        else:
            yield [], "该基金的管理人历史净值来源未接入"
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
        existing[row["kind"]][row["date"]].update(k for k,v in row["data"].items() if v is not None)

    def checked():
        if stop.is_set():
            raise InterruptedError

    def read_period(feed, left, right, days, required, known, prior):
        if source and feed == source.key:
            yield from manager.nav_pages(get, feed, code, left, right, observed, product)
        elif feed == "sh_scale":
            yield from sh_scale(get, code, left, right, observed)
        elif feed == "1833" or (feed == "shares" and sid.endswith(".SZ")):
            catalog = "1833" if feed == "1833" else "scsj_fund_jjgm"
            yield from _sz_records(get, fund, catalog, left, right, observed)
        else:
            # 逐日归档只重取缺项、近期或到期复查的记录。中断后从已提交的日期接续。
            cutoff = (date.fromisoformat(observed) - timedelta(days=29)).isoformat()
            audit = prior and (date.fromisoformat(observed) - date.fromisoformat(prior[1][:10])).days >= 30
            # 回执缺失时复用历史已存行；到期复查不得跳过已存行。
            due = [d for d in days if d >= cutoff or audit or not set(required) <= known.get(d, set())]
            if feed == "shares":
                for on in reversed(due):
                    checked()
                    yield sh_share(get, code, on, observed), ""
                return
            recent = [on for on in due if on > ARCHIVE_END.isoformat()]
            while recent:
                checked()
                last = (date.fromisoformat(recent[0]) + timedelta(days=CURRENT_QUERY_DAYS-1)).isoformat()
                group = [d for d in recent if d <= last]
                yield from _sz_records(get, fund, CURRENT, group[0], group[-1], observed)
                recent = recent[len(group):]
            for on in reversed(due):
                if on <= ARCHIVE_END.isoformat():
                    checked()
                    yield from _sz_records(get, fund, ARCHIVE, on, on, observed)

    nav_days = {r["date"] for r in old if r["kind"] in ("manager_nav","exchange_nav","daily")
                and r["data"].get("nav") is not None}
    failures = defaultdict(int)
    for month_first, month_last in months(start, end):
        for feed, required, kind in feeds:
            checked()
            if failures[feed] >= 3:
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
            prior = saved.get((feed, left))
            expected_days = reported_days(prior) if kind == "manager_nav" else days
            if not needs_period(saved, feed, left, month_last, observed, known, expected=expected_days, required=required):
                continue
            last_part = None
            try:
                disclosed = defaultdict(set)
                reported_dates = set()
                # 分页源先核对整个小区间，再提交每份原件；单日源逐日提交以便断点恢复。
                parts = read_period(feed, left, month_last, days, required, known, prior)
                if kind in ("manager_nav", "exchange_nav") or feed == "sh_scale" or feed == "shares" and sid.endswith(".SZ"):
                    parts = list(parts)
                for batch, note in parts:
                    if kind in ("manager_nav", "exchange_nav"):
                        nav_days.update(r["date"] for r in batch if r["data"].get("nav") is not None)
                    if kind == "manager_nav":
                        reported_dates.update(batch.disclosure_dates)
                    for field, dates in _dates_in_fields(batch, required).items():
                        disclosed[field].update(dates)
                    if wanted is not None:
                        yield batch, note
                    else:
                        if last_part is not None:
                            yield last_part
                        last_part = batch, note
                if wanted is None:
                    receipt, note = last_part if last_part is not None else (Batch([], None), "")
                    expected = {field: days for field in required} if session_feed else {}
                    if session_feed:
                        for field in required:
                            disclosed[field].update(on for on in days if field in known.get(on, ()))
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
                        pending["未取得披露记录"] = [left, month_last]
                    receipt.checkpoint = (feed, left, month_last, disclosed, pending)
                    yield receipt, note
                failures[feed] = 0
            except InterruptedError:
                raise
            except SOURCE_ERRORS:
                if last_part is not None:
                    yield last_part
                failures[feed] += 1
                labels = {"shares":"份额", "1833":"深交所单位净值", "sz_price":"深交所行情",
                          "sh_scale":"上交所人民币规模"}
                label = source.label + "净值" if kind == "manager_nav" else labels[feed]
                receipt = failed_period("request_failed", left, month_last) if kind == "manager_nav" else []
                yield receipt, f"{left} 至 {month_last} {label}请求失败或响应未通过核对"
                if failures[feed] == 3:
                    yield [], f"{label}连续三段失败，余下区间下次继续"
    # 近期列表仅补当前尚未返回的净值，从不登记成历史区间的检查凭据。
    if "nav" in selections and sid.endswith(".SZ") and end not in nav_days:
        left = max(start, (date.fromisoformat(end) - timedelta(days=29)).isoformat())
        try:
            yield from _sz_records(get, fund, "fund_jjjz", left, end, observed)
        except InterruptedError:
            raise
        except SOURCE_ERRORS:
            yield [], "深交所近期净值待补"
