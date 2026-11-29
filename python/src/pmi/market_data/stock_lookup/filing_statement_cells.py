"""读取年报合并主表的物理列。报表范围、期间、币种和金额单位均来自原件。"""

from dataclasses import dataclass
from io import BytesIO
import re

import pdfplumber

from .bse_financial import currency_declaration
from .filing_cells import ERRORS, records
from .filing_layout import CASH, PROFIT, SCALE, amount, clean_field, compact, currency_unit
from .reports import table_pages

TITLE = re.compile(r"(?:\([一二三四五六七八九十]+\)|[一二三四五六七八九十\d]+[.、])?(?:20\d{2}年度)?"
                   r"(合并及(?:母)?公司|合并|母公司|公司)?(利润表|现金流量表|资产负债表|(?:股东|所有者)权益变动表)(?:\(续\))?")
STOP = re.compile(r"^(?:法定代表人|公司负责人|后附财务报表附注|财务报表附注|第[一二三四五六七八九十]+节)")
CASH_LABELS = dict(CASH, **{"经营活动产生/(使用)的现金流量净额": "经营活动现金流量净额"})
UNITS = r"(百万元|亿元|万元|千元|元)"


def annual_note_pairs(lines, index, width, labels):
    """同一表头下每个原行取一次，缺列、错列和重复都不组成依据。"""
    values = {}
    for line in lines[index:]:
        fields = line.split()
        if not fields or fields[0] not in labels:
            continue
        nums = tuple(amount(s) for s in fields[1:])
        if len(nums) != width or None in nums or fields[0] in values:
            return {}
        values[fields[0]] = nums
    return values


def corroborated_annual_summary(pages, period, tables, result):
    """扫描主表的年报可由两个合并附注与年度摘要的本年及上年六个原数相互验证。"""
    from .filing_layout import SUMMARY

    if not period.endswith("-12-31") or tables.get("currency") != "CNY":
        return
    year = int(period[:4])
    year_pair = f"{year}年{year-1}年"
    sales_tables, cash_tables = [], []
    for n, page in enumerate(pages, 1):
        if "合并财务报表主要项目注释" not in compact(page):
            continue
        lines = page.splitlines()
        bounds = [compact(line) for line in lines]
        if f"{year}年度人民币元" not in bounds[:7]:
            continue
        for pos, line in enumerate(bounds[:-1]):
            if line != year_pair:
                continue
            if (bounds[pos + 1] == "收入成本收入成本" and pos and
                    "营业收入和营业成本情况" in bounds[pos - 1]):
                values = annual_note_pairs(lines, pos + 2, 4, {"主营业务", "其他业务", "合计"})
                if (len(values) == 3 and all(a + b == total for a, b, total in
                        zip(values["主营业务"], values["其他业务"], values["合计"]))):
                    sales_tables.append((n, values["合计"]))
            if pos and "将净利润调节为经营活动现金流量" in bounds[pos - 1]:
                values = annual_note_pairs(lines, pos + 1, 2, {"净利润", "经营活动产生的现金流量净额"})
                if len(values) == 2:
                    cash_tables.append((n, values))
    if len(sales_tables) != 1 or len(cash_tables) != 1:
        return
    sales_page, (sales, cost, prior_sales, prior_cost) = sales_tables[0]
    cash_page, flows = cash_tables[0]
    anchors = {"营业收入": (sales, prior_sales), **flows}
    aliases = {**SUMMARY, "净利润": ("合并净利润", "元")}
    headers = {f"{name}{year_pair}本期比上年同期增减(%){year-2}年": name for name in ("主要会计数据", "主要财务指标")}
    for n, page in enumerate(pages[:40], 1):
        lines = page.splitlines()
        if not any(compact(s) == "近三年主要会计数据" for s in lines):
            continue
        rows, active = {}, None
        for index, line in enumerate(lines):
            norm = compact(line)
            if norm in headers:
                active = headers[norm]
                if active == "主要会计数据" and not any(compact(l) in ("单位:元", "单位:人民币元")
                                                   for l in lines[max(0, index-3):index]):
                    active = None
                continue
            if "年末" in norm or "分季度" in norm:
                active = None
            fields = line.split()
            if not active or len(fields) < 4:
                continue
            name = compact(fields[0])
            if name not in aliases or (aliases[name][1] == "元") != (active == "主要会计数据"):
                continue
            pair = tuple(amount(s) for s in fields[1:3])
            if None in pair or name in rows:
                rows.clear()
                break
            rows[name] = pair
        if not all(rows.get(k) == v for k, v in anchors.items()):
            continue
        for name, pair in rows.items():
            label, unit = aliases[name]
            for role, value in zip(("current", "prior"), pair):
                result[role].append(dict(label=label, value=str(value), unit=unit, page=n,
                                         source_label=f"{name}（与 p.{sales_page}、p.{cash_page} 两期合并附注勾稽）"))
        for role, value in (("current", cost), ("prior", prior_cost)):
            write_cell(result, role, "营业成本", "收入、成本合计（两期合并附注）", value, "元", sales_page)


