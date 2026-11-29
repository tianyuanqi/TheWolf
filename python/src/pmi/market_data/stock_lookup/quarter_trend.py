"""用已公开的同股财报还原单季度趋势。金融估值不读取这里的近似值。"""

from datetime import date
from decimal import Decimal

from .quarter_cash import quarter_cash_value
from .research_finance import ENDS, Figure, Report, calculate, missing, period_key, verified_quarter_table


class QuarterTrend:
    """固定一份展示报告的披露日。较晚的年报只可补全其自身视图中的历史季度。"""

    def __init__(self, reports: dict[str, Report], frame: Report):
        self.frame = frame
        self.year = frame.period[:4]
        self.reports = {
            p: r
            for p, r in reports.items()
            if p <= frame.period
            and r.published <= frame.published
            and (
                not frame.data.get("stock_id")
                or not r.data.get("stock_id")
                or frame.data["stock_id"] == r.data["stock_id"]
            )
        }
        self.annual = self.reports.get(self.year + "-12-31")
        self.annual_rows = {}
        if self.annual:
            clean, conflicts = verified_quarter_table(self.annual.data.get("reported_quarters", []))
            for item in clean:
                self.annual_rows[item["quarter"], item["key"]] = Figure(Decimal(item["value"]), item["proof"])
            for slot in [*conflicts, *self.annual.data.get("quarter_conflicts", [])]:
                self.annual_rows[tuple(slot)] = missing("年报同一季度的同一字段存在冲突")

    def field(self, report: Report | None, key: str) -> Figure:
        if not report:
            return missing("缺少对应期间的报告")
        value = report.field(key)
        if value.value is not None:
            return value
        if key == "ordinary" and report.data.get("trend", {}).get("ordinary_basis"):
            parent = self.field(report, "parent")
            if parent.value is not None:
                proof = report.data["trend"]["ordinary_basis"]
                return Figure(parent.value, f"{parent.proof}，{proof}")
        return value

    def comparable(self, left: Report | None, right: Report | None) -> bool:
        """检查当年累计值的版本、合并列报口径及已知追溯调整。"""
        if (
            not left
            or not right
            or left.period[:4] != right.period[:4]
            or left.published > self.frame.published
        ):
            return False
        a, b = (r.data.get("trend", {}) for r in (left, right))
        if a.get("changed") or b.get("changed"):
            return False
        if left.period == period_key(right.period, -1):
            for key in ("sales", "parent", "cash"):
                direct = right.direct.get(key)
                earlier, later = left.field(key), right.field(key)
                if (
                    direct is not None
                    and earlier.value is not None
                    and later.value is not None
                    and later.value - earlier.value != direct.value
                ):
                    return False
        if left.basis and right.basis:
            return left.basis == right.basis
        return bool(
            left.data.get("stock_id")
            and left.data.get("stock_id") == right.data.get("stock_id")
            and a.get("scope")
            and b.get("scope")
        )

    def amount(self, end: str, key: str) -> Figure:
        """以原表单季、相邻累计差或仅剩一个未知数的同年合计求金额。"""
        n = ENDS.index(end[5:]) + 1
        reported = self.annual_rows.get((n, key))
        if reported is not None:
            return reported
        report = self.reports.get(end)
        if report and key in report.direct:
            return report.direct[key]
        if n == 1:
            first = self.field(report, key)
            if first.value is not None:
                return first
        before = self.reports.get(period_key(end, -1)) if n > 1 else None
        if self.comparable(before, report):
            delta = calculate(self.field(report, key), self.field(before, key), "差")
            if delta.value is not None:
                return delta
        if (
            report
            and before
            and report.bse_interim_matches(before)
            and not any(r.data.get("trend", {}).get("changed") for r in (report, before))
        ):
            legacy = report.cumulative_quarter(key, before)
            if legacy.value is not None:
                return legacy
        # 两个累计边界之间只有目标季度未知时，扣掉其余已披露的单季金额。
        for upper in range(n, ENDS.index(self.frame.period[5:]) + 2):
            stop = self.reports.get(self.year + "-" + ENDS[upper - 1])
            total = self.field(stop, key)
            if not stop or total.value is None:
                continue
            for lower in range(n - 1, -1, -1):
                start = self.reports.get(self.year + "-" + ENDS[lower - 1]) if lower else None
                if lower and not self.comparable(start, stop):
                    continue
                value = calculate(total, self.field(start, key), "差") if lower else total
                sub = []
                for j in range(lower + 1, upper + 1):
                    if j == n:
                        continue
                    other = self.reports.get(self.year + "-" + ENDS[j - 1])
                    known = self.annual_rows.get((j, key)) if stop is self.annual else None
                    if known is None and other and (other is stop or self.comparable(other, stop)):
                        known = other.direct.get(key) or (self.field(other, key) if j == 1 else None)
                    if known is None or known.value is None:
                        break
                    sub.append(known)
                else:
                    if sub and value.value is not None:
                        for item in sub:
                            value = calculate(value, item, "差")
                        return value
        return missing("缺少同口径的相邻累计报告或可唯一拆出的单季金额")

    def cash_per_share(self, end: str, report: Report | None) -> Figure:
        """一季取累计，其余季度对同年度相邻两份可比报告的累计每股值求差。"""
        if not report:
            return missing(f"缺少 {end} 本期累计报告")
        if end.endswith("03-31"):
            return quarter_cash_value(report, None, self.reports.values())
        before = period_key(end, -1)
        previous = self.reports.get(before)
        if not previous:
            return missing(f"缺少 {before} 相邻上期累计报告")
        if previous.published > report.published:
            return missing(f"{before} 的报告版本晚于 {end} 的累计报告，可比性待核")
        if not self.comparable(previous, report):
            bse_match = (
                not (previous.basis and report.basis)
                and not any(r.data.get("trend", {}).get("changed") for r in (previous, report))
                and report.bse_interim_matches(previous)
            )
            if not bse_match:
                return missing(f"{before} 与 {end} 的累计报告可比性待核")
        return quarter_cash_value(report, previous, self.reports.values())

    def weighted(self, report: Report, prev: Report | None, key: str) -> Figure:
        """从普通股口径的累计利润和基本 EPS 或未年化 ROE 还原当季分母。"""
        denominator = "weighted_shares" if key == "eps" else "weighted_equity"
        if denominator in report.direct:
            base = report.direct[denominator]
            if base.value > 0:
                return calculate(
                    self.amount(report.period, "ordinary"), base, "每股" if key == "eps" else "占比"
                )
        if not self.comparable(prev, report):
            return missing("缺少同口径的相邻累计报告")
        if any(r.data.get("trend", {}).get("weighted_changed") for r in (report, prev)):
            return missing("普通股利润分配或股数调整的可比口径待核")
        this_profit, prior_profit = (self.field(r, "ordinary") for r in (report, prev))
        this_rate, prior_rate = (self.field(r, key) for r in (report, prev))
        if this_profit.value is None or prior_profit.value is None:
            return missing("缺少与两期指标对应的普通股股东应占利润")
        if this_rate.value is None or prior_rate.value is None or not this_rate.value or not prior_rate.value:
            return missing("两期累计指标缺失或为零，无法还原加权分母")
        current, previous = this_profit.value, prior_profit.value
        gain = current - previous
        if key == "eps":
            start = date(int(self.year) - 1, 12, 31)
            t, p = ((date.fromisoformat(r.period) - start).days for r in (report, prev))
            now, old = current / this_rate.value, previous / prior_rate.value
            denom = (t * now - p * old) / (t - p)
            explain = f"按累计普通股利润÷基本每股收益还原两期加权股数，按 {t}、{p} 天拆出当季加权股数"
            scale = 1
        else:
            t = ENDS.index(report.period[5:]) + 1
            now, old = current * 100 / this_rate.value, previous * 100 / prior_rate.value
            denom = t * now - (t - 1) * old + (previous - (t - 1) * gain) / 2
            explain = f"两期累计普通股利润÷未年化收益率还原加权净资产，按 {3*t}、{3*(t-1)} 个月拆分，利润按半期计权，分红及其他权益变动沿用累计指标隐含权重"
            scale = 100
        if min(now, old, denom) <= 0:
            return missing("反推的加权分母非正，无法核实")
        proof = "、".join(f.proof for f in (this_profit, this_rate, prior_profit, prior_rate))
        return Figure(gain * scale / denom, f"{proof}。{explain}，再用单季普通股利润除以当季分母")

    def metric(self, end: str, key: str) -> Figure:
        """返回当前报告可用的单季数、原件／算式依据或缺值原因。"""
        report = self.reports.get(end)
        n = ENDS.index(end[5:]) + 1
        excluded = (report or self.frame).data.get("inapplicable", {})
        if key in excluded:
            return missing("不适用 · " + excluded[key])
        if key == "cash_ps":
            return self.cash_per_share(end, report)
        direct = self.annual_rows.get((n, key))
        if direct is not None:
            return direct
        if report and key in report.direct:
            return report.direct[key]
        if key in ("eps", "roe"):
            if not report:
                return missing("缺少本期财务报告")
            if key in report.quarter_limits:
                denominator = "weighted_shares" if key == "eps" else "weighted_equity"
                if denominator in report.direct and report.direct[denominator].value > 0:
                    return self.weighted(report, self.reports.get(period_key(end, -1)), key)
                return missing(report.quarter_limits[key])
            if n == 1:
                first = self.field(report, key)
                if first.value is not None:
                    return first
                return self.weighted(report, None, key)
            return self.weighted(report, self.reports.get(period_key(end, -1)), key)
        if key in ("gross_margin", "net_margin"):
            component = "net" if key == "net_margin" else "cost"
            annual_fields = {k for k in ("sales", component) if (n, k) in self.annual_rows}
            if self.annual and len(annual_fields) == 1:
                earlier = QuarterTrend(self.reports, report) if report and report is not self.annual else None
                field = next(iter(annual_fields))
                original = earlier.amount(end, field) if earlier else None
                revised = self.annual.data.get("trend", {}).get("changed") or (
                    original
                    and original.value is not None
                    and original.value != self.annual_rows[n, field].value
                )
                if revised:
                    # 整组使用目标季度当时的报表，避免重述后收入除以重述前的成本／净利。
                    return (
                        earlier.metric(end, key)
                        if earlier
                        else missing("缺少同一重述口径的单季收入及成本或净利润")
                    )
            sales = self.amount(end, "sales")
            if sales.value == 0:
                return missing("营业收入为零")
            net = (
                self.amount(end, "net")
                if key == "net_margin"
                else calculate(sales, self.amount(end, "cost"), "差")
            )
            return calculate(net, sales, "占比")
        return self.amount(end, key)
