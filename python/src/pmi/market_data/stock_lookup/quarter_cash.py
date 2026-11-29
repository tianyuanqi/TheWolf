"""在同年可比的累计每股值上求季度差，按两期共同可行的股数计算结果。"""

from dataclasses import dataclass
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR
from itertools import product

from .research_finance import Figure, Report, missing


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


@dataclass
class CumulativeCash:
    cash: Decimal | None
    printed: Decimal | None
    ranges: list
    proof: str

    def at(self, shares):
        return self.cash / shares if self.cash is not None and shares is not None else self.printed


def _printed_range(cash, shares, printed):
    """用印刷每股值的末位精度筛股数，区间中的分母仍须为正整数。"""
    low, high = shares
    half = Decimal("0.5").scaleb(printed.as_tuple().exponent)
    # 变为正的每股数后 cash / shares 单调递减，零和负现金流保留原符号。
    center = -printed if cash < 0 else printed
    minimum, maximum = center - half, center + half
    if cash == 0:
        return shares if minimum <= 0 <= maximum else None
    if maximum <= 0:
        return None
    low = max(low, (abs(cash) / maximum).to_integral_value(rounding=ROUND_CEILING))
    if minimum > 0:
        high = min(high, (abs(cash) / minimum).to_integral_value(rounding=ROUND_FLOOR))
    return (low, high) if low <= high else None


def _cumulative(report, periods):
    if "cash_ps" in report.data.get("inapplicable", {}):
        return missing(f"{report.period} 不适用 · " + report.data["inapplicable"]["cash_ps"])
    printed = report.field("cash_ps")
    if raw := report.data.get("trend", {}).get("cumulative_cash_ps"):
        printed = Figure(Decimal(raw["value"]), f"{report.period} {raw['proof']}")
    evidence = _share_ranges(report, periods)
    if isinstance(evidence, Figure):
        return evidence
    ranges, share_proof = evidence
    cash = report.field("cash")
    if cash.value is None or not ranges:
        if printed.value is not None:
            if cash.value is not None and not _printed_range(cash.value, (Decimal(1), Decimal("Infinity")), printed.value):
                return missing(f"{report.period} 披露的累计每股值与累计经营现金流净额不符")
            return CumulativeCash(None, printed.value, ranges or [(None, None)], printed.proof)
        reason = ("缺少累计经营现金流净额" if cash.value is None else
                  f"累计经营现金流净额 {cash.value / 100000000:,.2f} 亿元，缺少期末普通股总股数")
        return missing(f"{report.period} {reason}")
    proof = f"{cash.proof} ÷（{share_proof}）"
    if printed.value is not None:
        ranges = [match for r in ranges if (match := _printed_range(cash.value, r, printed.value))]
        if not ranges:
            return missing(f"{report.period} 披露的累计每股值与经营现金流和普通股数不符")
        proof += f"，与{printed.proof}核对"
    return CumulativeCash(cash.value, printed.value, ranges, proof)


def _feasible_pairs(previous, current, increasing, decreasing):
    """两期范围受同一股本变动约束时，极值在可行边界的端点或股数相等处取得。"""
    for first, second in product(previous, current):
        for old, new in product(set(first), set(second)):
            if old is None or new is None or (
                (not increasing or old <= new) and (not decreasing or old >= new)
            ):
                yield old, new
        if (increasing or decreasing) and first[0] is not None and second[0] is not None:
            low, high = max(first[0], second[0]), min(first[1], second[1])
            if low <= high:
                yield low, low
                yield high, high


def quarter_cash_value(report: Report, previous: Report | None, reports) -> Figure:
    periods = [
        dict(item, proof=f"{r.period} {item['proof']}")
        for r in reports for item in r.data.get("trend", {}).get("share_periods", ())
    ]
    current = _cumulative(report, periods)
    if isinstance(current, Figure):
        return current
    if previous is None:
        values = [current.at(n) for bounds in current.ranges for n in bounds]
        proof = current.proof
    else:
        prior = _cumulative(previous, periods)
        if isinstance(prior, Figure):
            return prior
        moves = [(Decimal(p["values"][0]), Decimal(p["values"][-1])) for p in periods
                 if len(p["values"]) == 2 and p["start"] <= previous.period < report.period <= p["end"]]
        pairs = _feasible_pairs(prior.ranges, current.ranges,
                                any(a < b for a, b in moves), any(a > b for a, b in moves))
        values = [current.at(new) - prior.at(old) for old, new in pairs]
        if not values:
            return missing(f"{previous.period} 与 {report.period} 的普通股变动及期末股数矛盾")
        proof = f"本期累计每股值（{current.proof}）减上期累计每股值（{prior.proof}）"
    low, high = min(values), max(values)
    if low == high:
        return Figure(low, proof)
    return Figure((low + high) / 2, proof + "，取可行结果的中点")
