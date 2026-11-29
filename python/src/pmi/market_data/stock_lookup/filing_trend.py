"""用于季度趋势的印刷栏和股本证据，不把账面股本的人民币金额直接当成股数。"""

import re
from datetime import date, timedelta
from decimal import Decimal

from .filing_layout import (
    Columns,
    SCALE,
    SUMMARY,
    SUMMARY_NAME,
    TITLE,
    SECTION_END,
    adjacent_labels,
    amount,
    clean_field,
    collect_row,
    compact,
    currency_unit,
    line,
    statement_header,
)

AMOUNTS = {k: v[0] for k, v in SUMMARY.items() if v[1] == "元"}
KEYS = {
    "营业收入": "sales",
    "营业总收入": "revenue",
    "归母净利润": "parent",
    "扣非归母净利润": "adjusted",
    "经营活动现金流量净额": "cash",
}
NUM = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.0+)?"
SHARES = r"(?:\d{1,3}(?:,\d{3})+|\d+)"
OLD_SUMMARY = re.compile(r"(?:\d+(?:\.\d+)*[.、]?|[一二三四五六七八九十]+、)?主要财务数据")


def add_annual(grid, year, tables):
    """在年报主要数据中的四个印刷季度栏取数，并与合并全年合计核平。"""
    printed = tuple("第" + q + "季度" for q in "一二三四")
    found = []
    for page, rows in grid.items():
        for i, row in enumerate(rows):
            if not re.fullmatch(
                rf"(?:[一二三四五六七八九十]+、|\([一二三四五六七八九十]+\)|\d+[.、])?{year}年分季度主要财务数据",
                line(row),
            ):
                continue
            near = rows[i + 1 : i + 7]
            unit = next((u for r in near if (u := currency_unit(line(r)))), None)
            head = next((k for k, r in enumerate(near) if tuple(compact(c.text) for c in r) == printed), None)
            if not unit or head is None:
                continue
            centers = tuple(c.center for c in near[head])
            cols = Columns(centers[0] - (centers[1] - centers[0]), centers, printed, unit)
            cells = {}
            for j in range(i + head + 2, len(rows)):
                content = line(rows[j])
                if "季度数据与已披露" in content or re.match(r"^[一二三四五六七八九十]+、", content):
                    break
                _, values = cols.parts(rows[j])
                if set(values) != set(printed):
                    continue
                labels = {
                    AMOUNTS[k] for s in adjacent_labels(rows, j, cols) if (k := clean_field(s)) in AMOUNTS
                }
                nums = [amount(values[k].text) for k in printed]
                if len(labels) == 1 and all(n is not None for n in nums):
                    label = labels.pop()
                    cells.setdefault(label, []).append([v * SCALE[unit] for v in nums])
            totals = {
                x["label"]: Decimal(x["value"])
                for x in tables["current"]
                if x["unit"] == "元" and x.get("value") is not None
            }
            out = []
            for label, values in cells.items():
                if len(values) != 1 or label not in totals or sum(values[0]) != totals[label]:
                    continue
                out.extend(
                    dict(
                        key=KEYS[label],
                        quarter=n,
                        value=format(v, "f"),
                        proof=f"{year} 年报 p.{page} {label} · 第{n}季度",
                    )
                    for n, v in enumerate(values[0], 1)
                )
            if out:
                found.append(out)
    if len(found) == 1:
        tables["reported_quarters"] = found[0]


