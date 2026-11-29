"""北交所公开报告按原表表头读取两期合并数，只发布能绑定列、单位及页码的项目。"""

from decimal import Decimal
import re

from .filing_pdf import from_pages

NUMBER = r"-?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
NOTE = r"(?:\s+[一二三四五六七八九十]+(?:[、,，]\s*(?:\d+|[（(][一二三四五六七八九十百]+[）)])|[（(][一二三四五六七八九十百]+[）)]\d+))?"
LABELS = {
    r"一[、.]营业总收入": ("营业总收入", "元"),
    r"(?:其中[：:])?营业收入": ("营业收入", "元"),
    r"(?:其中[：:])?营业成本": ("营业成本", "元"),
    r"[四五六][、.]净利润(?:[（(]净亏损以[^)）]+[）)])?": ("合并净利润", "元"),
    r"(?:\d[.、])?归属于母公司(?:所有者|股东)的净利润(?:[（(]净亏损以[“\"]?[-－][”\"]?号填列[）)])?": ("归母净利润", "元"),
    r"[（(]一[）)]基本每股收益[（(]元[/／]股[）)]": ("基本每股收益", "元/股"),
    r"经营活动产生的现金流量净额": ("经营活动现金流量净额", "元"),
}
# PDFKit's text order for the published six-column product templates, including the comparison-group headers.
PRODUCT_HEADERS = {
    "营业收营业成入比上本比上毛利率比上年同期分产品营业收入营业成本毛利率%年同期年同期增减增减%增减%",
    "营业收入营业成本毛利率比类别/项目营业收入比上年同营业成本毛利率%比上年同上年同期期期增减%增减增减%",
    "分产品营业收入营业成本毛利率%营业收入比上年同期增减%营业成本比上年同期增减%毛利率比上年同期增减",
}
STATEMENT = re.compile(r"^(?:[（(][一二三四五六七八九十]+[）)])?\s*(合并|母公司)(利润表|现金流量表|资产负债表|股东权益变动表)(?:[（(]续[）)])?$")


def period_header(line, period):
    year, month = int(period[:4]), int(period[5:7])
    compact = "".join(line.split()).replace("－", "-").replace("—", "-")
    span = r"年(?:度)?" if month == 12 else fr"年1[-至]{month}月"
    return re.fullmatch(fr"项目(?:附注)?{year}{span}{year-1}{span}", compact) is not None


def statement_cells(pages, period, *, single_quarter=False):
    cells, conflicting = {}, set()
    section, header, yuan = None, False, False
    four = False
    for page, block in enumerate(pages, 1):
        block = re.sub(r"([（(]净亏损以)\s*([“\"]?)\s*([-－])\s*([”\"]?)\s*(号填列[）)])",
                       r"\1\2\3\4\5", block)
        block = re.sub(r"净亏\s*损以", "净亏损以", block)
        for line in block.splitlines():
            line = line.strip()
            heading = STATEMENT.fullmatch(line)
            if heading or re.search(r"(?:母公司|合并)(?:利润表|现金流量表|资产负债表|股东权益变动表)", line):
                section = heading[2] if heading and heading[1] == "合并" else None
                header, yuan = False, False
                continue
            if re.match(r"^(?:法定代表人|公司负责人|附[注录][：:]|第[一二三四五六七八九十]+[节章])", line):
                section = None
            if section not in ("利润表", "现金流量表"):
                continue
            if line.startswith(("单位", "币种", "金额单位")):
                yuan = re.fullmatch(r"单位[：:]\s*(?:人民币)?元", line) is not None
            if line.startswith("项目"):
                year = int(period[:4])
                four = period.endswith("09-30") and "".join(line.split()).removeprefix("项目").removeprefix("附注") == (
                    f"{year}年7-9月{year-1}年7-9月{year}年1-9月{year-1}年1-9月")
                header = four or period_header(line, period)
            if not header or not yuan or single_quarter and not four:
                continue
            for pattern, (key, unit) in LABELS.items():
                if (section == "现金流量表") != (key == "经营活动现金流量净额"):
                    continue
                skips = fr"(?:\s+{NUMBER}){{2}}" if four else ""
                pair_pattern = fr"\s+({NUMBER})\s+({NUMBER})"
                columns = pair_pattern + skips if single_quarter else skips + pair_pattern
                match = re.fullmatch(fr"({pattern}){NOTE}{columns}", line)
                if match:
                    pair = tuple(dict(label=key, unit=unit, value=v.replace(",", ""), page=page,
                                      source_label=match[1]) for v in match.groups()[1:])
                    if key in cells and [x["value"] for x in cells[key]] != [x["value"] for x in pair]:
                        conflicting.add(key)
                    cells[key] = pair
                    break
    return {k: v for k, v in cells.items() if k not in conflicting}


