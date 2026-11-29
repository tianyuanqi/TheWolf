"""从股份变动表的期末数量核对已发行普通股总数。"""

from io import BytesIO
from decimal import Decimal, ROUND_HALF_UP
import re

import pdfplumber

from .filing_cells import ERRORS, records
from .filing_layout import amount, compact
from .reports import table_pages


def printed_share_total(body):
    """少数年报整张表是一个文字块。两个端点的 100% 与限售、流通两行须同时对平。"""
    lines = compact(body)
    if (not all(s in lines for s in ("股份变动", "单位:股", "人民币普通股","本次变动前","本次变动后"))
            or "优先股" in lines or not re.search(r"数量比例(?:\(%\))?.{0,25}小计数量比例",lines)):
        return None
    row = r"[ \t]+((?:[+–—\d.,%\-]+[ \t]+){1,11}[+–—\d.,%\-]+)(?=\s|$)"
    totals = {}
    for key,name in (("restricted","一、有限售条件(?:流通)?股份"),("free","二、无限售条件(?:流通)?股份"),
                     ("total","三、股份总数")):
        matches = re.findall(name+row,body)
        if len(matches)!=1:
            return None
        fields = matches[0].split()
        if len(fields)<4:
            return None
        first, start_pct, last, end_pct = (amount(w.strip("%")) for w in (*fields[:2],*fields[-2:]))
        if None in (first,start_pct,last,end_pct) or any(n!=int(n) or n<0 for n in (first,last)):
            return None
        if not (0<=start_pct<=100 and 0<=end_pct<=100) or key=="total" and (start_pct,end_pct)!=(100,100):
            return None
        totals[key] = first,last
    if all(totals["total"][i]==totals["free"][i]+totals["restricted"][i] for i in (0,1)) and totals["total"][1]>0:
        return int(totals["total"][1])
    return None


def closing_shares(rows, period, unit):
    rows = [[(c,compact(c.text)) for c in row] for row in rows]
    if not rows:
        return None
    parents = {s:c for c,s in rows[0]}
    spans = [next((c for k,c in parents.items() if re.fullmatch(r"(?:本次)?变动"+t,k)),None) for t in ("前","后")]
    if not all(spans):
        year,month,day = map(int,period.split("-"))
        dates = (f"{year-1}年12月31日",f"{year}年{month}月{day}日")
        spans = [next((c for k,c in parents.items() if k.removeprefix("于")==d),None) for d in dates]
    if not all(spans):
        return None
    labels = "".join(s for row in rows for c,s in row if c.center<min(p.left for p in spans))
    if "优先股" in labels or "人民币普通股" not in labels:
        return None
    values = []
    for span in spans:
        children = [c for row in rows[1:5] for c,s in row if (s=="数量(股)" or unit and s=="数量") and span.left<c.center<span.right]
        if len(children)!=1:
            return None
        column = children[0]
        counts = {}
        for index,row in enumerate(rows):
            label = "".join(v for c,v in row if c.center < spans[0].left)
            if not label:
                continue
            pieces = []
            for step in (-1,1):
                parts = [""]
                for j in range(index+step,index+step*4,step):
                    if not 0<=j<len(rows) or not rows[j] or any(c.center>=spans[0].left for c,v in rows[j]):
                        break
                    part = "".join(v for _,v in rows[j])
                    parts.append(part+parts[-1] if step<0 else parts[-1]+part)
                pieces.append(parts)
            names = {m[1] for a in pieces[0] for b in pieces[1] if (m:=re.fullmatch(
                r"(?:[一二三]、)?(股份总数|(?:无|有)限售条件(?:流通)?股份)",a+label+b))}
            if len(names)!=1:
                continue
            name = names.pop()
            key = "total" if name=="股份总数" else "free" if name.startswith("无") else "restricted"
            raw = [s for c,s in row if column.left<=c.center<column.right]
            if key in counts:
                if not raw:
                    continue
                if counts[key]!=0:
                    return None
            value = amount(raw[0]) if len(raw)==1 else None
            if value is None and key!="total" and (not raw or raw==["-"]):
                value = 0
            if value is None or value<0 or value!=int(value):
                return None
            counts[key] = int(value)
        if len(counts)!=3 or counts["total"]<=0 or counts["free"]+counts["restricted"]!=counts["total"]:
            return None
        values.append(counts["total"])
    return values[1]


