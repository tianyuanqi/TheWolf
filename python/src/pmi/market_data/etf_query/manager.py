"""管理人官方净值登记。各源翻译请求和原表，共用日期、数值与分页校验。"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from html.parser import HTMLParser
import json
import re
from typing import Callable
from urllib.parse import parse_qs, urlencode, urlsplit

from .performance import currency_code
from .reports import numeric

HUAXIA = "https://fund.chinaamc.com/product/fundLishijingzhi.do"
HARVEST = "https://www.jsfund.cn/servlet/json"
HUATAI = "https://www.huatai-pb.com/common-web/chart/fundnettable/getFundNetTableJson"
SOUTHERN = "https://www.nffund.com/nfwebApi/fund/newValueList"
HUATAI_SITE = "9496d23c648f4a72a79150c3f2ac669b"
NAV_FIELDS = ("nav", "cumulative_nav")
DATA_TYPES = {"nav": "单位净值", "cumulative_nav": "累计净值", "dividend": "分红", "split": "折算", "pcf": "PCF"}


class MappingMissing(ValueError):
    """基金代码没有绑定到该管理人的具体份额。"""


def product_page(code):
    return f"https://www.jsfund.cn/main/fund/{code}/fundAnn.shtml"


class ProductHTML(HTMLParser):
    def __init__(self, raw):
        super().__init__()
        self.inputs, self.rows, self.cells, self.product = {}, {}, [], []
        self.table = self.cell = None
        self.in_title = False
        self.feed(raw.decode("utf-8-sig"))
        self.close()

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        if tag == "input":
            self.inputs[fields.get("id")] = fields.get("value")
        elif tag == "h2":
            self.in_title = fields.get("id") == "product_title"
        elif tag == "table":
            self.table = fields.get("id")
        elif self.table and tag == "tr":
            self.cells = []
        elif self.table and tag in ("td", "th"):
            self.cell = []

    def handle_data(self, data):
        if self.in_title:
            self.product.append(data.strip())
        if self.cell is not None:
            self.cell.append(data.strip())

    def handle_endtag(self, tag):
        if tag == "h2":
            self.in_title = False
        if self.table and tag in ("td", "th") and self.cell is not None:
            self.cells.append("".join(self.cell))
            self.cell = None
        elif self.table and tag == "tr" and self.cells:
            self.rows.setdefault(self.table, []).append(self.cells)
        elif tag == "table":
            self.table = None


def harvest_id(raw, code):
    page = ProductHTML(raw)
    if not page.product and "product_id" not in page.inputs:
        raise ValueError("嘉实产品页未返回预期的页面内容")
    product = page.inputs.get("product_id") or ""
    if code not in page.product or not re.fullmatch(r"[0-9]+", product):
        raise MappingMissing("嘉实产品页代码与内部编号不符")
    return product


def _hx_rows(raw, code, product, first, last, page):
    html = ProductHTML(raw)
    if any(html.inputs.get(k) != v for k, v in (("fundcode",code),("beginDate",first),("endDate",last))):
        raise ValueError("华夏产品或净值区间不符")
    text = raw.decode("utf-8-sig")
    def page_number(key):
        values = set(re.findall(r"let\s+" + key + r"\s*=\s*'([0-9]+)'", text))
        if len(values) != 1:
            raise ValueError("华夏分页依据不完整")
        return int(values.pop())
    pages = page_number("totalPage")
    if page_number("currentPage") != page or not 0 <= pages <= 2:
        raise ValueError("华夏净值页次不符")
    header, = html.rows["hoverBox1"]
    day_col, nav_col, sum_col = (header.index(label) for label in ("净值日期", "单位净值", "累计净值"))
    unit = next((i for i, label in enumerate(header) if label in ("净值币种", "基金份额计价币种", "币种")), None)
    rows = html.rows.get("hoverBox1_1", [])
    if (page < pages and len(rows) != 20) or len(rows) > 20 or (pages == 0 and rows):
        raise ValueError("华夏净值明细不完整")
    return pages, None, [(row[day_col], row[nav_col], row[sum_col], row[unit] if unit is not None else None)
                   for row in rows]


def _js_rows(raw, code, product, first, last, page):
    doc = json.loads(raw, parse_float=Decimal)
    info, = doc["results"]
    count, size = int(info["totalRows"]), int(info["numPerPage"])
    pages, rows = int(info["totalPages"]), info["data"]
    if (str(doc["error_no"]) != "0" or int(info["currentPage"]) != page or size != 20
            or not 0 <= count <= 31 or pages not in ({0,1} if not count else {(count + 19)//20})
            or len(rows) != min(20,max(0,count-(page-1)*20))):
        raise ValueError("嘉实净值明细或页次不符")
    if any(str(row["product_id"]) != product for row in rows):
        raise ValueError("嘉实净值的内部产品编号不符")
    return pages, count, [(r["nav_date"], r["relate_price"], r.get("cumulative_net"), r.get("money_type")) for r in rows]


def _huatai_rows(raw, code, product, first, last, page):
    doc = json.loads(raw, parse_float=Decimal)
    count, pages, rows = doc["totalCount"], doc["totalPage"], doc["dataList"]
    if (doc["isHb"] is not False or type(doc["currentPage"]) is not int or doc["currentPage"] != page
            or type(pages) is not int or type(count) is not int or not isinstance(rows, list)
            or not 0 <= len(rows) <= count <= 31
            or (count == 0 and pages not in (0, 1))
            or (count > 0 and (not rows or not page <= pages <= count))
            or any(r["fundcode"] != product for r in rows)):
        raise ValueError("华泰柏瑞净值的产品、类型或页数不符")
    return pages, count, [(r["date"], r["netvalue"], r.get("totalnetvalue"), None) for r in rows]


def _southern_rows(raw, code, product, first, last, page):
    doc = json.loads(raw, parse_float=Decimal)
    info = doc["data"]["jjjzList"]
    rows = info["list"]
    # total/pages 是该基金自成立以来的总数。单个自然月最多 31 个日期，
    # 当页行数及区间末页标记才是本次带日期请求的分页依据。
    if (doc["code"] != "ETS-5BP00000" or info["pageNum"] != page or info["pageSize"] != 31
            or not isinstance(rows, list) or info["size"] != len(rows) or info["total"] < len(rows)
            or info["isLastPage"] is not True or info["hasNextPage"] is not False):
        raise ValueError("南方净值区间未完整返回")
    result = []
    for row in rows:
        on = row["fdate_ex"]
        if (not isinstance(on, str) or row.get("fundCode") not in (None, "", product)
                or row["fdate"] != on.replace("-", "")):
            raise ValueError("南方净值的产品或归属日不符")
        result.append((on, row["fundNav"], row.get("ljfundNav"), None))
    return 1, len(rows), result


def _hx_params(product, first, last, page):
    return dict(fundcode=product, beginDate=first, endDate=last, pageIndex=page)


def _js_params(product, first, last, page):
    return dict(funcNo="741012", product_id=product, type=1, start_date=first, end_date=last,
                curtpage=page, numperpage=20)


def _huatai_params(product, first, last, page):
    return {"fundcode": product, "from": first, "to": last, "pages": f"{page}-31", "siteId": HUATAI_SITE}


def _southern_params(product, first, last, page):
    return dict(fundCode=product, curPage=page, pageSize=31,
                startDate=first.replace("-", ""), endDate=last.replace("-", ""))


@dataclass(frozen=True)
class FundProduct:
    """官网使用的份额代码及该产品已核实的披露能力。"""
    code: str
    capabilities: tuple[str, ...] = NAV_FIELDS
    trading_daily: bool = False


@dataclass(frozen=True)
class NavSource:
    """绑定公司、来源身份与具体份额。已验证的代码直查、官网映射或逐只登记各自独立。"""
    key: str
    company: str
    label: str
    endpoint: str
    method: str
    params: Callable
    parse: Callable
    products: dict[str, FundProduct] | None = None
    identity_page: Callable | None = None
    parse_identity: Callable | None = None
    capabilities: tuple[str, ...] = NAV_FIELDS
    reference: str | None = None
    product_field: str = "fundcode"

    def mapped(self, sid: str) -> bool:
        return bool(re.fullmatch(r"[0-9]{6}\.(SH|SZ)", sid)) and (self.products is None or sid in self.products)

    def product(self, get: Callable, sid: str) -> str:
        """解析本次下载所选份额；产品页网络失败与成功页面缺映射分别上报。"""
        if not self.mapped(sid):
            raise MappingMissing("未登记该 ETF 的官方产品编号")
        if self.identity_page:
            code = sid[:6]
            return self.parse_identity(get(self.identity_page(code)), code)
        return self.products[sid].code if self.products is not None else sid[:6]

    def fields(self, sid: str) -> tuple[str, ...]:
        product = (self.products or {}).get(sid)
        return product.capabilities if product else self.capabilities

    def request(self, code, product, first, last, page):
        args = self.params(product, first, last, page)
        if self.method == "GET":
            return self.endpoint + "?" + urlencode(args), None
        return self.endpoint + "#" + urlencode(dict(args, fundcode=code)), args

    def matches(self, url: str, sid: str) -> bool:
        """核对历史凭据的确切官方端点、市场及份额，兼容原两家的 POST 定位格式。"""
        if not self.mapped(sid):
            return False
        sep = "?" if self.method == "GET" else "#"
        base, marker, params = url.partition(sep)
        fields = parse_qs(params)
        product = self.products[sid].code if self.products else sid[:6]
        bound = product if self.method == "GET" else sid[:6]
        if base != self.endpoint or not marker or fields.get("fundcode") != [bound]:
            return False
        identity = fields.get(self.product_field, [])
        if self.identity_page:
            return len(identity) == 1 and bool(re.fullmatch(r"[0-9]+", identity[0]))
        return identity == [product]


SOURCES = {s.key: s for s in (
    NavSource("huaxia", "华夏基金管理有限公司", "华夏", HUAXIA, "POST", _hx_params, _hx_rows),
    NavSource("harvest", "嘉实基金管理有限公司", "嘉实", HARVEST, "POST", _js_params, _js_rows,
              identity_page=product_page, parse_identity=harvest_id, product_field="product_id"),
    NavSource("huatai_pb", "华泰柏瑞基金管理有限公司", "华泰柏瑞", HUATAI, "GET", _huatai_params, _huatai_rows,
              products={"510300.SH": FundProduct("510300", trading_daily=True)},
              reference="https://www.huatai-pb.com/products/zhishu/{code}/"),
    NavSource("southern", "南方基金管理股份有限公司", "南方", SOUTHERN, "POST", _southern_params, _southern_rows,
              products={"510500.SH": FundProduct("510500", trading_daily=True),
                        "512100.SH": FundProduct("512100", trading_daily=True)},
              reference="https://www.nffund.com/new/personal-financing/detail.html?fundCode={code}",
              product_field="fundCode"),
)}
BY_COMPANY = {s.company: s for s in SOURCES.values()}
HOSTS = tuple(urlsplit(s.endpoint).netloc for s in SOURCES.values())
FORM_ENDPOINTS = frozenset(s.endpoint for s in SOURCES.values() if s.method == "POST")


def locator_ok(url: str, sid: str) -> bool:
    """校验管理人净值原件可归属到所选 ETF。"""
    return any(s.matches(url, sid) for s in SOURCES.values())


def read_request(reader, source: NavSource, sid: str, url: str, form=None) -> bytes:
    """只执行该基金管理人登记的净值请求，POST 的留档参数必须与发送内容相同。"""
    if source.identity_page and url == source.identity_page(sid[:6]) and form is None:
        return reader.read_url(url, 4 * 1024 * 1024)
    if not source.matches(url, sid):
        raise ValueError("基金与管理人净值来源不符")
    options = {"source_page": source.reference.format(code=sid[:6])} if source.reference else {}
    if source.method == "POST":
        identity = parse_qs(urlsplit(url).fragment).get(source.product_field)
        if (form is None or identity != [str(form.get(source.product_field))]
                or url != source.endpoint + "#" + urlencode(dict(form, fundcode=sid[:6]))):
            raise ValueError("管理人净值凭据与实际请求不符")
        return reader.read_url(source.endpoint, 4 * 1024 * 1024, form_body=form, **options)
    if form is not None:
        raise ValueError("管理人净值请求方式不符")
    return reader.read_url(url, 4 * 1024 * 1024, **options)


def nav_pages(get, manager, code, first, last, observed, product=None):
    """将完整月段的来源页归一为单位／累计净值，日期按归属日，首次可知按取得日。"""
    from .official import Batch, fact
    source = SOURCES[manager]
    span = (date.fromisoformat(last) - date.fromisoformat(first)).days + 1
    if not 1 <= span <= 31 or first[:7] != last[:7] or last > observed:
        raise ValueError("管理人净值每次查询一个自然月内的日期")
    previous, seen = None, set()
    for page in range(1, span + 1):
        url, form = source.request(code, product or code, first, last, page)
        raw = get(url, form=form) if form is not None else get(url)
        pages, total, rows = source.parse(raw, code, product or code, first, last, page)
        if (not 0 <= pages <= span or total is not None and not 0 <= total <= span
                or previous not in (None, (pages, total)) or (page < pages and not rows)):
            raise ValueError("管理人净值分页发生变化")
        previous = pages, total
        facts = []
        for on, nav, cumulative, unit in rows:
            if date.fromisoformat(on).isoformat() != on or not first <= on <= last or on in seen:
                raise ValueError("管理人净值日期越界或分页重复")
            seen.add(on)
            fields = {}
            for key, value in zip(NAV_FIELDS, (nav, cumulative)):
                if value is None or str(value).strip() in ("", "-", "--"):
                    continue
                n = numeric(str(value))
                if n is None or n <= 0 or "%" in str(value):
                    raise ValueError("管理人份额净值原值待核")
                fields[key] = format(n, "f")
            if fields:
                if explicit := currency_code(unit):
                    fields["nav_currency"] = explicit
                facts.append(fact("manager_nav", on, observed, url, fields, first_seen=True))
        if page >= pages and total is not None and len(seen) != total:
            raise ValueError("管理人净值总行数不符")
        batch = Batch(facts, raw)
        batch.disclosure_dates = {row[0] for row in rows}
        yield batch, ""
        if page >= pages:
            return
