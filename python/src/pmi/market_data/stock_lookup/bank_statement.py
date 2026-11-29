"""识别银行合并报表的净收入列报格式。按报告内的单位与累计期间提取，按物理页码留证。"""

from decimal import Decimal
import re

AMOUNT = r"(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]+)?"
SIGNED = rf"(?:{AMOUNT}|\({AMOUNT}\)|-{AMOUNT})"
LINE = re.compile(rf"(.+?)\s+({SIGNED})\s+({SIGNED})")
COMPONENTS = ("净利息收入", "净手续费及佣金收入", "其他净收入小计")
UNIT = "（除特别注明外，货币单位均以人民币百万元列示）"


def quarter_body(text, year, month):
    """季度表可把累计栏排在单季栏之前。仅接受明列两年累计栏，逐行核对两数后的边界。"""
    match = re.search(r"(?m)^(?:未经审计)?合并利润表\s*\n", text)
    if not match:
        return None
    end_day = 31 if month == 3 else 30
    body = " ".join(text[match.end():].split())
    start = re.search(r"(?:^|\s)营业收入(?=\s+利息收入)", body)
    if not start:
        return None
    heading = "".join(body[:start.start()].split())
    duration = f"截至{month}月{end_day}日止1-{month}月期间"
    columns = f"{year}年{year-1}年"
    units = (UNIT, "单位：人民币百万元")
    first_pair = {unit + prefix + columns for unit in units for prefix in ("项目" + duration, duration + "项目")}
    if month == 3:
        first_pair.update(unit + prefix + f"{year}年1-3月{year-1}年1-3月"
                          for unit in units for prefix in ("", "项目"))
    four_columns = {unit + "截至9月30日止截至9月30日止" + prefix + "1-9月期间7-9月期间" + columns * 2
                    for unit in units for prefix in ("", "项目")} if month == 9 else set()
    if heading not in first_pair | four_columns:
        return None
    trailing = fr"(?:\s+{SIGNED}){{2}}" if heading in four_columns else ""
    body = body[start.end():].split("每股收益", 1)[0]
    groups = re.fullmatch(r"(.*?)\s营业支出\s(.*?)\s归属于[：:]\s(.*)", body)
    if not groups:
        return None
    lines = ["营业收入"]
    for section, keys, marker in zip(groups.groups(), [(*COMPONENTS, "营业收入合计"),
            ("营业支出合计", "净利润"), ("本行股东的净利润",)], ["营业支出", "归属于：", None]):
        for key in keys:
            matches = re.findall(fr"(?:^|\s){key}\s+({SIGNED})\s+({SIGNED}){trailing}(?=\s+[\u4e00-\u9fff]|$)", section.strip())
            if len(matches) == 1:
                lines.append(" ".join((key, *matches[0])))
        if marker:
            lines.append(marker)
    return lines


def number(value: str) -> Decimal:
    return Decimal(value.replace(",", "").replace("(", "-").replace(")", ""))


def add_pair(fields: dict, label: str, source: str, values: tuple, page: int, *, per_share=False):
    for column, value in zip(("current", "prior"), values):
        fields[column].append(dict(label=label, source_label=source, page=page,
                                   value=str(value if per_share else value * 1000000),
                                   unit="元/股" if per_share else "元"))


