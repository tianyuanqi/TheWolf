"""同步时读取同一已存财报的基本 EPS 计算表。记录披露的组成项和页码。"""

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from hashlib import sha256
from io import BytesIO
import re

import pdfplumber
from pdfminer.pdfexceptions import PDFException
from pdfplumber.utils.exceptions import PdfminerException

from .reports import text_pages
from .sources import local_bytes, StockError


HEADING = "基本每股收益的计算过程"
TITLE = re.compile(r"[\d一二三四五六七八九十、.()（）]*" + HEADING)
NUM = r"-?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
ROWS = {
    "ordinary": ("归属于公司普通股股东的净利润", "A"),
    "opening": ("期初股份总数", "D"),
    "bonus": ("因公积金转增股本或股票股利分配等增加股份数", "E"),
    "issued": ("发行新股或债转股等增加股份数", "F"),
    "issue_months": ("增加股份次月起至报告期期末的累计月数", "G"),
    "bought": ("因回购等减少股份数", "H"),
    "buy_months": ("减少股份次月起至报告期期末的累计月数", "I"),
    "reduction": ("报告期缩股数", "J"),
    "months": ("报告期月份数", "K"),
    "weighted": ("发行在外的普通股加权平均数", r"(?:L=D\+E\+F×G/K-H×I/K-J)?"),
    "eps": ("基本每股收益", "M=A/L"),
}


def monthly_note(lines, months, expected_eps, expected_profit, closing=None, parent=None):
    """只读单列本期数。结构、利润、月份、股数算式和 EPS 均须勾稽。"""
    lines = ["".join(line.split()) for line in lines]
    if "项目序号本期数" not in lines:
        return None
    units = " ".join(line for line in lines if "单位" in line)
    if any(fx in units for fx in ("美元","港元","港币","欧元","外币","分/股")):
        return None
    scales = {"":1, "千":1000, "万":10000, "百万":1000000, "亿":100000000}
    def scale(unit):
        found = {scales[m] for m in re.findall(r"(百万|千|万|亿|)" + unit, units)}
        return found.pop() if len(found) == 1 else (None if found else 1)
    money, shares = scale(r"元(?!/股)"), scale(r"(?<!/)股(?!数|份|本)")
    if not money or not shares:
        return None
    values = {}
    for key, (label, symbol) in ROWS.items():
        matches = [re.fullmatch(label + symbol + f"({NUM})?", line) for line in lines if line.startswith(label)]
        if not matches and key in ("bought", "buy_months", "reduction"):
            values[key] = Decimal(0)  # 省略的回购行仍需与原表 L 交叉勾稽。
            continue
        if len(matches) != 1 or not matches[0]:
            return None
        raw = matches[0][1]
        if not raw and key in ("ordinary", "opening", "months", "weighted", "eps"):
            return None
        values[key] = Decimal(raw.replace(",", "") if raw else 0)
    v = values
    for k in ("opening", "bonus", "issued", "bought", "reduction", "weighted"):
        v[k] *= shares
    v["ordinary"] *= money
    if (expected_profit is not None and v["ordinary"] != expected_profit or v["eps"] != expected_eps or v["months"] != months
            or v["opening"] <= 0 or v["weighted"] <= 0):
        return None
    # 金额和股数成比例缩放会留下相同 EPS。零利润时尤其需要独立的计量单位或绝对股数。
    ending = v["opening"] + v["bonus"] + v["issued"] - v["bought"] - v["reduction"]
    if not (v["ordinary"] and v["ordinary"] in (expected_profit, parent) or closing == ending
            or re.search(r"(?:单位[：:]|[,，、])(?:百万|千|万|亿)?股", units)):
        return None
    counts = [v[k] for k in ("opening", "bonus", "issued", "bought", "reduction", "issue_months", "buy_months")]
    if any(x < 0 or x != x.to_integral_value() for x in counts) or max(v["issue_months"], v["buy_months"]) > months:
        return None
    check = v["opening"] + v["bonus"] - v["reduction"] + (v["issued"]*v["issue_months"] - v["bought"]*v["buy_months"]) / months
    if (check.quantize(Decimal(1).scaleb(v["weighted"].as_tuple().exponent), rounding=ROUND_HALF_UP) != v["weighted"]
            or (v["ordinary"] / v["weighted"]).quantize(Decimal(1).scaleb(v["eps"].as_tuple().exponent), rounding=ROUND_HALF_UP) != v["eps"]):
        return None
    return {k:format(n, "f") for k,n in values.items()}


def no_other_equity(pages):
    """核对报告期优先股说明和合并表期初、期末的其他权益工具栏。"""
    text = "".join(pages)
    if "报告期公司不存在优先股" not in text:
        return False
    balance = text.partition("合并资产负债表")[2].partition("母公司资产负债表")[0]
    return bool(re.search(r"股本[\d,.]+其他权益工具其中[：:]优先股永续债资本公积[\d,.]+", balance))


