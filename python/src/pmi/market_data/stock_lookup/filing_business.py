"""读取年报经营章节、横排销售明细和附注中的客户所在地收入。"""

from decimal import Decimal
import re

from .filing_layout import Columns, Grid, Row, SCALE, amount, compact, currency_unit, line

DIMS = {"分行业": "industry", "分产品": "product", "分地区": "region"}


def company_profile(pages: list[str]) -> dict | None:
    for page, text in enumerate(pages, 1):
        lines = text.splitlines()
        for index, heading in enumerate(lines):
            if not re.fullmatch(r"(?:[一二三四五六七八九十]+、|、)?报告期内公司(?:从事的(?:主要业务|业务情况)|所属行业及主营业务情况)(?:说明)?", compact(heading)):
                continue
            body = ""
            for s in lines[index+1:index+10]:
                value = compact(s)
                if not body and value in ("", "√适用□不适用", "☑适用□不适用"):
                    continue
                if not body and not value.startswith(("公司主要业务是", "公司主要业务为", "公司主要从事", "本公司主要从事")):
                    break
                body += s.strip()
                if "。" in body:
                    return dict(text=body.partition("。")[0] + "。", page=page)
    return None


def income_line(dim: str, name: str, value: Decimal, unit: str, page: int) -> dict:
    return dict(dimension=dim, name=name, source_amount=format(value,"f"), source_unit=unit,
                amount=format(value * SCALE[unit], "f"), page=page)


def vertical_sales(rows: list[Row], page: int) -> list[dict]:
    unit, dimension, columns = None, None, None
    active = False
    result = []
    for row in rows:
        body = line(row)
        if "主营业务分行业、分产品" in body:
            active, columns, unit = True, None, None
            continue
        if not active:
            continue
        if "单位:" in body:
            unit = currency_unit(body)
            columns = None
            continue
        if re.fullmatch("主营业务分(?:行业|产品|地区|销售模式)情况", body):
            dimension = DIMS.get(body[4:-2])
            columns = None
            continue
        if dimension and unit:
            names = [compact(c.text) for c in row]
            if names[:3] == [next(k for k,v in DIMS.items() if v == dimension), "营业收入", "营业成本"]:
                columns = Columns(row[0].center, tuple(c.center for c in row[1:]),
                                  tuple(["sales", *[f"other{j}" for j in range(2, len(row))]]), unit)
                continue
        if columns:
            label, cells = columns.parts(row)
            if not label and not cells.get("sales"):
                continue
            value = amount(cells["sales"].text) if "sales" in cells else None
            if value is None or not label or label in ("合计","小计"):
                columns = None
                continue
            result.append(income_line(dimension, label, value, unit, page))
    return result


def horizontal_sales(rows: list[Row], page: int) -> list[dict]:
    for i,row in enumerate(rows):
        if not re.fullmatch(r"(?:\d+[、.]|[一二三四五六七八九十]+、)?销售情况", line(row)):
            continue
        group = next((j for j in range(i+1,min(i+6,len(rows))) if "按地区" in line(rows[j]) and "按产品" in line(rows[j])), None)
        if group is None or group + 2 >= len(rows):
            continue
        units = [currency_unit(line(r)) for r in rows[i+1:group] if "单位:" in line(r)]
        if len(units) != 1 or not units[0]:
            continue
        heads, names = rows[group], rows[group+1]
        if [compact(c.text) for c in heads] != ["项目","按产品档次","按销售渠道","按地区"] or len(names) < 3:
            continue
        # 按父表头中心分配子列；每组的印刷中心必须落在其子列覆盖范围内。
        groups = [[] for _ in heads[1:]]
        for c in names:
            group_index = min(range(3), key=lambda j: abs(c.center - heads[j+1].center))
            groups[group_index].append(c)
        if any(not g or not g[0].left <= h.center <= g[-1].right for g,h in zip(groups,heads[1:])):
            continue
        dimensions = [d for g,d in zip(groups, ("product",None,"region")) for _ in g]
        for j in range(group+2, min(group+6,len(rows))):
            values = rows[j]
            if len(values) != len(names)+1 or not all(amount(c.text) is not None for c in values[1:]):
                continue
            tag = compact(values[0].text)
            if j > group+2 and len(rows[j-1]) == 1:
                tag = line(rows[j-1]) + tag
            if tag not in ("报告期主要业务收入","报告期主营业务收入","主营业务收入"):
                continue
            if any(min(range(len(names)), key=lambda k: abs(c.center-names[k].center)) != k
                   for k,c in enumerate(values[1:])):
                continue
            return [income_line(d, compact(c.text), amount(v.text), units[0], page)
                    for d,c,v in zip(dimensions, names, values[1:]) if d]
    return []