def group_income(pages: list[str], period: str) -> dict:
    """同页需有完整合并表头、两期金额和营业支出区间；独立法人利润表不能替代。"""
    year = int(period[:4])
    month = int(period[5:7])
    columns = f"项目附注{year}年{year-1}年"
    headers = set()
    for unit in (UNIT, "单位：人民币百万元"):
        if month == 6:
            headers.add(unit + "截至6月30日止6个月期间" + columns)
        elif month == 12:
            headers.add(f"{year}年12月31日止年度" + unit + columns)
    statements = []
    for page, text in enumerate(pages, 1):
        if "净利息收入" not in text or "合并利润表" not in text:
            continue
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        titles = [i for i, line in enumerate(lines) if line in ("合并利润表", "未经审计合并利润表")]
        if len(titles) != 1:
            continue
        body = lines[titles[0] + 1:]
        if month in (3, 9):
            body = quarter_body(text, year, month)
            if body is None:
                continue
        if any(body.count(heading) != 1 for heading in ("营业收入", "营业支出", "归属于：")):
            continue
        start, end, attribution = (body.index(h) for h in ("营业收入", "营业支出", "归属于："))
        if (month in (6, 12) and "".join("".join(body[:start]).split()) not in headers) or not start < end < attribution:
            continue
        amounts = {}
        for line in body[start+1:end]:
            match = LINE.fullmatch(line)
            if match and match[1] in (*COMPONENTS, "营业收入合计"):
                amounts.setdefault(match[1], []).append((number(match[2]), number(match[3])))
        totals = amounts.get("营业收入合计", [])
        total = totals[0] if len(totals) == 1 else None
        info = dict(current=[], prior=[], inapplicable=[])
        components = all(len(amounts.get(k, [])) == 1 for k in COMPONENTS)
        reconciled = total and components and all(sum(amounts[k][0][i] for k in COMPONENTS) == total[i] for i in range(2))
        if reconciled:
            add_pair(info, "营业收入", "营业收入合计", total, page)
            info["ps_note"] = f"p.{page} 合并营业收入按净利息等净收入列报，市销率所需的收入可比性尚未核实"
            rows = [dict(dimension="product", name=k, page=page, source_amount=str(amounts[k][0][0]),
                         amount=str(amounts[k][0][0] * 1000000))
                    for k in COMPONENTS]
            info["income"] = dict(unit="元", source_unit="人民币百万元", net_income_breakdown=True, rows=rows,
                                  source_total=str(total[0]), total=str(total[0] * 1000000), page=page)
        expense = body[end+1:attribution]
        net = [m for line in expense if (m := LINE.fullmatch(line)) and m[1] == "净利润"]
        if len(net) == 1:
            add_pair(info, "合并净利润", "净利润", (number(net[0][2]), number(net[0][3])), page)
        parent = [m for line in body[attribution+1:] if (m := LINE.fullmatch(line)) and m[1] == "本行股东的净利润"]
        profits = (number(parent[0][2]), number(parent[0][3])) if len(parent) == 1 else None
        if profits:
            add_pair(info, "归母净利润", "本行股东的净利润", profits, page)
        if components and any(s.startswith("营业支出合计 ") for s in expense) and not any("营业成本" in s for s in expense):
            info["inapplicable"].append(dict(label="销售毛利率", page=page,
                reason="合并利润表按净利息等收入和营业支出列报，未列与销售收入配对的营业成本"))
        info["comparison"] = (total, profits)
        statements.append(info)
    if len(statements) != 1:
        return {}
    result = statements[0]
    totals, profits = result.pop("comparison")
    if totals and profits and month in (6, 12):
        summary = group_summary(pages, year, totals, profits, annual=month == 12)
        for column in ("current", "prior"):
            result[column].extend(summary.get(column, []))
        if summary.get("roe_note"):
            result["roe_note"] = summary["roe_note"]
    if totals and profits and month == 9:
        summary = third_quarter_summary(pages, year, totals, profits)
        if summary.get("roe_note"):
            result["roe_note"] = summary.pop("roe_note")
        for column, fields in summary.items():
            result.setdefault(column, []).extend(fields)
    if totals and profits and month == 3:
        summary = first_quarter_summary(pages, year, totals, profits)
        for column in ("current", "prior"):
            result[column].extend(summary.get(column, []))
        if summary.get("roe_note"):
            result["roe_note"] = summary["roe_note"]
    profiles = []
    for page, text in enumerate(pages, 1):
        section = re.search(r"(?m)^\s*(?:[0-9]+(?:\.[0-9]+)*\s+)?公司业务概要\s*$", text)
        if section:
            tail = re.split(r"(?m)^\s*[0-9]+(?:\.[0-9]+)+\s+\S", text[section.end():], maxsplit=1)[0]
            sentence = re.search(r"(?m)^(?:本公司|本集团)向客户提供[^。\n]*(?:\n[^。\n]+)*?。", tail)
            if sentence:
                profiles.append(dict(text="".join(sentence[0].split()), page=page))
    if len(profiles) == 1:
        result["profile"] = profiles[0]
    return result