def equity_activity(raw, pages, period):
    """检查本期合并权益变动表中优先股、永续债和其他三栏，包含期内发行又赎回的情形。"""
    start = next((i for i,p in enumerate(pages) if "合并所有者权益变动表" in p and
                  (period[:4]+"年" in p or period[:4]+"年" in "".join(pages[i:i+2]))), None)
    if start is None:
        return ""
    band = None
    year = int(period[:4])
    suffix = "年半年度" if period.endswith("06-30") else "年度"
    current, prior = f"{year}{suffix}", f"{year-1}{suffix}"
    with pdfplumber.open(BytesIO(raw), pages=range(start+1, min(start+10,len(pages))+1)) as doc:
        for page in doc.pages:
            found = False
            last_bottom = 0
            for table in page.find_tables():
                if len(table.columns) < 12:
                    continue
                header = None
                grid = table.extract()
                for row, cells in zip(table.rows[:14], grid[:14]):
                    labels = ["".join((c or "").split()) for c in cells]
                    if "优先股" in labels and "永续债" in labels and "其他" in labels[labels.index("永续债")+1:]:
                        left = labels.index("优先股")
                        right = labels.index("其他", labels.index("永续债")+1)
                        header = row.cells[left][0], row.cells[right][2], row.cells[right][3]
                        break
                    if {"股本","其他权益工具","资本公积"} <= set(labels):
                        first, last = row.cells[labels.index("股本")], row.cells[labels.index("资本公积")]
                        header = first[2], last[0], max(first[3],last[3])
                        break
                top = table.bbox[1]
                if header:
                    left, right, top = header
                    titles = "".join(cell or "" for row in grid[:4] for cell in row).replace("\n","")
                    above = "".join(c["text"] for c in page.chars if last_bottom <= c["top"] < table.bbox[1])
                    if band and (prior in titles or re.search(r"上(?:年同期|期|年)金额",above) and current not in titles):
                        return f"p.{first_page}–{page.page_number} 本期合并权益变动表其他权益工具栏"
                    if right <= left:
                        return ""
                    if band is None:
                        if current not in "".join(pages[max(start,page.page_number-2):page.page_number]):
                            return ""
                        first_page = page.page_number
                    band = left, right
                if band:
                    found = True
                    # 每一续页的列界须一致；仅检查表内本期行，不计入页码和上一年度表头。
                    edges = [edge for col in table.columns for edge in (col.bbox[0],col.bbox[2])]
                    if any(min(abs(edge-x) for edge in edges) > 1 for x in band):
                        return ""
                    if any(re.search("[1-9]",c["text"]) and band[0] < (c["x0"]+c["x1"])/2 < band[1]
                           and top < (c["top"]+c["bottom"])/2 < table.bbox[3] for c in page.chars):
                        return ""
                    labels = "".join("".join((cell or "").split()) for row,cells in zip(table.rows,grid)
                                     for bounds,cell in zip(row.cells,cells) if bounds and bounds[2] <= band[0])
                    if re.search(r"四[、.]本期期末余额",labels):
                        return f"p.{first_page}–{page.page_number} 本期合并权益变动表其他权益工具栏"
                last_bottom = table.bbox[3]
            if band and not found:
                return ""
    return ""


def read_monthly_note(path, version, period, report):
    raw = local_bytes(path, 32 * 1024 * 1024)
    if sha256(raw).hexdigest() != version:
        return None
    raw_pages = text_pages(raw)
    pages = ["".join("".join(line.split()) for line in page.splitlines()
                     if line.strip() != str(i) and not line.strip().endswith("报告全文"))
             for i,page in enumerate(raw_pages, 1)]
    starts = [i for i,page in enumerate(raw_pages)
              if any(TITLE.fullmatch("".join(line.split())) for line in page.splitlines())]
    if len(starts) != 1:
        return None
    start = starts[0]
    indices = list(range(start+1, min(start+3, len(pages))+1))
    with pdfplumber.open(BytesIO(raw), pages=indices) as doc:
        lines = []
        first = None
        prior_line = ""
        for page in doc.pages:
            for line in (page.extract_text() or "").splitlines():
                compact = "".join(line.split())
                if TITLE.fullmatch(compact):
                    first, lines = page.page_number, [prior_line] if "单位" in prior_line else []
                elif first is not None:
                    lines.append(compact)
                    if compact.startswith("基本每股收益M=A/L"):
                        facts = report["facts"]
                        profit = Decimal(facts["ordinary"]["value"]) if "ordinary" in facts else None
                        parent = Decimal(facts["parent"]["value"])
                        closing = Decimal(facts["shares"]["value"]) if "shares" in facts else None
                        values = monthly_note(lines, int(period[5:7]), Decimal(facts["eps"]["value"]), profit, closing, parent)
                        if values:
                            equity = ""
                            if Decimal(values["ordinary"]) == parent and no_other_equity(pages):
                                equity = equity_activity(raw, pages, period)
                            values.update(page=f"p.{first}–{page.page_number}", ordinary_only=equity)
                        return values
                prior_line = compact
    return None


def filing_inputs(root, sid, archived, report):
    """季度股数与原版分季利润只供 EPS 对口径，保留原件版本。"""
    period = archived["date"]
    facts = report.get("facts", {})
    result = dict(version=archived["sha256"], reference=archived["evidence"], published=archived["published_at"])
    for key in ("parent", "eps", "shares"):
        item = facts.get(key, {})
        if item.get("proof") and item.get("value") is not None:
            result[key] = {k:item[k] for k in ("value", "proof")}
    if period.endswith("12-31") and "parent" in result:
        rows = [r for r in report.get("reported_quarters", []) if r.get("key") == "parent"]
        if (len(rows) == 4 and {r["quarter"] for r in rows} == {1,2,3,4} and all(r.get("proof") for r in rows)
                and sum(Decimal(r["value"]) for r in rows) == Decimal(result["parent"]["value"])):
            result["quarter_parent"] = {str(r["quarter"]):{k:r[k] for k in ("value","proof")} for r in rows}
    if root and "eps" in result and "parent" in result:
        try:
            note = read_monthly_note(root / sid / "evidence" / "filings" / (period + ".pdf"), result["version"], period, report)
        except (OSError, StockError, PDFException, PdfminerException, ValueError, InvalidOperation, KeyError):
            note = None
        if note:
            result["note"] = note
    return result
