"""单只 ETF 的交易所数据通道，仅在显式下载任务内访问白名单来源。"""

from __future__ import annotations

from hashlib import sha256

from collections import defaultdict
from datetime import date, timedelta
from html import unescape
import json
import re
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit

from pdfminer.psexceptions import PSException
from pdfplumber.utils.exceptions import PdfminerException

from pmi.market_data.index_catalog import ETF_DAY_K, ETF_MANUAL_DAY_K
from .history import PRICE_FIELDS, checkpoints, months, needs_period, trading_dates
from . import daily, manager, pcf
from .performance import MISSING_RETURN_SERIES, currency_code
from pmi.market_data.stock_lookup.sources import SourceRequests, StockSource, StockError
from pmi.market_data.stock_lookup.szse import (
    ANNOUNCEMENTS, SzseReports, announcement_pdf_url,
)
from ..szse_archive import ARCHIVE, CURRENT, HISTORY as SZ, ReportRouteMismatch, declared_boundary
from ..storage.database import now
from pmi.market_data.storage.originals import Originals
from . import legacy
from .reports import extract_report, numeric, report_period

SSE = "https://query.sse.com.cn/commonQuery.do"
SIZE = "COMMON_SSE_ZQPZ_ETFZL_ETFJBXX_JJGM_MOREN_L"
PCF = "COMMON_SSE_CP_JJLB_ETFJJGK_GGSGSHQD_JBXX_C"
ANN = "COMMON_PL_JJXX_JJGG_L"
HOSTS = (
    "yunhq.sse.com.cn",
    "query.sse.com.cn",
    "www.sse.com.cn",
    "static.sse.com.cn",
    "www.szse.cn",
    "disc.static.szse.cn",
    "fund.szse.cn",
    "reportdocs.static.szse.cn",
) + manager.HOSTS
PAGE = 100
PARSER_VERSION = 4
QUARTERLY_VERSION = 6


def benchmark_index(url: str) -> str | None:
    """只有已登记人民币价格指数可从这条独立行情通道取数。"""
    u = urlsplit(url)
    if u.scheme != "https" or u.netloc != "yunhq.sse.com.cn:32042" or u.fragment:
        return None
    for index in ETF_MANUAL_DAY_K.values():
        if u.path == "/v1/sh1/dayk/" + index.code:
            return index.index_id
    return None


def official_url(url: str, sid: str) -> bool:
    """只用于基金本身的交易与披露来源，基准指数单独验证。"""
    u = urlsplit(url)
    return (
        u.scheme == "https"
        and u.hostname in HOSTS
        and u.hostname not in ("yunhq.sse.com.cn", "reportdocs.static.szse.cn")
        and u.hostname.endswith(".sse.com.cn" if sid.endswith(".SH") else ".szse.cn")
        and u.netloc == u.hostname
        and not u.username
        and not u.password
    )


def _date(value) -> str:
    value = str(value)
    if re.fullmatch(r"\d{8}", value):
        value = value[:4] + "-" + value[4:6] + "-" + value[6:]
    stamp = date.fromisoformat(value)
    return stamp.isoformat()


def _amount(value, multiplier=1, *, positive=False):
    v = numeric(str(value))
    if v is None or any(mark in str(value) for mark in ("%", "％")) or v < 0 or positive and v <= 0:
        return None
    return format(v * multiplier, "f")


def fact(kind, on, public, url, data, *, first_seen=False):
    row = dict(kind=kind, date=on, public=public, source=url, data=data)
    if first_seen:
        row["first_seen"] = True
    return row


class Batch(list):
    """原件和该原件提取的事实在同一发布动作内关联。"""

    def __init__(self, rows, raw, document=None):
        super().__init__(rows)
        self.raw = raw
        self.document = document
        self.checkpoint = None
        self.issues = []

    def problem(self, kind, source, first, last, reason, *, error=None, code="request_failed", stage=None):
        if stage is None:
            stage = "request" if isinstance(error, OSError) or isinstance(error, StockError) and error.code != "stock_input_invalid" else "parse"
        if error is not None:
            detail = error.message if isinstance(error, StockError) else str(error) if isinstance(error, ValueError) else type(error).__name__
            reason = f"{reason}（{detail[:160]}）"
        self.issues.append(dict(kind=kind, source=source, first=first, last=last,
                                code=code, stage=stage, reason=reason))
        return self, reason


def _clean(text):
    return unescape(re.sub(r"<[^>]+>|\s+", "", str(text))).replace("（", "(").replace("）", ")")


def _nav_currency_proof(facts, sid, on, public):
    """符号￥同时可指人民币和日元；查找该份额当时已公开的净值计价证据。"""
    candidates = []
    for row in facts:
        if row["date"] > on or row["public"] > public:
            continue
        src = urlsplit(row["source"])
        if not src.path.lower().endswith(".pdf") or not official_url(row["source"],sid):
            continue
        data = row["data"]
        unit = data.get("currency") if row["kind"]=="profile" else (
            data.get("nav_currency") if row["kind"]=="daily" and "nav" in data else None)
        if unit:
            candidates.append((row["date"],row["public"],currency_code(unit),row["source"]))
    if not candidates:
        return None, None
    date_key = max(c[:2] for c in candidates)
    choices = [(unit,source) for d,p,unit,source in candidates if (d,p)==date_key]
    if len({unit for unit,source in choices})!=1:
        return None,None
    return choices[0]