def first_quarter_summary(pages: list[str], year: int, totals: tuple, profits: tuple) -> dict:
    """以合并利润表两期收入与归母利润定位一季报集团摘要，只读本期及上年同期栏。"""
    header = f"（人民币百万元，特别注明除外）{year}年1-3月{year-1}年1-3月同比增减(%)"
    labels = {"营业收入": "营业收入", "归属于本行股东的净利润": "归母净利润",
              "扣除非经常性损益后归属于本行股东的净利润": "扣非归母净利润",
              "归属于本行普通股股东的基本每股收益(人民币元)": "基本每股收益",
              "经营活动产生的现金流量净额": "经营活动现金流量净额"}
    matches = []
    for page, text in enumerate(pages[:12], 1):
        if "本集团主要会计数据及财务指标" not in "".join(text.split()):
            continue
        lines = text.splitlines()
        heads = [i for i, line in enumerate(lines) if "".join(line.split()) == header]
        if len(heads) != 1:
            continue
        cells = {}
        for line in lines[heads[0]+1:]:
            if re.match(r"^注[：:]", line):
                break
            m = re.fullmatch(rf"(.+?)\s+({SIGNED})\s+({SIGNED})\s+{SIGNED}", line.strip())
            if m:
                source = re.sub(r"\(\d+\)$", "", "".join(m[1].split())).replace("（人民币元）", "(人民币元)")
                if source in labels:
                    cells.setdefault(source, []).append((number(m[2]), number(m[3])))
        if cells.get("营业收入") != [totals] or cells.get("归属于本行股东的净利润") != [profits]:
            continue
        fields = dict(current=[], prior=[])
        for source, pairs in cells.items():
            if len(pairs) == 1 and labels[source] not in ("营业收入", "归母净利润"):
                add_pair(fields, labels[source], source, pairs[0], page, per_share=labels[source] == "基本每股收益")
        if "年化后归属于本行普通股股东的加权平均净资产" in "".join(text.split()):
            fields["roe_note"] = f"p.{page} 该表披露年化加权平均净资产收益率，未核实未年化值"
        matches.append(fields)
    return matches[0] if len(matches) == 1 else {}


def third_quarter_summary(pages, year, totals, profits):
    """从有完整表头的集团三季报同时取 7—9 月及 1—9 月数据。累计数与合并表对账。"""
    header = (f"（人民币百万元，特别注明除外）报告期{year}年7-9月{year}年7-9月比上年同期增减(%)"
              f"{year}年1-9月{year}年1-9月比上年同期增减(%)")
    table_unit = "（人民币百万元，特别注明除外）"
    fields = []
    for page, text in enumerate(pages[:12], 1):
        if "本集团主要会计数据及财务指标" not in "".join(text.split()):
            continue
        sections = text.split(table_unit)
        for section in sections[1:]:
            before, sep, after = section.partition("营业收入")
            if not sep or table_unit + "".join(before.split()) != header:
                continue
            body = "营业收入" + after.split("年化", 1)[0]
            labels = {"营业收入":"营业收入", "归属于本行股东的净利润":"归母净利润",
                      "扣除非经常性损益后归属于本行股东的净利润":"扣非归母净利润",
                      "归属于本行普通股股东的基本每股收益":"基本每股收益"}
            columns = {}
            for label, key in labels.items():
                name = r"\s*".join(re.escape(ch) for ch in label)
                pattern = fr"(?:^|\n){name}\s+({SIGNED})\s+{SIGNED}\s+({SIGNED})\s+{SIGNED}(?=\s*\n|$)"
                if key == "基本每股收益":
                    pattern += r"\s*\n（人民币元）"
                matches = re.findall(pattern, body)
                if len(matches) == 1:
                    columns[key] = (label, *(number(v) for v in matches[0]))
            if (columns.get("营业收入", (None,)*3)[2] != totals[0]
                    or columns.get("归母净利润", (None,)*3)[2] != profits[0]):
                continue
            info = dict(current=[], prior=[], quarter=[])
            for key, (label, single, cumulative) in columns.items():
                eps = key == "基本每股收益"
                cell = dict(label=key, source_label=label, page=page, unit="元/股" if eps else "元")
                scale = 1 if eps else 1000000
                info["quarter"].append(dict(cell, value=str(single*scale)))
                if key in ("扣非归母净利润", "基本每股收益"):
                    info["current"].append(dict(cell, value=str(cumulative*scale)))
            cash = re.search(fr"{re.escape(table_unit)}\s*{year}年1-9月\s*{year-1}年1-9月\s*同比增减\(%\)\s*\n"
                             fr"经营活动产生的现金流量净额\s+({SIGNED})\s+({SIGNED})\s+{SIGNED}(?=\s*\n)", text)
            if cash:
                add_pair(info, "经营活动现金流量净额", "经营活动产生的现金流量净额", tuple(map(number, cash.groups())), page)
            if "年化后归属于本行普通股股东的加权平均" in "".join(after.split()):
                info["roe_note"] = f"p.{page} 该表披露年化加权平均净资产收益率，未核实未年化值"
                annualized = re.findall(
                    rf"(?m)^年化后归属于本行普通股股东的加权平均\s*\n({SIGNED})\s+(?:上升|下降){AMOUNT}个百分点\s+"
                    rf"({SIGNED})\s+(?:上升|下降){AMOUNT}个百分点\s*\n净资产收益率\(%\)\s*$", after)
                if len(annualized) == 1:
                    single, cumulative = annualized[0]
                    info["roe_note"] = (f"p.{page} 原表年化 ROE 为 1—9 月 {number(cumulative)}%、"
                                        f"7—9 月 {number(single)}%，未年化值待核")
            checked = quarter_statement(pages, year, columns)
            if checked:
                single_net, prior_eps = checked
                info["quarter"].append(single_net)
                info["prior"].append(prior_eps)
            fields.append(info)
    return fields[0] if len(fields) == 1 else {}


