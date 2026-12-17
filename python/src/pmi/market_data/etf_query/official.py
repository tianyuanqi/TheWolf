"""单只 ETF 的交易所数据通道，仅在显式下载任务内访问白名单来源。"""

from __future__ import annotations

from functools import lru_cache
from hashlib import sha256
from itertools import groupby

from collections import defaultdict
from datetime import date, timedelta
import json
from urllib.parse import urljoin, urlsplit

from pdfminer.psexceptions import PSException
from pdfplumber.utils.exceptions import PdfminerException

from pmi.market_data import run_log
from pmi.market_data.index_catalog import ETF_DAY_K, ETF_MANUAL_DAY_K
from .history import PRICE_FIELDS, checkpoints, months, needs_period, trading_dates
from . import daily, manager, pcf
from .performance import MISSING_RETURN_SERIES, currency_code, daily_rows, performance_window
from pmi.market_data.stock_lookup.sources import SourceRequests, StockSource, StockError
from pmi.market_data.stock_lookup.szse import (
    ANNOUNCEMENTS, SzseReports, announcement_pdf_url,
)
from pmi.market_data.storage.originals import Originals
from . import legacy
from .reports import extract_report, numeric, report_period

from .receipts import Batch, PAGE, SSE, _date, _amount, _params, _sse_list, fact, sse_page
from .szse_daily import ARCHIVE, CURRENT, SZ, _sz_records, _sz_rows, saved_sz_price_references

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
PARSER_VERSION = 4
QUARTERLY_VERSION = 6


@lru_cache(maxsize=2048)
def benchmark_index(url: str) -> str | None:
    """只有已登记人民币价格指数可从这条独立行情通道取数。"""
    u = urlsplit(url)
    if u.scheme != "https" or u.netloc != "yunhq.sse.com.cn:32042" or u.fragment:
        return None
    for index in ETF_MANUAL_DAY_K.values():
        if u.path == "/v1/sh1/dayk/" + index.code:
            return index.index_id
    return None


@lru_cache(maxsize=2048)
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


def pcf_locator(sid):
    return _params(PCF, dict(FUNDID2=sid[:6]))


def _notice_entries(sid: str, items: list) -> list[tuple[str, str, str]]:
    """按挂牌市场核对每条公告归属，保留披露日期、原题及官方链接。"""
    code = sid[:6]
    rows = []
    for item in items:
        if sid.endswith(".SH"):
            link = urljoin("https://www.sse.com.cn", item.get("URL", ""))
            if (str(item.get("SECURITY_CODE", "")).strip() != code or not official_url(link, sid)
                    or not urlsplit(link).path.startswith("/disclosure/fund/announcement/")):
                raise ValueError("上交所公告身份无法核实")
            rows.append((_date(item["SSEDATE"]), item["TITLE"], link))
        else:
            codes = item.get("secCode")
            if not isinstance(codes, list) or codes.count(code) != 1:
                raise ValueError("深交所公告身份无法核实")
            rows.append((_date(item["publishTime"][:10]), item["title"], announcement_pdf_url(item["attachPath"])))
    return rows


def stored_notice_entries(sid: str, raw: bytes) -> list[tuple[str, str, str]]:
    """复核原件中的公告行。单页只能证明行内容，覆盖区间另取完整查询回执。"""
    doc = json.loads(raw)
    if sid.endswith(".SH"):
        meta = doc["pageHelp"]
        page, size = int(meta["pageNo"]), int(meta["pageSize"])
        if page < 1 or size < 1:
            raise ValueError("上交所公告分页参数无效")
        count, items = sse_page(doc, ANN, page, size)
        if meta.get("pageCount") is not None and int(meta["pageCount"]) != (count + size - 1) // size:
            raise ValueError("上交所公告报告的总页数不符")
    else:
        page, size = doc.get("pageNum", 1), doc.get("pageSize", 100)
        if type(page) is not int or type(size) is not int or page < 1 or size < 1:
            raise ValueError("深交所公告分页参数无效")
        _, items = SzseReports.index_page(raw, page, size=size)
    return _notice_entries(sid, items)


