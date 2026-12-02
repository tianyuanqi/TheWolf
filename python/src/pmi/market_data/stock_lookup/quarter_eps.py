"""由普通股股东利润和发行在外普通股的时间权重复算单季基本 EPS。"""

from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
import re

from .eps_capital import capital_points, checked_capital
from .quarter_roe import ordinary_profit, same_basis
from .research_finance import ENDS, Figure, calculate, missing, period_key
from .research_valuation import shares_at


def quarter_start(end):
    return date(int(end[:4]), 3 * ENDS.index(end[5:]) + 1, 1)


def cumulative_shares(trend, report, previous):
    current = report.field("weighted_shares")
    if current.value is None:
        return missing("缺少本期累计加权平均普通股数")
    if current.value <= 0:
        return missing("本期累计加权平均普通股数非正")
    if report.period.endswith("03-31"):
        return current
    if not previous or previous.field("weighted_shares").value is None:
        return missing("缺少上期累计加权平均普通股数")
    prior = previous.field("weighted_shares")
    if prior.value <= 0 or not trend.comparable(previous, report, "ordinary") or not same_basis(trend, prior, current):
        return missing("相邻累计加权股数的期间或重述口径待核")
    before, now = (r.data.get("facts", {}).get("weighted_shares", {}) for r in (previous, report))
    basis = now.get("share_basis")
    if before.get("share_basis") != basis or not basis and any(
            r.data.get("trend", {}).get("weighted_changed") or r.data.get("eps_basis", {}).get("weighted_changed")
            for r in (previous, report)):
        return missing("相邻累计股数尚未对齐到同一送转或重述口径")
    start = quarter_start(report.period)
    end = date.fromisoformat(report.period)
    year_start = start.replace(month=1)
    lengths = {"days": ((end - year_start).days + 1, (start - year_start).days),
               "months": (end.month, start.month - 1)}
    modes = (before.get("weighting"), now.get("weighting"))
    if modes == (None, None):
        # 两种算法数学上相同才可省去计权约定，例如两期加权股数相同。
        if prior.value != current.value and lengths["days"][0] * lengths["months"][1] != lengths["months"][0] * lengths["days"][1]:
            return missing("累计股数采用天数还是月份加权尚待核实")
        mode = "days"
    elif modes[0] == modes[1] and modes[0] in lengths:
        mode = modes[0]
    else:
        return missing("两份报告的股数计权方法缺失或不一致")
    total, earlier = lengths[mode]
    value = (current.value * total - prior.value * earlier) / (total - earlier)
    if value <= 0:
        return missing("由两期累计加权股数还原的单季股数非正")
    unit = "个月" if mode == "months" else "天"
    formula = f"({current.formula} × {total} − {prior.formula} × {earlier}) ÷ {total-earlier}"
    proof = (f"{current.proof}、{prior.proof}。单季加权股数 = "
             f"({current.value} 股 × {total}{unit} − {prior.value} 股 × {earlier}{unit}) ÷ {total-earlier}{unit} = {value} 股")
    return Figure(value, proof, formula=formula, inputs=current.inputs + prior.inputs)


def verified_intervals(checks, sid, period, published):
    """只复用原股本核实实际覆盖且截至报告公开日已可知的区间。"""
    from .mairui_finance import number

    for check in checks:
        if not isinstance(check, dict):
            continue
        record = check.get("record", check)
        if not isinstance(record, dict) or any(r.get("stock_id", sid) != sid for r in (check, record)):
            continue
        start = max(str(check.get("start", "")), str(record.get("effective", "")))
        stop = min(str(check.get("end", record.get("verified_through", ""))), str(record.get("verified_through", "")))
        if not start or not stop or start > period or stop > published or start > stop:
            continue
        size, _ = shares_at([record], stop)
        if size.value is None:
            continue
        for group in record["classes"]:
            if all(group.get(k) is not None for k in ("issued", "treasury", "outstanding")):
                issued, treasury, net = (number(group[k]) for k in ("issued", "treasury", "outstanding"))
                if (issued is None or treasury is None or min(issued, treasury) < 0 or
                        any(v != v.to_integral_value() for v in (issued,treasury)) or issued - treasury != net):
                    break
        else:
            yield start, stop, size.value, size.proof, check.get("object_id")


