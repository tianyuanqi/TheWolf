"""从正式报告文本层读取可定位的合并本期栏、主营段落和本期收入构成。"""

import re
from decimal import Decimal

from .bank_statement import group_income
from .bank_notes import annual_quarters, ordinary_equity, parent_basis_page, region_income
from .filing_summary import summary_fields

NUMBER = r"-?(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]+)?"
ROW = re.compile(rf"(.+?)\s+({NUMBER})\s+({NUMBER})")
PERIOD_HEADERS = {
    "项目本期发生额上期发生额",
    "项目本期金额上期金额",
    "项目年初至报告期末上年同期",
    "项目本期金额上年同期金额",
}
FINANCE_LABELS = {
    "合并利润表": {
        "营业总收入": "营业总收入",
        "营业收入": "营业收入",
        "营业成本": "营业成本",
        "归属于母公司股东的净利润": "归母净利润",
        "归属于母公司所有者的净利润": "归母净利润",
        "净利润": "合并净利润",
    },
    "合并现金流量表": {"经营活动产生的现金流量净额": "经营活动现金流量净额"},
    "合并资产负债表": {"普通股股东净资产": "普通股股东净资产"},
}
DIMENSIONS = {"分产品": "product", "分行业": "industry", "分地区": "region"}


def strip_numbering(line: str) -> str:
    return re.sub(r"^(?:[一二三四五六七八九十]+、|[（(]\d+[)）]|\d+[.、])\s*", "", line).strip()


