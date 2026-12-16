"""用已公开的同股财报还原单季度趋势。金融估值不读取这里的近似值。"""

from copy import copy
from dataclasses import replace
from decimal import Decimal

from .quarter_cash import closing_shares
from .quarter_eps import single_quarter_eps
from .quarter_roe import single_quarter_roe
from .research_finance import ENDS, Figure, Report, calculate, missing, period_key, verified_quarter_table

QUARTER_AMOUNT_PENDING = "缺少同口径的相邻累计报告或可唯一拆出的单季金额"


class QuarterTrend:
    """固定一份展示报告的披露日。较晚的年报只可补全其自身视图中的历史季度。"""

    def __init__(self, reports: dict[str, Report], frame: Report, *, known_through=None):
        self.frame = frame
        self.known_through = known_through or frame.published
        self.year = frame.period[:4]
        self.reports = {
            p: r
            for p, r in reports.items()
            if p <= frame.period
            and r.published <= self.known_through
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
                self.annual_rows[item["quarter"], item["key"]] = Figure(Decimal(item["value"]), item["proof"],
                    formula="年报分季度表", inputs=((self.annual.period,self.annual.version,item["key"]),))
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
                return Figure(parent.value, f"{parent.proof}，{proof}", formula=parent.formula, inputs=parent.inputs)
        return value

    def comparable(self, left: Report | None, right: Report | None, key: str) -> bool:
        """检查当年累计值的版本、合并列报口径及已知追溯调整。"""
        if (
            not left
            or not right
            or left.period[:4] != right.period[:4]
            or left.published > self.known_through
        ):
            return False
        a, b = (r.data.get("trend", {}) for r in (left, right))
        if a.get("changed") or b.get("changed"):
            return False
        if left.period == period_key(right.period, -1):
            direct = right.direct.get(key)
            earlier, later = left.field(key), right.field(key)
            if direct and earlier.value is not None and later.value is not None and later.value - earlier.value != direct.value:
                return False
        if left.field_basis(key) or right.field_basis(key):
            return left.field_basis(key) == right.field_basis(key)
        return bool(
            left.data.get("stock_id")
            and left.data.get("stock_id") == right.data.get("stock_id")
            and a.get("scope")
            and a["scope"] == b.get("scope")
            and left.data.get("currency") == right.data.get("currency")
        )

    def amount(self, end: str, key: str) -> Figure:
        """以原表单季、相邻累计差或仅剩一个未知数的同年合计求金额。"""
        n = ENDS.index(end[5:]) + 1
        reported = self.annual_rows.get((n, key))
        if reported is not None:
            return reported
        report = self.reports.get(end)
        if report and ("quarter."+key in report.data.get("conflicts", {}) or key in report.data.get("conflicts", {})):
            return missing("本期来源字段存在冲突")
        if report and key in report.direct:
            return report.direct[key]
        if n == 1:
            first = self.field(report, key)
            if first.value is not None:
                return first
        before = self.reports.get(period_key(end, -1)) if n > 1 else None
        if self.comparable(before, report, key):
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
                if lower and not self.comparable(start, stop, key):
                    continue
                value = calculate(total, self.field(start, key), "差") if lower else total
                sub = []
                for j in range(lower + 1, upper + 1):
                    if j == n:
                        continue
                    other = self.reports.get(self.year + "-" + ENDS[j - 1])
                    known = self.annual_rows.get((j, key)) if stop is self.annual else None
                    if known is None and other and (other is stop or self.comparable(other, stop, key)):
                        known = other.direct.get(key) or (self.field(other, key) if j == 1 else None)
                    if known is None or known.value is None:
                        break
                    sub.append(known)
                else:
                    if sub and value.value is not None:
                        for item in sub:
                            value = calculate(value, item, "差")
                        return value
        return missing(QUARTER_AMOUNT_PENDING)

    def cash_per_share(self, end: str, report: Report | None) -> Figure:
        if not report:
            return missing(f"缺少 {end} 的期末普通股数")
        shares = closing_shares(report, self.reports.values())
        value = calculate(self.amount(end, "cash"), shares, "每股")
        return replace(value, method=shares.method) if value.value is not None and shares.method else value

    def ratio_disclosure(self, n, report, key):
        annual = self.annual_rows.get((n, key))
        quarter = report.direct.get(key) if report else None
        quarter_date = report.data.get("quarter_published", {}).get(key, report.published) if report else ""
        if report and quarter is None and n == 1 and key not in report.quarter_limits:
            first = report.field(key)
            if first.value is not None:
                quarter, quarter_date = first, report.field_published(key)
        if annual is None or not report:
            return quarter if annual is None else annual
        annual_date = self.annual.published
        if report.data.get(key + "_changed_at", "") > annual_date or quarter and quarter_date > annual_date:
            return quarter
        if quarter and quarter_date and quarter_date == annual_date and quarter.value != annual.value:
            return missing("同一披露日的单季" + ("加权 ROE" if key == "roe" else "基本 EPS") + "存在冲突")
        if key == "eps" and quarter and annual.value is not None and quarter_date < annual_date:
            # 原季已披露时保留其股数口径。只有明确的原期利润更正才能替换它。
            restated = self.annual_rows.get((n,"ordinary")) or self.annual_rows.get((n,"parent"))
            original = report.direct.get("ordinary" if (n,"ordinary") in self.annual_rows else "parent")
            if n == 1 and original is None:
                original = report.field("ordinary" if (n,"ordinary") in self.annual_rows else "parent")
            if not (restated and original and restated.value is not None and original.value is not None
                    and restated.value != original.value):
                return quarter
        return annual

    def profit_scope(self, key):
        """无公告链接时，归档利润只能支持其累计栏通过对版的指标。"""
        replacements = {}
        for period, report in self.reports.items():
            for group, attr in (("facts","facts"), ("quarter","direct")):
                cell = report.data.get(group, {}).get("ordinary", {})
                if cell.get("ratio_scope", key) != key and "ordinary" in getattr(report, attr):
                    filtered = replacements.setdefault(period, copy(report))
                    setattr(filtered, attr, {k:v for k,v in getattr(report, attr).items() if k != "ordinary"})
        if not replacements:
            return self
        scoped = copy(self)
        scoped.reports = {**self.reports, **replacements}
        if self.annual:
            scoped.annual = scoped.reports[self.annual.period]
        scoped.frame = scoped.reports.get(self.frame.period, self.frame)
        return scoped

    def metric(self, end: str, key: str) -> Figure:
        """返回当前报告可用的单季数、原件／算式依据或缺值原因。"""
        report = self.reports.get(end)
        n = ENDS.index(end[5:]) + 1
        excluded = (report or self.frame).data.get("inapplicable", {})
        if key in excluded:
            return missing("不适用 · " + excluded[key])
        if key == "cash_ps":
            return self.cash_per_share(end, report)
        if key in ("roe", "eps"):
            direct = self.ratio_disclosure(n, report, key)
        else:
            direct = self.annual_rows.get((n, key))
            if direct is None and report:
                direct = report.direct.get(key)
        if direct is not None:
            return replace(direct, method="披露") if key in ("roe","eps") and direct.value is not None else direct
        if key in ("eps", "roe"):
            if not report:
                return missing("缺少本期财务报告")
            scoped = self.profit_scope(key)
            compute = single_quarter_roe if key == "roe" else single_quarter_eps
            return compute(scoped, scoped.reports[end])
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
