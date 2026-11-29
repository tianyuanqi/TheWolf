"""按印刷坐标绑定合并报表的期间、比较列、单位和原始行名。"""

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
import re
from unicodedata import normalize

from .reports import CellText, positioned_pages

Row = tuple[CellText, ...]
Grid = dict[int, list[Row]]
AMOUNT = re.compile(r"-?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?")
SCALE = {unit: Decimal(10) ** power for unit, power in (("元", 0), ("千元", 3), ("万元", 4), ("百万元", 6), ("亿元", 8))}
TITLE = re.compile(r"(?:[（(][一二三四五六七八九十]+[）)]|[一二三四五六七八九十\d]+[、.])?(?:未经审计)?(合并|母公司)(?:年初到报告期末)?(利润表|现金流量表|资产负债表|所有者权益变动表|股东权益变动表)(?:\(续\))?")
SECTION_END = re.compile(r"^(?:(?:\([一二三四五六七八九十]+\)|[一二三四五六七八九十]+、))?(?:公司负责人|法定代表人|主管会计工作负责人|财务报表附注|会计报表附注|第[一二三四五六七八九十]+[节章])")
NOTE_NUMBER = re.compile(r"^(?:[一二三四五六七八九十]+、|\(?\d+\)?[.、])")
SUMMARY_NAME = re.compile(r"(?:[一二三四五六七八九十]+、|\([一二三四五六七八九十]+\))?(?:近三年|公司)?主要会计数据[和及]财务指标")
PROFIT = {
    "营业总收入": "营业总收入", "营业收入": "营业收入", "营业成本": "营业成本", "净利润": "合并净利润",
    "归属于母公司股东的净利润": "归母净利润", "归属于母公司所有者的净利润": "归母净利润",
}
BALANCE = {"普通股股东净资产": "普通股股东净资产"}
CASH = {"经营活动产生的现金流量净额": "经营活动现金流量净额"}
SUMMARY = {
    "营业收入": ("营业收入", "元"), "营业总收入": ("营业总收入", "元"),
    "归属于上市公司股东的净利润": ("归母净利润", "元"),
    "归属于上市公司股东的扣除非经常性损益的净利润": ("扣非归母净利润", "元"),
    "归属于上市公司股东的扣除非经常性损益后的净利润": ("扣非归母净利润", "元"),
    "经营活动产生的现金流量净额": ("经营活动现金流量净额", "元"),
    "基本每股收益(元/股)": ("基本每股收益", "元/股"),
    "加权平均净资产收益率(%)": ("加权平均净资产收益率", "%"),
}


def compact(text: str) -> str:
    return "".join(normalize("NFKC", text).replace("\u1160", "").split()).replace("—", "-").replace("–", "-")


def line(row: Row) -> str:
    return "".join(compact(cell.text) for cell in row)


def amount(text: str) -> Decimal | None:
    """数字内部断裂、百分比及缺值符号均不作为货币金额。"""
    value = normalize("NFKC", text).strip().replace("−", "-")
    if value.startswith("(") and value.endswith(")"):
        value = "-" + value[1:-1]
    if AMOUNT.fullmatch(value):
        return Decimal(value.replace(",", ""))
    return None


def currency_unit(text: str) -> str | None:
    unit = re.fullmatch(r"(?:金额|货币)?单位:(元|千元|万元|百万元|亿元)[,，]?币种:人民币(?:审计类型:(?:未经审计|经审计|已审计))?", text)
    if not unit:
        unit = re.fullmatch(r"(?:金额|货币)?单位:人民币(元|千元|万元|百万元|亿元)", text)
    return unit[1] if unit else None


def candidate_grid(raw: bytes, pages: list[str]) -> Grid:
    """合并表可连续数页。只重排表名、经营章节和附注命中的页及紧邻续页。"""
    indices = set()
    for i, text in enumerate(pages):
        labels = [compact(s) for s in text.splitlines()]
        if any(TITLE.fullmatch(s) or SUMMARY_NAME.fullmatch(s) or "分季度主要财务数据" in s
               or re.fullmatch(r"2\.1主要财务数据", s) for s in labels):
            indices.update(range(i, min(i + 5, len(pages))))
        if any("主营业务分行业" in s or "销售情况" in s or "对外交易收入的分布" in s for s in labels):
            indices.add(i)
    return positioned_pages(raw, indices)


