"""从主要会计数据表的原始单元格读取披露值，按物理列而非数组下标绑定多层表头。"""

from dataclasses import dataclass
from io import BytesIO
import re

import pdfplumber
from pdfminer.pdfexceptions import PDFException
from pdfplumber.utils.exceptions import PdfminerException

from .bse_financial import currency_declaration
from .filing_layout import SCALE, amount, compact
from .research_finance import excluded_roe_label


SUMMARY = re.compile(r"^(?:第[一二三四五六七八九十]+节|[一二三四五六七八九十]+、|\([一二三四五六七八九十]+\)|\d+(?:\.\d+)*[.、]?)?"
                     r"(?:(?:基于中国企业会计准则编制的|公司|近三年)?主要(?:会计数据(?:及|和|与)财务指标|财务数据|财务指标|会计数据)|会计数据和财务指标)$")
END = re.compile(r"^(?:[（(一二三四五六七八九十\d§].{0,8})?(?:非经常性损益项目|主要会计数据.{0,10}变动|股东(?:信息|情况)|重要事项|营运情况|偿债能力|母公司(?:财务|利润|资产)|合并(?:利润表|资产负债表))")
UNIT = re.compile(r"(?:金额|货币)?单位:(人民币)?(百万元|亿元|万元|千元|元)(人民币)?(?:[,，]?币种:(人民币|美元|港币|港元|欧元))?"
                  r"(?:\((?:另有说明者除外|除另有说明外)\))?")
SUFFIX = re.compile(r"\((人民币)?(百万元|亿元|万元|千元|元)(/股)?\)$")
FIELDS = {
    "营业收入": "营业收入", "营业总收入": "营业总收入", "净利润": "合并净利润",
    "归属于上市公司股东的净利润": "归母净利润", "归属于母公司股东的净利润": "归母净利润",
    "归属于本行股东的净利润": "归母净利润",
    "归属于本公司股东的净利润": "归母净利润",
    "归属于本公司股东的扣除非经常性损益的净利润": "扣非归母净利润",
    "归属于母公司所有者的净利润": "归母净利润",
    "扣除非经常性损益后归属于母公司所有者的净利润": "扣非归母净利润",
    "归属于上市公司股东的扣除非经常性损益的净利润": "扣非归母净利润",
    "归属于上市公司股东的扣除非经常性损益后的净利润": "扣非归母净利润",
    "归属于母公司股东扣除非经常性损益后的净利润": "扣非归母净利润",
    "扣除非经常性损益后归属于本行股东的净利润": "扣非归母净利润",
    "经营活动产生的现金流量净额": "经营活动现金流量净额", "经营活动的现金流量净额": "经营活动现金流量净额",
    "基本每股收益": "基本每股收益", "基本和稀释每股收益": "基本每股收益",
    "每股经营活动产生的现金流量净额": "每股经营现金流",
    "加权平均净资产收益率": "加权平均净资产收益率",
}
ERRORS = (PDFException, PdfminerException, ValueError, OverflowError, RecursionError)


@dataclass(frozen=True)
class Cell:
    left: float
    right: float
    text: str

    @property
    def center(self):
        return (self.left + self.right) / 2


def role(header: str, period: str) -> str | None:
    """单季的上年同期不得写入累计比较栏。调整前、期末余额及百分比栏均不取。"""
    if any(s in header for s in ("比", "增减", "变动", "调整前", "期末余额", "年度末", "年末")):
        return None
    header = header.removesuffix("调整后")
    year, month = int(period[:4]), int(period[5:7])
    dated = re.fullmatch(r"(?:年初至报告期末|本报告期|上年同期|本期|上年)?\(?(\d{4})年(\d{1,2})[-至~—](\d{1,2})月\)?", header)
    if dated:
        y, first, last = map(int, dated.groups())
        if y not in (year, year-1) or last != month:
            return None
        if first == 1:
            return "current" if y == year else "prior"
        return "quarter" if y == year and first == month-2 else None
    if header == "年初至报告期末":
        return "current"
    if header in ("本期", "本报告期", "报告期"):
        if month == 9:
            return "quarter" if header == "本报告期" else None
        return "current"
    if header == "上年同期":
        return "prior"
    if month == 12 and header.removesuffix("度") in (f"{year}年", f"{year-1}年"):
        return "current" if header.startswith(str(year)) else "prior"
    return None


def field(label: str):
    suffix = SUFFIX.search(label)
    name = label[:suffix.start()] if suffix else label
    name = re.sub(r"(?:%?\(依据归属于上市公司股东的净利润计算\)|\((?:未年化|非年化)(?:,%)?\)|\(%\)|%)$", "", name)
    target = FIELDS.get(name)
    if not target or (suffix and suffix[3] and target not in ("基本每股收益","每股经营现金流")):
        return None
    return target, (suffix[2] if suffix else None), bool(suffix and suffix[1])