def profitability(pages, period, cells):
    """按报告首页所指期间，核对盈利能力表两年收入与合并利润表，再取扣非前 ROE 等指标。"""
    if "营业收入" not in cells or period[5:] not in ("06-30", "12-31"):
        return {}
    year = int(period[:4])
    annual = period.endswith("12-31")
    header = f"{year}年{year-1}年本年比上年增减%{year-2}年" if annual else "本期上年同期增减比例%"
    names = {"营业收入": ("营业收入", "元"), "归属于上市公司股东的净利润": ("归母净利润", "元"),
             "归属于上市公司股东的扣除非经常性损益后的净利润": ("扣非归母净利润", "元"),
             "加权平均净资产收益率%（依据归属于上市公司股东的净利润计算）": ("加权平均净资产收益率", "%"),
             "基本每股收益": ("基本每股收益", "元/股")}
    for page, text in enumerate(pages[:20], 1):
        section = re.search(r"(?:^|\n)(?:[（(]一[）)]|一、)\s*盈利能力\s*\n单位[：:]\s*元\s*\n(.*?)"
                            r"(?=\n(?:[（(]二[）)]|二、)|$)", text, re.S)
        if not section:
            continue
        block = section[1]
        if "".join(block.partition("营业收入")[0].split()) != header:
            continue
        found = {}
        for label, (key, unit) in names.items():
            source = r"\s*".join(re.escape(ch) for ch in label)
            suffix = "%" if unit == "%" else ""
            extra = fr"\s+{NUMBER}{suffix}" if annual else ""
            pattern = fr"(?:^|\n){source}\s+({NUMBER}){suffix}\s+({NUMBER}){suffix}\s+(?:{NUMBER}%|-){extra}(?=\s*\n|$)"
            matches = list(re.finditer(pattern, block))
            if len(matches) == 1:
                found[key] = tuple(dict(label=key, unit=unit, page=page, source_label=label,
                                        value=v.replace(",", "")) for v in matches[0].groups())
        if "营业收入" in found and all(Decimal(a["value"]) == Decimal(b["value"]) for a,b in zip(found["营业收入"], cells["营业收入"])):
            cash = []
            cash_columns = fr"{year}\s*年\s+{year-1}\s*年" if annual else r"本期金额\s+上期金额"
            for n, block in enumerate(pages, 1):
                m = re.search(r"(?:^|\n)(?:[（(]?[0-9]+[、.)）]\s*)?现金流量状况\s*\n单位[：:]\s*元\s*\n"
                              fr"项目\s+{cash_columns}\s+变动比例%\s*\n经营活动产生的现金流量净额\s+"
                              fr"({NUMBER})\s+({NUMBER})\s+(?:{NUMBER}%|-)(?=\s*\n|$)", block)
                if m:
                    cash.append(tuple(dict(label="经营活动现金流量净额", unit="元", page=n,
                                           source_label="经营活动产生的现金流量净额", value=v.replace(",", "")) for v in m.groups()))
            if len(cash) == 1:
                found["经营活动现金流量净额"] = cash[0]
            return found
    return {}