def pcf_rows(raw, code, start, end, clicked, url, evidence=(), *, bound_public=None):
    doc = raw if isinstance(raw, dict) else json.loads(raw)
    if doc.get("sqlId") != PCF or doc.get("actionErrors") or doc.get("fieldErrors"):
        raise ValueError("申赎清单来源不符")
    result = []
    for row in doc.get("result", []):
        if str(row.get("TRADE_CODE", "")).strip() != code:
            raise ValueError("申赎清单证券身份不符")
        public, on = _date(row["TRADING_DAY"]), _date(row["PRE_TRADING_DAY"])
        if not on < public <= clicked or not start <= on <= end:
            continue
        data = {
            k: row[v] for k, v in (("full_name", "FUND_NAME"), ("manager", "FUND_COMP_NAME")) if row.get(v)
        }
        list_day = public
        public = max(public, bound_public or public)
        if data:
            identities = [r for r in evidence if r["kind"] == "profile" and r["date"] == list_day
                          and r["source"] == url and r["public"] <= clicked]
            prior = {}
            prior_day = public
            for r in sorted(identities, key=lambda item:item["public"]):
                prior.update(r["data"])
                prior_day = r["public"]
            changed = any(k in prior and prior[k] != v for k,v in data.items())
            profile_public = clicked if changed else max(public, prior_day)
            result.append(fact("profile", list_day, profile_public, url, data, first_seen=changed and not bound_public))
        printed = str(row.get("NAV") or "").strip()
        yen = printed.startswith(("￥","¥"))
        value = printed[1:].strip() if yen else printed
        val = _amount(value, positive=True)
        if val:
            # 当前接口可以重发同一个清单日的更正。清单日只证明首版公开日期。
            # 对已经观察到的该日净值，改值用首次观察到更正的日期；同值沿用前版日期。
            known = [r for r in evidence if r["kind"] == "daily" and r["date"] == on
                     and r["source"] == url and "nav" in r["data"] and r["public"] <= clicked]
            if known:
                _, latest = max(enumerate(known), key=lambda item: (item[1]["public"], item[0]))
                if numeric(str(latest["data"]["nav"])) == numeric(val):
                    public = max(public, latest["public"])
                else:
                    public = clicked
            daily = {"nav":val}
            iso = currency_code(row.get("NAV_CURRENCY"))
            if iso:
                if yen and iso not in ("CNY","JPY"):
                    raise ValueError("净值符号与原件计价币种不符")
                daily["nav_currency"] = iso
            elif yen:
                iso, proof = _nav_currency_proof(evidence, code + ".SH", on, public)
                if iso in ("CNY","JPY"):
                    daily.update(nav_currency=iso,nav_currency_source=proof)
            if known and "nav_currency" in daily:
                units = [r for r in evidence if r["kind"] == "daily" and r["date"] == on
                         and r["source"] == url and r["data"].get("nav_currency") and r["public"] <= clicked]
                if units:
                    _, old = max(enumerate(units),key=lambda item:(item[1]["public"],item[0]))
                    public = max(public,old["public"]) if old["data"]["nav_currency"]==daily["nav_currency"] else clicked
                elif row.get("NAV_CURRENCY"):
                    public = clicked
            result.append(fact("daily", on, public, url, daily, first_seen=public > list_day and not bound_public))
    return result


def _params(sql, params, page=None):
    p = {"sqlId": sql, **params, "isPagination": "true" if page else "false"}
    if page:
        p.update(
            {
                "pageHelp.pageSize": PAGE,
                "pageHelp.pageNo": page,
                "pageHelp.beginPage": page,
                "pageHelp.endPage": page,
                "pageHelp.cacheSize": 1,
            }
        )
    return SSE + "?" + urlencode(p)


def pcf_locator(sid):
    return _params(PCF, dict(FUNDID2=sid[:6]))


def _sse_list(get, sql, params):
    page = 1
    total = None
    while True:
        url = _params(sql, params, page)
        raw = get(url)
        doc = json.loads(raw)
        meta = doc.get("pageHelp", {})
        current = int(meta["total"])
        rows = doc.get("result")
        if (
            doc.get("sqlId") != sql
            or doc.get("actionErrors")
            or doc.get("fieldErrors")
            or int(meta["pageNo"]) != page
            or int(meta["pageSize"]) != PAGE
            or not isinstance(rows, list)
            or len(rows) != min(PAGE, max(0, current - (page - 1) * PAGE))
            or total not in (None, current)
            or not 0 <= current <= 100000
        ):
            raise ValueError("上交所分页、总数或证券资料不一致")
        yield url, raw, rows
        total = current
        if page * PAGE >= current:
            break
        page += 1