def from_pages(pages: list[str], period_end: str) -> dict:
    """只有本期／比较期列明确且单位可核对的表才提取，不猜单列金额或跨页表头。"""
    cells, rows, notes, profile = {}, [], {}, None
    ambiguous = set()
    comparative, disclosure_pages = {}, {}
    total = None
    currency = None
    for page, text in enumerate(pages, 1):
        section, dimension, header, unit = None, None, False, False
        lines = text.splitlines()
        for line_index, source_line in enumerate(lines):
            line = strip_numbering(source_line.strip())
            compact = "".join(line.split())
            # 文本层有时把章节号单独排在上一行。
            if compact == "、报告期内公司从事的主要业务":
                compact = compact[1:]
            if compact in FINANCE_LABELS or compact in ("营业收入构成", "报告期内公司从事的主要业务"):
                section = compact
                dimension, header, unit = None, False, False
                continue
            if not compact or not section:
                continue
            if section == "报告期内公司从事的主要业务":
                if not profile and line.startswith(("公司主要从事", "本公司主要从事")):
                    paragraph = [line]
                    for continuation in lines[line_index + 1:]:
                        if "。" in paragraph[-1] or not continuation.strip() or strip_numbering(continuation) != continuation.strip():
                            break
                        paragraph.append(continuation.strip())
                    sentence, stop, _ = "".join(paragraph).partition("。")
                    if stop:
                        profile = dict(text=sentence + stop, page=page)
                section = None
                continue
            if compact in ("单位：元币种：人民币", "币种：人民币单位：元", "单位：人民币元"):
                unit, currency = True, "CNY"
                continue
            headers = PERIOD_HEADERS
            if section == "合并资产负债表":
                headers = {"项目期末余额期初余额"}
            elif section in FINANCE_LABELS and not period_end.endswith(("03-31", "12-31")):
                headers = {"项目年初至报告期末上年同期"}
            if compact in headers:
                header = compact
                continue
            if section == "营业收入构成" and compact in DIMENSIONS:
                dimension = DIMENSIONS[compact]
                continue
            gap = re.fullmatch(r"本期(?:原表|报告)?未披露(产品|行业|地区)分拆[。]?", compact)
            if section == "营业收入构成" and gap:
                notes[DIMENSIONS["分" + gap[1]]] = line
                disclosure_pages[DIMENSIONS["分" + gap[1]]] = page
                continue
            row = ROW.fullmatch(line)
            if not row:
                # 未能识别前表的列名时也要截断，后面的母公司表不能借用“合并”和单位。
                if not header and (re.fullmatch(r"编制单位[：:]\s*[^：:]{1,70}", line)
                                   or re.fullmatch(r"[0-9年月日至—－–.\- ]{4,35}", line)):
                    continue
                section = None
                continue
            if not header or not unit:
                section = None
                continue
            label = row[1].strip().removeprefix("其中：").strip()
            value = row[2].replace(",", "")
            if section == "营业收入构成":
                if label == "营业收入合计":
                    total = dict(total=value, page=page)
                elif dimension:
                    rows.append(dict(dimension=dimension, name=label, amount=value, page=page))
            elif key := FINANCE_LABELS[section].get(label):
                if key in cells:
                    ambiguous.add(key)
                cells[key] = dict(label=key, source_label=label, value=value, unit="元", page=page)
                if "上年同期" in header and section != "合并资产负债表":
                    comparative[key] = dict(cells[key], value=row[3].replace(",", ""))
    summary = summary_fields(pages, period_end)
    bank = group_income(pages, period_end)
    quarters = []
    if bank.get("income"):
        bank["current"].extend(ordinary_equity(pages, period_end))
        if period_end.endswith(("12-31", "06-30")):
            totals = tuple(Decimal(next(v["value"] for v in bank[col] if v["label"] == "营业收入")) / 1000000
                           for col in ("current", "prior"))
            bank["income"]["rows"].extend(region_income(pages, period_end, totals))
        if period_end.endswith("12-31"):
            quarters = annual_quarters(pages, int(period_end[:4]), bank["current"])
            bank.setdefault("quarter", []).extend(dict(label=q["label"], source_label=q["source_label"],
                                                      page=q["page"], value=q["value"], unit="元")
                                                 for q in quarters if q["quarter"] == 4)
    for field in [*summary.get("current", []), *bank.get("current", [])]:
        label = field["label"]
        if label in cells and Decimal(cells[label]["value"]) != Decimal(field["value"]):
            ambiguous.add(label)
        cells.setdefault(label, field)
    prior = dict(comparative)
    prior_conflicts = set(ambiguous)
    for field in [*summary.get("prior", []), *bank.get("prior", [])]:
        label = field["label"]
        if label in prior and (prior[label]["unit"] != field["unit"] or Decimal(prior[label]["value"]) != Decimal(field["value"])):
            prior_conflicts.add(label)
        prior.setdefault(label, field)
    income = dict(unit="元", rows=rows, notes=notes, disclosure_pages=disclosure_pages, **(total or {}))
    return dict(
        currency="CNY" if bank else currency or summary.get("currency"),
        scope="合并",
        current=[v for k, v in cells.items() if k not in ambiguous],
        quarter=[v for v in [*summary.get("quarter", []), *bank.get("quarter", [])] if v["label"] not in ambiguous],
        prior=[v for k, v in prior.items() if k not in prior_conflicts],
        ps_note=bank.get("ps_note"),
        roe_note=bank.get("roe_note"),
        reported_quarters=[{k: q[k] for k in ("key", "quarter", "value", "proof")} for q in quarters if q["key"] != "cash"],
        parent_basis_page=parent_basis_page(pages, period_end) if bank.get("income") else None,
        revenue_note=("银行合并利润表列示营业收入合计，尚未核实营业总收入口径" if bank.get("income") else None),
        inapplicable=bank.get("inapplicable", []),
        operations={"income": bank.get("income", income), "profile": profile or bank.get("profile")},
    )


def currency_context(raw: bytes, pages: list[str], filing: dict, annual: dict | None = None) -> dict:
    """本期合并表的期初与上年人民币合并表期末逐项勾稽。证据固定到原件指纹。"""
    from .bse_financial import currency_basis
    from .reports import table_pages
    starts = (i for i,p in enumerate(pages) if any(re.fullmatch(
        r"(?:[（(一二三四五六七八九十\d、.）)]+)?合并资产负债表", "".join(line.split())
    ) for line in p.splitlines()))
    indices = {j for i in starts for j in range(i, min(i+6, len(pages)))}
    layout = table_pages(raw, indices) if indices else []
    proof, anchors = currency_basis(pages, layout, filing, annual)
    context = {"balance_anchor": anchors}
    if proof:
        context.update(currency_proof=proof, currency="CNY")
    return context


def from_pdf(raw: bytes, pages: list[str], period: str) -> dict:
    """合并文本层与坐标核验结果，原件和报告期由调用方先行固定。"""
    from .filing_layout import with_layout
    return with_layout(raw, pages, period, from_pages(pages, period))