def profile(pages):
    for page, text in enumerate(pages, 1):
        m = re.search(r"(?:^|\n)[一二三四五六七八九十]+、\s*业务概要\s*\n商业模式报告期内变化情况[：:]\s*\n"
                      r"((?:公司|本公司)[^。]{6,420}。)", text)
        if m:
            return dict(text="".join(m[1].split()), page=page)


def products(pages, cells):
    if not {"营业收入", "营业成本"}.issubset(cells):
        return {}
    for page, text in enumerate(pages, 1):
        section = re.search(r"按产品分类分析[：:]\s*\n(?:[√□☑]适用\s*[√□☑]不适用\s*)?单位[：:]\s*元\s*\n(.*?)"
                            rf"\n合计\s+({NUMBER})\s+({NUMBER})\s+(?:-|—)", text, re.S)
        if not section:
            continue
        body = section[1].replace("其他业务\n收入", "其他业务收入")
        first = re.search(rf"(?m)^(\S+)\s+{NUMBER}\s+{NUMBER}\s", body)
        if not first:
            continue
        headings = "".join(body[:first.start()].split())
        if headings not in PRODUCT_HEADERS:
            continue
        rows, costs = [], []
        for match in re.finditer(rf"(?m)^([^\s\d][^\s]{{0,39}})\s+({NUMBER})\s+({NUMBER})\s+(?:{NUMBER}%|-)", body[first.start():]):
            rows.append(dict(dimension="product", name=match[1], amount=match[2].replace(",", ""), page=page))
            costs.append(Decimal(match[3].replace(",", "")))
        total, cost = (Decimal(v.replace(",", "")) for v in section.groups()[1:])
        if (rows and len({r["name"] for r in rows}) == len(rows)
                and total == sum(Decimal(r["amount"]) for r in rows) == Decimal(cells["营业收入"][0]["value"])
                and cost == sum(costs) == Decimal(cells["营业成本"][0]["value"])):
            return dict(unit="元", total=format(total, "f"), page=page, rows=rows, notes={})
    return {}


def quarterly_roe(pages, period):
    """累计和单季常同页，仅读取列出当年及上年同一累计区间的扣非前 ROE。"""
    year, month = int(period[:4]), int(period[5:7])
    if month not in (3, 9) or not any("合并利润表" in p for p in pages):
        return None
    label = "加权平均净资产收益率%（依据归属于上市公司股东的净利润计算）"
    values = []
    for page, text in enumerate(pages[:12], 1):
        if "年化" in re.sub(r"(?:未|非)年化", "", "".join(text.split())):
            continue
        sections = re.split(r"(?m)^(?=(?:项目\s*)?年初至报告期末比\s*$)", text)
        if "主要财务数据" not in "".join(text.split()) or len(sections) != 2:
            continue
        text = sections[1]
        header = "".join(text.split()).split("营业收入", 1)[0]
        if (len(header) > 140 or "上年同期" not in header or header.find(f"{year}年1-{month}月") < 0
                or header.find(f"{year-1}年1-{month}月") <= header.find(f"{year}年1-{month}月")):
            continue
        start = re.search(r"(?m)^营业收入\s+" + NUMBER, text)
        if not start:
            continue
        block = re.split(r"(?m)^\s*(?:本报告期|财务数据重大变动原因[：:])\s*$", text[start.start():], maxsplit=1)[0]
        if "年化" in re.sub(r"(?:未|非)年化", "", header + "".join(block.split())):
            continue
        row = r"\s*".join(re.escape(ch) for ch in label)
        matches = list(re.finditer(fr"(?:^|\n){row}\s+(?:-\s+)?({NUMBER})%\s+({NUMBER})%(?:\s+-)?(?=\s*\n|$)", block))
        if len(matches) == 1:
            values.append(tuple(dict(label="加权平均净资产收益率", unit="%", page=page, source_label=label,
                                     value=v.replace(",", "")) for v in matches[0].groups()))
    return values[0] if len(values) == 1 else None