def _sz_rows(raw, code, catalog, page, *, query_period=None):
    tables = json.loads(raw)
    tab = "tab2" if catalog in (ARCHIVE, CURRENT) else "tab1"
    matching = [t for t in tables if t.get("metadata", {}).get("tabkey") == tab]
    if len(matching) != 1:
        raise ValueError("深交所返回表不唯一")
    table = matching[0]
    meta = table["metadata"]
    boundary = None
    if query_period is not None:
        boundary = declared_boundary(meta, catalog, tab, code, *query_period, rejected=bool(table.get("error")))
    if meta.get("catalogid") != catalog or table.get("error"):
        raise ValueError("深交所报表不符或返回错误")
    rows = table["data"]
    pagination = (meta["pageno"], meta["recordcount"], meta["pagecount"])
    reported_page, n, pages = map(int, pagination)
    if n < 0 or pages > 400 or not isinstance(rows, list) or (not rows and n):
        raise ValueError("深交所记录数不一致")
    # 基金净值首屏可返回实际明细而三项分页统计均为零。只处理本次返回的行。
    if catalog == "fund_jjjz" and page == 1 and all(str(value) == "0" for value in pagination):
        n, pages = len(rows), 1
    elif reported_page != page or pages < 0 or (n and not pages):
        raise ValueError("深交所报表或页码不符")
    elif "pagesize" in meta:
        size = int(meta["pagesize"])
        if size <= 0 or (n and pages != (n + size - 1)//size) or len(rows) != min(size, max(0, n-(page-1)*size)):
            raise ValueError("深交所分页不完整")
    elif n == 0 and rows:
        raise ValueError("深交所报表或页码不符")
    cols = {k: _clean(re.split(r'<span[^>]+class=[\'"]?tip', v, maxsplit=1, flags=re.I)[0]) for k, v in meta["cols"].items()}
    if boundary is not None:
        labels = set(cols.values())
        if (not labels.intersection(("交易日期", "交易日", "日期")) or
                not labels.intersection(("基金代码", "证券代码", "交易代码", "代码")) or
                not labels.intersection(("收盘价(元)", "今收(元)", "收盘(元)", "今收"))):
            raise ValueError("深交所基金行情归档分界缺少对应行情表头")
    return cols, rows, n, pages, boundary


def _sz_items(row, cols, code):
    items = {label: _clean(row.get(k, "")) for k, label in cols.items()}
    codes = [v for k, v in items.items() if k in ("基金代码", "证券代码", "交易代码", "代码")]
    if codes != [code]:
        raise ValueError("深交所记录与所选基金不符")
    dates = [v for k, v in items.items()
             if k in ("净值日期", "净值归属日期", "估值日期", "交易日期", "交易日", "日期", "统计日期")]
    if len(dates) != 1:
        raise ValueError("日期字段待核")
    return _date(dates[0]), items


def _sz_price_reference(items):
    for label in ("前收", "前收(元)", "前收盘价", "前收盘价(元)"):
        if label in items:
            return _amount(items[label], positive=True)
    return None


def saved_sz_price_references(store, sid, missing):
    """只补已存行情漏读的交易所前收，沿用该原页最初可见的日期。"""
    if not missing:
        return
    originals = defaultdict(dict)
    with store.db.read() as c:
        if not c.execute("SELECT 1 FROM sqlite_master WHERE name='etf_query_fact'").fetchone():
            return
        for on, public, url, doc in c.execute("""SELECT as_of,public_day,source,original_id FROM etf_query_fact
                WHERE fund=? AND kind='daily' AND as_of BETWEEN ? AND ? AND source LIKE ?
                AND original_id IS NOT NULL ORDER BY public_day,ordinal""",
                (sid, min(missing), max(missing), SZ + "?%")):
            if on in missing:
                originals[url, doc].setdefault(on, public)
    for (url, doc), dates in originals.items():
        query = parse_qs(urlsplit(url).query)
        if (query.get("CATALOGID") not in ([CURRENT], [ARCHIVE]) or query.get("TABKEY") != ["tab2"]
                or query.get("txtDMorJC") != [sid[:6]]):
            continue
        try:
            raw = Originals(store.db).get(doc)
            cols, rows, _, _, _ = _sz_rows(raw, sid[:6], query["CATALOGID"][0], int(query["PAGENO"][0]))
            recovered = Batch([], raw)
            for row in rows:
                on, items = _sz_items(row, cols, sid[:6])
                if on in dates and (value := _sz_price_reference(items)) is not None:
                    recovered.append(fact("daily", on, dates[on], url, {"price_reference": value}))
            if recovered:
                yield recovered, ""
        except daily.SOURCE_ERRORS as error:
            yield Batch([], None).problem("price", url, min(dates), max(dates), "已存深交所行情前收待核", error=error, stage="parse")


def _sz_records(get, fund, catalog, start, end, clicked, *, route=None):
    """只按返回表头识别日期、基金代码、单位和币种；缺少单位的列不入库。"""
    code = fund["code"]
    count = None
    seen = set()
    fetched = 0
    valid_pages = True
    for page in range(1, 401):
        args = dict(SHOWTYPE="JSON", CATALOGID=catalog, PAGENO=page)
        if catalog in (ARCHIVE, CURRENT):
            args.update(TABKEY="tab2",txtDMorJC=code,txtBeginDate=start)
            if catalog == CURRENT:
                args["txtEndDate"] = end
        elif catalog == "1833":
            args.update(TABKEY="tab1", txtDmorjc=code, txtKsrq=start, txtZzrq=end)
        elif catalog == "scsj_fund_jjgm":
            args.update(TABKEY="tab1",jjlb="ETF",txtDm=code,txtStart=start,txtEnd=end)
        else:
            args.update(TABKEY="tab1", txtDm=code)
        url = SZ + "?" + urlencode(args)
        try:
            raw = get(url)
            observed = now()
            period = (start, end) if route is not None else None
            cols, rows, n, pages, boundary = _sz_rows(raw, code, catalog, page, query_period=period)
        except daily.SOURCE_ERRORS as error:
            error.requested_period = (url, start, end)
            raise
        if count not in (None, n):
            raise ValueError("深交所总数变化")
        count = n
        out = Batch([], raw)
        for row in rows:
            on, items = _sz_items(row, cols, code)
            if boundary and (on <= str(boundary)) != (catalog == ARCHIVE):
                raise ReportRouteMismatch("深交所基金栏交易日与本页归档分界不符")
            if on in seen:
                raise ValueError("深交所分页重叠")
            seen.add(on)
            fetched += 1
            if not start <= on <= end:
                if catalog != "fund_jjjz":
                    raise ValueError("深交所明细日期超出请求区间")
                continue
            data = {}
            for label, value in items.items():
                key = factor = None
                if label in (
                    "单位净值(元)",
                    "单位基金净值(元)",
                    "单位净值(元/份)",
                    "基金份额净值(元)",
                    "基金单位净值(元)",
                    "基金份额净值(元/份)",
                ):
                    key, factor = "nav", 1
                if catalog in (ARCHIVE, CURRENT) and label in ("开盘", "最高", "最低"):
                    key, factor = {"开盘":"open", "最高":"high", "最低":"low"}[label], 1
                if label in ("收盘价(元)", "今收(元)", "收盘(元)") or catalog in (ARCHIVE,CURRENT) and label=="今收":
                    key, factor = "close", 1
                if label in ("基金份额(万份)", "总份额(万份)", "基金总份额(万份)", "期末份额(万份)", "份额(万份)", "规模(万份)", "基金规模(万份)"):
                    key, factor = "shares", 10000
                if label in ("基金份额(份)", "基金总份额(份)", "总份额(份)"):
                    key, factor = "shares", 1
                if label in ("成交量(份)", "成交量(万份)"):
                    key, factor = "volume", 10000 if "万" in label else 1
                if label in ("成交额(元)", "成交金额(元)", "成交额(万元)", "成交金额(万元)"):
                    key, factor = "amount", 10000 if "万" in label else 1
                if key:
                    v = _amount(value, factor, positive=key in ("open", "high", "low", "close", "nav"))
                    if v is not None:
                        data[key] = v
            if all(k in data for k in ("open", "high", "low", "close")):
                op, hi, lo, close = (numeric(data[k]) for k in ("open","high","low","close"))
                if not lo <= min(op,close) <= max(op,close) <= hi:
                    for field in ("open", "high", "low", "close"):
                        del data[field]
                    out.problem("price", catalog, on, on, "深交所行情高低价不符")
            if catalog in (ARCHIVE, CURRENT) and "close" in data:
                if (value := _sz_price_reference(items)) is not None:
                    data["price_reference"] = value
            if "close" in data or "amount" in data:
                data["trade_currency"] = currency_code(items.get("交易币种") or items.get("交易货币")) or "CNY"
            if "nav" in data:
                if unit := currency_code(items.get("净值币种") or items.get("净值计价币种")):
                    data["nav_currency"] = unit
            if not data:
                out.problem("nav" if catalog in ("1833", "fund_jjjz") else catalog,
                            catalog, on, on, "报表字段或单位待核")
                continue
            pub = next((items[k] for k in ("披露日期", "公告日期", "公布日期") if items.get(k)), None)
            public = _date(pub) if pub else clicked
            if on <= public <= clicked:
                record = fact("exchange_nav" if catalog=="1833" else "daily", on, public, url, data, first_seen=not pub)
                record["check_revision"] = bool(pub)
                out.append(record)
            else:
                out.problem(catalog, url, on, on, "披露日与资料日期或观察日不符")
        valid_pages = valid_pages and not out.issues
        if page >= pages and fetched != count:
            raise ValueError("深交所记录不完整")
        if boundary is not None and page >= pages and valid_pages:
            route.cutoff = boundary
            out.archive_evidence = (boundary, url, observed)
        yield out, ""
        if page >= pages:
            break


def notice_pages(get, sid, left, right):
    """读取该代码、披露日期区间的全部公告页，空页也保留响应。"""
    code = sid[:6]
    if sid.endswith(".SH"):
        params = dict(SECURITY_CODE=code, TITLE="", ORG_BULLETIN_TYPE="", OTHER_TYPE="",
                      START_DATE=left, END_DATE=right, type="inParams")
        for url, raw, items in _sse_list(get, ANN, params):
            meta = json.loads(raw)["pageHelp"]
            count = int(meta["total"])
            if meta.get("pageCount") is not None and int(meta["pageCount"]) != (count + PAGE-1)//PAGE:
                raise ValueError("上交所公告报告的总页数不符")
            rows = []
            for item in items:
                link = urljoin("https://www.sse.com.cn", item.get("URL", ""))
                if (str(item.get("SECURITY_CODE", "")).strip() != code or not official_url(link, sid)
                        or not urlsplit(link).path.startswith("/disclosure/fund/announcement/")):
                    raise ValueError("上交所公告身份无法核实")
                rows.append((_date(item["SSEDATE"]), item["TITLE"], link))
            yield url, raw, rows, count
    else:
        page, total = 1, None
        while True:
            raw = get(ANNOUNCEMENTS, {"stock":[code], "channelCode":["etfNotice_disc"],
                                      "seDate":[left, right], "pageNum":page, "pageSize":100})
            count, items = SzseReports.index_page(raw, page)
            if total not in (None, count) or not 0 <= count <= 30000 or len(items) != min(100, max(0, count-(page-1)*100)):
                raise ValueError("深交所公告分页不完整")
            rows = []
            for item in items:
                codes = item.get("secCode")
                if not isinstance(codes,list) or codes.count(code) != 1:
                    raise ValueError("深交所公告身份无法核实")
                rows.append((_date(item["publishTime"][:10]), item["title"], announcement_pdf_url(item["attachPath"])))
            yield ANNOUNCEMENTS, raw, rows, count
            total = count
            if page * 100 >= count:
                break
            page += 1


def checked_notice_pages(get, sid, left, right):
    seen = set()
    total = None
    for page in notice_pages(get, sid, left, right):
        _, _, rows, total = page
        for public, title, url in rows:
            if not left <= public <= right or not title or not official_url(url, sid) or url in seen:
                raise ValueError("公告日期、身份或分页重复")
            seen.add(url)
        yield page
    if len(seen) != total:
        raise ValueError("公告总数与逐页明细不符")


def complete_notice_pages(get, sid, left, right):
    return list(checked_notice_pages(get, sid, left, right))


class OfficialSources:
    """输出分批原件/事实及单项缺口；部分渠道失败不影响其他栏目。"""

    def _collect(self, store, fund, job, old, stop, get):
        code = fund["code"]
        sid = fund["id"]
        clicked = job["clicked"][:10]
        start, end = job["start"], job["end"]
        kinds = job.get("console_kinds")
        selections = set(kinds or ("price", "shares", "nav", "holdings", "scale"))
        start = max(start, fund.get("established") or start)
        for row in old:
            established = row["data"].get("established") if row["kind"] == "profile" else None
            if established:
                start = max(start, established)
        listed = max(start, fund.get("listed_on") or start)
        currency_evidence = list(old)
        prior_pcf = []
        saved_events = {}
        # 解析器扩充后重新读取已有原件。分项曾成功保存不等于整份报告已用新版解析过。
        with store.db.read() as c:
            local_reports = {r["url"]: r for r in legacy.reports(c, sid)}
            receipts = store.read(c, "etf-documents:" + sid) or {}
            if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='etf_query_fact'").fetchone():
                if sid.endswith(".SH") and "nav" in selections:
                    locator = pcf_locator(sid)
                    prior_pcf = list(c.execute("""
                        SELECT original_id, COALESCE(MIN(CASE WHEN kind='daily' THEN public_day END), MIN(public_day))
                        FROM etf_query_fact WHERE fund=? AND source=? AND original_id IS NOT NULL
                        GROUP BY original_id HAVING MAX(kind='daily' AND json_extract(payload,'$.nav_currency') IS NOT NULL)=0
                        ORDER BY MIN(ordinal)""",(sid,locator)))
                archived = c.execute("""SELECT as_of, public_day, source, original_id, kind FROM etf_query_fact
                                        WHERE fund=? AND original_id IS NOT NULL AND kind IN ('portfolio','holders','profile')
                                        ORDER BY ordinal""", (sid,))
                notices_by_url = {r["source"]: r["data"] for r in old if r["kind"] == "notice"}
                for url, public, doc in c.execute("""SELECT source,public_day,original_id FROM etf_query_fact
                        WHERE fund=? AND kind='event' AND original_id IS NOT NULL
                        AND (json_extract(payload,'$.type')!='split' OR json_extract(payload,'$.factor') IS NOT NULL)
                        ORDER BY ordinal""", (sid,)):
                    if url in notices_by_url:
                        saved_events[url, public, notices_by_url[url]["title"]] = doc
                for on, public, source, doc, kind in archived:
                    url = source.split("#")[0]
                    if not urlsplit(url).path.lower().endswith(".pdf"):
                        continue
                    title = notices_by_url.get(url, {}).get("title", "")
                    period = report_period(title) or (on if kind in ("portfolio", "holders") else None)
                    if period or "基金产品资料概要" in title:
                        local_reports.setdefault(url,dict(url=url, doc=doc, public=public, title=title, period=period))
        daily_read = False
        # 沪市整段日 K 先发布；查询者在较慢的报告和逐日份额回填期间即可读图。
        if sid.endswith(".SH") and "price" in selections:
            yield from daily.sync(store, fund, job, old, stop, get, start, listed, {"price"})
            selections.remove("price")

        def read_daily():
            if sid.endswith(".SH"):
                if "nav" in selections:
                    url = pcf_locator(sid)
                    for original, first_seen in prior_pcf:
                        if stop.is_set():
                            raise InterruptedError
                        try:
                            prior = Originals(store.db).get(original)
                            rows = pcf_rows(prior, code, start, end, min(first_seen, clicked), url, currency_evidence,
                                            bound_public=first_seen)
                            restored = [r for r in rows if r["kind"] == "daily"]
                            currency_evidence.extend(restored)
                            yield Batch(restored, prior), ""
                        except (ValueError, KeyError, OSError) as error:
                            yield Batch([], None).problem("nav", url, first_seen, first_seen, "已存申赎清单原件待核", error=error, stage="parse")
                    current = any(r["kind"] == "daily" and r["source"] == url and r["date"] == end
                                  and r["public"] == clicked and r["data"].get("nav") is not None for r in currency_evidence)
                    if not current:
                        try:
                            raw = get(url)
                            yield Batch(pcf_rows(raw, code, start, end, clicked, url, currency_evidence), raw), ""
                        except InterruptedError:
                            raise
                        except daily.SOURCE_ERRORS as error:
                            yield Batch([], None).problem("nav", url, end, clicked, "最新申赎清单净值待补", error=error)
            yield from daily.sync(store, fund, job, old, stop, get, start, listed, selections)

        if "holdings" in selections:
            saved = set()
            extracted = defaultdict(set)
            for row in old:
                url = row["source"].split("#")[0]
                if url in receipts:
                    identity = row["kind"]
                    extracted[url].update((identity, key) for key, value in row["data"].items() if value)
                    if identity == "portfolio" and any(v.get("weight") is not None for v in row["data"].get("assets", [])):
                        extracted[url].add(("portfolio", "net_asset_weights"))
            for url, receipt in receipts.items():
                if not kinds and receipt.get("selection") == "holdings":
                    local_reports[url] = receipt
                    continue
                quarterly = "季度报告" in receipt["title"]
                version = QUARTERLY_VERSION if quarterly else PARSER_VERSION
                required = {("share_review","basis"), ("daily","nav"), ("portfolio", "net_asset_weights"),
                            ("portfolio", "positions"), ("portfolio", "industries")}
                if not quarterly:
                    required.update({("holders","institution"), ("holders","personal")})
                if not receipt.get("period"):
                    required = {("profile","benchmark_name"), ("profile","tracking_index")}
                older_complete = receipt["version"] < version and required <= extracted[url]
                if receipt["version"] == version or older_complete:
                    saved.add(url)
                else:
                    local_reports[url] = receipt
            def parse(raw, item):
                nonlocal start, listed
                period, public, url, title = (item[k] for k in ("period", "public", "url", "title"))
                if period:
                    out = extract_report(raw, sid, period, public, url)
                else:
                    from .profile import extract_profile
                    out = extract_profile(raw, sid, public, url, title)
                if not out:
                    raise ValueError("产品文件身份或数据待核")
                for row in out:
                    if row["kind"] != "profile":
                        continue
                    established = row["data"].get("established")
                    if established and established <= clicked:
                        start = max(start, established)
                    listed = max(start, listed, row["data"].get("listed") or start)
                out = [r for r in out if start <= (r["data"]["end"] if r["kind"] == "share_review" else r["date"])
                       and start <= r["public"]]

                currency_evidence.extend(r for r in out if r["kind"] in ("profile","daily"))
                version = QUARTERLY_VERSION if "季度报告" in title else PARSER_VERSION
                stamp = dict(url=url,period=period,public=public,title=title,version=version)
                if period and ("年度报告" in title or "中期报告" in title):
                    from .payouts import report_evidence
                    try:
                        stamp["payout_evidence"] = report_evidence(raw)
                    except (ValueError, KeyError, OSError, PSException, PdfminerException):
                        pass  # 分配段落缺失只影响待定位的分红。
                return Batch(out, raw, stamp)

            for url, item in sorted(local_reports.items(), key=lambda x: x[1]["public"], reverse=True):
                if stop.is_set():
                    raise InterruptedError
                if (kinds is None or item["period"]) and start <= item["public"] <= clicked and url not in saved:
                    try:
                        batch = parse(Originals(store.db).get(item["doc"]), item)
                        if item["title"]:
                            batch.append(fact("notice", item["period"] or item["public"], item["public"], url,
                                              {"title":item["title"], "type":"定期报告" if item["period"] else "基金公告"}))
                        if batch and batch[0]["date"] >= start:
                            yield batch, ""
                        saved.add(url)
                    except (ValueError, KeyError, OSError, PSException, PdfminerException) as error:
                        yield Batch([], None).problem("holdings", url, item["public"], item["public"],
                            "已有产品文件原表待核", error=error, stage="parse")

            with store.db.read() as c:
                segments = checkpoints(c, sid)
            indexed = {r["source"]:r for r in old if r["kind"] == "notice"}
            old_notices = {url: {"notice"} for url in indexed}
            seen_notices = {(r["source"], r["public"], r["data"].get("title")) for r in old if r["kind"] == "notice"}
            feed = "reports" if kinds else "notices"
            from .share_review import index_reviews, read_event, review_ranges
            if not kinds:
                # 旧目录完整时只读确实缺参数、仍可能影响近期结果的实施文件。
                from .payouts import payout_bounds
                from .view import payout_documents
                with store.db.read() as c:
                    documents = payout_documents(c, sid, clicked)
                limits = payout_bounds(old, documents=documents, database=store.db)
                recent = trading_dates(max(listed, (date.fromisoformat(end)-timedelta(days=400)).isoformat()), end)
                recent_start = recent[-251:][0] if recent else end
                active_events = set()
                for review in review_ranges([r for r in old if r["kind"] == "share_review"]):
                    for public, url, title in review.get("income_pending", ()):
                        bound, located = limits.get(url, (end, False))
                        if not located and bound >= recent_start:
                            active_events.add((url, public, title))
                    pending = review.get("pending_from")
                    if pending and review.get("pending_until", end) >= recent_start:
                        from .share_review import SPLIT, _title
                        active_events.update((url, pending, row["data"]["title"]) for url,row in indexed.items()
                                             if row["public"] == pending and SPLIT.search(_title(row["data"]["title"])))
                for url, public, title in sorted(active_events, key=lambda item:item[1], reverse=True):
                    if (url, public, title) in saved_events:
                        continue
                    if stop.is_set():
                        raise InterruptedError
                    try:
                        event = read_event(get, sid, public, title, url)
                        saved_events[url, public, title] = sha256(event.raw).hexdigest()
                        yield event, ""
                    except InterruptedError:
                        raise
                    except (StockError, ValueError, KeyError, OSError, PSException, PdfminerException) as error:
                        yield Batch([], None).problem("event", url, public, public, "已登记的事件原件待补", error=error)
                        if isinstance(error, StockError) and error.stops_source:
                            break
            failures = 0
            resumed = False
            # 先核对足够覆盖60个交易日的最近公告，再进入长历史逐日回补。
            recent = (date.fromisoformat(end)-timedelta(days=110)).isoformat()
            for left, right in months(start, clicked):
                if not daily_read and right < recent:
                    yield from read_daily()
                    daily_read = True
                if right < start:
                    break  # 本轮产品资料可能刚核实了成立日。
                left = max(start, left)
                month_start = left
                prior = segments.get((feed, left))
                pending_docs = set(prior[3].get("documents", ())) if prior else set()
                for url in sorted(pending_docs.copy(), key=lambda u:indexed.get(u,{}).get("public",""), reverse=True):
                    if stop.is_set():
                        raise InterruptedError
                    notice = indexed.get(url)
                    if not notice:
                        continue
                    if url not in saved:
                        public, title = notice["public"], notice["data"]["title"]
                        try:
                            yield parse(get(url), dict(url=url,period=report_period(title),public=public,title=title)), ""
                            saved.add(url)
                        except InterruptedError:
                            raise
                        except (StockError, ValueError, KeyError, OSError, PSException, PdfminerException) as error:
                            yield Batch([], None).problem("holdings", url, public, public, "已登记的产品文件待补", error=error)
                            continue
                    pending_docs.discard(url)
                if not needs_period(segments, feed, left, right, clicked, old_notices):
                    if prior and pending_docs != set(prior[3].get("documents", ())):
                        receipt = Batch([], None)
                        receipt.checkpoint = (feed, left, prior[0], {}, {"documents": sorted(pending_docs)} if pending_docs else {})
                        yield receipt, ""
                    continue
                if (prior and not (prior[3].keys() - {"documents"}) and prior[0]
                        and all(url in old_notices for url in prior[2].get("notice", ()))):
                    # 上次在最后一个披露日内查的目录须包括该日后来发布的公告。
                    after = date.fromisoformat(prior[0])
                    if prior[1][:10] > prior[0]:
                        after += timedelta(days=1)
                    left = min(right, max(left, after.isoformat()))
                pages, disclosed = [], []
                try:
                    for page in checked_notice_pages(get, sid, left, right):
                        pages.append(page)
                        _, index_raw, entries, _ = page
                        new_notices = Batch([], index_raw)
                        for public, title, url in entries:
                            if stop.is_set():
                                raise InterruptedError
                            period = report_period(title)
                            if kinds is not None and not period or public < start:
                                continue
                            product = "基金产品资料概要" in title and not any(
                                w in title for w in ("提示性", "摘要", "关于", "更正公告"))
                            if ((period or product and kinds is None) and url not in saved and url not in pending_docs
                                    and urlsplit(url).path.lower().endswith(".pdf")):
                                try:
                                    batch = parse(get(url), dict(url=url, period=period, public=public, title=title))
                                    if batch:
                                        yield batch, ""
                                    saved.add(url)
                                except InterruptedError:
                                    raise
                                except (StockError, ValueError, KeyError, OSError, PSException, PdfminerException) as error:
                                    pending_docs.add(url)
                                    yield Batch([], None).problem("holdings" if period else "profile", url,
                                        period or public, period or public, "产品文件原表待补", error=error)
                            if (period or public) >= start:
                                disclosed.append(url)
                                if (url, public, title) not in seen_notices:
                                    notice = fact("notice", period or public, public, url,
                                                  {"title":title, "type":"定期报告" if period else "基金公告"})
                                    new_notices.append(notice)
                                    seen_notices.add((url, public, title))
                        if new_notices:
                            yield new_notices, ""
                    if not kinds and left <= end:
                        for batch in index_reviews(get, sid, left, min(right, end), clicked, pages, saved_events=saved_events):
                            yield batch, ""
                    receipt = Batch([], None)
                    receipt.checkpoint = (feed, month_start, right, {"notice":disclosed},
                                          {"documents": sorted(pending_docs)} if pending_docs else {})
                    yield receipt, ""
                    failures = 0
                except InterruptedError:
                    raise
                except daily.SOURCE_ERRORS as error:
                    source = SSE if sid.endswith(".SH") else ANNOUNCEMENTS
                    yield Batch([], None).problem(feed, source, left, right, f"{left} 至 {right} 公告及定期报告索引待补", error=error)
                    failures += 1
                    if isinstance(error, StockError) and error.stops_source:
                        break
                    if failures >= 3:
                        if resumed or job.get("slot"):
                            break
                        if not daily_read:
                            yield from read_daily()
                            daily_read = True
                        resumed = True
        if not daily_read:
            yield from read_daily()

    def collect(self, store, fund, job, old, stop):
        from . import benchmark

        sid = fund["id"]
        reader = StockSource(store.db.root, hosts=HOSTS, before_send=job.get("reserve"))
        requests = SourceRequests(stop, store=store if job.get("reserve") else None, check_writes=job.get("check_writes"))
        source = manager.for_company(fund.get("manager"))

        def get(url, body=None, *, benchmark=False, form=None):
            if stop.is_set():
                raise InterruptedError
            key = (url, json.dumps(body or form, sort_keys=True))
            if source and urlsplit(url).hostname in manager.HOSTS and not benchmark and body is None:
                return requests.run(urlsplit(url).hostname, lambda: manager.read_request(reader, source, sid, url, form), key=key)
            is_kline = sid.endswith(".SH") and daily.kline_matches(url, sid)
            if benchmark:
                allowed = benchmark_index(url) in (ETF_MANUAL_DAY_K if job.get("manual_benchmark") else ETF_DAY_K)
            else:
                allowed = official_url(url, sid) or is_kline or pcf.file_matches(url, sid)
            if form is not None or not allowed:
                raise ValueError("来源地址不属于该交易所")
            return requests.run(urlsplit(url).hostname, lambda: reader.read_url(
                url, 20 * 1024 * 1024 if url.lower().endswith(".pdf") else 4 * 1024 * 1024, json_body=body
            ), key=key)

        known = list(old)
        nav_failures = set()
        for rows, note in self._collect(store, fund, job, old, stop, get):
            known.extend(rows)
            nav_failures.update(issue["kind"] for issue in getattr(rows, "issues", ())
                                if issue["stage"] in ("request", "parse", "mapping"))
            yield rows, note
        if job.get("console_kinds"):
            return
        established = [r["data"]["established"] for r in known if r["kind"]=="profile" and r["data"].get("established")]
        if established:
            job = dict(job,start=max(job["start"],max(established)))
        begin = max(job["start"], fund.get("listed_on") or job["start"])
        sessions = trading_dates(begin, job["end"]) if begin <= job["end"] else ()
        if sid.endswith(".SZ"):
            files = {r["date"] for r in old if r["kind"]=="pcf"}
            for batch, note in pcf.history(get,store,sid,begin,job["clicked"][:10],old,stop,manual=not job.get("slot")):
                known.extend(batch)
                files.update(r["date"] for r in batch if r["kind"]=="pcf")
                yield batch, note
            yield [], f"深市申赎清单已存 {len(files)} 个清单日"
        else:
            yield [], "沪市申赎清单按最新原件读取，逐日历史清单覆盖待核"
        from .download import display_facts
        visible = list(display_facts(known, sid))
        fields = defaultdict(set)
        for row in visible:
            if row["kind"] == "daily":
                fields[row["date"]].update(k for k,v in row["data"].items() if v is not None)
        for label, required in (("完整日行情", PRICE_FIELDS), ("日终份额", ("shares",))):
            dates = sorted(on for on, values in fields.items() if set(required) <= values)
            if dates:
                yield [], f"{label}实存 {len(dates)} 日（{dates[0]} 至 {dates[-1]}）"
            gaps = [on for on in sessions if not set(required) <= fields[on]]
            if gaps:
                yield Batch([], None).problem("price" if required == PRICE_FIELDS else "shares",
                    "交易所日频资料", gaps[0], gaps[-1], f"{label}缺 {len(gaps)} 个交易日", code="history_incomplete", stage="coverage")
            elif sessions:
                yield [], f"{label}已覆盖目标内 {len(sessions)} 个交易日，最新 {sessions[-1]}"
        for key, label in (("nav","单位净值"), ("cumulative_nav","累计净值")):
            dates = sorted(on for on in fields if job["start"] <= on <= job["end"] and key in fields[on])
            if dates:
                yield [], f"{label}已存 {len(dates)} 个披露日（{dates[0]} 至 {dates[-1]}），目标截至 {job['end']}"
            elif key == "cumulative_nav" and (not source or key not in source.fields(sid)):
                yield Batch([], None).problem(key, "管理人官网", begin, job["end"],
                    f"该份额类别的{label}来源未接入", code="source_not_connected", stage="mapping")
            elif not nav_failures.intersection(("nav", "exchange_nav", "manager_nav", key)):
                yield Batch([], None).problem(key, "基金净值披露", begin, job["end"],
                    f"本地尚缺{label}，披露状态待核", code="history_incomplete", stage="coverage")
        if sid.endswith(".SH"):
            scale_days = sorted(on for on in fields if begin <= on <= job["end"] and "reported_size_cny" in fields[on])
            yield [], (f"上交所人民币规模已存 {len(scale_days)} 日（{scale_days[0]} 至 {scale_days[-1]}）"
                       if scale_days else "目标内尚无上交所人民币规模原值")
        portfolio = max((r for r in known if r["kind"] == "portfolio"), default=None,
                        key=lambda r: (r["date"], r["public"]))
        from .identity import money_market
        if money_market(fund) and not (portfolio and portfolio["data"].get("positions")):
            yield Batch([], None).problem("top_stock_weight", "基金类型", begin, job["end"],
                "货币市场基金的股票重仓及股票行业分布不适用", code="inapplicable", stage="calculation")
        elif portfolio and portfolio["data"].get("no_stocks") is True:
            yield Batch([], None).problem("top_stock_weight", portfolio["source"], portfolio["date"], portfolio["date"],
                "本期报告明确无股票持仓，股票重仓合计不适用", code="inapplicable", stage="calculation")
        yield from benchmark.history(lambda url:get(url,benchmark=True), fund, job, known, stop)
        # 用与详情相同的窗口、公告和普通日估算规则说明实际缺项。
        if sessions and not any(values.intersection(("nav", "total_return_index")) for values in fields.values()):
            recent = sessions[-60:]
            yield Batch([], None).problem("fund_return", "基金收益窗口", recent[0], recent[-1],
                MISSING_RETURN_SERIES, code="missing_input", stage="calculation")
        elif visible:
            from itertools import groupby
            from .payouts import payout_bounds
            from .view import notice_coverage, payout_documents, project
            cutoff = job["clicked"][:10]
            with store.db.read() as c:
                catalog_day = store.etf_catalog(c)[0].get("as_of")
                notices = notice_coverage(checkpoints(c, sid))
                documents = payout_documents(c, sid, cutoff)
            page = project(fund, catalog_day, visible, {}, estimates=True, today=date.fromisoformat(cutoff),
                           notice_segments=notices, payout_limits=payout_bounds(visible, documents=documents, database=store.db))
            for reason, group in groupby(page["rows"], key=lambda row: row.get("return_issue")):
                if reason:
                    dates = [row["date"] for row in group]
                    yield Batch([], None).problem("fund_return", "基金收益窗口", dates[0], dates[-1],
                        reason, code="missing_input", stage="calculation")