def reconciled_notes(raw, pages, period, tables, result):
    """主表有扫描页时，用同版本累计现金流勾稽合并附注，用收入及现金流勾稽变动分析表。"""
    from .filing_layout import same_disclosure
    from decimal import Decimal

    if not period.endswith("12-31"):
        return
    facts = [*tables.get("current", []), *result["current"]]
    def fact(name):
        cells = [f for f in facts if f["label"]==name and f["unit"]=="元" and f.get("value") is not None]
        if cells and (match:=same_disclosure(cells)):
            return Decimal(match["value"])
        return None
    cash, sales = fact("经营活动现金流量净额"),fact("营业收入")
    if cash is None:
        return
    net, cost = fact("合并净利润"),fact("营业成本")
    candidates = {i for i,p in enumerate(pages) if
                  (net is None and "将净利润调节为经营活动现金流量" in compact(p)) or
                  (cost is None and sales is not None and "利润表及现金流量表相关科目变动分析表" in compact(p))}
    if not candidates:
        return
    ordered = table_pages(raw,candidates)
    year = int(period[:4])
    for i in candidates:
        lines = ordered[i].splitlines()
        body = compact(ordered[i])
        if "母公司财务报表" in body:
            continue
        management = "利润表及现金流量表相关科目变动分析表" in body
        if management:
            header = "科目本期数上年同期数变动比例(%)"
            target,label = "营业成本","营业成本"
        else:
            if "合并财务报表" not in body or "将净利润调节为经营活动现金流量" not in body:
                continue
            header = f"{year}年{year-1}年"
            target,label = "合并净利润","净利润"
        at = [n for n,l in enumerate(lines) if compact(l)==header]
        if len(at)!=1:
            continue
        units = {unit for l in lines[:at[0]] if (unit:=local_unit(compact(l),False))}
        if len(units)!=1:
            continue
        unit = units.pop()
        values = {}
        for line in lines[at[0]+1:]:
            cols = line.split()
            if len(cols)>=3 and amount(cols[1]) is not None and amount(cols[2]) is not None:
                if cols[0] in values:
                    values[cols[0]] = None
                else:
                    values[cols[0]] = amount(cols[1])
        flow = values.get("经营活动产生的现金流量净额")
        revenue = values.get("营业收入")
        if flow is None or flow*SCALE[unit]!=cash or management and (revenue is None or revenue*SCALE[unit]!=sales):
            continue
        if (value:=values.get(label)) is not None:
            write_cell(result,"current",target,label+"（与本期合并现金流勾稽）",value,unit,i+1)


def local_unit(line, rmb):
    if unit := currency_unit(line):
        return unit
    match = re.fullmatch(r"\(?(?:除(?:特别|另有)(?:注明|说明)外,?)?(?:金额)?单位(?:均为|为|:)(人民币)?" + UNITS + r"\)?", line)
    if not match:
        match = re.fullmatch(r"20\d{2}年度(人民币)" + UNITS, line)
    if not match:
        match = re.fullmatch(r"(人民币)" + UNITS, line)
    if match and (match[1] or rmb):
        return match[2]
    return None


