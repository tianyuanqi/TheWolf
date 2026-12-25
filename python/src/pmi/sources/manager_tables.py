"""华夏、嘉实、华泰柏瑞、南方官网单日净值与产品页的原表解析。"""

import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import urlencode

from .fields import decode

HUAXIA = "https://fund.chinaamc.com/product/fundLishijingzhi.do"
HARVEST = "https://www.jsfund.cn/servlet/json"
HUATAI = "https://www.huatai-pb.com/common-web/chart/fundnettable/getFundNetTableJson"
SOUTHERN = "https://www.nffund.com/nfwebApi/fund/newValueList"
HUATAI_SITE = "9496d23c648f4a72a79150c3f2ac669b"


def currency_code(value) -> str | None:
    currencies = {
        "人民币": "CNY",
        "人民币元": "CNY",
        "RMB": "CNY",
        "港元": "HKD",
        "港币": "HKD",
        "美元": "USD",
        "日元": "JPY",
        "欧元": "EUR",
        "英镑": "GBP",
        "澳元": "AUD",
        "澳大利亚元": "AUD",
        "加拿大元": "CAD",
        "加元": "CAD",
        "新加坡元": "SGD",
        "瑞士法郎": "CHF",
    }
    if not isinstance(value, str):
        return None
    value = value.strip().upper()
    value = currencies.get(value, value)
    return value if len(value) == 3 and value.isascii() and value.isalpha() else None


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
    codes = set(re.findall(r"(?<!\d)\d{6}(?!\d)", "".join(page.product)))
    if codes != {code} or not re.fullmatch(r"[0-9]+", product):
        raise ValueError("嘉实产品页代码与内部编号不符")
    return product


def _hx_rows(raw, code, product, stamp):
    html = ProductHTML(raw)
    if any(html.inputs.get(k) != v for k, v in (("fundcode", code), ("beginDate", stamp), ("endDate", stamp))):
        raise ValueError("华夏产品或净值区间不符")
    text = raw.decode("utf-8-sig")

    def page_number(key):
        values = set(re.findall(r"let\s+" + key + r"\s*=\s*'([0-9]+)'", text))
        if len(values) != 1:
            raise ValueError("华夏分页依据不完整")
        return int(values.pop())
    pages = page_number("totalPage")
    if page_number("currentPage") != 1 or pages not in (0, 1):
        raise ValueError("华夏净值页次不符")
    header, = html.rows["hoverBox1"]
    header = ["".join(unicodedata.normalize("NFKC", c).split()) for c in header]
    day_col = header.index("净值日期")

    def nav_col(names):
        return next((i for i, val in enumerate(header)
                     if re.sub(r"\((?:人民币)?元(?:/份)?\)$", "", val) in names), None)
    cols = [nav_col(("单位净值", "基金份额净值")), nav_col(("累计净值", "基金份额累计净值"))]
    if cols == [None, None]:
        raise ValueError("华夏净值表缺少净值列")
    unit = next((i for i, label in enumerate(header) if label in ("净值币种", "基金份额计价币种", "币种")), None)
    rows = html.rows.get("hoverBox1_1", [])
    if len(rows) > 1 or (pages == 0 and rows):
        raise ValueError("华夏净值明细不完整")
    return pages, None, [(row[day_col], *(row[i] if i is not None and i < len(row) else None
                                         for i in (*cols, unit))) for row in rows]


def _js_rows(raw, code, product, stamp):
    doc = decode(raw)
    info, = doc["results"]
    count, size = int(info["totalRows"]), int(info["numPerPage"])
    pages, rows = int(info["totalPages"]), info["data"]
    if (str(doc["error_no"]) != "0" or int(info["currentPage"]) != 1 or size != 20
            or count not in (0, 1) or pages not in (0, 1) or (count and not pages)
            or len(rows) != count):
        raise ValueError("嘉实净值明细或页次不符")
    if any(str(row["product_id"]) != product or row.get("fundcode") not in (None, "", code) for row in rows):
        raise ValueError("嘉实净值的内部产品编号或份额代码不符")
    return pages, count, [(r["nav_date"], r.get("relate_price"), r.get("cumulative_net"), r.get("money_type")) for r in rows]


def _huatai_rows(raw, code, product, stamp):
    doc = decode(raw)
    count, pages, rows = doc["totalCount"], doc["totalPage"], doc["dataList"]
    if (doc["isHb"] is not False or type(doc["currentPage"]) is not int or doc["currentPage"] != 1
            or type(pages) is not int or type(count) is not int or not isinstance(rows, list)
            or not 0 <= len(rows) == count <= 1
            or (count == 0 and pages not in (0, 1))
            or (count == 1 and pages != 1)
            or any(r["fundcode"] != product for r in rows)):
        raise ValueError("华泰柏瑞净值的产品、类型或页数不符")
    return pages, count, [(r["date"], r.get("netvalue"), r.get("totalnetvalue"), None) for r in rows]


def _southern_rows(raw, code, product, stamp):
    doc = decode(raw)
    info = doc["data"]["jjjzList"]
    rows = info["list"]
    # total/pages 是该基金自成立以来的总数，本次查询按当页行数和末页标记核对。
    if (doc["code"] != "ETS-5BP00000" or info["pageNum"] != 1 or info["pageSize"] != 31
            or not isinstance(rows, list) or info["size"] != len(rows) or info["total"] < len(rows)
            or info["isLastPage"] is not True or info["hasNextPage"] is not False):
        raise ValueError("南方净值区间未完整返回")
    result = []
    for row in rows:
        on = row["fdate_ex"]
        if (not isinstance(on, str) or row.get("fundCode") not in (None, "", product)
                or row["fdate"] != on.replace("-", "")):
            raise ValueError("南方净值的产品或归属日不符")
        result.append((on, row.get("fundNav"), row.get("ljfundNav"), None))
    return 1, len(rows), result


@dataclass(frozen=True)
class NavSource:
    label: str
    endpoint: str
    parse: Callable
    reference: str | None = None

    def request(self, product: str, stamp: str):
        """各官网的起止日相同，只请求缺项当天的第一页。"""
        if self.endpoint == HUATAI:
            query = {"fundcode": product, "from": stamp, "to": stamp, "pages": "1-31", "siteId": HUATAI_SITE}
            return self.endpoint + "?" + urlencode(query), None
        if self.endpoint == HUAXIA:
            form = dict(fundcode=product, beginDate=stamp, endDate=stamp, pageIndex=1)
        elif self.endpoint == HARVEST:
            form = dict(funcNo="741012", product_id=product, type=1, start_date=stamp, end_date=stamp,
                        curtpage=1, numperpage=20)
        else:
            day = stamp.replace("-", "")
            form = dict(fundCode=product, curPage=1, pageSize=31, startDate=day, endDate=day)
        return self.endpoint, urlencode(form).encode()


SOURCES = {
    "huaxia": NavSource("华夏", HUAXIA, _hx_rows),
    "harvest": NavSource("嘉实", HARVEST, _js_rows),
    "huatai_pb": NavSource("华泰柏瑞", HUATAI, _huatai_rows, "https://www.huatai-pb.com/products/zhishu/{code}/"),
    "southern": NavSource("南方", SOUTHERN, _southern_rows,
                          "https://www.nffund.com/new/personal-financing/detail.html?fundCode={code}"),
}