@dataclass(frozen=True)
class Columns:
    label: float
    centers: tuple[float, ...]
    roles: tuple[str, ...]
    unit: str
    inferred_label: bool = False

    def parts(self, row: Row) -> tuple[str, dict[str, CellText]]:
        """每个印刷栏最多一个数值段。附注、增减幅度与比较期始终分开。"""
        first = (self.label + self.centers[0]) / 2
        names, values = [], {}
        for cell in row:
            if cell.center < first or (self.roles[0] == "note" and cell.right < self.centers[0] - 4
                                       and amount(cell.text) is None):
                names.append(compact(cell.text))
                continue
            index = min(range(len(self.centers)), key=lambda i: abs(cell.center - self.centers[i]))
            role = self.roles[index]
            if len(self.centers) > 1:
                spacing = min(abs(self.centers[index] - v) for j,v in enumerate(self.centers) if j != index)
                if abs(cell.center - self.centers[index]) > spacing * 0.7:
                    return "".join(names), {}
            if role.startswith("change"):
                continue
            if role in values:
                return "".join(names), {}
            values[role] = cell
        return "".join(names), values


def statement_header(rows: list[Row], start: int, period: str, section: str, *, rmb=False, cumulative=False, carried_unit=None):
    year, month = int(period[:4]), int(period[5:7])
    expected = {
        3: r"(?:第一季度|一季度|1[-至]3月)", 6: r"(?:半年度|上半年|1[-至]6月)",
        9: r"(?:前三季度|1[-至]9月)", 12: r"(?:度|1[-至]12月)?",
    }[month]
    qualifiers = {3: "1-3月", 6: "1-6月", 9: "1-9月", 12: "1-12月"}
    unit, label, columns = carried_unit, None, {}
    for index in range(start, min(start + 12, len(rows))):
        row = rows[index]
        body = line(row)
        if body.startswith(("单位:", "金额单位:", "货币单位:", "币种:")):
            unit = currency_unit(body)
            if not unit and rmb and (bare := re.fullmatch(r"(?:金额|货币)?单位:(百万元|亿元|万元|千元|元)", body)):
                unit = bare[1]
            if not unit:
                return None
            continue
        if TITLE.fullmatch(body) or SECTION_END.match(body):
            return None
        if label is not None and any(amount(c.text) is not None for c in row):
            break
        if any(word in body for word in ("调整前", "调整后", "增减", "上年末", "第三季度(7", "母公司")):
            return None
        if unit and section != "资产负债表" and label is None and len(row) == 2:
            dates = [compact(c.text) for c in row]
            roles = {f"{year}年1-{month}月": "current", f"{year-1}年1-{month}月": "prior"}
            if set(dates) == roles.keys():
                for data in rows[index+1:index+5]:
                    if (len(data) == 3 and data[0].right < row[0].left and amount(data[0].text) is None
                            and all(amount(c.text) is not None for c in data[1:])
                            and all(abs(c.center - h.center) < (row[1].center - row[0].center) / 3
                                    for c, h in zip(data[1:], row))):
                        return Columns(data[0].center, tuple(c.center for c in row),
                                       tuple(roles[d] for d in dates), unit, inferred_label=True), index + 1
        if label is None and not any(compact(c.text) == "项目" for c in row) and not (
                unit and any(any(compact(c.text) == "项目" for c in r) for r in rows[index+1:index+3])):
            continue
        for cell in row:
            name = compact(cell.text)
            if section != "资产负债表" and (cumulative or month in (3, 6, 12)):
                relative = {"本期发生额": "current", "上期发生额": "prior", "上期发生额(已重述)": "prior"}
                if name in relative:
                    if relative[name] in columns:
                        return None
                    columns[relative[name]] = cell.center
                    continue
            dated = re.fullmatch(r"(20\d{2}年[^()]+)\((\d{1,2}[-至]\d{1,2}月)\)", name)
            if dated:
                if dated[2].replace("至", "-") != qualifiers[month]:
                    return None
                name = dated[1]
            if name == "项目":
                if label is not None:
                    return None
                label = cell.center
            elif re.fullmatch(r"附注[一二三四五六七八九十]?", name):
                if "note" in columns:
                    return None
                columns["note"] = cell.center
            elif section == "资产负债表":
                for role, value in (("current", f"{year}年{month}月{int(period[-2:])}日"), ("opening", f"{year-1}年12月31日")):
                    if name == value:
                        if role in columns:
                            return None
                        columns[role] = cell.center
                if label is not None and re.match(r"20\d{2}年", name) and cell.center not in columns.values():
                    return None
            else:
                if label is not None and re.match(r"20\d{2}年", name) and name[:4] not in (str(year), str(year-1)):
                    return None
                for role, y in (("current", year), ("prior", year-1)):
                    if re.fullmatch(str(y) + "年" + expected, name):
                        if role in columns:
                            return None
                        columns[role] = cell.center
                    elif name.startswith(str(y) + "年") and label is not None:
                        return None
                if re.fullmatch(r"\(\d{1,2}[-至]\d{1,2}月\)", name) and name[1:-1].replace("至", "-") != qualifiers[month]:
                    return None
        if label is not None and "current" in columns and ("prior" in columns or "opening" in columns):
            following = rows[index + 1:index + 3]
            if any(re.search(r"调整[前后]|增减", line(r)) for r in following):
                return None
            if any(m[1].replace("至", "-") != qualifiers[month] for r in following
                   for m in re.finditer(r"\((\d{1,2}[-至]\d{1,2}月)\)", line(r))):
                return None
            ordered = sorted(columns.items(), key=lambda p: p[1])
            if not unit or not label < ordered[0][1] or ordered[-1][0] not in ("prior", "opening"):
                return None
            return Columns(label, tuple(v for _, v in ordered), tuple(k for k, _ in ordered), unit), index + 1
    return None


