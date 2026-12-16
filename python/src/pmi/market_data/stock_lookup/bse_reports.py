"""北交所公司公告查询、原件地址与官方新旧证券代码对照。"""

from pmi.market_data.history_config import history_years
from html.parser import HTMLParser
import json
import re
from datetime import date
from urllib.parse import urlencode

from .sources import MAX_FILE, StockError, day, invalid
from .bse_tables import bse_tables
from .bse_financial import currency_basis, filing_currency, needed_pages
from .reports import table_pages, text_pages
from .filing_identity import verify_filing_pages
from .sse_reports import INDEX_LIMIT, SseReports, filings_for_title, latest_editions

HOST = "www.bse.cn"
BASE = "https://" + HOST
MAPPING = BASE + "/service/code_mapping.html"
QUERY_PATH = "/disclosureInfoController/companyAnnouncement.do"
PDF_PATH = re.compile(r"/disclosure/(20\d{2})/\1-\d{2}-\d{2}/[\w-]+\.(?i:pdf)", re.ASCII)
FIELDS = ("companyCd", "companyName", "disclosureTitle", "disclosurePostTitle", "destFilePath", "publishDate", "fileExt")


def index_url(sid, begin, end, page, *, keyword="报告"):
    params = {"disclosureType[]": "5", "disclosureSubtype[]": "", "xxfcbj[]": "2", "isNewThree": "1",
              "companyCd": sid[:6], "startTime": begin, "endTime": end, "keyword": keyword, "page": page - 1,
              "needFields[]": FIELDS, "sortfield": "xxssdq", "sorttype": "asc", "callback": "wolfReports"}
    return BASE + QUERY_PATH + "?" + urlencode(params, doseq=True)


def index_page(raw, page):
    match = re.fullmatch(rb"wolfReports\((.*)\);?", raw.strip(), re.S)
    if not match:
        raise invalid("北交所公告响应缺少完整分页")
    try:
        envelope = json.loads(match[1])
        if len(envelope) != 1 or envelope[0]["status"] != 0:
            raise ValueError
        info = envelope[0]["listInfo"]
        rows, total = info["content"], info["totalElements"]
        if type(total) is not int or total < 0:
            raise ValueError
        pages = (total + 19) // 20
        if (not isinstance(rows, list) or info["size"] != 20 or info["number"] != page - 1
                or info["totalPages"] != pages or not 1 <= page <= max(1, pages)
                or info["firstPage"] is not (page == 1) or info["lastPage"] is not (page >= pages)
                or info["numberOfElements"] != len(rows) or len(rows) != min(20, total - (page - 1) * 20)):
            raise ValueError
    except (ValueError, TypeError, KeyError, IndexError):
        raise invalid("北交所公告页码、总数和实际条数不一致") from None
    return total, rows


