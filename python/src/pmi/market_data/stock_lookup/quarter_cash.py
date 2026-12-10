"""按报告期的股数证据核算单季经营现金流。"""

from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR

from .research_finance import Figure, missing


def _share_ranges(report, periods):
    """股数为整数。普通区间取交集，已确认的单批变动只保留实际可能的离散股数。"""
    end = report.period
    bounds, choices, proofs = [], None, []
    shares = report.field("shares")
    if shares.value is not None:
        bounds.append((shares.value, shares.value))
        proofs.append(shares.proof)
    for item in periods:
        if item["start"] <= end <= item["end"]:
            values = {Decimal(x) for x in item["values"]}
            if not values or min(values) <= 0:
                return missing(f"{end} 普通股股数无效")
            bounds.append((min(values), max(values)))
            proofs.append(item["proof"])
            if item.get("discrete"):
                choices = values if choices is None else choices & values
    trend = report.data.get("trend", {})
    holdings = trend.get("holdings") or ([trend["holding"]] if trend.get("holding") else [])
    for holding in holdings:
        count, pct, step = (Decimal(holding[k]) for k in ("count", "pct", "step"))
        if count > 0 and 0 < step / 2 < pct <= 100:
            bounds.append((count * 100 / min(100, pct + step / 2), count * 100 / (pct - step / 2)))
            proofs.append(f"{end} {holding['proof']}，按持股比例的披露精度核对")
    if not bounds:
        return [], ""
    low = max(b[0] for b in bounds).to_integral_value(rounding=ROUND_CEILING)
    high = min(b[1] for b in bounds).to_integral_value(rounding=ROUND_FLOOR)
    ranges = [(low, high)] if choices is None else [(n, n) for n in sorted(choices) if low <= n <= high]
    if low <= 0 or low > high or not ranges:
        return missing(f"{end} 普通股股数证据冲突或股数非正")
    return ranges, "、".join(dict.fromkeys(proofs))


def closing_shares(report, reports):
    """只采用能唯一确定该季末普通股数的证据。"""
    periods = [dict(item, proof=f"{r.period} {item['proof']}")
               for r in reports for item in r.data.get("trend", {}).get("share_periods", ())]
    evidence = _share_ranges(report, periods)
    if isinstance(evidence, Figure):
        return evidence
    ranges, proof = evidence
    if len(ranges) == 1 and ranges[0][0] == ranges[0][1]:
        sources = [(r.period,r.version,"shares") for r in reports if r is report or any(
            item["start"] <= report.period <= item["end"] for item in r.data.get("trend", {}).get("share_periods", ()))]
        return Figure(ranges[0][0], proof, formula=f"期末[{report.period}].普通股数", inputs=tuple(sources),
                      method="估算" if "估算期末股数" in proof else "")
    return missing(f"缺少 {report.period} 唯一可核实的期末普通股股数")