def quarter_statement(pages, year, summary):
    """右侧单季两列在文本层单独排列。行数、收入、利润归属和基本 EPS 须能交叉核对。"""
    if not {"营业收入", "归母净利润", "基本每股收益"}.issubset(summary):
        return None
    matched = []
    header = fr"截至\s*9\s*月\s*30\s*日止\s*7-9\s*月期间\s*{year}\s*年\s+{year-1}\s*年\s*\n"
    for page, text in enumerate(pages, 1):
        if not quarter_body(text, year, 9):
            continue
        halves = re.split(header, text)
        if len(halves) != 2:
            continue
        left = " ".join(halves[0].split()).partition("营业收入 利息收入")[2]
        names = re.findall(fr"(?<!\S)([^\s\d]+)\s+{SIGNED}\s+{SIGNED}(?=\s|$)", "利息收入" + left)
        rows = [re.fullmatch(fr"({SIGNED})\s+({SIGNED})", line.strip())
                for line in halves[1].splitlines() if line.strip()]
        if len(names) != len(rows) or len(set(names)) != len(names) or not all(rows):
            continue
        values = {name: tuple(map(number, row.groups())) for name, row in zip(names, rows)}
        required = {"营业收入合计", "净利润", "本行股东的净利润", "少数股东的净利润", "（人民币元）", *COMPONENTS}
        eps = re.findall(fr"基本及稀释每股收益\s+（人民币元）\s+({SIGNED})\s+({SIGNED})(?=\s|$)", left)
        if not required.issubset(values) or len(eps) != 1 or number(eps[0][0]) != summary["基本每股收益"][2]:
            continue
        if (values["营业收入合计"][0] != summary["营业收入"][1]
                or values["本行股东的净利润"][0] != summary["归母净利润"][1]
                or values["（人民币元）"][0] != summary["基本每股收益"][1]):
            continue
        if all(values["净利润"][i] == values["本行股东的净利润"][i] + values["少数股东的净利润"][i]
               and values["营业收入合计"][i] == sum(values[k][i] for k in COMPONENTS) for i in (0, 1)):
            matched.append((dict(label="合并净利润", source_label="净利润", page=page, unit="元",
                                 value=str(values["净利润"][0] * 1000000)),
                            dict(label="基本每股收益", source_label="基本及稀释每股收益", page=page, unit="元/股",
                                 value=str(number(eps[0][1])))))
    return matched[0] if len(matched) == 1 else None


