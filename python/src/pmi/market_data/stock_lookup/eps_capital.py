"""用结构化股本变动和两份累计基本 EPS 核对单季估算分母。"""

from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from .quarter_roe import ordinary_profit, same_basis
from .research_finance import Figure, missing

CAPITAL_PENDING = "年初至季末股本记录缺失、冲突或公开日待核"


def capital_points(report, opening):
    releases_by_day = {}
    for row in report.data.get("eps_capital", ()):
        day = row["day"]
        published = row.get("published") or ""
        if not opening <= day <= report.period or published > report.published:
            continue
        shares = Decimal(row["shares"]) if row["shares"] is not None else None
        releases_by_day.setdefault(day, {}).setdefault(published, set()).add(shares)
    points = {}
    for day, releases in releases_by_day.items():
        latest = max(releases)
        sizes = releases[latest] | releases.get("", set())
        if not latest or len(sizes) != 1:
            return {}
        size = sizes.pop()
        if size is None or size <= 0:
            return {}
        points[day] = size
    return points


def changes(points, start, end):
    """忽略只重复同一股数的快照，保留每次实际变动及生效日。"""
    last = points[start]
    result = []
    for day in sorted(day for day in points if start < day <= end):
        if points[day] != last:
            last = points[day]
            result.append((day, last))
    return result


def average_shares(points, start, end, mode):
    # start 是计权期间首日的前一天。按天从生效当日计，按月从变动次月计。
    last_day = date.fromisoformat(end)

    def remaining(day):
        stamp = date.fromisoformat(day)
        if mode == "months":
            return (last_day.year - stamp.year) * 12 + last_day.month - stamp.month
        return (last_day - stamp).days

    length = remaining(start)
    previous = points[start]
    total = previous * length
    for day, shares in changes(points, start, end):
        weight = remaining(day) + 1 if mode == "days" else remaining(day)
        total += (shares - previous) * weight
        previous = shares
    return total / length


def checked_capital(trend, report, previous, notes):
    """两期分别按当时已披露的利润、股数和基本 EPS 校验。返回值只用于趋势估算。"""
    if not previous or not trend.comparable(previous, report, "parent"):
        return missing("缺少可比的相邻两期累计归母净利润")
    pair = (previous, report)
    if any(r.data.get("eps_basis", {}).get("weighted_changed") or r.data.get("trend", {}).get("weighted_changed")
           or r.data.get("eps_capital_restated") or r.data.get("eps_capital_adjustments") for r in pair):
        return missing("已知送转或股数重述，缺少同口径加权普通股数")
    if any(r.field("treasury_shares").value not in (None, 0) for r in pair):
        return missing("已知库存股股数，缺少扣除库存股后的完整变动记录")
    opening = f"{int(report.period[:4]) - 1}-12-31"
    prior, current = (capital_points(r, opening) for r in pair)
    if not ({opening, previous.period} <= prior.keys() and {opening, previous.period, report.period} <= current.keys()):
        why = "库存股金额不能换算股数，" if any(r.field("treasury_amount").value not in (None, 0) for r in pair) else ""
        return missing(why + CAPITAL_PENDING)
    if prior[opening] != current[opening] or changes(prior, opening, previous.period) != changes(current, opening, previous.period):
        return missing("相邻两份报告采用的前期股本变动记录不一致")

    weights = [r.data.get(group, {}).get("weighted_shares", {}) for r in pair for group in ("facts", "quarter")]
    modes = {cell["weighting"] for cell in weights if cell.get("weighting")}
    if notes:
        modes.add("months")
    if len(modes) > 1 or not modes <= {"days", "months"}:
        return missing("相邻报告的股数计权方法不一致")
    mode = next(iter(modes), "days")
    inputs, checks = [], []
    for r, points in zip(pair, (prior, current)):
        filed = r.data.get("eps_filing", {}).get("shares")
        if r.field("shares").value not in (None, points[r.period]) or filed and Decimal(filed["value"]) != points[r.period]:
            return missing(f"{r.period} 的期末股数来源不一致")
        parent, eps = r.field("parent"), r.field("eps")
        ordinary = ordinary_profit(trend, r)
        if parent.value is None or ordinary.value is None or ordinary.value != parent.value:
            return missing(f"{r.period} 缺少可用作普通股利润的累计归母净利润")
        if eps.value is None or r.field_published("eps") < r.data.get("roe_profit_changed_at", ""):
            return missing(f"{r.period} 缺少可核对的同口径累计基本 EPS")
        average = average_shares(points, opening, r.period, mode)
        disclosed_weight = r.field("weighted_shares").value
        if disclosed_weight is not None and average.quantize(
                Decimal(1).scaleb(disclosed_weight.as_tuple().exponent), rounding=ROUND_HALF_UP) != disclosed_weight:
            return missing(f"{r.period} 总股数估算与已披露的累计加权普通股数不符")
        # 结构化数字可能去掉尾零。0.1 至少按 0.10 核对，保留来源给出的更高精度。
        quantum = Decimal(1).scaleb(min(-2, eps.value.as_tuple().exponent))
        computed = (parent.value / average).quantize(quantum, rounding=ROUND_HALF_UP)
        if computed != eps.value:
            return missing(f"{r.period} 按加权总股数核算的累计 EPS 为 {computed}，与披露的 {eps.value} 不符")
        legs = [parent, ordinary, eps]
        for key in ("shares", "weighted_shares", "treasury_amount"):
            if key in r.facts:
                legs.append(r.field(key))
        if not same_basis(trend, *legs):
            return missing(f"{r.period} 累计利润、EPS 与股数口径不一致")
        inputs.extend(item for leg in legs for item in leg.inputs)
        inputs.append((r.period, r.data.get("eps_capital_version", r.version), "eps_capital"))
        checks.append(f"{r.period} 累计归母 {parent.value} 元 ÷ 加权总股数 {average:,.2f} 股，按披露精度为 {computed} 元/股")

    base = average_shares(current, previous.period, report.period, mode)
    records = [(previous.period, current[previous.period]), *changes(current, previous.period, report.period)]
    if records[-1][0] != report.period:
        records.append((report.period, current[report.period]))
    detail = "、".join(f"{day} 为 {shares} 股" for day, shares in records)
    unit = "日" if mode == "days" else "月"
    treasury = "有库存股金额，回购股数待核。" if any(r.field("treasury_amount").value not in (None, 0) for r in pair) else ""
    proof = f"{treasury}按结构化股本变动逐{unit}估算，当季加权总股数 {base:,.2f} 股（{detail}）。" + "。".join(checks)
    for owner in notes:
        filing = owner.data["eps_filing"]
        inputs.append((owner.period, filing["version"], "eps_note"))
        proof += f"。月份依据见 {filing['reference']} {filing['note']['page']}"
    return Figure(base, proof, formula=f"Σ(普通股总股数 × {unit}数) ÷ 当季{unit}数",
                  inputs=tuple(dict.fromkeys(inputs)), method="估算")
