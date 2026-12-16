"""按上交所公开定期报告查询页的证券、日期和分页协议定位报告全文。"""

from pmi.market_data.history_config import history_years
from datetime import date
import json
import re
from urllib.parse import urlencode, urljoin, urlsplit, urlunsplit

from .exchange_inputs import ExchangeInputs
from .filing_pdf import currency_context, from_pages
from .filing_layout import with_layout
from .filing_identity import PERIODS, TITLE, verify_filing_pages
from .reports import readable_pdf, text_pages
from .sources import MAX_FILE, StockError, day, decode, invalid

QUERY_HOST = "query.sse.com.cn"
PDF_HOSTS = {"www.sse.com.cn", "static.sse.com.cn"}
REPORT_KINDS = ("finance", "annual", "interim")
PAGE_SIZE = 25
INDEX_LIMIT = 2 * 1024 * 1024
EDITION = re.compile(r"(?:全文)?(?:[（(](?:全文|A股(?:版)?|修订[版稿后]?|更正[版稿后]?|更新[版稿后]?)[）)])*")
# 已逐份核实为递延薪酬补充披露。保留公告索引，只在选取财务报表版本时排除。
PAY_SUPPLEMENTS = {
    ("000001.SZ", "2021-12-31", "https://disc.static.szse.cn/disc/disk03/finalpage/2022-08-13/93f5998e-eebe-42a3-ad07-dfef30a8b3d8.PDF"),
    ("000001.SZ", "2022-12-31", "https://disc.static.szse.cn/disc/disk03/finalpage/2023-08-04/37a7ff3b-2b6f-4c30-8994-5ed858aaad12.PDF"),
    ("000001.SZ", "2023-12-31", "https://disc.static.szse.cn/disc/disk03/finalpage/2024-12-06/bf44b022-7a32-42a3-960b-19aca4cc1ada.PDF"),
}


def page_counts(raw: bytes, page: int, size: int) -> dict:
    """只从失败的交易所公开响应提取诊断计数，缺失值保持未知。"""
    declared = received = None
    valid_total = False
    try:
        payload = re.sub(rb"^\w+\((.*)\);?$", rb"\1", raw.strip(), flags=re.S)
        data = json.loads(payload)
        if isinstance(data, list):
            info = data[0]["listInfo"]
            total, rows = info.get("totalElements"), info.get("content")
        elif "pageHelp" in data:
            total, rows = data["pageHelp"].get("total"), data.get("result")
        else:
            total, rows = data.get("announceCount"), data.get("data")
        if re.fullmatch(r"\d{1,8}", str(total)):
            declared = int(total)
            valid_total = type(total) is int
        received = len(rows) if isinstance(rows, list) else None
    except (UnicodeError, ValueError, KeyError, TypeError, IndexError, AttributeError, RecursionError):
        pass
    expected = None if declared is None else min(size, max(0, declared - (page-1)*size))
    return dict(page=page, declared=declared, expected=expected, received=received, valid_total=valid_total)


class RejectedPage(StockError):
    def __init__(self, reason: str, details: dict):
        self.details = details
        def display(key):
            value = details[key]
            return "未知" if value is None else str(value)
        super().__init__("stock_input_invalid",
                         f"{reason}（{details['begin']} 至 {details['end']} 第{details['page']}页，"
                         f"总数{display('declared')}、应收{display('expected')}、实收{display('received')}）")


def index_url(sid: str, begin: str, end: str, page: int, *, keyword="报告") -> str:
    params = {
        "isPagination": "true", "pageHelp.pageSize": PAGE_SIZE, "pageHelp.pageNo": page,
        "pageHelp.beginPage": page, "pageHelp.endPage": page, "pageHelp.cacheSize": 1,
        "productId": sid[:6], "securityType": "0101,120100,020100,020200,120200",
        "reportType2": "ALL", "reportType": "ALL", "keyWord": keyword, "beginDate": begin, "endDate": end,
        "jsonCallBack": "wolfStockReports",
    }
    return "https://" + QUERY_HOST + "/security/stock/queryCompanyBulletin.do?" + urlencode(params)


