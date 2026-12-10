"""固定报告版本上的累计值、单季度、同比与滚动十二个月。金额保留人民币元。"""

from __future__ import annotations

from dataclasses import dataclass, replace
from decimal import Decimal, InvalidOperation
import re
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
    formula: str = ""
    inputs: tuple = ()
    method: str = ""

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
        if not suitable_ratio_cell(key, item, ENDS[item["quarter"] - 1], single=True):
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
    return any(word in label for word in ("年化", "扣非", "扣除非经常", "摊薄"))


def suitable_roe_cell(item, period, *, single=False):
    label = " ".join(str(item.get(k) or "") for k in ("source_label", "column", "proof"))
    if excluded_roe_label(label):
        return False
    if not single or period.endswith("03-31"):
        return True
    if any(s in label for s in ("年初至", "累计", "上半年", "全年")):
        return False
    column = (item.get("column") or "").strip()
    return not (period.endswith(("06-30", "12-31")) and column in ("本报告期", "本期", "本期数"))


def suitable_ratio_cell(key, item, period, *, single=False):
    if key == "roe":
        return suitable_roe_cell(item, period, single=single)
    if key not in ("eps", "weighted_shares"):
        return True
    if "unit" in item and item["unit"] != ("股" if key == "weighted_shares" else "元/股"):
        return False
    label = " ".join(str(item[k]) for k in ("source_label", "column") if item.get(k)) or str(item.get("proof") or "")
    label = re.sub(r"第[一二三四1-4]季度报(?:告)?", "", label)
    label = label.replace("扣非前", "").replace("扣除非经常性损益前", "")
    if any(s in label for s in ("稀释", "摊薄", "扣非", "扣除非经常")):
        return False
    if key == "weighted_shares" and any(s in label for s in ("期末总股本", "期末普通股数")):
        return False
    q = ENDS.index(period[-5:]) + 1
    for start_month, start_day, end_month, end_day in re.findall(
        r"(?:\d{4}[年/-])?(\d{1,2})[月/-](\d{1,2})日?\s*(?:至|到|—|~|～)\s*(?:\d{4}[年/-])?(\d{1,2})[月/-](\d{1,2})日?", label
    ):
        if (int(start_month), int(start_day), int(end_month), int(end_day)) != (
            3*q-2 if single else 1, 1, 3*q, int(period[-2:])
        ):
            return False
    explicit = [int(n) if n.isdigit() else "一二三四".index(n) + 1
                for n in re.findall(r"第([一二三四1-4])季(?:度)?", label)]
    for start, end in re.findall(r"(?<!\d)(\d{1,2})\s*月?\s*[-－—–~至到]\s*(\d{1,2})\s*月", label):
        a, b = int(start), int(end)
        if (a,b) in ((1,3),(4,6),(7,9),(10,12)):
            explicit.append(b//3)
        elif single or (a,b) != (1, 3*q):
            return False
    if single and ("上年同期" in label or any(n != q for n in explicit)):
        return False
    if q > 1 and single:
        if any(s in label for s in ("年初至", "累计", "上半年", "全年")):
            return False
        if not explicit and q in (2,4) and item.get("column") in ("本报告期", "本期", "本期数"):
            return False
    if q > 1 and not single and (explicit or "本报告期单季" in label):
        return False
    return True


def merge_annual_ratios(target, rows, conflicts=()):
    """合入同一版年报的分季披露，冲突只影响对应的单元。"""
    added = [r for r in rows if isinstance(r, dict) and r.get("key") in ("roe", "eps")]
    blocked = {tuple(s) for s in conflicts if len(s) == 2 and s[1] in ("roe", "eps")}
    if not added and not blocked:
        return
    previous = target.get("reported_quarters", [])
    clean, disputed = verified_quarter_table([*previous, *added])
    blocked.update(tuple(s) for s in target.get("quarter_conflicts", []))
    blocked.update(disputed)
    target["reported_quarters"] = [r for r in clean if (r["quarter"], r["key"]) not in blocked]
    if blocked:
        target["quarter_conflicts"] = [list(s) for s in sorted(blocked)]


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
    op = {"差":"−", "每股":"÷", "占比":"÷"}[operation]
    formula = f"({a.formula} {op} {b.formula})" + (" × 100" if operation == "占比" else "")
    return Figure(value, f"{a.proof}、{b.proof}（{operation}）", formula=formula,
                  inputs=tuple(dict.fromkeys(a.inputs + b.inputs)))


class Report:
    """只接受当前正式报告对应的提取列；没有补充提取时保留原有经核验的指标。"""

    def __init__(self, row: dict, supplement: dict):
        pair = supplement.get("conflicts", {}).get("eps")
        if isinstance(pair, list) and len(pair) == 2 and all(isinstance(cell, dict) and cell.get("unit") == "元/股"
                and cell.get("column") == "jbmgsy" and cell.get("proof") for cell in pair):
            from .mairui_finance import conflicting_cells, finer_eps
            if {cell.get("table") for cell in pair} == {"income","pershareindex"} and not conflicting_cells("eps", *pair):
                supplement = dict(supplement, facts={**supplement.get("facts", {}), "eps":finer_eps(*pair)},
                                  reasons={k:v for k,v in supplement.get("reasons", {}).items() if k != "eps"},
                                  conflicts={k:v for k,v in supplement["conflicts"].items() if k != "eps"})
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
                if match[0] == "eps" and not suitable_ratio_cell("eps", field, self.period):
                    continue
                page = f" p.{field['source_page']}" if field.get("source_page") else ""
                self.facts[match[0]] = Figure(
                    Decimal(field["value"]), self.period + page + " " + field["label"],
                    formula=match[0], inputs=((self.period, self.version, match[0]),)
                )
                if match[0] == "sales" and label == "营业收入合计" and self.reasons.get("revenue"):
                    amount = Decimal(field["value"]) / 100000000
                    self.reasons["revenue"] = f"原表营业收入合计 {amount:,.2f} 亿元（{page.strip()}），营业总收入口径待核"
        self.facts.update(self.parse_fields(supplement.get("facts", {})))
        self.direct = self.parse_fields(supplement.get("quarter", {}), "单季")
        self.basis = supplement.get("basis")

    def parse_fields(self, fields: Mapping, kind="披露") -> dict[str, Figure]:
        return {
            key: Figure(Decimal(item["value"]), self.period + " " + item["proof"],
                        formula=f"{kind}[{item.get('target_period', self.period)}].{key}", inputs=((self.period,self.version,key),))
            for key, item in fields.items()
            if suitable_ratio_cell(key, item, self.period, single=kind == "单季")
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

    def field_basis(self, key):
        return self.data.get("basis_by_field", {}).get(key, self.basis)

    def field_published(self, key):
        return self.data.get("field_published", {}).get(key, self.published)

    def prior_published(self, key):
        return self.data.get("prior_published", {}).get(key, self.published)

    def effective_prior(self, earlier):
        columns = self.parse_fields(self.data.get("prior", {}), "比较列")
        if earlier:
            for k in columns:
                if earlier.field_published(k) > self.prior_published(k):
                    columns[k] = (earlier.field(k) if self.field_basis(k) and earlier.field_basis(k) == self.field_basis(k)
                                  else missing("后来更正的上年同期口径待核"))
        return columns

    def amount(self, key: str, previous: Report | None) -> Figure:
        if key in self.direct:
            return self.direct[key]
        return self.cumulative_quarter(key, previous)

    def cumulative_quarter(self, key: str, previous: Report | None) -> Figure:
        if self.period.endswith("03-31"):
            return self.field(key)
        if previous is None:
            return missing("缺少同口径的相邻累计报告")
        if not self.field_basis(key) or self.field_basis(key) != previous.field_basis(key):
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
        if quarterly and key in ("cash_ps", "roe", "eps"):
            from .quarter_trend import QuarterTrend

            reports = {r.period: r for r in (previous, self) if r}
            return QuarterTrend(reports, self).metric(self.period, key)
        if quarterly and key in self.direct:
            return self.direct[key]
        if quarterly and key in self.quarter_limits:
            return missing(self.quarter_limits[key])
        if not quarterly and key in self.facts and key not in ("cash_ps", "net_margin", "gross_margin"):
            return self.facts[key]
        def amount(name):
            return self.amount(name, previous) if quarterly else self.field(name)

        if key in ("net_margin", "gross_margin"):
            sales = amount("sales")
            if sales.value == 0:
                return missing("营业收入为零")
            numerator = amount("net") if key == "net_margin" else calculate(sales, amount("cost"), "差")
            return calculate(numerator, sales, "占比")
        if key == "cash_ps":
            for field in ("cash_ps", "reported_cash_ps"):
                if field in self.facts and self.field_published(field) >= self.field_published("cash"):
                    return self.facts[field]
            if direct := self.data.get("trend", {}).get("cumulative_cash_ps"):
                return Figure(Decimal(direct["value"]), f"{self.period} {direct['proof']}")
            cash, shares = amount("cash"), self.field("shares")
            if cash.value is not None and shares.value is None:
                return missing(f"经营现金流净额 {cash.value/100000000:,.2f} 亿元，缺少 {self.period} 普通股总股数")
            return calculate(cash, shares, "每股")
        return amount(key)

    def ordinary_equity(self, reports=()) -> Figure:
        """普通股权益、明确的权益扣除、可说明的归母权益近似依次取用。"""
        if "equity" in self.facts:
            return self.facts["equity"]
        parent, other = self.field("parent_equity"), self.field("other_equity")
        instruments = {"preferred_equity", "perpetual_equity", "preferred_distribution", "perpetual_distribution", "other_profit"}
        conflicts = {k.removeprefix("facts.") for k in self.data.get("conflicts", {})}
        if conflicts.intersection(instruments | {"equity", "parent_equity", "other_equity"}):
            return missing("普通股权益或其他权益工具的同版数据冲突")
        parts = [self.field(k).value for k in ("preferred_equity", "perpetual_equity")]
        if other.value is not None:
            if any(v < 0 for v in parts if v is not None) or sum(v for v in parts if v is not None) > other.value:
                return missing("归属其他权益工具的合计与权益明细冲突")
            return calculate(parent, other, "差")
        if any(self.field(k).value not in (None, 0) for k in instruments):
            return missing("已披露其他权益工具，缺可扣除的账面权益合计")
        for earlier in sorted((r for r in reports if r.period < self.period and r.published <= self.published),
                              key=lambda r: r.period, reverse=True):
            other_before = earlier.field("other_equity").value
            if other_before not in (None, 0) or any(earlier.field(k).value not in (None, 0) for k in instruments):
                return missing("较早报告披露过其他权益工具，本期期末余额待核")
            if other_before == 0:
                break
        assets, liabilities = self.field("assets").value, self.field("liabilities").value
        if (assets is not None and (assets < 0 or parent.value is not None and parent.value > assets)
                or liabilities is not None and liabilities < 0):
            return missing("归母权益与合并资产负债资料冲突")
        if (parent.value is not None and self.data.get("scope") == "合并" and self.data.get("currency") == "CNY"
                and self.field_published("parent_equity")):
            return replace(parent, proof=parent.proof + "（以同期合并归母净资产近似普通股净资产，分母为估算值）", method="估算")
        return calculate(parent, other, "差")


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


def financial_history(reports: dict[str, Report], *, quarter_series=False, revisited=False, calculations=None) -> list[dict]:
    """逐年按季度保留原报告，筛选只改变取哪期，不改变同比基期。"""
    from .quarter_trend import QuarterTrend

    result = []
    for end, report in sorted(reports.items()):
        frame = max((r for p,r in reports.items() if p[:4] == end[:4]), key=lambda r:r.period) if revisited else report
        trend = QuarterTrend(reports, frame, known_through=max(r.published for r in reports.values()) if revisited else None)
        last_year = reports.get(period_key(end, -4))
        metrics = []
        prior = report.effective_prior(last_year)
        for key in METRICS:
            value = report.metric(key, None, False)
            quarter = trend.metric(end, key)
            if calculations is not None and quarter.value is not None:
                calculations.setdefault(end, {})[key] = dict(value=quarter.text(), formula=quarter.formula or quarter.proof,
                                                             inputs=[list(ref) for ref in quarter.inputs],
                                                             **({"method": quarter.method} if quarter.method else {}))
            base = last_year.metric(key, None, False) if last_year else None
            comparable = bool(last_year and report.basis and report.basis == last_year.basis)
            if key in prior:
                base = prior[key]
                comparable = True
            elif key == "net_margin" and {"net", "sales"} <= prior.keys():
                base = calculate(prior["net"], prior["sales"], "占比")
                comparable = True
            elif key == "gross_margin" and {"cost", "sales"} <= prior.keys():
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
                    **({"quarter_method": quarter.method} if quarter.method else {}),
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
                                       proof=historical.proof, reason=historical.reason,
                                       **({"method": historical.method} if historical.method else {})))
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