def notice_pages(get, sid, left, right):
    """读取该代码、披露日期区间的全部公告页，空页也保留响应。"""
    code = sid[:6]
    if sid.endswith(".SH"):
        params = dict(SECURITY_CODE=code, TITLE="", ORG_BULLETIN_TYPE="", OTHER_TYPE="",
                      START_DATE=left, END_DATE=right, type="inParams")
        for url, raw, items in _sse_list(get, ANN, params, page_size=PAGE):
            meta = json.loads(raw)["pageHelp"]
            count = int(meta["total"])
            if meta.get("pageCount") is not None and int(meta["pageCount"]) != (count + PAGE-1)//PAGE:
                raise ValueError("上交所公告报告的总页数不符")
            yield url, raw, _notice_entries(sid, items), count
    else:
        # ETF 与上市公司公告共用解析器，分页按本通道发出的请求核验。
        page, total, page_size = 1, None, 100
        while True:
            raw = get(ANNOUNCEMENTS, {"stock":[code], "channelCode":["etfNotice_disc"],
                                      "seDate":[left, right], "pageNum":page, "pageSize":page_size})
            count, items = SzseReports.index_page(raw, page, size=page_size)
            if total not in (None, count) or not 0 <= count <= 30000:
                raise ValueError("深交所公告分页不完整")
            yield ANNOUNCEMENTS, raw, _notice_entries(sid, items), count
            total = count
            if page * page_size >= count:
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


def _flow_coverage(rows, sessions):
    """盘点更新目标内的可比份额、同日净值与折算依据。只报告缺口，不安排补取。"""
    if not sessions:
        return
    target = [r for r in rows if sessions[0] <= r["date"] <= sessions[-1]]
    comparable = [r for r in target if r["raw_change"] is not None]
    if not comparable:
        return  # 缺份额及刚上市没有基准日由日值覆盖检查说明。
    verified = sum(r["conversion_status"] == "verified" for r in comparable)
    complete = sum(r["conversion_status"] == "verified" and r["flow"] is not None for r in comparable)
    yield [], (f"相邻份额可比较 {len(comparable)} 日，折算已核实 {verified} 日，"
               f"同时具备同日单位净值 {complete} 日")
    # 单只页可显示普通日估算。单列影响当日和此前 60 日基线的缺口，不能算成已核验。
    window = sessions[-61:]
    recent = [r for r in target if r["date"] >= window[0]]
    ready = sum(r["conversion_status"] == "verified" and r["flow"] is not None for r in recent)
    yield [], f"{window[0]} 至 {window[-1]}，相邻份额、同日净值和折算依据齐备 {ready}/{len(window)} 日"

    def review_issue(row):
        if row["raw_change"] is None or row["conversion_status"] == "verified":
            return None
        return row["change_issue"] or "折算依据不足，单只页暂按比例 1 估算"

    for reason, group in groupby(recent, key=review_issue):
        if reason:
            dates = [row["date"] for row in group]
            yield Batch([], None).problem("share_review", "份额折算核验", dates[0], dates[-1],
                reason, code="missing_input", stage="coverage")
    def missing_nav(row):
        return row["raw_change"] is not None and (row["nav"] is None or not row["nav_currency"])

    for missing, group in groupby(recent, key=missing_nav):
        if missing:
            dates = [row["date"] for row in group]
            yield Batch([], None).problem("nav", "净申赎估算", dates[0], dates[-1],
                f"有相邻份额，缺同日单位净值或币种 {len(dates)} 日", code="missing_input", stage="coverage")