@dataclass(frozen=True)
class PeriodColumns:
    # 中心坐标来自印刷表头。期间是主表的一部分，不能跨到下一张表。
    label_end: float
    centers: tuple
    roles: tuple
    bounds: tuple

    def values(self, row):
        label = "".join(compact(c.text) for c in row if c.center < self.label_end)
        values = {}
        for cell in row:
            if cell.center < self.label_end:
                continue
            index = next((i for i,(left,right) in enumerate(self.bounds) if left <= cell.center < right), None)
            if index is None or not (key := self.roles[index]):
                continue
            if key in values:
                return label, {}
            values[key] = amount(cell.text)
        return label, values


def ruled_header(row, year, dated=False):
    texts = [compact(c.text) for c in row]
    if "项目" not in texts:
        return None
    relative = {"本期金额":"current","本期发生额":"current","上期金额":"prior","上期发生额":"prior"} if dated else {}
    dates = [c for c in row if re.match(r"20\d{2}年", compact(c.text)) or compact(c.text) in relative]
    if len(dates) != 2:
        return None
    roles = []
    for cell in dates:
        if compact(cell.text) in relative:
            roles.append(relative[compact(cell.text)])
            continue
        match = re.fullmatch(r"(20\d{2})年度?(?:\((?:(?:经|已)?重述|重述后|调整后)"
                             r"(?:,附注[一二三四五六七八九十\d]+(?:\(\d+\))?)?\))?", compact(cell.text))
        if not match:
            return None
        roles.append({str(year): "current", str(year-1): "prior"}.get(match[1]))
    if set(roles) != {"current", "prior"}:
        return None
    notes = [c.center for c in row if compact(c.text).startswith("附注")]
    label_end = min(notes) - 3 if notes else dates[0].left
    return PeriodColumns(label_end, tuple(c.center for c in dates), tuple(roles), tuple((c.left,c.right) for c in dates))


def write_cell(result, key, target, source, value, unit, page, *, signed=False):
    result[key].append(dict(label=target, source_label=source, source_value=format(value, "f"), source_unit=unit,
                            unit="元", value=format(value*SCALE[unit]*(-1 if signed else 1), "f"), page=page))


def ruled_facts(rows, columns, section, unit, page, result):
    labels = PROFIT if section == "利润表" else CASH_LABELS
    for index,row in enumerate(rows):
        label, values = columns.values(row)
        if "current" not in values:
            continue
        if label=="净利润" and index:
            before, prior_values = columns.values(rows[index-1])
            if not prior_values and re.search(r"归属|持续经营|终止经营|少数股东",before):
                label = before+label
        if clean_field(label) not in labels and index+1 < len(rows):
            fragment, following = columns.values(rows[index+1])
            if not following and clean_field(label+fragment) in labels:
                label += fragment
        target = labels.get(clean_field(label))
        if target:
            for key,value in values.items():
                if value is not None:
                    write_cell(result, key, target, label, value, unit, page)


def word_rows(page, lines):
    from .filing_cells import Cell
    words = page.extract_words(x_tolerance=2, y_tolerance=2)
    return [sorted([Cell(w["x0"],w["x1"],w["text"]) for w in words
                    if line["top"]-1 <= (w["top"]+w["bottom"])/2 <= line["bottom"]+1], key=lambda c:c.left)
            for line in lines]


def year_cells(row):
    from .filing_cells import Cell
    dates = []
    for j,c in enumerate(row):
        token = compact(c.text)
        if re.fullmatch(r"20\d{2}", token) and j+1 < len(row) and compact(row[j+1].text) in ("年","年度"):
            dates.append(Cell(c.left,row[j+1].right,token))
        elif re.fullmatch(r"20\d{2}年度?", token):
            dates.append(Cell(c.left,c.right,token[:4]))
    return dates