def unchanged_ordinary_shares(pages, bodies, period):
    """期内实际派息注明的已发行总股数，须与整年未变的股本及期初期末附注对平。"""
    if not period.endswith("-12-31"):
        return None
    changes = [i for i, page in enumerate(bodies, 1) if re.search(
        r"报告期内[,，](?:本公司|公司)股份总数及股本结构(?:均)?未发生变化", page)]
    if not changes:
        return None
    disclosed = {}
    for i, page in enumerate(bodies, 1):
        for match in re.finditer(
            r"报告期内[,，](?:本公司|公司)实施了(?:20\d{2}年度)?利润分配方案[:：]"
            r"以实施权益分派股权登记日的公司总股本([\d,]+)股", page
        ):
            disclosed[match[1]] = i
    if len(disclosed) != 1:
        return None
    number, dividend_page = disclosed.popitem()
    if not int(number.replace(",", "")):
        return None
    total = re.escape(number) + r"(?:\.0+)?"
    for i, page in enumerate(pages, 1):
        if (i != dividend_page and re.search(r"股份总数\s+" + total + r"\s+" + total + r"(?![\d.,])", page)
                and all(word in bodies[i - 1] for word in ("期初", "期末"))):
            return dict(label="期末普通股总股数", value=number.replace(",", ""), unit="股", page=i,
                        source_label=f"股份总数（期初期末相同，p.{changes[0]} 股本未变，p.{dividend_page} 实施分配前总股数）")
    return None


def total_row_change(rows):
    """续页总股数的两端都是 100%，发行和注销之和等于小计，期初加小计等于期末。"""
    for index, row in enumerate(rows):
        cells = [compact(c.text) for c in row]
        if not cells:
            continue
        label = cells[0]
        if index + 1 < len(rows) and len(rows[index + 1]) == 1:
            label += compact(rows[index + 1][0].text) if label == "三、股份" else ""
        if label != "三、股份总数" or len(cells) < 7:
            continue
        if not all(amount(p.rstrip("%")) == 100 for p in (cells[2], cells[-1])):
            continue
        values = [amount(v.lstrip("+")) for v in (cells[1], *cells[3:-1])]
        if any(v is None or v != int(v) for v in values):
            continue
        opening, *changes, subtotal, closing = values
        if min(opening, closing) > 0 and sum(changes) == subtotal and opening + subtotal == closing:
            return int(closing)
    return None


def period_end_count(pages, bodies, period):
    """期末陈述与本年股本变动披露交叉核验。万股披露须用可回算的精确股数。"""
    year, month, day = map(int, period.split("-"))
    date = f"{year}年{month}月{day}日"
    stable = any("公司股份总数及股本结构未发生变化" in b for b in bodies)
    for i, body in enumerate(bodies, 1):
        declared = re.search(rf"(?:截至{date}[:，,]?(?:本公司|公司)总股本为?|"
                             rf"以(?:本公司|公司){date}的总股本)([\d,]+)股", body)
        if declared:
            num = declared[1]
            matching_table = any(re.search(r"三、股份总数" + re.escape(num) + r"100(?:\.0+)?%"
                                           + r"[+\d,.%-]{1,120}?" + re.escape(num) + r"100(?:\.0+)?%", b)
                                 for b in bodies)
            if (stable or matching_table) and int(num.replace(",", "")) > 0:
                return dict(label="期末普通股总股数", unit="股", value=num.replace(",", ""), page=i,
                            source_label=f"{period} 总股本（股本变动情况核对）")
        rounded = re.search(rf"截至{date}[,，]本公司累计发行股份总数([\d,]+\.\d+)万股", body)
        if not rounded or not stable:
            continue
        disclosed = Decimal(rounded[1].replace(",", ""))
        precision = Decimal(1).scaleb(disclosed.as_tuple().exponent)
        for j, page in enumerate(pages, 1):
            same = re.search(r"股份总数\s+([\d,]+)(?:\.0+)?\s+\1(?:\.0+)?(?![\d,.])", page)
            if not same or not all(w in compact(page) for w in ("期初", "期末")):
                continue
            exact = Decimal(same[1].replace(",", ""))
            if exact > 0 and (exact / 10000).quantize(precision, rounding=ROUND_HALF_UP) == disclosed:
                return dict(label="期末普通股总股数", unit="股", value=str(exact), page=j,
                            source_label=f"股份总数（期初期末相同，与 p.{i} 期末万股披露的精度核对）")
    return None