class OfficialSources:
    """输出分批原件/事实及单项缺口；部分渠道失败不影响其他栏目。"""

    def _collect(self, store, fund, job, old, stop, get):
        code = fund["code"]
        sid = fund["id"]
        clicked = job["clicked"][:10]
        start, end = job["start"], job["end"]
        kinds = job.get("console_kinds")
        selections = set(kinds or ("price", "shares", "nav", "holdings", "scale"))
        known_inception = bool(fund.get("established"))
        start = max(start, fund.get("established") or start)
        for row in old:
            established = row["data"].get("established") if row["kind"] == "profile" else None
            if established:
                known_inception = True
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

            # 已有净值且起点已核准的增量任务，先按原范围补日值，再重读旧报告。
            # 首单仍先核实成立日与上市日。控制台沿用预览限定的栏目和日期。
            daily_first = (kinds is None and known_inception and fund.get("listed_on")
                           and any(r["kind"] in ("manager_nav", "exchange_nav") and r["data"].get("nav") is not None
                                   for r in old))
            for url, item in sorted(local_reports.items(), key=lambda x: x[1]["public"], reverse=True):
                if stop.is_set():
                    raise InterruptedError
                if (kinds is None or item["period"]) and start <= item["public"] <= clicked and url not in saved:
                    if daily_first and not daily_read:
                        yield from read_daily()
                        daily_read = True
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
        def before_send(host):
            if job.get("reserve"):
                job["reserve"](host)
            run_log.event("source.send", asset=sid, host=host)

        reader = StockSource(store.db.root, hosts=HOSTS, before_send=before_send)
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
            pending = daily.pending_shares(url, sid, job)
            return requests.run(urlsplit(url).hostname, lambda: reader.read_url(
                url, 20 * 1024 * 1024 if url.lower().endswith(".pdf") else 4 * 1024 * 1024, json_body=body
            ), key=key, pending=pending)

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
        from .fact_selection import display_facts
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
        # 在本次已收到及已存资料上核对，既有公告月账不用重新发请求。
        rows = []
        if visible:
            from .payouts import payout_bounds
            from .view import notice_coverage, payout_documents, prepare_daily
            cutoff = job["clicked"][:10]
            with store.db.read() as c:
                catalog_day = store.etf_catalog(c)[0].get("as_of")
                notices = notice_coverage(checkpoints(c, sid))
                documents = payout_documents(c, sid, cutoff)
                share_days = {on for on, values in fields.items() if "shares" in values}
                adjustments = legacy.confirmed_adjustments(c, sid, share_days)
            # 折算只用于核对最后的回执。它不能参与采集去重或证明旧池份额已下载。
            reviewed = sorted([*adjustments, *visible], key=lambda row: row["public"]) if adjustments else visible
            ctx = prepare_daily(fund, catalog_day, reviewed, today=date.fromisoformat(cutoff), cutoff=cutoff,
                                estimates=True, dated_metrics=True, notice_segments=notices,
                                payout_limits=payout_bounds(visible, documents=documents, database=store.db))
            rows = daily_rows(ctx.sessions, ctx.daily, ctx.event_rows, ctx.flow_calendar, ctx.ranges,
                              estimates=True, fixed_nav=money_market(ctx.identity), price_reviews=ctx.price_reviews)
            yield from _flow_coverage(rows, sessions)
        if sessions and not any(values.intersection(("nav", "total_return_index")) for values in fields.values()):
            recent = sessions[-60:]
            yield Batch([], None).problem("fund_return", "基金收益窗口", recent[0], recent[-1],
                MISSING_RETURN_SERIES, code="missing_input", stage="calculation")
        elif rows:
            window, _ = performance_window(rows[-60:], ctx.daily, True)
            for reason, group in groupby(window, key=lambda row: row.get("return_issue")):
                if reason:
                    dates = [row["date"] for row in group]
                    yield Batch([], None).problem("fund_return", "基金收益窗口", dates[0], dates[-1],
                        reason, code="missing_input", stage="calculation")