def clean_field(label: str) -> str:
    label = NOTE_NUMBER.sub("", label).removeprefix("其中:").removeprefix("减:")
    # 合并净利润及归母利润可附负数填写说明；其他修饰语有金融含义。
    return re.sub(r"\(净亏损以[“\"”‘’'-]+号填列\)$", "", label)


def adjacent_labels(rows: list[Row], index: int, columns: Columns) -> list[str]:
    """只拼紧邻且无数值的标签行。不能跨过另一条已有金额的行。"""
    name, _ = columns.parts(rows[index])
    before, after = [], []
    for direction, fragments in ((-1, before), (1, after)):
        for step in (1, 2):
            pos = index + step * direction
            if not 0 <= pos < len(rows):
                break
            part, values = columns.parts(rows[pos])
            if not part or values or SECTION_END.match(part) or TITLE.fullmatch(part):
                break
            fragments.append(part)
    if any("扣除非经常性损益后" in s or "年化" in s for s in [name, *before[:1]]):
        if "净资产收益率" in name or "每股收益" in name:
            return []
    return [a + name + b for a in ("", *["".join(reversed(before[:i])) for i in range(1, len(before)+1)])
            for b in ("", *["".join(after[:i]) for i in range(1, len(after)+1)])]


def collect_row(result: dict, rows: list[Row], index: int, columns: Columns, aliases: dict, page: int) -> None:
    _, values = columns.parts(rows[index])
    if "current" not in values:
        return
    labels = adjacent_labels(rows, index, columns)
    matches = {clean_field(s) for s in labels}.intersection(aliases)
    if len(matches) != 1:
        return
    label = matches.pop()
    original_label = min((s for s in labels if clean_field(s) == label), key=len)
    target, unit = aliases[label]
    for role in ("current", "prior", "quarter"):
        cell = values.get(role)
        if not cell:
            continue
        text = cell.text.strip()
        value = amount(text.removesuffix("%") if unit == "%" else text)
        if value is None:
            continue
        original = format(value, "f")
        if unit == "元":
            value *= SCALE[columns.unit]
        result[role].append(dict(label=target, source_label=original_label, unit=unit, page=page,
                                 value=format(value, "f"), source_value=original,
                                 source_unit=columns.unit if unit == "元" else unit,
                                 **({"inferred_label": True} if columns.inferred_label else {})))


