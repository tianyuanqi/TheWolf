"""提取定期报告「主要会计数据和财务指标」中列义、单位和期间明确的行。"""

import re
from collections.abc import Iterator

from .research_finance import excluded_roe_label

FIELDS = {
    "营业收入": ("营业收入", "元"),
    "归属于上市公司股东的净利润": ("归母净利润", "元"),
    "归属于上市公司股东的扣除非经常性损益的净利润": ("扣非归母净利润", "元"),
    "经营活动产生的现金流量净额": ("经营活动现金流量净额", "元"),
    "基本每股收益": ("基本每股收益", "元/股"),
    "稀释每股收益": (None, "元/股"),
    "加权平均净资产收益率": ("加权平均净资产收益率", "%"),
}
# PDF 文本层会在中文标签中换行。数值之间的空白仍是列边界。
LABEL = re.compile(r"^[ \t]*(?:" + "|".join(r"\s*".join(label) for label in FIELDS) + ")", re.MULTILINE)
CELL = re.compile(r"(?:-?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?%?|[—－-])")
TITLE = re.compile(r"(?:[（(][一二三四五六七八九十]+[）)]|[一二三四五六七八九十]*、)?主要会计数据[和及]财务指标")
REPORT = {"03-31": "第一季度", "06-30": "半年度", "09-30": "第三季度", "12-31": "年度"}
RESTATEMENT_QUESTION = "公司是否需追溯调整或重述以前年度会计数据"
ADJUSTED_ANNUAL_COLUMNS = "调整前调整后调整后调整前调整后"
MISSING = {"—", "－", "-"}


def _summary_blocks(pages: list[str], report_title: str) -> Iterator[tuple[int, str, bool]]:
    """定位章节并保留数值所在页。标题独占页尾时，仅使用同份报告紧邻页的完整表头。"""
    running_title = next(("".join(line.split()) for line in pages[0].splitlines() if line.strip()), "")
    for page, text in enumerate(pages, 1):
        lines = text.splitlines()
        start = next((i for i, line in enumerate(lines) if TITLE.fullmatch("".join(line.split()))), None)
        if start is None:
            continue
        tail = [line for line in lines[start + 1:] if line.strip()]
        trailer = ["".join(line.split()) for line in tail]
        if trailer and trailer[-1] == str(page):
            trailer.pop()
        if trailer not in ([], [RESTATEMENT_QUESTION]):
            yield page, "\n".join(tail), False
            continue
        if page >= len(pages) or report_title not in running_title:
            continue
        following = iter(line for line in pages[page].splitlines() if line.strip())
        if "".join(next(following, "").split()) != running_title:
            continue
        line = next(following, "")
        if line.strip() == str(page + 1):
            line = next(following, "")
        if "".join(line.split()) in {"□是☑否", "□是√否", "□是\uf052否"}:
            line = next(following, "")
        yield page + 1, "\n".join([line, *following]), True


def summary_fields(pages: list[str], period: str) -> dict:
    """按同页完整表头识别当期、单季及上年可比值。重述年报使用原表明确标记的上年调整后列。"""
    if not pages:
        return {}
    year, ending = period[:4], period[5:]
    title = REPORT.get(ending)
    report_title = f"{year}年{title}报告"
    if not title or report_title not in "".join(pages[0].split()):
        return {}
    compact = "".join("".join(p.split()) for p in pages)
    if not re.search(r"合并(?:年初到报告期末)?利润表", compact):
        return {}
    # 使用本报告的金额单位定义或公司记账本位币声明，外币换算及子公司币种本身不构成证据。
    glossary = any("释义" in p and "元、万元" in p and "指人民币元、人民币万元" in "".join(p.split())
                   for p in pages)
    rmb = glossary or re.search(r"本公司以人民币为记账本位币|财务报表以人民币元列[报示]", compact)
    declarations = re.findall(
        r"(?:本(?:集团|公司)(?:的)?(?:合并)?财务报表|(?:本)?(?:合并)?财务报表)(?:均)?(?:以|采用)"
        r"([^，。；]{1,12}?)(?:列报|列示|呈列|(?:作?为)(?:列报|呈报)货币)", compact)
    if any(currency not in {"人民币", "人民币元", "CNY", "RMB"} for currency in declarations):
        rmb = False
    annual = ending == "12-31"
    q3 = ending == "09-30"
    if annual:
        y = int(year)
        header = f"{y}年{y-1}年本年比上年增减{y-2}年"
    elif q3:
        header = "本报告期本报告期比上年同期增减年初至报告期末年初至报告期末比上年同期增减"
    else:
        header = "本报告期上年同期本报告期比上年同期增减"
    matches = []
    for page, block, continued in _summary_blocks(pages, report_title):
        # 指标期末余额表在同页接续，不能沿用损益表的本期、上期列。
        block = re.split(r"本报告期末|\d{4}\s*年末|总\s*资\s*产|[（(]二[）)]", block, maxsplit=1)[0]
        labels = list(LABEL.finditer(block))
        if not labels:
            continue
        prefix = "".join(block[:labels[0].start()].split()).removesuffix("（%）")
        adjusted = annual and prefix.endswith(header + ADJUSTED_ANNUAL_COLUMNS)
        columns = header + ADJUSTED_ANNUAL_COLUMNS if adjusted else header
        if not prefix.endswith(columns):
            continue
        intro = prefix.removesuffix(columns)
        if intro and (continued or not re.fullmatch(
                RESTATEMENT_QUESTION + (r"[☑√\uf052]是□否追溯调整或重述原因会计政策变更" if adjusted
                                        else r"□是[☑√\uf052]否"), intro)):
            continue
        if adjusted:
            width, current, comparison = 6, 0, ("prior", 2)
        elif q3:
            width, current, comparison = 4, 2, ("quarter", 0)
        else:
            width, current, comparison = 4 if annual else 3, 0, ("prior", 1)
        fields = {"current": [], "quarter": [], "prior": [], "currency": "CNY" if rmb else None}
        for i, match in enumerate(labels):
            name = "".join(match.group().split())
            label, unit = FIELDS[name]
            if not label or (not rmb and unit != "%"):
                continue
            if unit == "%" and excluded_roe_label(re.split(r"[\d%—]", block[:match.start()])[-1] + name):
                continue
            end = labels[i+1].start() if i+1 < len(labels) else len(block)
            row = block[match.end():end].strip()
            # 有限的单位标记可位于数字前后（跨行提取时末尾的括号常落在下一行）。
            unit_label = r"[（(]\s*" + r"\s*".join(re.escape(c) for c in unit) + r"\s*[）)]"
            row, count = re.subn(unit_label, " ", row)
            if (unit != "%" and count != 1) or count > 1:
                continue
            values = row.split()
            if len(values) != width or not all(CELL.fullmatch(v) for v in values):
                continue
            if adjusted and any(v not in MISSING and v.endswith("%") != (unit == "%" or col == 3)
                                for col, v in enumerate(values)):
                continue
            for dest, pos in (("current", current), comparison):
                value = values[pos]
                if value in MISSING or value.endswith("%") != (unit == "%"):
                    continue
                cell = dict(label=label, source_label=name, unit=unit, page=page,
                            value=value.replace(",", "").removesuffix("%"))
                if adjusted and dest == "prior":
                    cell["adjusted"] = True
                fields[dest].append(cell)
        if fields["current"]:
            matches.append(fields)
    return matches[0] if len(matches) == 1 else {}
