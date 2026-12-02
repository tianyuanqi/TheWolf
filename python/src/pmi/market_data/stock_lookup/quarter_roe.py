"""单季普通股加权 ROE。估算只供财务趋势，保留使用的披露版本。"""

from dataclasses import replace

from .research_finance import ENDS, Figure, calculate, excluded_roe_label, missing, period_key


def ordinary_profit(trend, report):
    conflicts = report.data.get("conflicts", {})
    fields = ("ordinary", "parent", "preferred_distribution", "perpetual_distribution")
    ordinary = trend.field(report, "ordinary")
    if ordinary.value is not None and not any(k in conflicts for k in ("ordinary", "facts.ordinary")):
        return ordinary
    if any(k in conflicts or "facts." + k in conflicts for k in fields):
        return missing("普通股利润或权益工具分配存在同版冲突")
    parent = report.field("parent")
    preferred, perpetual = (report.field(k) for k in fields[2:])
    if preferred.value is not None and perpetual.value is not None:
        return calculate(calculate(parent, preferred, "差"), perpetual, "差")
    instruments = ("other_equity", "preferred_equity", "perpetual_equity", *fields[2:])
    if any(k in conflicts or "facts." + k in conflicts for k in instruments):
        return missing("其他权益工具或分配金额存在同版冲突")
    if any(report.field(k).value not in (None, 0) for k in instruments):
        return missing("已知存在其他权益工具，普通股利润分配资料待补")
    if parent.value is None:
        return ordinary
    return replace(parent, method="估算", proof=parent.proof + "（归母净利润近似普通股股东利润）")


def cumulative_equity(report, profit):
    """人民币元。能取得原始累计分母时，避开由百分数舍入造成的误差。"""
    conflicts = report.data.get("conflicts", {})
    if "weighted_equity" in conflicts or "facts.weighted_equity" in conflicts:
        return missing("累计加权普通股净资产存在同版冲突")
    disclosed = report.field("weighted_equity")
    changed_at = report.data.get("roe_profit_changed_at", "")
    if disclosed.value is not None and report.field_published("weighted_equity") >= changed_at:
        return disclosed
    if report.field_published("roe") < changed_at:
        return missing("累计利润已更正，尚缺同口径更正后的累计 ROE 或加权净资产")
    if excluded_roe_label(report.quarter_limits.get("roe", "")) or "roe" in conflicts or "facts.roe" in conflicts:
        return missing("缺少同口径的扣非前未年化累计 ROE")
    rate = report.field("roe")
    if not rate.value:
        return missing("缺少累计加权净资产，累计 ROE 缺失或为零，无法反求分母")
    return calculate(profit, rate, "占比")


def same_basis(trend, *figures):
    bases = []
    for f in figures:
        for period, version, key in f.inputs:
            owner = trend.reports.get(period)
            comparative = trend.reports.get(period_key(period, -4))
            if comparative and version and comparative.data.get("comparative_versions", {}).get(key) == version:
                owner = comparative
            if owner is None:
                return False
            bases.append(owner.field_basis(key))
    return not bases or all(b == bases[0] for b in bases)


def single_quarter_roe(trend, report):
    """优先用该季明确分母。否则分解相邻累计分母并校正利润半期权重。"""
    n = ENDS.index(report.period[5:]) + 1
    prev = trend.reports.get(period_key(report.period, -1)) if n > 1 else None
    conflicts = report.data.get("conflicts", {})
    if "quarter.roe" in conflicts or "quarter.weighted_equity" in conflicts or "quarter.ordinary" in conflicts:
        return missing("同一版本的单季 ROE 或加权依据存在冲突")
    quarter_base = trend.annual_rows.get((n, "weighted_equity"), report.direct.get("weighted_equity"))
    if quarter_base is None and n == 1 and "weighted_equity" in report.facts:
        quarter_base = report.field("weighted_equity")
    gain = trend.amount(report.period, "ordinary")
    if quarter_base is not None:
        if quarter_base.value is None or quarter_base.value <= 0:
            return missing(quarter_base.reason or "该季加权普通股净资产非正")
        if gain.value is not None and same_basis(trend, gain, quarter_base):
            return replace(calculate(gain, quarter_base, "占比"), method="复算")

    current_profit = ordinary_profit(trend, report)
    if n == 1 and quarter_base is not None:
        if current_profit.value is None:
            return current_profit
        if same_basis(trend, current_profit, quarter_base):
            ratio = calculate(current_profit, quarter_base, "占比")
            return replace(ratio, method=current_profit.method or "复算")
        return missing("普通股利润与分母的会计口径不一致")
    if not prev or not trend.comparable(prev, report, "ordinary"):
        return missing("缺少同口径的相邻累计报告")
    if any(r.data.get("trend", {}).get("weighted_changed") for r in (prev, report)):
        return missing("普通股权益或利润分配的可比口径待核")
    prior_profit = ordinary_profit(trend, prev)
    estimated_profit = False
    if gain.value is None:
        gain = calculate(current_profit, prior_profit, "差")
        if gain.value is None:
            return gain
        estimated_profit = bool(current_profit.method or prior_profit.method)
    if quarter_base is not None:
        if not same_basis(trend, gain, quarter_base):
            return missing("普通股利润与单季分母的会计口径不一致")
        ratio = calculate(gain, quarter_base, "占比")
        return replace(ratio, method="估算" if estimated_profit else "复算")

    if prior_profit.value is None:
        return prior_profit
    current = cumulative_equity(report, current_profit)
    prior = cumulative_equity(prev, prior_profit)
    if not same_basis(trend, gain, prior_profit, current, prior):
        return missing("相邻累计利润与加权净资产的会计口径不一致")
    for base in (current, prior):
        if base.value is None or base.value <= 0:
            return missing(base.reason or "累计加权普通股净资产非正")

    # 累计公式按本期利润的一半计入权益。按月还原季度时，
    # 须把上期利润换为季初留存，并将本季利润的权重还原为 1/2。
    denominator = n * current.value - (n - 1) * prior.value + (prior_profit.value - (n - 1) * gain.value) / 2
    if denominator <= 0:
        return missing("按月份及利润权重估算的当季加权净资产非正")
    inputs = tuple(dict.fromkeys(current.inputs + prior.inputs + prior_profit.inputs + gain.inputs))
    proof = (f"{prev.period}、{report.period} 累计加权净资产 {prior.value:,.2f}、{current.value:,.2f} 元，"
             f"按 {3 * (n - 1)}、{3 * n} 个月和利润半期权重估算当季净资产 {denominator:,.2f} 元。"
             f"上期累计利润 {prior_profit.value:,.2f} 元，当季利润 {gain.value:,.2f} 元。"
             f"{current.proof}，{prior.proof}。{prior_profit.proof}、{gain.proof}")
    formula = (f"100 × {gain.formula} ÷ ({n} × {current.formula} − {n - 1} × {prior.formula}"
               f" + ({prior_profit.formula} − {n - 1} × {gain.formula}) ÷ 2)")
    return Figure(gain.value * 100 / denominator, proof, formula=formula, inputs=inputs, method="估算")