def statements(grid: Grid, pages: list[str], period: str, result: dict, *, rmb=False) -> None:
    aliases = {k: {s: (v, "元") for s,v in mapping.items()}
               for k,mapping in (("利润表", PROFIT), ("现金流量表", CASH), ("资产负债表", BALANCE))}
    previous, running, columns, section = 0, "", None, None
    annual_to_date = False
    for page, rows in sorted(grid.items()):
        heading = line(rows[0]) if rows else ""
        if page != previous + 1 or (not annual_to_date and
                (heading != running or not re.search(r"(?:季|年)度?报告(?:全文)?$", heading))):
            columns = None
        previous, running = page, heading
        first_data = 0
        for index, row in enumerate(rows):
            body = line(row)
            title = TITLE.fullmatch(body)
            if title:
                if columns and title[1] == "合并" and title[2] == section and body.endswith("(续)"):
                    repeated = statement_header(rows, index + 1, period, section, rmb=rmb, cumulative=annual_to_date)
                    if repeated:
                        columns, first_data = repeated
                    continue
                columns = None
                section = title[2]
                annual_to_date = title[1] == "合并" and "年初到报告期末" in body
                if title[1] == "合并" and section in aliases:
                    header = statement_header(rows, index + 1, period, section, rmb=rmb, cumulative=annual_to_date)
                    if header:
                        columns, first_data = header
                continue
            if SECTION_END.match(body) or re.search(r"(?:母公司|合并)(?:利润表|现金流量表|资产负债表|权益变动表)", body):
                columns = None
            if columns and index >= first_data:
                if body == "项目本期发生额上期发生额" and annual_to_date:
                    repeated = statement_header(rows, index, period, section, rmb=rmb, cumulative=True,
                                                carried_unit=columns.unit)
                    columns, first_data = repeated if repeated else (None, 0)
                    continue
                if any(compact(c.text) == "项目" for c in row) or "单位:" in body:
                    columns = None
                    continue
                collect_row(result, rows, index, columns, aliases[section], page)


def unruled_annual_statements(pages, period, result):
    """无格线年报将整行存成一个定位块时，须在同页再次取得合并标题、人民币和两个确切年度。"""
    if not period.endswith("-12-31"):
        return
    year = int(period[:4])
    numeric = r"(?:[(][-+]?|[-−－])?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?[)]?"
    note = r"(?:\s+(?:\d+|[一二三四五六七八九十]+[、,]\d+))?"
    pair = re.compile(r"(.+?)" + note + rf"\s+({numeric})\s+({numeric})")
    for page, body in enumerate(pages, 1):
        section = None
        unit, dated = None, False
        lines = body.splitlines()
        for n, raw in enumerate(lines):
            text = compact(raw)
            if title := TITLE.fullmatch(text):
                section = title[2] if title[1] == "合并" else None
                unit, dated = None, False
                continue
            if section not in ("利润表", "现金流量表"):
                continue
            if (SECTION_END.match(text) or text in ("利润表", "资产负债表", "现金流量表", "所有者权益变动表")
                    or re.match(r"^(?:后附财务报表附注|母公司|附注:|法定代表人)", text)):
                section = None
                continue
            if text.startswith(("单位:", "金额单位:", "币种:")):
                unit, dated = currency_unit(text), False
                continue
            if match := re.fullmatch(rf"{year}年度人民币(百万元|亿元|万元|千元|元)", text):
                unit, dated = match[1], False
                continue
            if text.startswith(("项目", "附注")):
                dated = bool(re.fullmatch(rf"(?:项目)?(?:附注[一二三四五六七八九十]?)?{year}年度?{year-1}年度?", text))
                continue
            if not dated or not unit or not (match := pair.fullmatch(normalize("NFKC", raw).strip())):
                continue
            label = clean_field(compact(match[1]))
            mapping = PROFIT if section == "利润表" else CASH
            if (label.endswith("(净亏") and n >= len(lines)-3 and page < len(pages) and
                    re.search(r'损以[“"”\-－]+号填列\)', compact("".join(pages[page].splitlines()[:5])))):
                label = label.removesuffix("(净亏")
            eps = section == "利润表" and label == "基本每股收益" and unit == "元"
            if label not in mapping and not eps:
                continue
            for key, value in zip(("current", "prior"), match.groups()[1:]):
                if (number := amount(value)) is not None:
                    result[key].append(dict(label="基本每股收益" if eps else mapping[label], source_label=match[1],
                         unit="元/股" if eps else "元", page=page, value=format(number*SCALE[unit], "f"),
                         source_value=format(number,"f"), source_unit="元/股" if eps else unit))