def share_cells(raw, pages, period, result):
    bodies = [compact(p) for p in pages]
    starts = {i for i,p in enumerate(bodies) if ("股份总数" in p and "人民币普通股" in p)
              or ("股份变动" in p and "本次变动前" in p and "本次变动后" in p)}
    candidates = {j+1 for i in starts for j in range(i,min(len(pages),i+2))}
    year,month,day = map(int,period.split("-"))
    # 季报也可能直接披露期末 A/H 股数；两类普通股之和须能逐股复现总数。
    breakdown = (rf"截至{year}年{month}月{day}日[,，](?:本公司|公司)总股(?:本|数)为([\d,]+)股[,，]"
                 r"其中A股为?([\d,]+)股[,，]H股为?([\d,]+)股[。.]")
    for i, body in enumerate(bodies, 1):
        for match in re.finditer(breakdown, body):
            total, a_shares, h_shares = (int(num.replace(",", "")) for num in match.groups())
            if total == a_shares + h_shares and min(a_shares, h_shares) > 0:
                result["current"].append(dict(label="期末普通股总股数", value=str(total), unit="股", page=i,
                                              source_label=f"{period} A 股及 H 股合计与总股本核对"))
    preferred = any(re.search(r"优先股相关情况□适用[√☑\uf052]不适用|报告期公司不存在优先股",p) for p in bodies)
    if preferred:
        if count := period_end_count(pages, bodies, period):
            result["current"].append(count)
        unchanged = unchanged_ordinary_shares(pages, bodies, period)
        if unchanged:
            result["current"].append(unchanged)
        dated = rf"截至{year}年{month}月{day}日[,，](?:本公司|公司)(?:普通股)?总股数为([\d,]+)股"
        for i,p in enumerate(bodies,1):
            if not (match:=re.search(dated,p)):
                continue
            number = match[1]
            if any(j!=i and re.search(r"股份总数\s+"+re.escape(number)+r"\s+"+re.escape(number)+r"(?![\d,])",page)
                   for j,page in enumerate(pages,1)):
                result["current"].append(dict(label="期末普通股总股数",source_label=f"{period} 总股数（股本表核对）",
                                              value=number.replace(",",""),unit="股",page=i))
                break
    if not candidates:
        return
    try:
        with pdfplumber.open(BytesIO(raw),pages=sorted(candidates)) as doc:
            for page in doc.pages:
                try:
                    unit = "单位:股" in compact(page.extract_text() or "")
                    grids = [records(t) for t in page.find_tables()]
                    counts = [v for grid in grids if (v:=closing_shares(grid,period,unit))]
                    if not counts:
                        i = page.page_number-1
                        spread = "".join(bodies[max(0,i-1):i+1])
                        if all(k in spread for k in ("股份变动","本次变动前","本次变动后","单位:股","人民币普通股")):
                            table_scope = spread.split("本次变动前", 1)[-1].split("三、股份总数", 1)[0]
                            if ("优先股" not in table_scope and
                                    all(k in table_scope for k in ("发行新股", "小计", "人民币普通股"))):
                                counts.extend(v for grid in grids if (v := total_row_change(grid)))
                            changes = re.findall(r"公司总股本由(?:期初的)?([\d,]+)股(?:变更|减少|增加)为(?:期末的)?([\d,]+)股",bodies[i])
                            for grid in grids:
                                for row in grid:
                                    fields = [compact(c.text) for c in row]
                                    if (len(fields)>=5 and fields[0]=="三、股份总数" and (fields[1],fields[-2]) in changes
                                            and all(amount(x.rstrip("%"))==100 for x in (fields[2],fields[-1]))):
                                        counts.append(int(fields[-2].replace(",","")))
                    if not counts:
                        i = page.page_number-1
                        count = printed_share_total(table_pages(raw,{i})[i])
                        if count:
                            counts.append(count)
                    for count in counts:
                        result["current"].append(dict(label="期末普通股总股数",source_label="股份变动后数量 · 股份总数",
                                                      value=str(count),unit="股",page=page.page_number))
                except ERRORS:
                    continue
                finally:
                    page.close()
    except ERRORS:
        return
