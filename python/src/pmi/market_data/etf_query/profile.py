"""从交易所披露的基金产品资料概要分别读取基金身份、适用费率及比较基准。"""

from collections import defaultdict
from io import BytesIO
import re
import unicodedata

import pdfplumber

from .reports import iso_date

LABELS = {
    "基金全称": "full_name",
    "基金名称": "full_name",
    "基金管理人": "manager",
    "基金类型": "fund_type",
    "基金合同生效日": "established",
    "上市日期": "listed",
    "交易币种": "trade_currency",
    "交易货币": "trade_currency",
    "基金份额计价币种": "currency",
    "基金计价货币": "currency",
    "计价货币": "currency",
    "计价币种": "currency",
    "跟踪指数": "tracking_index",
    "标的指数": "tracking_index",
    "业绩比较基准": "benchmark_name",
}
FEE = {
    "管理费": "management_fee",
    "基金管理费": "management_fee",
    "托管费": "custody_fee",
    "基金托管费": "custody_fee",
}
PCT = re.compile(r"^(\d+(?:\.\d+)?)%$")
CODE_LABEL = re.compile(r"(?:基金主代码|基金代码|交易代码)[:：]?(\d{6})(?!\d)")
COMPACT = re.compile(r"\s+")


def compact(text):
    return COMPACT.sub("", unicodedata.normalize("NFKC", str(text or "")))


def profile_tables(
    pages: list[tuple[str, list]], sid: str, public: str, url: str, title: str = ""
) -> list[dict]:
    """只认本基金产品资料概要和带单位的费率。多档或含糊的费率留空。"""
    texts = [compact(raw) for raw, _ in pages]
    if not texts or not any("产品资料概要" in text for text in texts[:2]):
        return []
    pages_data = defaultdict(dict)
    fee_values = defaultdict(set)
    has_id = False
    main_codes, traded_codes = set(), set()
    annual_table = False
    for page, ((_, tables), text) in enumerate(zip(pages, texts), 1):
        has_id |= sid[:6] in CODE_LABEL.findall(text)
        main_codes.update(re.findall(r"基金主代码:?(\d{6})(?!\d)", text))
        traded_codes.update(re.findall(r"交易代码:?(\d{6})(?!\d)", text))
        for table in tables:
            is_rate = any("年费率" in COMPACT.sub("", str(c or "")) for row in table[:3] for c in row)
            if is_rate:
                annual_table = True
            for raw in table:
                cells = [compact(c) for c in raw]
                for i, label in enumerate(cells[:-1]):
                    val = cells[i + 1]
                    if re.fullmatch(r"[0-9]{6}", val):
                        if label.rstrip(":") == "基金主代码":
                            main_codes.add(val)
                        if label.rstrip(":") in ("场内交易代码", "交易代码"):
                            traded_codes.add(val)
                    if label.rstrip("：:") in {"基金代码", "基金主代码", "交易代码"} and val == sid[:6]:
                        has_id = True
                    key = LABELS.get(label.rstrip("：:"))
                    if key and val and val not in LABELS and len(val) <= 240:
                        if key in {"established", "listed"}:
                            val = iso_date(val)
                        if val and val not in ("—", "-", "不适用"):
                            pages_data[page][key] = val
                    fee = FEE.get(label.rstrip("：:"))
                    if fee and (is_rate or annual_table and "基金运作相关费用" in text):
                        rates = [PCT.fullmatch(c) for c in cells[i + 1 :]]
                        matches = [m[1] for m in rates if m]
                        if len(matches) == 1 and not any(
                            any(x in c for x in ("分档", "超过", "以下", "以上", "浮动", "优惠")) for c in cells
                        ):
                            fee_values[fee].add((matches[0], page))
        for label, key in (("基金管理费", "management_fee"), ("基金托管费", "custody_fee")):
            for m in re.finditer(label + r"(?:的)?年费率(?:为|是|[:：])(\d+(?:\.\d+)?)%", text):
                fee_values[key].add((m[1], page))
        bench = re.search(r"业绩比较基准(?:为|是|[:：])([^。；;]{1,120})[。；;]", text)
        if bench:
            pages_data[page].setdefault("benchmark_name", bench[1])
        tracking = re.search(r"(?:本基金(?:的)?)?标的指数(?:为|是|[:：])([^。；;]{1,100})[。；;]", text)
        if tracking:
            pages_data[page].setdefault("tracking_index", tracking[1])
    if not has_id or len(main_codes) > 1 or main_codes and sid[:6] not in main_codes | traded_codes:
        return []
    for key, observed in fee_values.items():
        if len({v for v, _ in observed}) == 1:
            value, page = min(observed, key=lambda item: item[1])
            pages_data[page][key] = value
    if title and not any("full_name" in fields for fields in pages_data.values()):
        name = re.fullmatch(r"(.{2,120}证券投资基金)(?:基金)?产品资料概要.*", COMPACT.sub("", title))
        if name:
            pages_data[1]["full_name"] = name[1]
    return [
        dict(kind="profile", date=public, public=public, source=url + f"#page={page}", data=data)
        for page, data in sorted(pages_data.items())
        if data
    ]


def extract_profile(raw: bytes, sid: str, public: str, url: str, title: str = "") -> list[dict]:
    """在已绑定的公告原件内提取，保留披露日期、官方链接与逐页依据。"""
    with pdfplumber.open(BytesIO(raw)) as pdf:
        if not 0 < len(pdf.pages) <= 40:
            return []
        return profile_tables(
            [(p.extract_text(), p.extract_tables()) for p in pdf.pages], sid, public, url, title
        )