def pdf_url(value: str) -> str:
    """旧公告也有 HTTP 绝对链接。只请求交易所固定路径上的 HTTPS 原件。"""
    if not isinstance(value, str) or not value or any(c in value for c in ("\\", "%", "..")):
        raise invalid("报告全文地址无法核对")
    url = urlsplit(urljoin("https://www.sse.com.cn/", value))
    if (url.scheme not in ("http", "https") or url.netloc not in PDF_HOSTS or url.query or url.fragment
            or not re.fullmatch(r"/disclosure/listedinfo/announcement/[A-Za-z0-9_./-]+\.(?i:pdf)", url.path)):
        raise invalid("报告全文地址不属于已核对的上交所公告目录")
    return urlunsplit(("https", url.netloc, url.path, "", ""))


def index_page(raw: bytes, page: int) -> tuple[int, list]:
    raw = raw.strip()
    if raw.startswith(b"wolfStockReports("):
        raw = raw.removesuffix(b";").rstrip()
        if not raw.endswith(b")"):
            raise invalid("上交所公告分页响应不完整")
        raw = raw[len(b"wolfStockReports("):-1]
    data = decode(raw)
    pagination, rows = data.get("pageHelp"), data.get("result")
    if not isinstance(rows, list) or not isinstance(pagination, dict):
        raise invalid("上交所公告响应缺少记录或分页依据")
    numbers = [str(pagination.get(k)) for k in ("pageNo", "pageSize", "total", "pageCount")]
    if any(not re.fullmatch(r"[0-9]{1,8}", n) for n in numbers):
        raise invalid("上交所公告分页字段无效")
    actual, size, total, pages = map(int, numbers)
    expected = (total + PAGE_SIZE - 1) // PAGE_SIZE
    if (actual != page or size != PAGE_SIZE or pages not in ((0, 1) if total == 0 else (expected,))
            or page > max(1, expected) or len(rows) != min(PAGE_SIZE, max(0, total - (page - 1) * PAGE_SIZE))):
        raise invalid("上交所公告页码、总数和实际条数不一致")
    return total, rows


def disclosures_for_row(row: dict, sid: str, begin: str, end: str) -> list[dict]:
    if not isinstance(row, dict) or row.get("SECURITY_CODE") != sid[:6]:
        raise invalid("上交所公告记录与所选股票不一致")
    public = day(row.get("SSEDATE")).isoformat()
    title, issuer = row.get("TITLE"), row.get("SECURITY_NAME")
    if (not begin <= public <= end or not isinstance(title, str) or not title.strip() or not isinstance(row.get("URL"), str)
            or not isinstance(issuer, str) or not issuer.strip() or issuer.lower() == "null"):
        raise invalid("上交所公告的披露日、公司或标题无法核对")
    return filings_for_title(sid, public, issuer.strip(), title, lambda: pdf_url(row["URL"]))


def filings_for_title(sid, public, issuer, title, original_url) -> list[dict]:
    compact = "".join(title.split())
    if sid.endswith(".SH") and re.match(r"^[\[【]H股公告[\]】]", compact, re.I):
        return []
    compact = re.sub(r"^[\[【](?:定期报告|临时公告)[\]】]", "", compact)
    matches = list(TITLE.finditer(compact))
    if not matches:
        return []
    notice = any(label in compact for label in ("关于", "说明", "公告"))
    if notice and not any(label in compact for label in ("更正", "修订", "更新", "补充", "取消", "撤销", "撤回")):
        return []
    if not notice and any(label in compact for label in ("审计", "问询", "回复")):
        return []
    filings = {}
    for match in matches:
        tail = compact[match.end():]
        if notice and re.match(r"^[》）)]*(?:的)?(?:业绩说明会|业绩发布会|说明会|预约披露(?:时间|日期)|问询函)", tail):
            continue
        # “报告摘要的更正”只涉及摘要，“报告及摘要的更正”同时影响全文。
        if re.match(r"^[（(]?(?:摘要|英文|正文)", tail) and not re.search(r"(?:及|和|与|、)(?:其|报告)?全文", tail):
            continue
        kind, suffix = PERIODS[match[2]]
        period = match[1] + "-" + suffix
        if period > public:
            raise invalid("报告期晚于公告披露时间")
        result = dict(stock_id=sid, kind=kind, period_end=period, published_at=public,
                      issuer=issuer, title=title, evidence=original_url())
        if notice:
            result["issue"] = "报告存在变更公告，尚未确认对应的有效全文"
        elif not EDITION.fullmatch(tail):
            result["issue"] = "报告标题中的版本说明尚未核实"
        filings[period] = result
    if not notice and len(filings) > 1:
        raise invalid("公告涉及多份定期报告，版本对应关系尚未核实")
    return list(filings.values())


