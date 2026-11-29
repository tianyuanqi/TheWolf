"""固定报告版本上的累计值、单季度、同比与滚动十二个月。金额保留人民币元。"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Mapping

METRICS = ("revenue", "parent", "adjusted", "roe", "net_margin", "gross_margin", "cash_ps", "eps")
RATIOS = {"roe", "net_margin", "gross_margin"}
ENDS = ("03-31", "06-30", "09-30", "12-31")
BASE_FIELDS = {
    "营业总收入": ("revenue", "元"),
    "营业收入": ("sales", "元"),
    "归母净利润": ("parent", "元"),
    "扣非归母净利润": ("adjusted", "元"),
    "经营活动现金流量净额": ("cash", "元"),
    "基本每股收益": ("eps", "元/股"),
    "加权平均净资产收益率": ("roe", "%"),
}


@dataclass(frozen=True)
class Figure:
    """数值与原表或计算依据同进同出，缺值理由可单独传给图表。"""

    value: Decimal | None
    proof: str = ""
    reason: str = ""

    def text(self):
        return None if self.value is None else format(self.value, "f")


def missing(reason: str) -> Figure:
    return Figure(None, reason=reason)


def verified_quarter_table(entries: list) -> tuple[list[dict], set[tuple]]:
    """同一份年报内相同季度和字段的不同数值不能相互覆盖；其他单元可用。"""
    cells, conflicts = {}, set()
    for item in entries:
        if not isinstance(item, dict) or type(item.get("quarter")) is not int or item["quarter"] not in (1,2,3,4):
            continue
        key = item.get("key")
        if not isinstance(key,str) or not key:
            continue
        slot = (item["quarter"], key)
        try:
            number = Decimal(str(item["value"]))
            if not number.is_finite() or not isinstance(item.get("proof"),str) or not item["proof"].strip():
                raise ValueError
        except (KeyError, ValueError, InvalidOperation):
            conflicts.add(slot)
            continue
        if slot in cells and Decimal(cells[slot]["value"]) != number:
            conflicts.add(slot)
        else:
            cells[slot] = dict(quarter=slot[0], key=key, value=format(number,"f"), proof=item["proof"])
    return [item for slot,item in cells.items() if slot not in conflicts], conflicts


def excluded_roe_label(label: str) -> bool:
    """识别年化和扣非后指标，保留原表明确写出的未年化、扣非前指标。"""
    for accepted in ("未年化", "非年化", "扣非前", "扣除非经常性损益前", "扣除非经常性损益之前"):
        label = label.replace(accepted, "")
    return any(word in label for word in ("年化", "扣非", "扣除非经常"))


def period_key(period: str, offset: int) -> str:
    """偏移自然季度，跨年时保持四个标准期末。"""
    year = int(period[:4])
    year_delta, quarter = divmod(ENDS.index(period[5:]) + offset, 4)
    return f"{year + year_delta}-{ENDS[quarter]}"


def calculate(a: Figure, b: Figure, operation: str) -> Figure:
    if a.value is None or b.value is None:
        return missing("；".join(dict.fromkeys(v.reason for v in (a, b) if v.value is None)))
    if operation == "差":
        value = a.value - b.value
    elif b.value == 0:
        return missing("计算分母为零")
    else:
        value = a.value / b.value * (100 if operation == "占比" else 1)
    return Figure(value, f"{a.proof}、{b.proof}（{operation}）")


class Report:
    """只接受当前正式报告对应的提取列；没有补充提取时保留原有经核验的指标。"""

    def __init__(self, row: dict, supplement: dict):
        self.period, self.published = row["date"], row["published_at"]
        self.version = row.get("sha256")
        self.facts: dict[str, Figure] = {}
        self.data = supplement
        self.reasons = dict(supplement.get("reasons", {}))
        self.quarter_limits = dict(supplement.get("quarter_reasons", {}))
        for field in row["values"]:
            match = BASE_FIELDS.get(field["label"])
            if match and field["unit"] == match[1]:
                label = field.get("source_label", field["label"])
                if match[0] == "roe" and excluded_roe_label(label):
                    self.quarter_limits["roe"] = "原表仅列年化或扣非后 ROE"
                    continue
                page = f" p.{field['source_page']}" if field.get("source_page") else ""
                self.facts[match[0]] = Figure(
                    Decimal(field["value"]), self.period + page + " " + field["label"]
                )
                if match[0] == "sales" and label == "营业收入合计" and self.reasons.get("revenue"):
                    amount = Decimal(field["value"]) / 100000000
                    self.reasons["revenue"] = f"原表营业收入合计 {amount:,.2f} 亿元（{page.strip()}），营业总收入口径待核"
        self.facts.update(self.parse_fields(supplement.get("facts", {})))
        self.direct = self.parse_fields(supplement.get("quarter", {}))
        self.basis = supplement.get("basis")

    def parse_fields(self, fields: Mapping) -> dict[str, Figure]:
        return {
            key: Figure(Decimal(item["value"]), self.period + " " + item["proof"])
            for key, item in fields.items()
        }

    def field(self, key: str) -> Figure:
        labels = {
            "shares": "期末普通股总股数",
            "cash": "经营活动现金流量净额",
            "cost": "营业成本",
            "sales": "营业收入",
            "net": "合并净利润",
            "parent": "归母净利润",
            "adjusted": "扣非归母净利润",
            "equity": "普通股净资产",
            "parent_equity": "归母权益",
            "other_equity": "归属其他权益工具持有人的权益",
            "ordinary": "普通股利润",
            "revenue": "营业总收入",
        }
        return self.facts.get(key, missing(self.reasons.get(key) or "资料待补 · " + labels.get(key, key)))

    def amount(self, key: str, previous: Report | None) -> Figure:
        if key in self.direct:
            return self.direct[key]
        return self.cumulative_quarter(key, previous)

    def cumulative_quarter(self, key: str, previous: Report | None) -> Figure:
        if self.period.endswith("03-31"):
            return self.field(key)
        if previous is None:
            return missing("缺少同口径的相邻累计报告")
        if not self.basis or self.basis != previous.basis:
            if key not in {"revenue","cost","net"} or not self.bse_interim_matches(previous):
                return missing("缺少同口径的相邻累计报告")
        return calculate(self.field(key), previous.field(key), "差")

    def bse_interim_matches(self, previous: Report) -> bool:
        if (not self.data.get("no_restatement") or not self.data.get("bse_extract_version")
                or not self.data.get("currency_proof") or not previous.data.get("currency_proof")
                or not self.period.endswith("09-30") or previous.period != period_key(self.period,-1)
                or self.data.get("stock_id") != previous.data.get("stock_id") or previous.published > self.published):
            return False
        for field in ("sales","parent","cash"):
            direct = self.direct.get(field)
            difference = calculate(self.field(field), previous.field(field), "差")
            if not direct or direct.value is None or direct.value != difference.value:
                return False
        return True

    def metric(self, key: str, previous: Report | None, quarterly: bool) -> Figure:
        if key in self.data.get("inapplicable", {}):
            return missing("不适用 · " + self.data["inapplicable"][key])
        if quarterly and key == "cash_ps":
            from .quarter_trend import QuarterTrend

            reports = {r.period: r for r in (previous, self) if r}
            return QuarterTrend(reports, self).metric(self.period, key)
        if quarterly and key in self.direct:
            return self.direct[key]
        if quarterly and key in self.quarter_limits:
            return missing(self.quarter_limits[key])
        if not quarterly and key in self.facts:
            return self.facts[key]
        if quarterly and key in ("roe", "eps"):
            if self.period.endswith("03-31"):
                return self.field(key)
            label = "扣非前未年化加权 ROE" if key == "roe" else "基本每股收益"
            return missing("尚无经核对的单季" + label)

        def amount(name):
            return self.amount(name, previous) if quarterly else self.field(name)

        if key in ("net_margin", "gross_margin"):
            sales = amount("sales")
            if sales.value == 0:
                return missing("营业收入为零")
            numerator = amount("net") if key == "net_margin" else calculate(sales, amount("cost"), "差")
            return calculate(numerator, sales, "占比")
        if key == "cash_ps":
            cash, shares = amount("cash"), self.field("shares")
            if (cash.value is None or shares.value is None) and (direct := self.data.get("trend", {}).get("cumulative_cash_ps")):
                return Figure(Decimal(direct["value"]), f"{self.period} {direct['proof']}")
            if cash.value is not None and shares.value is None:
                return missing(f"经营现金流净额 {cash.value/100000000:,.2f} 亿元，缺少 {self.period} 普通股总股数")
            return calculate(cash, shares, "每股")
        return amount(key)

    def ordinary_equity(self) -> Figure:
        """直接披露优先。其他权益份额只有核实为零才允许视为零。"""
        if "equity" in self.facts:
            return self.facts["equity"]
        return calculate(self.field("parent_equity"), self.field("other_equity"), "差")


def yoy(value: Figure, previous: Figure | None, ratio: bool, comparable: bool) -> Figure:
    if value.value is None or previous is None or previous.value is None:
        return missing("本期或上年同期值缺失")
    if not comparable:
        return missing("同期口径可比性待核")
    if ratio:
        return calculate(value, previous, "差")
    if previous.value <= 0:
        return missing("上年同期基数" + ("为零" if previous.value == 0 else "为负"))
    return calculate(calculate(value, previous, "差"), previous, "占比")


def financial_history(reports: dict[str, Report], *, quarter_series=False) -> list[dict]:
    """逐年按季度保留原报告，筛选只改变取哪期，不改变同比基期。"""
    from .quarter_trend import QuarterTrend

    result = []
    for end, report in sorted(reports.items()):
        trend = QuarterTrend(reports, report)
        last_year = reports.get(period_key(end, -4))
        metrics = []
        for key in METRICS:
            value = report.metric(key, None, False)
            quarter = trend.metric(end, key)
            base = last_year.metric(key, None, False) if last_year else None
            comparable = bool(last_year and report.basis and report.basis == last_year.basis)
            if key in report.data.get("prior", {}):
                base = report.parse_fields(report.data["prior"])[key]
                comparable = True
            elif key == "net_margin" and {"net", "sales"} <= report.data.get("prior", {}).keys():
                prior = report.parse_fields(report.data["prior"])
                base = calculate(prior["net"], prior["sales"], "占比")
                comparable = True
            elif key == "gross_margin" and {"cost", "sales"} <= report.data.get("prior", {}).keys():
                prior = report.parse_fields(report.data["prior"])
                base = calculate(calculate(prior["sales"], prior["cost"], "差"), prior["sales"], "占比")
                comparable = True
            change = yoy(value, base, key in RATIOS, comparable)
            metrics.append(
                dict(
                    key=key,
                    value=value.text(),
                    proof=value.proof,
                    reason=value.reason,
                    quarter=quarter.text(),
                    quarter_reason=quarter.reason,
                    quarter_proof=quarter.proof,
                    yoy=change.text(),
                    yoy_reason=change.reason,
                )
            )
        series = []
        if quarter_series:
            for n, suffix in enumerate(ENDS[:ENDS.index(end[5:])], 1):
                for key in METRICS:
                    historical = trend.metric(end[:5] + suffix, key)
                    series.append(dict(quarter=n, key=key, value=historical.text(),
                                       proof=historical.proof, reason=historical.reason))
        result.append(
            dict(
                **({"quarter_series": series} if quarter_series else {}),
                period=end,
                published=report.published,
                version=report.version,
                metrics=metrics,
                reported_quarters=[q for q in verified_quarter_table(report.data.get("reported_quarters", []))[0]
                                   if q["key"] != "cash_ps"],
            )
        )
    return result