class CodeTable(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows, self.cells, self.cell = [], None, None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.cells = []
        elif tag in ("th", "td") and self.cells is not None:
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in ("th", "td") and self.cell is not None:
            self.cells.append("".join("".join(self.cell).split()))
            self.cell = None
        elif tag == "tr" and self.cells is not None:
            self.rows.append(self.cells)
            self.cells = None


def mapping_row(raw, current, issuer, *, required=True):
    table = CodeTable()
    table.feed(raw.decode("utf-8"))
    headers = ["序号", "证券简称", "上市日期", "旧代码", "新代码"]
    if headers not in table.rows:
        raise invalid("北交所新旧代码对照表的表头无法核对")
    rows = [r for r in table.rows[table.rows.index(headers)+1:] if len(r) == 5]
    matches = [r for r in rows if r[4] == current]
    if rows and not required and not matches:
        return None
    if len(matches) != 1 or matches[0][1] != issuer or not re.fullmatch("[0-9]{6}", matches[0][3]):
        raise invalid("北交所新旧代码对照表不能确认该公司的旧代码")
    old = matches[0][3]
    if old == current or sum(r[3] == old for r in rows) != 1:
        raise invalid("北交所新旧代码对照出现相互冲突的股票")
    return matches[0]


def previous_code(raw, current, issuer):
    return mapping_row(raw, current, issuer)[3]


class BseReports(SseReports):
    page_size = 20
    index_url = staticmethod(index_url)
    index_page = staticmethod(index_page)
    extract = staticmethod(bse_tables)
    old_code = None

    def __init__(self, sid, cutoff, inputs):
        super().__init__(sid, cutoff, inputs)
        self.opening_annual = {}
        self.listing_dates = dict(inputs.plan.get("listing_dates", {})) if inputs and inputs.plan.get("manual") else {}

    def read_tables(self, raw, pages, filing, *, annual=None):
        if filing["kind"] in ("annual", "interim"):
            for page in pages[:16]:
                match = re.search(r"公司股票上市交易所\s*北京证券交易所\s+上市时间\s*(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日", page)
                if match:
                    listed = date(*(int(v) for v in match.groups()))
                    if listed <= day(filing["published_at"]):
                        self.listing_dates[listed.isoformat()] = [filing["evidence"], filing["sha256"]]
                    break
        quarter_headers = set()
        layout = table_pages(raw, needed_pages(pages), quarter_headers=quarter_headers)
        end = f"{int(filing['period_end'][:4])-1}-12-31"
        prior = next((r for r in self.catalog or [] if r["period_end"] == end and not r.get("issue")
                      and r["published_at"] <= filing["published_at"]), None)
        if (not prior and filing["kind"] != "annual" and int(end[:4]) == self.cutoff.year - history_years() - 1
                and filing_currency(pages, layout)[0] is None and not self.history_issue):
            # 最早一季需要上年人民币列报作为旁证。只用当时已公开的有效版本，不增加展示期次。
            candidates = [r for r in self.opening_annual.values() if r["published_at"] <= filing["published_at"]]
            editions = latest_editions(candidates)
            if len(editions) == 1 and not editions[0].get("issue"):
                prior = editions[0]
                if not self.saved_version(prior):
                    self.fetch_currency_witness(prior)
        if annual is None and prior and filing["kind"] != "annual" and (ref := self.saved_version(prior)):
            annual = self.tables.get(ref)
            if annual is None:
                saved = self.inputs.originals.get(ref)
                prior_pages = text_pages(saved)
                verify_filing_pages(prior_pages, prior, prior["issuer"], code=prior.get("filing_code"))
                layout_prior = table_pages(saved, needed_pages(prior_pages))
                prior = dict(prior, sha256=ref)
                evidence, balances = currency_basis(prior_pages, layout_prior, prior, None)
                annual = dict(prior, currency_proof=evidence, balance_anchor=balances)
        proof, balances = currency_basis(pages, layout, filing, annual)
        from .filing_layout import with_layout
        tables = dict(bse_tables(pages, filing["period_end"], layout, proof, quarter_headers), balance_anchor=balances)
        return with_layout(raw, pages, filing["period_end"], tables, financial=False)

    def fetch_currency_witness(self, prior):
        url = prior["evidence"]
        try:
            raw = self.inputs.fetch("finance", url, MAX_FILE)
            pages = text_pages(raw)
            verify_filing_pages(pages, prior, prior["issuer"], code=prior.get("filing_code"))
            self.inputs.save("finance", url, [(url, raw)], "application/pdf")
        except StockError:
            # 缺少币种旁证时，当前报告仍可独立提供百分比。
            return

    def verify_old_code(self, kind, issuer, *, required=True):
        refs = self.inputs.stored(MAPPING, price=True) if kind == "prices" else self.inputs.stored(MAPPING)
        if refs is None and kind == "prices":
            refs = self.inputs.historical(MAPPING, "0001-01-01", price=True)
        if refs is None:
            raw = self.inputs.fetch(kind, MAPPING, INDEX_LIMIT)
        else:
            raw = self.inputs.originals.get(refs[0]["object_id"], limit=INDEX_LIMIT)
        row = mapping_row(raw, self.sid[:6], issuer, required=required)
        self.old_code = row[3] if row else None
        if refs is None:
            refs = self.inputs.save(kind, MAPPING, [(MAPPING, raw)], "text/html")
        self.index_objects.add(refs[0]["object_id"])
        if row and kind == "prices":
            stamp = re.fullmatch(r"(\d{4})[/-](\d{1,2})[/-](\d{1,2})", row[2])
            if not stamp:
                raise invalid("北交所对照表中的上市日期无法核对")
            listed = date(*(int(n) for n in stamp.groups()))
            self.listing_dates[listed.isoformat()] = [MAPPING, refs[0]["object_id"]]
        return refs[0]["object_id"]

    def entries(self, kind, row, begin, end):
        code, issuer = row["companyCd"], row["companyName"]
        public, title, path = day(row["publishDate"]).isoformat(), row["disclosureTitle"], row["destFilePath"]
        if (not isinstance(issuer, str) or not issuer.strip() or not isinstance(title, str) or not title
                or not isinstance(path, str) or not begin <= public <= end):
            raise invalid("北交所公告的公司、标题、地址或披露日无法核对")
        if code != self.sid[:6]:
            if self.old_code is None:
                self.verify_old_code(kind, issuer)
            if code != self.old_code:
                raise invalid("北交所公告记录与所选股票不一致")

        def original_url():
            if row.get("fileExt", "").lower() != "pdf" or not PDF_PATH.fullmatch(path):
                raise invalid("报告全文地址不属于北交所正式公告目录")
            return BASE + path

        key = (title, public, path)
        title += (row.get("disclosurePostTitle") or "")
        filings = filings_for_title(self.sid, public, issuer.strip(), title, original_url)
        for filing in filings:
            filing["filing_code"] = code
            if filing["kind"] == "annual" and filing["period_end"] == f"{self.cutoff.year - history_years() - 1}-12-31":
                self.opening_annual[key] = filing
        return filings, key