def latest_editions(reports: list[dict]) -> list[dict]:
    editions = {}
    for filing in reports:
        if ((filing.get("stock_id"), filing["period_end"], filing.get("evidence")) in PAY_SUPPLEMENTS
                and filing.get("kind") == "annual"
                and filing.get("issue") and "补充公告" in filing.get("title", "")):
            continue
        by_date = editions.setdefault(filing["period_end"], {})
        by_date.setdefault(filing["published_at"], []).append(filing)
    result = []
    for end, by_date in sorted(editions.items()):
        latest = by_date[max(by_date)]
        selected = latest[0]
        if len(latest) > 1 and (any(r.get("issue") for r in latest) or len({r["evidence"] for r in latest}) > 1):
            selected = paired_bse_correction(latest) or dict(selected, issue="同日有多份报告或变更公告，尚未核实有效全文")
        result.append(selected)
    return result


def paired_bse_correction(latest):
    """同一发行人同日明确标注的一份更正后全文与其对应的更正公告。其他组合仍待核。"""
    if len(latest) != 2 or not all(r["stock_id"].endswith(".BJ") for r in latest):
        return None
    if len({(r["issuer"], r.get("filing_code"), r["kind"]) for r in latest}) != 1:
        return None
    def title(r):
        return re.sub(r"^\[(?:定期报告|临时公告)\]", "", "".join(r["title"].split())).replace("（","(").replace("）",")")
    for full, note in (latest, reversed(latest)):
        name = title(full)
        if not full.get("issue") and name.endswith("(更正后)") and full["evidence"] != note["evidence"]:
            stem = name.removesuffix("(更正后)")
            if title(note) in (stem + "更正公告", stem + "(更正公告)"):
                return full
    return None