def records(table):
    return [[Cell(box[0], box[2], text.strip()) for text, box in zip(row, geometry.cells) if box and text]
            for row, geometry in zip(table.extract(), table.rows)]


def sparse_summary(rows, period, ordered, page, scale, rmb, result):
    """装饰线只框住本年数值时，用另一文字布局的原行与该物理列逐项相互核对。"""
    if not rows or not period.endswith("12-31"):
        return
    headers = rows[0]
    if not headers or compact(headers[0].text) not in ("主要会计数据", "主要财务指标"):
        return
    anchor = [c for c in headers if role(compact(c.text),period) == "current"]
    if len(anchor)!=1 or not any("比上年" in compact(c.text) for c in headers):
        return
    current = anchor[0]
    if any(re.search(r"20\d{2}",c.text) for c in headers if c.center < current.center):
        return
    isolated = {amount(row[0].text) for row in rows[1:] if len(row)==1 and
                current.left <= row[0].center <= current.right and amount(row[0].text) is not None}
    if not isolated:
        return
    in_table = False
    previous = ""
    for line in ordered.splitlines():
        text = compact(line)
        if text.startswith(compact(headers[0].text)+period[:4]+"年"):
            in_table = True
            continue
        if not in_table:
            continue
        if (text.startswith(period[:4]+"年末") or SUMMARY.fullmatch(text) or END.match(text)
                or re.match(r"^[一二三四五六七八九十]+、",text)):
            break
        parts = line.strip().split()
        i = next((n for n,w in enumerate(parts) if amount(w) is not None),len(parts))
        if i==len(parts):
            previous = text
            continue
        label = compact("".join(parts[:i]))
        matched = field(previous+label) or field(label)
        previous = ""
        value = amount(parts[i])
        if not matched or value not in isolated or matched[0]=="合并净利润":
            continue
        target,local,_ = matched
        unit = "%" if target=="加权平均净资产收益率" else "元/股" if target in ("基本每股收益","每股经营现金流") else "元"
        if unit!="%" and (not rmb or (unit=="元" and not (local or scale))):
            continue
        source = local or scale if unit=="元" else unit
        result["current"].append(dict(label=target,source_label=label,unit=unit,page=page,
            value=format(value*SCALE.get(source,1),"f"),source_value=format(value,"f"),source_unit=source))


def joined_label(rows, index, left_edge):
    """只使用金额行紧邻的纯行名片段，不能跨过另一条有数值的科目。"""
    def label(row):
        return "".join(compact(c.text) for c in row if c.center < left_edge)

    name = label(rows[index])
    if not name:
        return None
    pieces = []
    for direction in (-1, 1):
        fragments = [""]
        for offset in (1, 2, 3):
            pos = index + direction*offset
            if not 0 <= pos < len(rows):
                break
            row = rows[pos]
            if not row or any(c.center >= left_edge for c in row):
                break
            part = label(row)
            fragments.append(part+fragments[-1] if direction < 0 else fragments[-1]+part)
        pieces.append(fragments)
    matches = {s for a in pieces[0] for b in pieces[1] if field(s := a+name+b)}
    if len({field(s)[0] for s in matches}) != 1:
        return None
    if any(field(s)[0] == "加权平均净资产收益率" for s in matches) and excluded_roe_label(
        pieces[0][-1] + name + pieces[1][-1]
    ):
        return None
    return max(matches, key=len)