def geographic_note(rows: list[Row], page: int, sales: dict) -> list[dict]:
    """当年和上年合计都与合并营业收入吻合才接收，表后归属说明也是核验条件。"""
    for i in range(2, len(rows)):
        if (line(rows[i-1]) != "对外交易收入的分布:" or "地理信息" not in line(rows[i-2])
                or [compact(c.text) for c in rows[i]] != ["项目","本年发生额","上年发生额"]):
            continue
        if any(currency_unit(line(r)) != "元" for r in rows[max(0, i-8):i] if "单位:" in line(r) or "币种:" in line(r)):
            continue
        columns = Columns(rows[i][0].center, tuple(c.center for c in rows[i][1:]), ("current","prior"), "元")
        result, sums = [], [Decimal(0),Decimal(0)]
        for j in range(i+1,len(rows)):
            name, cells = columns.parts(rows[j])
            if set(cells) != {"current","prior"} or not name:
                break
            values = [amount(cells[k].text) for k in ("current","prior")]
            if None in values:
                break
            if name == "合计":
                if (result and sums == values == [sales.get("current"),sales.get("prior")] and j+1 < len(rows)
                        and re.fullmatch(r"注:对外交易收入归属于客户所(?:处|在)区域。?",line(rows[j+1]))):
                    return result
                break
            result.append(income_line("region", name, values[0], "元", page))
            sums = [a+b for a,b in zip(sums, values)]
    return []


def add_business(tables: dict, grid: Grid, pages: list[str], period: str) -> None:
    operations = tables["operations"]
    if not operations.get("profile"):
        operations["profile"] = company_profile(pages)
    sales = {role: Decimal(c["value"]) for role in ("current","prior") for c in tables.get(role, [])
             if c["label"] == "营业收入" and c["unit"] == "元" and tables.get("currency") == "CNY"}
    found = {}
    for page, rows in grid.items():
        values = vertical_sales(rows, page) + horizontal_sales(rows, page)
        if period.endswith("12-31") and len(sales) == 2:
            values.extend(geographic_note(rows, page, sales))
        for item in values:
            found.setdefault(item["dimension"], []).append(item)
    income = operations.get("income") or dict(unit="元", rows=[], notes={})
    if found and (income.get("unit") != "元" or tables.get("currency") != "CNY"):
        income = dict(unit="元", rows=[], notes={})
    if found:
        income["currency"] = "CNY"
    existing = {r["dimension"] for r in income["rows"]}
    for dim, items in found.items():
        if dim in existing or len({r["name"] for r in items}) != len(items):
            continue
        income["rows"].extend(items)
        income.setdefault("notes", {}).pop(dim, None)
    if found and "current" in sales and income.get("total") is None:
        cell = next(c for c in tables["current"] if c["label"] == "营业收入")
        income.update(total=cell["value"], page=cell["page"])
    if not any(r["dimension"] == "region" for r in income["rows"]):
        for page, text in enumerate(pages, 1):
            if re.search(r"未按要求披露的事项及原因因涉及商业(?:秘密|机密),申请豁免披露按区域分类分析相关内容。", compact(text)):
                income.setdefault("notes", {})["region"] = "本期报告说明因涉及商业机密未披露按区域分类分析"
                income.setdefault("disclosure_pages", {})["region"] = page
                break
    operations["income"] = income