class SseReports:
    page_size = PAGE_SIZE
    index_url = staticmethod(index_url)
    index_page = staticmethod(index_page)
    extract = staticmethod(from_pages)

    def __init__(self, sid: str, cutoff: date, inputs: ExchangeInputs):
        self.sid, self.cutoff, self.inputs = sid, cutoff, inputs
        self.catalog = None
        self.editions = []
        self.index_objects = set()
        self.windows = {}
        self.window_counts = {}
        self.review_periods = ()
        self.tables = {}
        self.errors = {}
        self.history_issue = None
        self.refresh_saved = False
        self.history_end = f"{cutoff.year-3}-12-31"

    def fetch_index(self, kind, locator):
        return self.inputs.fetch(kind, locator, INDEX_LIMIT)

    def cached_pagination(self, first_page):
        return self.page_size, self.index_page

    def _window(self, kind: str, begin: str, end: str, cached_pages=None, *, allow_empty=False) -> list[dict]:
        locator = self.index_url(self.sid, begin, end, 1)
        refs = cached_pages if cached_pages is not None else self.inputs.stored(locator)
        if refs is None and end < str(self.cutoff) and self.inputs.plan.get("structured") is True and not self.review_periods:
            refs = self.inputs.historical(locator, end)
        refresh_current = end == str(self.cutoff) and self.inputs.plan.get("refresh_current_disclosures")
        if cached_pages is None and (refresh_current or self.review_periods and end >= min(self.review_periods)):
            refs = None
        page, total, files, reports, seen = 1, None, [], [], set()
        size, parse = self.page_size, self.index_page
        while total is None or (page - 1) * size < total:
            url = self.index_url(self.sid, begin, end, page)
            if refs is None:
                try:
                    raw = self.fetch_index(kind, url)
                except StockError as exc:
                    # 未见到任何新分页时，仍可按同一截至日已保存的整段目录整理手头原件。
                    # 目录局部已变或校验失败时，不能混用旧版分页。
                    if not self.refresh_saved or page != 1 or exc.code != "stock_material_unavailable":
                        raise
                    archived = self.inputs.stored(locator, include_unresolved=True)
                    if not archived:
                        raise
                    note = f"{begin} 至 {end} 公告重查未完成（{exc.message}），本次按已存目录补提"
                    self.history_issue = "；".join(filter(None, (self.history_issue, note)))
                    return self._window(kind, begin, end, cached_pages=archived)
                files.append((url, raw))
            elif page > len(refs) or refs[page - 1]["url"] != url:
                raise invalid("本地公告分页与该股票的查询范围不符")
            else:
                raw = self.inputs.originals.get(refs[page - 1]["object_id"], limit=INDEX_LIMIT)
            try:
                if refs is not None and page == 1:
                    size, parse = self.cached_pagination(raw)
                count, rows = parse(raw, page)
                if total is not None and total != count:
                    raise invalid("查询期间公告总数发生变化，请重新核对")
                total = count
                for row in rows:
                    filings, key = self.entries(kind, row, begin, end)
                    if key in seen:
                        raise invalid("交易所返回重复公告行，无法确认分页完整")
                    seen.add(key)
                    reports.extend(f for f in filings if f["period_end"][:4] >= str(self.cutoff.year - history_years()))
            except (StockError, KeyError, ValueError, TypeError, AttributeError) as exc:
                reason = exc.message if isinstance(exc, StockError) else "交易所公告行结构无法核对"
                details = dict(page_counts(raw, page, size), begin=begin, end=end, reason=reason,
                               previous_total=total)
                self.inputs.failed_page(kind, url, raw, details)
                raise RejectedPage(reason, details) from exc
            page += 1
        clicked = self.inputs.plan.get("first_click_at")
        if clicked and end == str(self.cutoff):
            same_day = [f for f in reports if f["published_at"] == end]
            if self.inputs.plan.get("retry_click"):
                seen_at_click = set(self.inputs.plan["observed_disclosures"])
                for filing in same_day:
                    if not filing.get("published_time") and filing["evidence"] not in seen_at_click:
                        filing["issue"] = "补查到同日披露，尚不能确认首次点击时已经公开"
            elif same_day:
                observed = sorted({f["evidence"] for f in same_day})
                if not self.inputs.change(kind, lambda c, record, part: record.update(observed_disclosures=observed)):
                    raise invalid("当前下载任务已变更")
        if refs is None:
            # 无全文或版本待核时留存已见的目录作为依据，下次手动补缺再核该日期段。
            resolved = latest_editions(reports)
            reusable = (self.inputs.plan.get("structured") or allow_empty or bool(resolved)) and not any(r.get("issue") for r in resolved)
            refs = self.inputs.save(kind, locator, files, "application/javascript", reusable=reusable)
        if len(refs) != page - 1:
            raise invalid("已保存的公告分页数量与返回总数不符")
        self.index_objects.update(ref["object_id"] for ref in refs)
        self.windows[end] = locator
        self.window_counts[begin, end] = total
        return reports

    def entries(self, kind, row, begin, end):
        filings = disclosures_for_row(row, self.sid, begin, end)
        if "static.sse.com.cn" in self.inputs.source.hosts:
            for filing in filings:
                # 官网公告的相对全文地址由 www 永久转向同路径的官方静态文件主机。
                if row["URL"].startswith("/disclosure/"):
                    filing["evidence"] = filing["evidence"].replace("https://www.sse.com.cn/", "https://static.sse.com.cn/", 1)
        return filings, (row["TITLE"], row["SSEDATE"], row["URL"])

    def disclosures(self, kind: str, material):
        if "index" in self.errors:
            raise self.errors["index"]
        if self.catalog is None:
            year = self.cutoff.year
            since = material.spec.get("index_since")
            first = max(f"{year - history_years()}-01-01", self.inputs.plan.get("listed_on") or "")
            try:
                all_reports = self._window(kind, max(first, since or f"{year-2}-01-01"), str(self.cutoff))
            except StockError as exc:
                self.errors["index"] = exc
                raise
            if not since and first <= self.history_end:
                try:
                    all_reports += self._window(kind, first, self.history_end)
                except StockError as exc:
                    self.history_issue = f"{first} 至 {self.history_end} 公告未核全，{exc.message}"
            self.editions = all_reports
            self.catalog = latest_editions(all_reports)
            if not self.history_issue and not self.inputs.plan.get("local_report_kind") and not self.inputs.plan.get("structured"):
                known = {r["period_end"] for r in self.catalog}
                missing = [f"{y}-12-31" for y in range(int(first[:4]), year) if f"{y}-12-31" not in known]
                # 某报告期末以后的公告段才可能包含缺失的报告。缺整类中报时两个区段均需再核。
                if not any(r["kind"] == "interim" for r in self.catalog):
                    missing.append(first)
                if missing:
                    for end, locator in self.windows.items():
                        if end >= min(missing):
                            self.inputs.recheck(kind, locator)
        material.retained.update(self.index_objects)
        if self.history_issue:
            material.spec["index_issue"] = self.history_issue
        return self.catalog, set()

    def resolve(self, kind: str, filing: dict, material) -> str:
        if filing.get("issue"):
            raise invalid(filing["issue"])
        url = filing["evidence"]
        if url in self.errors:
            raise self.errors[url]
        try:
            refs = self.inputs.stored(url)
            if refs is None:
                raw = self.inputs.fetch(kind, url, MAX_FILE)
            elif len(refs) != 1 or refs[0]["url"] != url:
                raise invalid("已保存的原件与公告地址不一致")
            else:
                version = refs[0]["object_id"]
                if version in self.tables:
                    table = self.tables[version]
                    if any(filing[k] != table[k] for k in ("stock_id", "period_end", "published_at", "evidence")):
                        raise invalid("同一原件被不同期次或版本的公告引用")
                    filing["sha256"] = version
                    material.retained.add(version)
                    return version
                raw = self.inputs.originals.get(version, limit=MAX_FILE)
            if not readable_pdf(raw):
                raise invalid("交易所披露的原件无法作为 PDF 打开")
            pages = text_pages(raw)
            verify_filing_pages(pages, filing, filing["issuer"], code=filing.get("filing_code"))
            if refs is None:
                refs = self.inputs.save(kind, url, [(url, raw)], "application/pdf")
            version = refs[0]["object_id"]
            filing["sha256"] = version
            self.tables[version] = {**filing, **self.read_tables(raw, pages, filing)}
            material.retained.add(version)
            return version
        except StockError as exc:
            self.errors[url] = exc
            raise

    def read_tables(self, raw, pages, filing, *, annual=None):
        from .bse_financial import matching_currency
        period = filing["period_end"]
        tables = self.extract(pages, period)
        if filing.get("sha256"):
            tables.update(currency_context(raw, pages, filing, annual))
            prior_end = f"{int(period[:4])-1}-12-31"
            prior = next((f for f in self.catalog or () if f["period_end"] == prior_end and not f.get("issue")
                          and f["published_at"] <= filing["published_at"]), None)
            if (not tables.get("currency") and tables["balance_anchor"] and not period.endswith("12-31")
                    and prior and self.inputs and (ref := self.saved_version(prior))):
                annual = self.tables.get(ref)
                if annual is None:
                    try:
                        previous = self.inputs.originals.get(ref, limit=MAX_FILE)
                        old_pages = text_pages(previous)
                        verify_filing_pages(old_pages, prior, prior["issuer"], code=prior.get("filing_code"))
                        old = dict(prior, sha256=ref)
                        annual = dict(old, **currency_context(previous, old_pages, old))
                    except (StockError, FileNotFoundError):
                        annual = None
                if proof := matching_currency(filing, tables["balance_anchor"], annual):
                    tables.update(currency="CNY", currency_proof=proof)
        return with_layout(raw, pages, period, tables)

    def saved_version(self, filing: dict) -> str | None:
        """先前已核验的公告定位到同一份原件时，可以直接与已发表的财务指纹比较。"""
        if filing.get("issue"):
            return None
        refs = self.inputs.stored(filing["evidence"])
        if refs and len(refs) == 1 and refs[0]["url"] == filing["evidence"]:
            return refs[0]["object_id"]
        return None