def same_disclosure(cells):
    amounts = {Decimal(c["value"]) for c in cells}
    if len({c["unit"] for c in cells}) != 1:
        return None
    if len(amounts) == 1:
        return next((c for c in cells if not c.get("inferred_label")), cells[0])
    if cells[0]["unit"] != "元":
        return None
    # 年报摘要可按千元或百万元取整。只有每个不同读数都有原始单位和印刷精度，
    # 且最细的原文金额能逐一重现这些读数时，才能返回该原文格。
    precisions = {}
    for cell in cells:
        unit = SCALE.get(cell.get("source_unit"))
        if unit is None or "source_value" not in cell:
            continue
        raw, value = Decimal(cell["source_value"]), Decimal(cell["value"])
        if raw * unit == value:
            precision = Decimal(1).scaleb(raw.as_tuple().exponent + unit.adjusted())
            precisions[value] = min(precision, precisions.get(value, precision))
    if set(precisions) != amounts:
        return None
    best = min(amounts, key=precisions.get)
    if all(best.quantize(step, rounding=ROUND_HALF_UP) == value for value, step in precisions.items()):
        return next(c for c in cells if Decimal(c["value"]) == best)
    return None


def merge_cells(tables: dict, extra: dict) -> None:
    """保留同一物理期间及币种下可复核的原文金额。"""
    for role in ("current", "prior", "quarter"):
        grouped = {}
        for cell in [*tables.get(role, []), *extra[role]]:
            grouped.setdefault(cell["label"], []).append(cell)
        tables[role] = []
        for label,cells in grouped.items():
            if cell := same_disclosure(cells):
                cell.pop("inferred_label", None)
                tables[role].append(cell)
            elif role=="current":
                pages = sorted({c["page"] for c in cells})
                tables.setdefault("field_conflicts",{})[label] = "原表读数冲突 · "+label+" · "+ "、".join(f"p.{p}" for p in pages)


def summary_columns(rows: list[Row], index: int, period: str, unit: str) -> tuple[Columns, int] | None:
    """用首个完整数据行确定列位置，再逐列读取其上方的多层表头。"""
    label = next((c for c in rows[index] if compact(c.text) in ("项目", "主要会计数据", "主要财务指标")), None)
    if not label:
        return None
    first = next((n for n in range(index + 1, min(len(rows), index + 9))
                  if sum(amount(c.text.strip().removesuffix("%")) is not None for c in rows[n]) >= 2), None)
    if first is None:
        return None
    cells = [c for c in rows[first] if c.left > label.center and amount(c.text.strip().removesuffix("%")) is not None]
    if len(cells) not in (2, 3, 4):
        return None
    centers = tuple(c.center for c in cells)
    begin = index
    while begin > max(0, index - 5):
        prior = rows[begin-1]
        if any(c.center < centers[0] - (centers[1] - centers[0]) / 2 for c in prior) or "单位:" in line(prior):
            break
        begin -= 1
    words = [""] * len(centers)
    for row in rows[begin:first]:
        for cell in row:
            if cell.center < (label.center + centers[0]) / 2:
                continue
            col = min(range(len(centers)), key=lambda j: abs(cell.center - centers[j]))
            words[col] += compact(cell.text)
    year, month = int(period[:4]), int(period[5:7])
    current_period = {3: "1-3月", 6: "1-6月", 9: "7-9月", 12: "1-12月"}[month]
    roles = []
    for n, word in enumerate(words):
        if "调整" in word or "期末余额" in word or "年末" in word:
            return None
        if (("增减" in word or "变动幅度" in word) and "同期" in word) or "本年比上年增减" in word:
            role = f"change{n}"
        elif word in ("本报告期", f"本报告期({current_period})"):
            role = "quarter" if month == 9 else "current"
        elif word in ("年初至报告期末", "年初至报告期末(1-9月)") and month == 9:
            role = "current"
        elif word in ("上年同期", f"上年同期({current_period})"):
            role = "prior"
        elif month == 12 and word in (f"{year}年", f"{year-1}年", f"{year-2}年"):
            role = {year:"current", year-1:"prior", year-2:"older"}[int(word[:4])]
        else:
            return None
        roles.append(role)
    expected = (["quarter", "change1", "current", "change3"] if month == 9 else
                ["current", "prior", "change2", "older"] if month == 12 else ["current", "prior", "change2"])
    if roles != expected and not (month == 3 and roles == ["current", "change1"]):
        return None
    return Columns(label.center, centers, tuple(roles), unit), first