def add_share_intervals(data, item, checks, period, published):
    """同版 EPS 附注可直接给出各段在外股数，或确认其适用已核实股本的范围。"""
    from .mairui_finance import iso_day, number

    start, end = (iso_day(item.get(k)) for k in ("start", "end"))
    mode, basis = item.get("weighting"), item.get("share_basis")
    if (item.get("unit") != "股" or item.get("target_period") != period or not item.get("table")
            or not item.get("column") or mode not in ("days", "months") or not isinstance(basis, str)
            or not basis.strip() or not start or not end or not start <= end <= period):
        return
    label = " ".join(str(item.get(k) or "") for k in ("table","column","source_label","proof"))
    label = label.replace("不含库存股", "已扣库存股").replace("不包含库存股", "已扣库存股")
    if (re.search(r"含库存股|(?:未|尚未)扣(?:除)?(?:回购|库存股)|库存股.{0,6}(?:未核|待核|不明)|稀释|流通股数", label)
            or "总股本" in label and not re.search(r"(?:已扣除?|扣除)(?:库存股|回购)|无库存股", label)):
        return
    proof = f"{item['reference']} {item['table']} {item['column']}"
    if item.get("field") == "eps_outstanding":
        value = number(item.get("value"))
        if value is None or value <= 0 or value != value.to_integral_value():
            return
        spans = [(start, end, value, proof, None)]
        # 全季不变的陈述覆盖季初。仅有首日的变动后余额不足以代替月初基数。
        if (mode == "months" and start == quarter_start(period).isoformat() and end == period and
                (item.get("unchanged") is True or re.search(r"(?:整季|全季|本季度).{0,18}(?:固定|无变动|未变)", label))):
            opening = (quarter_start(period) - timedelta(days=1)).isoformat()
            spans.append((opening, opening, value, proof + "（全季股数未变）", None))
    elif item.get("field") == "verified_outstanding":
        spans = [(max(start, a), min(end, b), v, f"{proof} · {p}", ref)
                 for a, b, v, p, ref in verified_intervals(checks, data["stock_id"], period, published) if a <= end and b >= start]
    else:
        return
    for a, b, v, p, ref in spans:
        span = dict(start=a, end=b, value=str(v), weighting=mode, share_basis=basis, proof=p)
        if ref:
            span["object_id"] = ref
        periods = data.setdefault("eps_share_periods", [])
        if span not in periods:
            periods.append(span)


def shares_from_history(report):
    periods = report.data.get("eps_share_periods") or []
    start, end = quarter_start(report.period), date.fromisoformat(report.period)
    opening = start - timedelta(days=1)
    spans = [s for s in periods if s["start"] <= report.period and s["end"] >= opening.isoformat()]
    if not spans:
        return missing("缺少覆盖全季的 EPS 在外普通股变动记录")
    if len({(s["weighting"], s["share_basis"]) for s in spans}) != 1:
        return missing("股本变动记录的计权或送转口径不一致")
    basis = report.data.get("facts", {}).get("weighted_shares", {}).get("share_basis")
    if basis and basis != spans[0]["share_basis"]:
        return missing("股本变动记录与本期财报的送转口径不一致")
    mode = spans[0]["weighting"]
    # 月份法按变动次月计入。每月使用上月最后一天的在外数，首月需有季初变动前的股数。
    first = opening if mode == "months" else start
    weighted = Decimal(0)
    count = 0
    for offset in range((end - first).days + 1):
        day = first + timedelta(days=offset)
        stamp = day.isoformat()
        sizes = {Decimal(s["value"]) for s in spans if s["start"] <= stamp <= s["end"]}
        if len(sizes) != 1:
            return missing(f"{stamp} 的 EPS 在外股数" + ("有冲突" if sizes else "缺少有效覆盖"))
        if mode == "days" or day < end and (day + timedelta(days=1)).day == 1:
            weighted += sizes.pop()
            count += 1
    unit = "日" if mode == "days" else "月"
    proof = "、".join(f"{s['start']} 至 {s['end']} {s['value']} 股（{s['proof']}）" for s in spans)
    return Figure(weighted / count, f"全季逐{unit}加权 {weighted} 股·{unit} ÷ {count}{unit}。{proof}",
                  formula=f"Σ(在外普通股数 × {unit}数) ÷ {count}",
                  inputs=((report.period, report.data.get("eps_period_version", report.version), "eps_share_periods"),))