def group_summary(pages: list[str], year: int, totals: tuple, profits: tuple, *, annual=False) -> dict:
    """集团主要指标表与合并利润表两期交叉核对，基本 EPS 只读明确的普通股每股栏。"""
    columns = (f"（人民币百万元，特别注明除外）{year}年1-6月{year-1}年1-6月"
               f"本期比上年同期增减(%){year-2}年1-6月经营业绩")
    if annual:
        columns = f"（人民币百万元，特别注明除外）{year}年{year-1}年本年比上年增减(%){year-2}年经营业绩"
    pattern = re.compile(rf"(.+?)\s+({SIGNED})\s+({SIGNED})\s+{SIGNED}\s+{SIGNED}")
    matches = []
    for page, text in enumerate(pages, 1):
        if "本集团主要会计数据和财务指标" + columns not in "".join(text.split()):
            continue
        rows = {}
        section = None
        for line in text.splitlines():
            line = line.strip()
            if line == "经营业绩":
                section = "money"
            elif line == "每股计（人民币元）":
                section = "per_share"
            elif line.startswith("财务比率"):
                break
            elif section and (m := pattern.fullmatch(line)):
                name = re.sub(r"\([0-9]+\)$", "", m[1])
                rows.setdefault((section, name), []).append((number(m[2]), number(m[3])))
        if rows.get(("money", "营业收入")) != [totals] or rows.get(("money", "归属于本行股东的净利润")) != [profits]:
            continue
        fields = dict(current=[], prior=[])
        for section, original, label in (
            ("money", "扣除非经常性损益后归属于本行股东的净利润", "扣非归母净利润"),
            ("money", "经营活动产生的现金流量净额", "经营活动现金流量净额"),
            ("per_share", "归属于本行普通股股东的基本每股收益", "基本每股收益"),
        ):
            values = rows.get((section, original), [])
            if len(values) == 1:
                add_pair(fields, label, original, values[0], page, per_share=section == "per_share")
        if not annual and re.search(r"财务比率\s*\(%\)\s*[（(]年化[）)]", text):
            fields["roe_note"] = f"p.{page} 该表披露年化加权平均净资产收益率，未核实未年化值"
        if annual and "财务比率(%)" in text and not re.search(r"财务比率\s*\(%\)\s*[（(]年化", text):
            ratios = text.split("财务比率(%)", 1)[1]
            roe = re.findall(fr"(?m)^归属于本行普通股股东的加权平均净资产收益率\s+({SIGNED})\s+({SIGNED})"
                             fr"\s+(?:上升|下降){AMOUNT}个百分点\s+{SIGNED}\s*$", ratios)
            if len(roe) == 1:
                for k, v in zip(("current", "prior"), roe[0]):
                    fields[k].append(dict(label="加权平均净资产收益率", source_label="归属于本行普通股股东的加权平均净资产收益率",
                                          value=str(number(v)), unit="%", page=page))
        cash_ps = rows.get(("per_share", "每股经营活动产生的现金流量净额"), [])
        cash = rows.get(("money", "经营活动产生的现金流量净额"), [])
        shares = ordinary_shares(pages, year, annual)
        if shares and len(cash_ps) == len(cash) == 1:
            count, share_page = shares
            def matches_printed(index):
                printed = cash_ps[0][index]
                return abs(cash[0][index] * 1000000 / count - printed) <= Decimal("0.5").scaleb(printed.as_tuple().exponent)

            if matches_printed(0):
                fields["current"].append(dict(label="期末普通股总股数", source_label="本公司普通股股份总数",
                                              value=str(count), unit="股", page=share_page))
                fields["current"].append(dict(label="每股经营现金流", source_label="每股经营活动产生的现金流量净额",
                                              value=str(cash_ps[0][0]), unit="元/股", page=page))
            # 年报变动表覆盖上年末。中报的年初数不能作为上年六月末股数。
            if annual and matches_printed(1):
                fields["prior"].append(dict(label="每股经营现金流", source_label="每股经营活动产生的现金流量净额",
                                            value=str(cash_ps[0][1]), unit="元/股", page=page))
        matches.append(fields)
    return matches[0] if len(matches) == 1 else {}


def ordinary_shares(pages, year, annual=True):
    """报告期末及上年末的普通股股份总数须一致，变动栏须明列横杠。"""
    matches = []
    for page, text in enumerate(pages, 1):
        if "报告期内本公司普通股股份变动情况" not in text:
            continue
        table = text.split("报告期内本公司普通股股份变动情况", 1)[1].split("截至报告期末", 1)[0]
        end = f"{year}年" + ("12月31日" if annual else "6月30日")
        if any(label not in table for label in (f"{year-1}年12月31日", end, "数量（股）")):
            continue
        row = re.search(fr"(?m)^\s*(?:3[.、]\s*)?股份总数\s+({AMOUNT})\s+100\.00\s+[–—-]\s+({AMOUNT})\s+100\.00\s*$", table)
        if row and number(row[1]) == number(row[2]) > 0 and number(row[1]) == number(row[1]).to_integral_value():
            matches.append((number(row[1]), page))
    return matches[0] if len(matches) == 1 else None