def summary_current(grid, period, extra):
    """旧版一季报和调整前后多栏年报只取印刷表头明确的当年栏，不动比较列。"""
    year = period[:4]
    for page, rows in grid.items():
        active = False
        columns = None
        unit = None
        for i, row in enumerate(rows):
            words = [compact(c.text) for c in row]
            body = line(row)
            if SUMMARY_NAME.fullmatch(body) or OLD_SUMMARY.fullmatch(body):
                active, columns, unit = True, None, None
                continue
            if re.fullmatch(r"\([一二]\)主要(?:会计数据|财务指标)", body):
                columns = None
                continue
            if (
                TITLE.fullmatch(body)
                or SECTION_END.match(body)
                or re.match(r"^(?:[一二三四五六七八九十]+、|\([一二三四五六七八九十]+\)|\d+[.、]\d+)", body)
                or "非经常性损益项目" in body
                or "财务指标的说明" in body
            ):
                active = False
            if not active:
                continue
            if body.startswith(("单位:", "金额单位:")):
                unit = currency_unit(body)
                columns = None
            if any(
                "年末" in w or w == "本报告期末" or "非经常性损益项目" in w or "财务指标的说明" in w
                for w in words
            ):
                columns = None
            older_q1 = period.endswith("03-31") and "年初至报告期末" in words and "上年初至上年报告" in body
            annual = period.endswith("12-31") and any(
                w in (year + "年", "主要财务指标" + year + "年", "主要会计数据" + year + "年") for w in words
            )
            if unit and (annual or older_q1):
                columns = None
                target = year + "年" if annual else "年初至报告期末"
                header = next(
                    c
                    for c in row
                    if compact(c.text).endswith(target)
                    and (
                        compact(c.text) == target
                        or compact(c.text).startswith(("主要财务指标", "主要会计数据"))
                    )
                )
                anchor = header.center if compact(header.text) == target else header.right - 10
                if annual:
                    headings = "".join(line(r) for r in rows[max(0, i - 2) : i + 4])
                    if str(int(year) - 1) + "年" not in headings or "调整后" not in headings:
                        continue
                # 首个带指标名的完整数值行固定各栏。比较列和增减列只作位置锚点。
                for data in rows[i + 1 : i + 8]:
                    nums = [c for c in data if amount(c.text) is not None]
                    if len(nums) < (5 if annual else 2) or not any(c.center < nums[0].left for c in data):
                        continue
                    centers = tuple(c.center for c in nums)
                    if abs(anchor - centers[0]) >= abs(anchor - centers[1]):
                        break
                    comparators = [
                        c
                        for r in rows[max(0, i - 2) : i + 4]
                        for c in r
                        if compact(c.text).startswith(("上年初至上年报告", str(int(year) - 1) + "年"))
                    ]
                    if not comparators or any(c.center <= anchor for c in comparators):
                        break
                    if older_q1 and len(centers) == 2:
                        centers += (centers[1] + centers[1] - centers[0],)
                    columns = Columns(
                        centers[0] - (centers[1] - centers[0]),
                        centers,
                        ("current", *(f"change{n}" for n in range(1, len(centers)))),
                        unit,
                    )
                    break
            if columns:
                collect_row(extra, rows, i, columns, SUMMARY, page)