def summaries(grid: Grid, pages: list[str], period: str, result: dict) -> None:
    compact_text = [compact(p) for p in pages]
    if not any("合并利润表" in p or "合并年初到报告期末利润表" in p for p in compact_text):
        return
    declarations = re.findall(r"(?:本集团|本公司)?(?:合并)?财务报表(?:均)?(?:以|采用)([^，。；]{1,12}?)(?:列报|列示|呈列)", "".join(compact_text))
    if any(c not in ("人民币", "人民币元", "CNY", "RMB") for c in declarations):
        return
    columns, unit, previous, active, running = None, None, 0, False, ""
    for page, rows in sorted(grid.items()):
        heading = line(rows[0]) if rows else ""
        if page != previous + 1 or heading != running or not re.search(r"(?:季|年)度?报告(?:全文)?$", heading):
            active, columns, unit = False, None, None
        previous, running = page, heading
        start = 0
        for i, row in enumerate(rows):
            name = line(row)
            if SUMMARY_NAME.fullmatch(name):
                active, columns, unit = True, None, None
                continue
            if not active:
                continue
            if re.match(r"^(?:\([一二三四五六七八九十]+\)|[一二三四五六七八九十]+、)", name):
                if re.fullmatch(r"\([一二]\)主要(?:会计数据|财务指标)", name):
                    columns = None
                else:
                    active, columns = False, None
                continue
            if any(k in name for k in ("主要会计数据和财务指标的说明", "非经常性损益项目和金额")) or TITLE.fullmatch(name):
                active, columns = False, None
                continue
            if "币种:" in name or "单位:" in name:
                unit = currency_unit(name)
                columns = None
                continue
            if any(compact(c.text) in ("项目","主要会计数据","主要财务指标") for c in row):
                header = summary_columns(rows, i, period, unit) if unit else None
                columns, start = header if header else (None, 0)
                continue
            if any("本报告期末" in compact(c.text) or re.fullmatch(r"20\d\d年末", compact(c.text)) for c in row):
                columns = None
            if columns and i >= start:
                collect_row(result, rows, i, columns, SUMMARY, page)
                # 同一指标的单季、累计可能印在相邻两条基线上（中间的同比文字换行）。
                if "quarter" in columns.roles and i+1 < len(rows):
                    name, values = columns.parts(row)
                    next_name, following = columns.parts(rows[i+1])
                    if (not name and not next_name and set(values) == {"quarter"} and set(following) == {"current"}):
                        joined = tuple(sorted((*row, *rows[i+1]), key=lambda c:c.left))
                        collect_row(result, [*rows[:i], joined, *rows[i+2:]], i, columns, SUMMARY, page)


def with_layout(raw: bytes, pages: list[str], period: str, tables: dict, *, financial=True) -> dict:
    """增强已通过证券及版本校验的报告，保持原表页、列、单位与同版本读数关联。"""
    from .filing_business import add_business
    from .filing_cells import summary_cells
    from .filing_statement_cells import annual_statements, corroborated_annual_summary, reconciled_notes
    from .filing_share_cells import share_cells
    from .filing_trend import add_annual, summary_current, share_evidence

    grid = candidate_grid(raw, pages)
    extra = {k: [] for k in ("current", "prior", "quarter")}
    if financial:
        statements(grid, pages, period, extra, rmb=tables.get("currency") == "CNY")
        unruled_annual_statements(pages, period, extra)
        summaries(grid, pages, period, extra)
    annual_statements(raw, pages, period, tables, extra)
    summary_cells(raw, pages, period, tables, extra)
    corroborated_annual_summary(pages, period, tables, extra)
    reconciled_notes(raw, pages, period, tables, extra)
    if financial:
        share_cells(raw, pages, period, extra)
    if any(c["unit"] == "元" for c in extra["current"]):
        tables["currency"] = "CNY"
    if financial and tables.get("scope") == "合并" and tables.get("currency") == "CNY":
        summary_current(grid, period, extra)
    merge_cells(tables, extra)
    if tables.get("scope") == "合并" and tables.get("currency") == "CNY":
        if period.endswith("12-31") and not tables.get("reported_quarters"):
            add_annual(grid, period[:4], tables)
        tables["trend"] = share_evidence(pages, period, grid)
    if period.endswith(("06-30", "12-31")):
        add_business(tables, grid, pages, period)
    return tables