def eps_profit(trend, report):
    profit = ordinary_profit(trend, report)
    if profit.method != "估算":
        return profit
    basis = report.data.get("eps_basis", {}).get("ordinary_basis")
    if not basis:
        return missing("缺少普通股股东应占利润依据")
    parent = report.field("parent")
    return replace(parent, proof=parent.proof + "，" + basis)


def filing_value(report, key):
    filing = report.data.get("eps_filing", {})
    cell = filing.get(key)
    if not cell or "eps_filing" in report.data.get("conflicts", {}):
        return None
    return Figure(Decimal(cell["value"]), f"{filing['reference']} {cell['proof']}",
                  formula=f"原表[{report.period}].{key}", inputs=((report.period,filing["version"],key),))


def usable_note(trend, report, owner):
    filing = owner.data.get("eps_filing", {})
    note = filing.get("note")
    if not note or not trend.comparable(report, owner, "ordinary"):
        return False
    if any(r.data.get("eps_changed_at", "") > filing["published"] or r.data.get("eps_basis", {}).get("changed")
           or r.data.get("eps_basis", {}).get("weighted_changed")
           or r.data.get("trend", {}).get("weighted_changed") for r in (owner,report)):
        return False
    conflicts = {k.removeprefix("facts.").removeprefix("quarter.") for k in owner.data.get("conflicts", {})}
    if conflicts & {"eps_filing","eps","parent","ordinary","weighted_shares","shares","other_equity",
                    "preferred_equity","perpetual_equity","preferred_distribution","perpetual_distribution"}:
        return False
    return (owner.field("parent").value == Decimal(filing["parent"]["value"]) and
            owner.field("eps").value == Decimal(note["eps"]) and
            owner.field("weighted_shares").value in (None, Decimal(note["weighted"])))


def note_shares(report, previous, owner):
    filing = owner.data["eps_filing"]
    note = filing["note"]
    opening, bonus, issued, months, bought, reduction = (
        Decimal(note[k]) for k in ("opening","bonus","issued","issue_months","bought","reduction"))
    if bought or reduction or bonus and owner.period != report.period:
        return None
    size = opening + bonus
    inputs = ((owner.period,filing["version"],"eps_note"),)
    detail = f"期初 {opening} 股，送转 {bonus} 股"
    if issued and months:
        prior = filing_value(previous, "shares") if previous else None
        if (owner.period != report.period or bonus or months < 3 or not prior or prior.value != size + issued
                or previous.data.get("eps_changed_at","") > previous.data["eps_filing"]["published"]):
            return None
        # 本年只有增发。上季末已达到全年变动后的股数，当季全程适用同一股数。
        size = prior.value
        detail += f"，全年新增 {issued} 股已在上季末计入（{prior.proof}）"
        inputs += prior.inputs
    elif issued:
        detail += f"，新增 {issued} 股在本报告期加权 0 个月"
    return Figure(size, f"{filing['reference']} {note['page']} 基本 EPS 计算表，{detail}，当季加权 {size} 股",
                  formula=f"附注[{owner.period}]当季加权股数({size})", inputs=inputs)


def stable_capital(report, previous):
    if not previous:
        return None
    points = capital_points(report, previous.period)
    if previous.period not in points or report.period not in points or len(set(points.values())) != 1:
        return None
    size = points[report.period]
    for r in (report, previous):
        if (r.data.get("eps_capital_restated") or r.data.get("eps_basis", {}).get("weighted_changed")
                or r.data.get("trend", {}).get("weighted_changed")):
            return None
        if any(previous.period < effective <= report.published for effective in r.data.get("eps_capital_adjustments", ())):
            return None
        if any(r.field(k).value not in (None,0) for k in ("treasury_amount","treasury_shares")):
            return None
        if r.field("shares").value not in (None,size):
            return None
        filed = filing_value(r, "shares")
        if filed and filed.value != size:
            return None
    proof = "、".join(f"{p['day']}（披露 {p['published']}）" for p in report.data["eps_capital"]
                    if p["day"] in points and p["published"] and p["published"] <= report.published
                    and p["shares"] is not None and Decimal(p["shares"]) == size)
    return Figure(size, f"麦蕊股本记录 {proof} 均为 {size} 股；未取得全季扣除库存股的加权股数，按记录股本估算",
                  formula=f"当季稳定股本估算({size})", inputs=((report.period,report.version,"eps_capital"),), method="估算")