def table_facts(table, page_no, period, table_unit, rmb, result, continuation=None):
    rows = records(table)
    first = next((i for i, row in enumerate(rows) if any(amount(c.text.rstrip("%％")) is not None for c in row)), 0)
    if not rows or first > 6 or len(rows[first]) < 2:
        return
    headers = rows[:first]
    if continuation and not any(role(compact(c.text), period) for row in headers for c in row):
        headers, left_edge = continuation
        first = 0
    elif not headers:
        return
    else:
        left_edge = rows[first][0].right
    def column(cell):
        text = "".join(compact(c.text) for row in headers for c in row if c.left < cell.center < c.right)
        return role(text, period)
    roles = {column(c) for row in headers for c in row if c.center >= left_edge}
    if not ({"current", "quarter"} & roles):
        return
    group_profit = any("归属于母公司所有者的净利润" in "".join(compact(c.text) for c in row if c.center < left_edge)
                       for row in rows[first:])
    for i in range(first, len(rows)):
        row = rows[i]
        if any("本报告期末" in c.text or "上年度末" in c.text or re.fullmatch(r"\d{4}年末", c.text) for c in row):
            break
        if len(row) < 2:
            continue
        label = joined_label(rows, i, left_edge)
        if not label:
            left, top, _, bottom = table.rows[i].bbox
            if left >= left_edge:
                continue
            # 行首被竖线切开时，同一金额格高度内应先逐行横读，再拼接多行科目。
            physical = compact(table.page.crop((left, top, left_edge, bottom)).extract_text())
            if not field(physical):
                continue
            label = physical
        target, local_unit, local_rmb = field(label)
        if target == "合并净利润" and not group_profit:
            continue
        unit = "%" if target == "加权平均净资产收益率" else "元/股" if target in ("基本每股收益", "每股经营现金流") else "元"
        scale = local_unit or table_unit
        if unit != "%" and (not (rmb or local_rmb) or (unit == "元" and not scale)):
            continue
        used = {}
        for cell in row:
            key = column(cell) if cell.center >= left_edge else None
            if not key or (key == "prior" and "current" not in roles):
                continue
            text = cell.text.strip()
            numeric = amount(text.rstrip("%％") if unit == "%" else text)
            if numeric is None:
                continue
            if key in used:
                used[key] = None
                continue
            value = numeric*SCALE[scale] if unit == "元" else numeric
            used[key] = dict(label=target, source_label=label, value=format(value, "f"), unit=unit, page=page_no,
                             source_value=format(numeric, "f"), source_unit=scale if unit == "元" else unit)
        for key, fact in used.items():
            if fact:
                result[key].append(fact)
    return headers, left_edge


def summary_cells(raw, pages, period, tables, result):
    if not any(re.search(r"合并(?:年初到报告期末|及(?:母)?公司)?利润表", compact(p)) for p in pages):
        return
    indices = {j for i,p in enumerate(pages[:25]) if any(SUMMARY.fullmatch(compact(s)) for s in p.splitlines())
               for j in range(i+1, min(len(pages), i+3)+1)}
    declared, _ = currency_declaration(pages)
    if not indices or declared is False:
        return
    from .reports import table_pages
    ordered = None
    try:
        with pdfplumber.open(BytesIO(raw), pages=sorted(indices)) as doc:
            previous_table = None
            for page in doc.pages:
                try:
                    lines = page.extract_text_lines(return_chars=False)
                    for table in page.find_tables():
                        preceding = [compact(s["text"]) for s in lines if s["top"] < table.bbox[1]]
                        active = False
                        unit, currency = None, declared is True or bool(tables.get("currency_proof"))
                        previous = [compact(s) for prior in pages[max(0,page.page_number-2):page.page_number-1]
                                    for s in prior.splitlines()]
                        for line in [*previous, *preceding]:
                            if SUMMARY.fullmatch(line):
                                active = True
                            elif END.match(line):
                                active = False
                                unit, currency = None, declared is True or bool(tables.get("currency_proof"))
                            if active and "单位:" in line:
                                unit_line = line[1:-1] if line.startswith("(") and line.endswith(")") else line
                                match = UNIT.fullmatch(unit_line)
                                unit = match[2] if match else None
                                if not match or (match[4] and match[4] != "人民币"):
                                    currency = False
                                    unit = None
                                elif match[1] or match[3] or match[4]:
                                    currency = True
                        observed = records(table)
                        data_row = next((row for row in observed if sum(amount(c.text.rstrip("%％")) is not None for c in row)>=2),[])
                        bounds = tuple(c.center for c in data_row[1:])
                        continued = None
                        if (previous_table and previous_table[0] == page.page_number-1 and table.bbox[1] < page.height*.23
                                and len(bounds) >= 2 and len(bounds) == len(previous_table[1])
                                and all(abs(a-b) < 3 for a,b in zip(bounds, previous_table[1]))
                                and not any(END.match(s) or SUMMARY.fullmatch(s) for s in preceding)):
                            continued, unit, currency = previous_table[2:]
                        previous_table = None
                        if active or continued:
                            header = table_facts(table, page.page_number, period, unit, currency, result, continued)
                            if not header and active:
                                rows = records(table)
                                if rows and rows[0] and compact(rows[0][0].text) in ("主要会计数据","主要财务指标"):
                                    if ordered is None:
                                        ordered = table_pages(raw,{n-1 for n in indices})
                                    sparse_summary(rows,period,ordered[page.page_number-1],page.page_number,unit,currency,result)
                            if header and table.bbox[3] > page.height*.76:
                                previous_table = page.page_number, bounds, header, unit, currency
                except ERRORS:
                    continue
                finally:
                    page.close()
    except ERRORS:
        return