def financial_basis(grid, period):
    """核对合并资产负债表两列及普通股权益组成，保留合并本期利润表定位。"""
    result = {}
    columns, found, previous = None, {}, 0
    in_equity = False
    for page, rows in sorted(grid.items()):
        if page != previous + 1:
            columns = None
        previous = page
        for i, row in enumerate(rows):
            heading = line(row)
            title = TITLE.fullmatch(heading)
            if title:
                columns, found, in_equity = None, {}, False
                if title[1] != "合并":
                    continue
                header = statement_header(rows, i + 1, period, title[2])
                if not header and title[2] == "资产负债表":
                    # 旧式表头以同页印刷日期确定“期末余额”对应哪一天。
                    nearby = rows[i + 1 : i + 9]
                    dated = f"{period[:4]}年{int(period[5:7])}月{int(period[8:])}日"
                    unit = next((v for r in nearby if (v := currency_unit(line(r)))), None)
                    if unit and any(line(r) == dated for r in nearby):
                        for r in nearby:
                            labels = tuple(compact(c.text) for c in r)
                            if labels in (
                                ("项目", "附注", "期末余额", "期初余额"),
                                ("项目", "期末余额", "期初余额"),
                            ):
                                roles = (
                                    ("note", "current", "opening") if len(r) == 4 else ("current", "opening")
                                )
                                header = Columns(r[0].center, tuple(c.center for c in r[1:]), roles, unit), i
                                break
                if header and title[2] == "利润表":
                    result["scope"] = f"p.{page} 人民币合并本年累计利润表"
                if header and title[2] == "资产负债表":
                    columns, _ = header
                continue
            if SECTION_END.match(heading):
                columns = None
            if columns is None:
                continue
            label, values = columns.parts(row)
            if label in ("实收资本(或股本)", "股本", "实收资本") and "current" in values:
                in_equity, found = True, {}
            if not in_equity:
                continue
            if label in ("其他权益工具", "其中:优先股", "永续债"):
                if label in found:
                    columns = None
                    continue
                found[label] = all(
                    role not in values or compact(values[role].text) in ("-", "0", "0.00")
                    for role in ("current", "opening")
                ) and all(compact(c.text) in (label, "-", "0", "0.00") for c in row)
            if label == "资本公积" and len(found) == 3 and all(found.values()) and values.get("current"):
                result["ordinary_basis"] = f"p.{page} 合并权益两期优先股、永续债及其他权益工具均无列值"
    return result


def prospective(text: str) -> bool:
    """仅查看截至本处的本句，预测、条件和方案不能证明股数已经变动。"""
    sentence = re.split(r"[。;；!?！？]", text)[-1]
    return bool(re.search(r"预计|计划|拟|将于|尚待|如获|若|假设", sentence))


def effective_day(text: str) -> date | None:
    """只绑定变动完成／生效的日期，排除公告披露日与董事会决议日。"""
    when = r"(20\d{2})年(\d{1,2})月(\d{1,2})日"
    event = r"(?:完成(?:了)?(?:股份(?:变更)?登记|股份注销|注销登记|注销)|生效)"
    days = set()
    patterns = (when + r"(?:公司)?(?:在[^，,。;；]{1,35})?(?:已|正式)?" + event,
                r"(?:股份(?:变更)?登记(?:完成)?日|注销完成日|生效日)(?:为|是|:)?" + when)
    for pattern in patterns:
        for match in re.finditer(pattern, text):
            if prospective(text[:match.end()]):
                continue
            try:
                days.add(date(*map(int, match.groups())))
            except ValueError:
                return None
    return days.pop() if len(days) == 1 else None