def capital_matches_notes(report, owners, size, *, stable):
    """用已公开附注的变动月份，独立复核当季的月加权股数。"""
    last = int(report.period[5:7])
    for owner in owners:
        note = owner.data["eps_filing"]["note"]
        if Decimal(note["bonus"]) or Decimal(note["reduction"]):
            return False  # 缺少送转或缩股日期时无法与普通总股本对齐。
        share_months = Decimal(note["opening"]) * 3
        for count, weight, sign in (("issued","issue_months",1),("bought","buy_months",-1)):
            change = Decimal(note[count])
            if not change:
                continue
            month = int(Decimal(note["months"]) - Decimal(note[weight]))
            if stable and last-2 <= month <= last:
                return False
            months_in_quarter = max(0, min(3, last - month))
            share_months += sign * change * months_in_quarter
        if share_months / 3 != size:
            return False
    return True


def supplemental_eps(trend, report, previous, gain, base):
    """已有精确输入优先。只给有来源覆盖且能说明估算依据的季度补值。"""
    missing_inputs = missing("；".join(v for v in (
        "缺少可核实的当季普通股股东利润" if gain.value is None else "",
        base.reason if base.value is None else "") if v))
    involved = [r for r in (report, previous) if r]
    blocked = {"eps","eps_filing","ordinary","parent","shares","weighted_shares","preferred_distribution",
               "perpetual_distribution","other_equity","preferred_equity","perpetual_equity","treasury_amount","treasury_shares"}
    if any(blocked & {k.removeprefix("facts.").removeprefix("quarter.") for k in r.data.get("conflicts", {})}
           or r.data.get("trend",{}).get("changed") for r in involved):
        return missing_inputs
    if base.value is None and report.data.get("eps_share_periods"):
        return missing_inputs
    notes = [owner for p,owner in sorted(trend.reports.items())
             if p[:4] == report.period[:4] and p >= report.period and usable_note(trend, report, owner)]
    if base.value is None:
        for owner in notes:
            exact = note_shares(report, previous, owner)
            if exact:
                base = exact
                break
    if base.value is None and previous and all("weighted_shares" in r.facts for r in involved):
        return missing_inputs
    capital = stable_capital(report, previous)
    if capital and not capital_matches_notes(report, notes, capital.value, stable=True):
        capital = None
    if base.value is None and capital:
        base = capital
    if previous and report.data.get("eps_capital") and (base.value is None or gain.value is None and not (capital or notes)):
        checked = checked_capital(trend, report, previous, notes)
        if checked.value is None:
            return checked
        if not capital_matches_notes(report, notes, checked.value, stable=False):
            return missing("已核实的 EPS 附注与当季股本估算不符")
        quarter_parent = calculate(report.field("parent"), previous.field("parent"), "差")
        if gain.value not in (None, quarter_parent.value):
            return missing("已知当季普通股利润与相邻累计归母利润差额不符")
        if gain.value is None:
            gain = replace(quarter_parent, method="估算", proof=quarter_parent.proof + "（归母净利润近似普通股股东利润）")
        if base.value is None:
            base = checked
        else:
            gain = replace(gain, proof=gain.proof + "。" + checked.proof, inputs=gain.inputs + checked.inputs)
    if not base.value or base.value < 0:
        if base.value is None and any(r.field("treasury_amount").value not in (None, 0)
                                      and r.field("treasury_shares").value is None for r in involved):
            return missing("财报记录了库存股金额，缺少对应股数或本季扣除库存股后的加权平均股数")
        return missing_inputs
    if gain.value is None and (capital or notes) and previous and trend.comparable(previous, report, "parent"):
        profits = [ordinary_profit(trend, r) for r in involved]
        if any(f.value is None for f in profits):
            return missing_inputs
        gain = calculate(*profits, "差")
        proxy = any(f.method == "估算" for f in profits)
        if proxy and any(f.method != "估算" and f.value != r.field("parent").value for r,f in zip(involved, profits)):
            return missing("普通股与归母利润已知有差异，缺少相邻期同口径的普通股利润")
        support = next((r for r in notes if r.data["eps_filing"]["note"]["ordinary_only"]), None)
        if proxy and support:
            parent_gain = calculate(report.field("parent"), previous.field("parent"), "差")
            if parent_gain.value == gain.value:
                filing = support.data["eps_filing"]
                gain = replace(parent_gain, proof=parent_gain.proof + f"，{filing['reference']} {filing['note']['page']} 普通股利润核对归母，{filing['note']['ordinary_only']}",
                               inputs=parent_gain.inputs + ((support.period,filing["version"],"eps_note"),))
                proxy = False
        if proxy:
            gain = replace(gain, method="估算")
    filing = report.data.get("eps_filing", {})
    original = filing.get("quarter_parent", {}).get("4")
    changed_at = report.data.get("roe_profit_changed_at","")
    if (changed_at and report.period.endswith("12-31") and previous and previous.field_published("parent") < changed_at
            and (gain.method == "估算" or base.method == "估算" or gain.value is None)
            and "ordinary" not in report.direct and "parent" not in report.direct
            and (not filing or filing["published"] < changed_at)):
        # 只保留有原版分季表的估算。重大更正或无法与原版前三季核对时，不能继续展示旧数。
        if not original or base.method != "估算" or previous.field_published("parent") > filing["published"]:
            return missing("全年利润已更正，缺少原版分季凭据或同口径前三季")
        old = Decimal(original["value"])
        current = report.field("parent")
        previous_total = previous.field("parent")
        if current.value is None or previous_total.value != Decimal(filing["parent"]["value"]) - old:
            return missing("全年利润已更正，原版前三季利润无法核对")
        updated = current.value - previous_total.value
        if (old/base.value).quantize(Decimal(".0001"), rounding=ROUND_HALF_UP) != (updated/base.value).quantize(Decimal(".0001"), rounding=ROUND_HALF_UP):
            return missing("全年利润更正会影响显示值，缺少同口径分季数据")
        gain = Figure(old, f"{filing['reference']} {original['proof']} 原版分季归母 {old} 元；全年已更正，缺同口径前三季分拆",
                      formula=f"原版分季归母[{report.period}]", inputs=((report.period,filing["version"],"quarter_parent"),
                      *current.inputs,*previous_total.inputs), method="估算")
    if gain.value is None or not same_basis(trend, gain, base):
        return missing_inputs
    return replace(calculate(gain, base, "每股"), method="估算" if "估算" in (gain.method,base.method) else "复算")