def bse_tables(pages, period, layout=None, currency_proof=None, quarter_headers=None):
    from .bse_financial import EXTRACT_VERSION, filing_currency, ending_shares, quarterly_summary, summary_rows
    from .bse_valuation import annual_quarters, ordinary_equity

    result = from_pages(pages, period)
    formatted = layout or pages
    declared, _ = filing_currency(pages, formatted)
    yuan = declared is True or declared is None and bool(currency_proof)
    if declared is False:
        result["currency"] = None
    statement = statement_cells(formatted, period)
    cells = dict(statement) if yuan else {}
    roe = quarterly_roe(pages, period)
    if roe:
        cells["加权平均净资产收益率"] = roe
    summary = quarterly_summary(formatted, period, statement.get("营业收入"))
    if not yuan:
        summary = {column: {k: pair for k, pair in values.items() if pair[0]["unit"] == "%"}
                   for column, values in summary.items()}
        cells.update(summary.get("cumulative", {}))
    additions = profitability(pages, period, cells)
    if "营业收入" in cells and period.endswith(("12-31","06-30")):
        for n,text in enumerate(formatted[:22],1):
            m=re.search(r"(?:盈利能力)\s*\n单位[：:]\s*元\s*\n(.*?)\n营业收入", text,re.S)
            if not m:
                continue
            heading="".join(m[1].split())
            if period.endswith("06-30"):
                matches=heading=="本期上年同期增减比例%"
            else:
                year=int(period[:4])
                matches=(re.findall(r"20\d{2}年",heading)==[f"{year}年",f"{year-1}年",f"{year-2}年"]
                         and re.sub(r"20\d{2}年","",heading)=="本年比上年增减%")
            if matches:
                found=summary_rows(text[m.end()-4:],n,annual=period.endswith("12-31"))
                if "营业收入" in found and all(Decimal(a["value"])==Decimal(b["value"]) for a,b in zip(found["营业收入"],cells["营业收入"])):
                    additions.update(found)
    additions.update(summary.get("cumulative",{}))
    if cells:
        for name, pair in additions.items():
            if name not in cells:
                cells[name] = pair
            elif any(Decimal(a["value"]) != Decimal(b["value"]) for a,b in zip(cells[name], pair)):
                del cells[name]
        if yuan:
            result["currency"] = "CNY"
        for index, key in enumerate(("current", "prior")):
            fields = {f["label"]: f for f in result[key]}
            for name, pair in cells.items():
                if name in fields and Decimal(fields[name]["value"]) != Decimal(pair[index]["value"]):
                    del fields[name]
                else:
                    fields[name] = pair[index]
            result[key] = list(fields.values())
        quarter = dict(summary.get("quarter") or (summary.get("cumulative") if period.endswith("03-31") else {}) or {})
        if yuan and period.endswith("09-30"):
            for name, pair in statement_cells(formatted, period, single_quarter=True).items():
                if name not in quarter or all(Decimal(a["value"]) == Decimal(b["value"]) for a,b in zip(pair, quarter[name])):
                    quarter[name] = pair
                else:
                    quarter.pop(name)
        if quarter:
            result["quarter"] = [pair[0] for pair in quarter.values()]
        share = ending_shares(formatted,period)
        if share and not any(cell["label"] == share["label"] for cell in result["current"]):
            result["current"].append(share)
        if yuan:
            equity = ordinary_equity(formatted, period)
            if equity and not any(cell["label"] == equity["label"] for cell in result["current"]):
                result["current"].append(equity)
            result["reported_quarters"] = annual_quarters(formatted, period, cells, quarter_headers)
        income = products(pages, cells)
        if income:
            result["operations"]["income"] = income
    if not result["operations"].get("profile"):
        result["operations"]["profile"] = profile(pages)
    result["bse_extract_version"] = EXTRACT_VERSION
    compact = "".join("".join(pages[:20]).split())
    if re.search(r"会计数据追溯调整或重述情况[：:]?□会计政策变更□会计差错更正□其他原因√不适用", compact):
        result["no_restatement"] = True
    if currency_proof:
        result["currency_proof"] = currency_proof
    return result