def plain_facts(page, lines, year, section, unit, result):
    rows = word_rows(page,lines)
    for index,row in enumerate(rows[:9]):
        notes = [c for c in row if re.fullmatch(r"附注[一二三四五六七八九十]?",compact(c.text))]
        if len(notes)!=1:
            continue
        note = notes[0]
        dates = sorted((d for r in rows[max(0,index-2):index+3] for d in year_cells(r) if d.left>note.right),
                       key=lambda c:c.center)
        if len(dates)!=2 or {d.text for d in dates}!={str(year),str(year-1)}:
            continue
        if any(re.search(r"调整前|重述前|母公司|本集团|本公司",compact(c.text))
               for r in rows[max(0,index-2):index+3] for c in r if c.center>note.right):
            return
        mid = (dates[0].center+dates[1].center)/2
        cols = PeriodColumns(note.left-1,tuple(d.center for d in dates),
                             tuple("current" if d.text==str(year) else "prior" for d in dates),
                             ((note.right+4,mid),(mid,page.width)))
        end = next((i for i,s in enumerate(lines[index+1:],index+1) if STOP.match(compact(s["text"]))), len(rows))
        ruled_facts(rows[index+1:end],cols,section,unit,page.page_number,result)
        return


def paired_facts(page, headers, year, section, unit, result):
    # 无线框并列表逐列印出“合并/公司”，按年度与范围两层标题的共同横坐标绑定。
    physical = word_rows(page, headers)
    for i, row in enumerate(physical[:-1]):
        if "附注" not in compact(headers[i]["text"]):
            continue
        dates = year_cells(row)
        scopes = physical[i+1]
        notes = [c for c in row if compact(c.text).startswith("附注")]
        if len(dates)!=4 or len(scopes)!=4 or len(notes)!=1:
            continue
        keys = []
        for date,scope in zip(dates,scopes):
            name = compact(scope.text)
            if name not in ("合并","本集团","公司","本公司","母公司") or not date.left-4 <= scope.center <= date.right+4:
                break
            keys.append((name in ("合并","本集团"),date.text))
        if set(keys) != {(g,str(y)) for g in (True,False) for y in (year,year-1)}:
            continue
        centers = [d.center for d in dates]
        cuts = [notes[0].right+2, *((a+b)/2 for a,b in zip(centers,centers[1:])), page.width]
        cols = PeriodColumns(notes[0].left-2,tuple(centers),tuple(
            ("current" if y==str(year) else "prior") if group else None for group,y in keys),tuple(zip(cuts,cuts[1:])))
        rows = []
        previous = ""
        for body in physical[i+2:]:
            label, values = cols.values(body)
            if STOP.match(label):
                break
            if not values or all(v is None for v in values.values()):
                previous = previous+label if label else previous
                continue
            # 换行后的“净利润”也可能属于上一行的归母或少数股东，不能单独记入合并净利润。
            joined = previous+label if previous and not re.match(r"^[一二三四五六七八九十]+、",label) else label
            if clean_field(joined) in PROFIT or clean_field(joined) in CASH_LABELS or not label:
                label = joined
            elif label == "净利润" and previous:
                label = joined
            rows.append((label,values))
            previous = ""
        # 本表费用括号的符号惯例，用两列的“利润总额 + 所得税 = 净利润”共同核实。
        pretax = next((v for s,v in rows if clean_field(s)=="利润总额"), {})
        tax = next((v for s,v in rows if s.startswith("减:所得税")), {})
        net = next((v for s,v in rows if clean_field(s)=="净利润"), {})
        signed = all(all(v.get(k) is not None for v in (pretax,tax,net)) and tax[k] != 0
                     and pretax[k]+tax[k]==net[k] for k in ("current","prior"))
        for label,values in rows:
            target = (PROFIT if section=="利润表" else CASH_LABELS).get(clean_field(label))
            if not target:
                continue
            for key,value in values.items():
                if value is not None:
                    if target=="营业成本" and value<0 and not signed:
                        continue
                    write_cell(result,key,target,label,value,unit,page.page_number,signed=signed and target=="营业成本")
        return