def single_quarter_eps(trend, report):
    previous = trend.reports.get(period_key(report.period, -1)) if not report.period.endswith("03-31") else None
    conflicts = report.data.get("conflicts", {})
    if any(k in conflicts for k in ("quarter.eps", "quarter.ordinary", "quarter.weighted_shares")):
        return missing("同一版本的单季基本 EPS 或其输入存在冲突")
    # 年报分季表可能早于该季更正，金额和股数都须避开已失效的分季列。
    n = ENDS.index(report.period[5:]) + 1
    if trend.annual and report.data.get("eps_changed_at", "") > trend.annual.published and trend.annual is not report:
        trend = type(trend)(trend.reports, report, known_through=trend.known_through)
    base = report.direct.get("weighted_shares")
    if base is None:
        base = cumulative_shares(trend, report, previous)
        if base.value is None and report.data.get("eps_share_periods"):
            base = shares_from_history(report)
    gain = trend.amount(report.period, "ordinary")
    if gain.value is None and not any(k in conflicts for k in ("ordinary","facts.ordinary")):
        if n == 1:
            gain = eps_profit(trend, report)
        elif previous and trend.comparable(previous, report, "ordinary"):
            gain = calculate(eps_profit(trend, report), eps_profit(trend, previous), "差")
    if any(r.data.get("eps_basis", {}).get("changed") for r in (report, previous) if r):
        if not (report.direct.get("ordinary") and report.direct.get("weighted_shares")):
            return missing("财报标明前期重述，缺少同口径的当季普通股利润或股数")
    if gain.value is None or base.value is None:
        return supplemental_eps(trend, report, previous, gain, base)
    if base.value <= 0 or not same_basis(trend, gain, base):
        return missing("普通股股东利润和单季加权股数非同一口径，或分母非正")
    return replace(calculate(gain, base, "每股"), method="复算")
