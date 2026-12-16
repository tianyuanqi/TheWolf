"""个股下载明细。只解释已发布的数据和校验结果，不重算指标或发起补取。"""

from collections import defaultdict
from collections.abc import Callable
from decimal import Decimal
import re

from .eps_capital import CAPITAL_PENDING
from .filing_coverage import LABELS
from .finance_results import missing_metrics
from .financial_dates import number
from .mairui_finance import table_rows, version
from .quarter_trend import QUARTER_AMOUNT_PENDING
from .research import F10_GROUPS
from .research_finance import ENDS, Report, period_key
from .sources import StockError


def capital_conflicts(history: list[dict], trend: dict[str, Report], cutoff: str | None,
                      read_receipt: Callable[[], dict | None]) -> set[str]:
    """仅在单季 EPS 未通过股数校验时，用相同生效日、公开日的本地原值说明原因。"""
    periods = {row["period"] for row in history for m in row["metrics"] if m["key"] == "eps"
               and m["quarter"] is None and (m.get("quarter_reason") or "").endswith(CAPITAL_PENDING)}
    if not periods or not cutoff:
        return set()
    try:
        record = read_receipt() or {}
        rows = table_rows(record.get("windows", []), "capital", cutoff, keep_all_windows=True)
    except (StockError, TypeError):
        return set()  # 旧回执不可核对时，保留已发布的原校验原因。
    conflicts = set()
    for period in periods:
        report = trend.get(period)
        if not report:
            continue
        for point in report.data.get("eps_capital", ()):
            public = point.get("published")
            if point["shares"] is not None or not public or public > report.published:
                continue
            row = version(rows.get(point["day"], ()), public)
            total, restricted, floating = (number(row.get(key)) for key in ("zgb", "xsltgf", "ysltag"))
            if None not in (total, restricted, floating) and restricted + floating != total:
                conflicts.add(period)
                break
    return conflicts


def quarters(periods: list[str]) -> str:
    years = defaultdict(list)
    for period in sorted(periods):
        years[period[:4]].append(ENDS.index(period[5:]))
    labels = []
    for year, indexes in years.items():
        names = ["一二三四"[i] for i in indexes]
        if len(indexes) >= 3 and indexes[-1] - indexes[0] + 1 == len(indexes):
            label = names[0] + "至" + names[-1]
        else:
            label = "、".join(names)
        labels.append(f"{year} 年{label}季度")
    return "、".join(labels)


def finance_notes(page: dict) -> list[str]:
    """缺整期与缺字段分别列出。同指标、缺值类型和原因都相同才合并季度。"""
    lines = [f"{gap['period']} 报告期 · {gap['reason']}" for gap in page["finance_gaps"]]
    groups = defaultdict(list)
    missing = list(missing_metrics(page["finance"], page["inapplicable"]))
    cumulative = {(period, m["key"]) for period, m in missing if m["value"] is None}
    for period, metric in missing:
        kinds, reasons = [], []
        if metric["value"] is None:
            kinds.append("累计")
            reason = metric.get("reason")
            reasons.append("财务接口未提供累计值" if not reason or reason == "未披露" else reason)
        if metric["quarter"] is None:
            kinds.append("单季")
            reason = metric.get("quarter_reason") or "现有资料无法核实单季值"
            if reason == QUARTER_AMOUNT_PENDING:
                if metric["value"] is None:
                    reason = "现有数据也无法单独算出本季度的金额"
                elif not period.endswith("03-31") and (period_key(period, -1), metric["key"]) in cumulative:
                    reason = "缺少上一季度末的累计值，无法从本期累计值中拆出单季金额"
            if metric["key"] == "eps" and period in page["capital_conflicts"]:
                reason = reason.replace(CAPITAL_PENDING, "限售股和流通 A 股合计与总股本不一致，无法核实单季加权股数")
            reasons.append(reason)
        key = (LABELS[metric["key"]], "、".join(kinds), "。".join(dict.fromkeys(reasons)))
        groups[key].append(period)
    if groups:
        lines.append(f"{len(missing)} 项指标待补（同一报告期的同一指标计一次）")
        for (label, kinds, reason), periods in sorted(groups.items(), key=lambda item: item[0][0]):
            count = f"（{len(periods)} 项）" if len(groups) > 1 else ""
            lines.append(f"{label}（{kinds}） · {quarters(periods)}{count} · {reason}")
    return lines


def explain_materials(job: dict, page: dict) -> None:
    """在详情副本中核对旧回执。保留实际取数失败，清除已经补齐的缺项。"""
    for part in job["materials"]:
        kind = part["kind"]
        if kind == "finance" and part["state"] in ("ready", "failed"):
            issue = part.get("note") or ""
            # 早期订单把覆盖计数与请求失败共用一个字段。只替换旧计数，保留来源错误。
            if re.fullmatch(r"\d+ 个报告期缺数据，\d+ 项累计或单季字段待补", issue):
                issue = ""
            notes = finance_notes(page)
            if not page["finance"] and not issue:
                issue = "本地暂无可展示的财务数据"
            part.update(count=len(page["finance"]), note="\n".join(filter(None, [issue, *notes])) or None,
                        coverage="partial" if issue or notes or part["state"] == "failed" else "complete")
        elif kind in ("annual", "interim") and part["state"] == "ready":
            if kind in job.get("business_updated", ()):
                if page["income_periods"].get(kind) == part["period"]:
                    part.update(coverage="complete", note="已保存 F10 收入分项")
                elif part.get("coverage") == "complete" or not part.get("note"):
                    part.update(coverage="partial", note="本地缺少与该报告期匹配的收入分项")
            elif part.get("coverage") == "partial" and not part.get("note"):
                part["note"] = "本地只有营业收入合计，缺少该期收入分项"


def set_page_result(job: dict, page: dict) -> None:
    """任务结束和重开详情使用同一完整性判断。页级缺项也给出具体原因。"""
    issues = []
    if job.get("business_partial"):
        issues.append(job.get("business_issue") or "经营分析 · 本次未取得完整的收入分项")
    if not page["peers_current"]:
        keys = {m["key"] for m in (page["peers"] or {}).get("metrics", ())}
        missing = [name for name, group in zip(("行情", "财务"), F10_GROUPS) if not keys.issuperset(group)]
        label = "、".join(missing) if missing else "行情日期"
        issues.append(f"同行对比（{label}） · {page['issues']['peers']}")
    excluded = page["inapplicable"]
    latest = excluded[max(excluded)] if excluded else ()
    names = {"pe": "市盈率", "pb": "市净率", "ps": "市销率"}
    by_reason = defaultdict(list)
    for item in page["valuation"]["items"]:
        if item["value"] is not None or item["key"] in latest or item["base"] is not None and Decimal(item["base"]) <= 0:
            continue
        by_reason[item["reason"] or "估值依据不足"].append(names[item["key"]])
    issues.extend(f"估值（{'、'.join(labels)}） · {reason}" for reason, labels in by_reason.items())
    ready = all(p["state"] == "ready" and p.get("coverage") != "partial" for p in job["materials"])
    complete = bool(ready and page["prices"]["daily"] and page["finance"] and page["business"] and not issues)
    job.update(page_complete=complete, summary="五个模块均已从本地数据库读取" if complete else "\n".join(issues))