def annual_statements(raw, pages, period, tables, result):
    if not period.endswith("12-31"):
        return
    declared, _ = currency_declaration(pages)
    if declared is False:
        return
    rmb = declared is True or bool(tables.get("currency_proof"))
    indices = {j for i,p in enumerate(pages) if re.search(r"合并(?:及(?:母)?公司)?(?:利润表|现金流量表)",compact(p))
               for j in range(i+1, min(len(pages), i+5)+1)}
    if not indices:
        return
    prior = None
    defaults = {m[1] for p in pages for m in re.finditer(
        r"编制(?:本)?财务报表(?:所)?采用的货币(?:均)?为人民币[,。]除有特别说明外[,，]均以人民币"+UNITS+r"为单位表示",compact(p))}
    default = defaults.pop() if len(defaults)==1 and declared is True else None
    year = int(period[:4])
    try:
        with pdfplumber.open(BytesIO(raw),pages=sorted(indices)) as doc:
            for page in doc.pages:
                try:
                    lines = page.extract_text_lines(return_chars=False)
                    headings = [(i,m) for i,s in enumerate(lines) if (m:=TITLE.fullmatch(compact(s["text"])))]
                    if not headings and not (prior and prior[0]==page.page_number-1):
                        prior = None
                        continue
                    scope, unit = None, None
                    previous,prior = prior,None
                    if previous and previous[0]==page.page_number-1:
                        _,scope,unit,columns,edges = previous
                    else:
                        columns,edges = None,None
                    markers = [(h,lines[h]["top"],m) for h,m in headings]
                    tables_on_page = page.find_tables()
                    for k,(h,top,m) in enumerate(markers):
                        if m[1] and m[1].startswith("合并") and m[2] in ("利润表","现金流量表"):
                            end = markers[k+1][0] if k+1<len(markers) else len(lines)
                            nearby = [compact(s["text"]) for s in lines[h+1:min(h+6,end)]]
                            explicit = [s for s in nearby if ("单位" in s and "编制单位" not in s) or
                                        re.fullmatch(r"(?:20\d{2}年度)?(?:人民币|美元|港币|欧元)\w*",s)]
                            local = local_unit(explicit[0],rmb) if len(explicit)==1 else default if not explicit else None
                            if local:
                                if m[1]=="合并" and any(top<=t.bbox[1]<(lines[end]["top"] if end<len(lines) else page.height)
                                        and (r:=records(t)) and ruled_header(r[0],year) for t in tables_on_page):
                                    continue
                                reader = plain_facts if m[1]=="合并" else paired_facts
                                reader(page,lines[h+1:end],year,m[2],local,result)
                    cursor = 0
                    dated = False
                    for table in tables_on_page:
                        top = table.bbox[1]
                        for line in lines[cursor:]:
                            if line["top"]>=top:
                                break
                            cursor += 1
                            body = compact(line["text"])
                            if title:=TITLE.fullmatch(body):
                                scope = title[2] if title[1]=="合并" and title[2] in ("利润表","现金流量表") else None
                                unit,columns = None,None
                                dated = body.startswith(f"{year}年度")
                            elif STOP.match(body):
                                scope,columns = None,None
                            elif body==f"{year}年度":
                                dated = True
                            elif "单位" in body and "编制单位" not in body or re.fullmatch(r"20\d{2}年度人民币\w+",body):
                                unit = local_unit(body,rmb)
                        if not scope or not unit:
                            continue
                        rows = records(table)
                        bounds = table.bbox[0],table.bbox[2]
                        header = ruled_header(rows[0],year,dated) if rows and rows[0] else None
                        if header:
                            columns,edges = header,bounds
                        elif (not columns or not edges or top>page.height*.25
                              or any(abs(a-b)>2 for a,b in zip(edges,bounds))
                              or any("项目"==compact(c.text) for row in rows[:2] for c in row)):
                            columns = None
                        if columns:
                            ruled_facts(rows[1:] if header else rows,columns,scope,unit,page.page_number,result)
                            if table.bbox[3]>page.height*.78 and not any(
                                STOP.match(compact(s["text"])) or TITLE.fullmatch(compact(s["text"]))
                                for s in lines if s["top"]>=table.bbox[3]):
                                prior = page.page_number,scope,unit,columns,edges
                    if markers:
                        h, top, last = markers[-1]
                        if (last[1]=="合并" and last[2] in ("利润表","现金流量表") and top>page.height*.72
                                and not any(t.bbox[1]>top for t in tables_on_page)):
                            tail = [compact(s["text"]) for s in lines[h+1:]]
                            scale = [u for s in tail if (u:=local_unit(s,rmb))]
                            if len(scale)==1 and all(s.isdecimal() or local_unit(s,rmb) for s in tail):
                                prior = page.page_number,last[2],scale[0],None,None
                except ERRORS:
                    prior = None
                finally:
                    page.close()
    except ERRORS:
        return