def share_evidence(pages, period, grid):
    """仅保留合并普通股口径、时间和单位可定位的股数候选及其出处。"""
    start = period[:4] + "-01-01"
    periods, ends, moves = [], [], []
    stable_page = None
    result = financial_basis(grid, period)
    all_text = compact("\n".join(pages))
    instrument = r"(?:优先股|永续债|其他权益工具)"
    if re.search(
        rf"{instrument}[^。;]{{0,18}}(?:支付|发放|分配|派发|计提)(?:了)?(?:利息|股息|股利)?[为共计人民币:]*[1-9]\d*"
        rf"|(?:本期|本年|本季度|报告期内)[^。;]{{0,30}}(?:发行|赎回|注销)[^。;]{{0,15}}{instrument}"
        rf"|(?:已|完成)(?:发行|赎回|注销)[^。;]{{0,10}}{instrument}"
        rf"|(?:优先股股息|永续债利息|其他权益工具持有者的分配)[:为]?[1-9][\d,]*(?:\.\d+)?(?:万元|元)",
        all_text,
    ):
        result.pop("ordinary_basis", None)
        result["weighted_changed"] = True
    quarter_ref = rf"(?:本年(?:度)?|{period[:4]}年)第?[一二三四1234]季度"
    if re.search(
        rf"{quarter_ref}[^。;]{{0,80}}(?:追溯调整|重述|更正)|(?:追溯调整|重述|更正)[^。;]{{0,65}}{quarter_ref}",
        all_text,
    ):
        result["changed"] = True
    if re.search(
        r"同一控制下企业合并.{0,30}(?:追溯调整|重述)|(?:重述|追溯调整).{0,18}(?:本年已披露季度|本年度前期|本年度前几个季度)|本期发生同一控制下企业合并[,，]被合并方.{0,25}为[-\d]",
        all_text,
    ):
        result["changed"] = True
    if re.search(
        r"(?:派发股票股利|资本公积(?:金)?转增股本|股份拆细|并股).{0,12}(?:已实施|实施完毕)|(?:优先股股息|永续债利息|其他权益工具持有者的分配)[:为]?[1-9][\d,]*(?:\.\d+)?(?:万元|元)",
        all_text,
    ):
        result["weighted_changed"] = True
    multi_class = not result.get("ordinary_basis") or bool(
        re.search(r"(?:境外上市外资股|境内上市外资股|H股|优先股)(?:股份)?[(:]?\d+[,.]?\d*万?股", all_text)
    )
    for page, raw in enumerate(pages, 1):
        body = compact(raw)
        if "报告期内,公司股份总数及股本结构未发生变化" in body:
            stable_page = page
        # 股本注释“股份总数”的股数先和同页“单位:股”或本报告另列的总股数核对。
        if "主要会计数据" in body and "本报告期末" in body and "上年度末" in body:
            match = re.search(rf"(?m)^\s*期末总股本\s+({NUM})(?=\s)", raw)
            if match:
                ends.append((Decimal(match[1].replace(",", "")), page))
        dated = rf"截至(20\d\d)年(\d{{1,2}})月(\d{{1,2}})日,公司总股本为({SHARES}(?:\.\d+)?)((?:万)?股)"
        body = re.sub(r"以(20\d\d)年年末总股本", r"截至\1年12月31日,公司总股本为", body)
        for match in re.finditer(dated, body):
            if prospective(body[:match.end()]):
                continue
            end = f"{match[1]}-{int(match[2]):02}-{int(match[3]):02}"
            printed = Decimal(match[4].replace(",", ""))
            if match[5] == "万股":
                value = printed * 10000
                half_step = Decimal(5000).scaleb(printed.as_tuple().exponent)
                same = {
                    Decimal(n.replace(",", ""))
                    for n in re.findall(rf"(?m)^\s*股份总数\s+({NUM})\s", "\n".join(pages))
                    if abs(Decimal(n.replace(",", "")) - value) < half_step
                }
                if len(same) != 1:
                    continue
                value = same.pop()
            else:
                value = printed
            if value > 0 and value == value.to_integral_value():
                periods.append(
                    dict(
                        start=end, end=end, values=[str(int(value))], proof=f"p.{page} 截至 {end} 公司总股本"
                    )
                )
                if end == period:
                    ends.append((value, page))
        if "股份变动" in body:
            for match in re.finditer(rf"公司股份总数由({SHARES})股(?:减少|增加|变更)至({SHARES})股", body):
                old, new = (int(x.replace(",", "")) for x in match.groups())
                # 变动说明可能追述往年或报告期后事件，须与本报告“股份总数”变动行勾稽。
                table = "\n".join(pages[max(0, page - 2) : page])
                for row in table.splitlines():
                    if not re.match(r"\s*(?:三、\s*)?股份总数\s+", row):
                        continue
                    amounts = [Decimal(x.replace(",", "")) for x in re.findall(r"-?\d[\d,]*(?:\.\d+)?", row)]
                    if (
                        len(amounts) >= 5
                        and amounts[:2] == [old, 100]
                        and amounts[-2:] == [new, 100]
                        and all(x in (0, new - old) for x in amounts[2:-2])
                    ):
                        start_of_sentence = body.rfind("。", 0, match.start()) + 1
                        end_of_sentence = body.find("。", match.end())
                        context = body[
                            start_of_sentence : end_of_sentence if end_of_sentence >= 0 else match.end()
                        ]
                        effective = effective_day(context)
                        increases = re.findall(
                            rf"(?:转股(?:增加)?|增发(?:新股)?|新增(?:股份)?|发行新股|转增(?:股份)?)({SHARES})股",
                            context,
                        )
                        decreases = re.findall(
                            rf"(?:回购(?:注销|股份)?|注销(?:了)?(?:股份)?|减少股份)({SHARES})股", context
                        )
                        same_direction = decreases if new < old else increases
                        supported = not (increases and decreases) and (
                            effective is not None
                            or "仅发生一次" in context
                            or sum(int(x.replace(",", "")) for x in same_direction) == abs(new - old)
                        )
                        # 回购可以分多笔成交。只有整批注销与全年减股数勾稽，才把注销前后股数当作离散候选。
                        batch = re.search(
                            rf"(?:累计)?回购股份({SHARES})股,并(?:已)?完成注销(?:登记)?,公司股份总数由", context
                        )
                        single_cancellation = bool(
                            batch and int(batch[1].replace(",", "")) == old - new
                            and not prospective(context[:batch.end()])
                            and not re.search(r"分次|分批|分期|多次|陆续|分别|累计注销", context)
                        )
                        moves.append((str(old), str(new), page, effective, supported, single_cancellation))
                        break
        # 仅普通股一类且分母明确的前十名股东表。持股比例的末位给出由舍入产生的误差。
        if not multi_class and "报告期末普通股股东" in body and "持股数量持股比例(%)" in body:
            header = re.search(r"持\s*股\s*数\s*量\s*持\s*股\s*比\s*例\s*[(（]\s*%\s*[）)]", raw)
            if header:
                section = re.split(r"前\s*(?:10|十)\s*名无限售|上年(?:同)?期末|期初持股", raw[header.end():])[0]
                for count, rate in re.findall(
                    r"(?:国有法人|境内非国有法人|境内自然人|境外法人|未知|其他)\s+([\d,]+)\s+(\d{1,3}\.\d+)(?=\s|$)", section
                ):
                    pct = Decimal(rate)
                    if 0 < pct <= 100:
                        result.setdefault("holdings", []).append(dict(
                            count=count.replace(",", ""), pct=rate, step=str(Decimal(1).scaleb(pct.as_tuple().exponent)),
                            proof=f"p.{page} 普通股股东持股数量与占比"))
    if result.get("holdings"):
        result["holding"] = result["holdings"][0]
    if not multi_class:
        for value, page in ends:
            if value > 0 and value == value.to_integral_value():
                periods.append(
                    dict(
                        start=start if stable_page else period,
                        end=period,
                        values=[str(int(value))],
                        proof=f"p.{page} 期末总股本"
                        + (f"，p.{stable_page} 股份总数未变" if stable_page else ""),
                    )
                )
        if len(moves) == 1 and not stable_page:
            old, new, page, effective, supported, single_cancellation = moves[0]
            if old != new and min(int(old), int(new)) > 0:
                if not supported:
                    periods.append(
                        dict(start=period, end=period, values=[new], proof=f"p.{page} 股份变动表期末总股数")
                    )
                elif effective is None:
                    periods.append(
                        dict(
                            start=start,
                            end=period,
                            values=[old, new],
                            proof=f"p.{page} 报告期股份变动前后总数",
                            **({"discrete": True} if single_cancellation else {}),
                        )
                    )
                    periods.append(
                        dict(start=period, end=period, values=[new], proof=f"p.{page} 完成变动后的总股本")
                    )
                elif start <= effective.isoformat() <= period:
                    prior = (effective - timedelta(days=1)).isoformat()
                    proof = f"p.{page} 股份变动于 {effective.isoformat()} 生效"
                    if start <= prior:
                        periods.append(dict(start=start, end=prior, values=[old], proof=proof))
                    periods.append(dict(start=effective.isoformat(), end=period, values=[new], proof=proof))
        result["share_periods"] = periods
    return result
