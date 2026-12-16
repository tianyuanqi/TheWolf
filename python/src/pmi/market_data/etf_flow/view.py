"""正式页面统一按固定当前池事后回算；公开事件按观察日过滤。"""
from __future__ import annotations

from dataclasses import asdict
from decimal import Decimal, localcontext
from typing import Any

from .calendar import preceding_window
from .calculation import Calculator, Metrics, cumulative, streak
from .context import select as select_context
from .holders import report_catalog
from .model import FlowError, FORMULA_VERSION, SHANGHAI, adjustment_for, day, digest, instant, number
from .repository import Loaded, Repository

PERIODS = (20, 60, 120, 260)


def _metrics(calc: Calculator, member: str, on: str) -> Metrics:
    if on in calc.positions and on <= calc.end:
        return calc.metrics(member, on)
    return {"date": on, "shares": None, "comparable_previous": None, "delta": None, "change_rate": None,
            "amount": None, "nav": None, "close": None, "turnover": None, "volume": None,
            "net_assets": None, "premium": None, "turnover_ratio": None, "adjustment": False, "reason": "input_missing"}


def build(repository: Repository, snapshot: str, *, mode: str, period: int, end: str | None,
          group: str | None, server_day: str, calculated_at: str | None = None,
          shared: tuple[Loaded, dict[str, list[dict]]] | None = None) -> dict[str, Any]:
    """固定范围只读回算；实际计算时刻与输入选择时刻分开，不保存结果。"""
    if mode != "current" or type(period) is not int or period not in PERIODS:
        raise FlowError("etf_invalid_view", 422)
    if shared:
        loaded, daily_sources = shared
    else:
        loaded = repository.load(snapshot, verify=False, window=(end, period, group, mode))
        daily_sources = {}
    end = day(end) if end is not None else loaded.calculator.end
    if end > loaded.calculator.end or preceding_window(end, 1)[-1] != end:
        raise FlowError("etf_invalid_evaluation_date", 422)
    dates = preceding_window(end, period)
    calc, evidence, context_ref = loaded.calculator, loaded.evidence, loaded.manifest["context_ref"]
    pool, rule = calc.pool, calc.rule
    calculated_at = calculated_at or calc.selection_at
    if instant(calculated_at) < instant(calc.selection_at):
        raise FlowError("etf_invalid_calculation_time")
    groups = [{"id": digest(name), "name": name, "member_ids": [m.id for m in pool.members if m.group == name]}
              for name in sorted({m.group for m in pool.members})]
    if group is not None and group not in {g["id"] for g in groups}:
        raise FlowError("etf_group_not_found", 422)
    members = [m for m in pool.members if group is None or m.group_id == group]
    material_mode = "posthoc_inputs"
    evaluations = repository.evaluations(loaded, mode, group, end=end,
                                         count=max(period, 20, rule.streak_days or 2))
    # 用固定快照绑定公开结果ID；原存储对象和实际金融结果不改写。
    evaluations = {on: {**row, "calculated_at": calculated_at, "result_id": digest({"snapshot_id": snapshot, "result_id": row["result_id"]})}
                   for on, row in evaluations.items() if on <= end}
    evaluation = evaluations.get(end)
    # 最近完整金额的日期不等于此前连续无缺口。
    complete_amount_through = repository.complete_amount_through(loaded, group, end, evaluations)
    series, running = [], Decimal(0)
    with localcontext() as context:
        context.prec = 180
        for on in dates:
            row = evaluations.get(on)
            if row is None or row["amount"] is None or row["partial"]:
                running = None
            elif running is not None:
                running += Decimal(row["amount"])
            series.append({"date": on, "state": row["state"] if row else "insufficient",
                           "evaluation": row, "cumulative": number(running)})
    # 累计/连续条件必须包含每个实际交易日，不能把稀疏历史记录压成连续N条。
    complete_tail = []
    for on in preceding_window(end, max(20, rule.streak_days or 2)):
        row = evaluations.get(on)
        if row is None:
            complete_tail = []
        else:
            complete_tail.append(row)
    member_rows, source_map = [], {}
    adjustment_sources: set[str] = set()
    active_day = instant(calc.selection_at).astimezone(SHANGHAI).date().isoformat()
    admission_at = calc.selection_at
    exclusions = {x["member_id"]: x["reason"] for x in evaluation["exclusions"]} if evaluation else {}
    for member in members:
        admission = calc.admission(member.id, rule, admission_at)
        reason = exclusions.get(member.id)
        if reason is None and not member.active(active_day):
            reason = "disabled" if member.disabled_date and member.disabled_date <= active_day else "not_enabled"
        if reason is None and admission is None:
            reason = "history_insufficient"
        metrics = _metrics(calc, member.id, end)
        reason = reason or metrics["reason"]
        member_series = []
        for on in dates:
            raw = calc.inputs.get((member.id, on))
            references = sorted({f.source.object_id for f in raw.fields.values()}) if raw else []
            # 只公开实际metrics路径采用的依据；窗口早于输入的fallback点不能凭证据补造。
            adjustment = adjustment_for(calc.adjustments, member.id, on, calc.selection_at) if on in calc.positions and on <= calc.end else None
            detail = None
            if adjustment is not None:
                detail = {"kind": adjustment.kind, "start": adjustment.start, "end": adjustment.end,
                          "factor": number(adjustment.factor), "tail": number(adjustment.tail),
                          "confirmed_at": adjustment.confirmed_at, "confirmation": adjustment.confirmation,
                          "source_ids": list(adjustment.source_ids)}
                adjustment_sources.update(adjustment.source_ids)
            member_series.append({"metrics": _metrics(calc, member.id, on), "source_ids": references,
                                  "adjustment_detail": detail})
            if on == end and raw:
                for field in raw.fields.values():
                    source_map[digest(asdict(field.source))] = asdict(field.source)
        admission_public = None if admission is None else {k: v for k, v in asdict(admission).items()
                                                          if k not in {"input_refs", "adjustment_refs"}} | {"id": admission.hash}
        member_rows.append({**asdict(member), "group_id": member.group_id, "active": member.active(active_day),
            "admission": admission_public, "reason": reason, "metrics": metrics,
            "amount_5": calc.member_cumulative(member.id, end, 5) if end in calc.positions else None,
            "amount_20": calc.member_cumulative(member.id, end, 20) if end in calc.positions else None,
            "amount_60": calc.member_cumulative(member.id, end, 60) if end in calc.positions else None,
            "series": member_series, "input_basis": material_mode, "input_version": calc.input_version,
            "input_selected_at": calc.selection_at,
            **({"daily_sources": daily_sources[member.id]} if member.id in daily_sources else {}),
            "holder_reports": report_catalog(evidence.holder_reports, {s.object_id: s for s in evidence.sources}, member.id, end)})
    public = evidence.public(end)
    allowed_ids = {m.id for m in members}
    disclosures = [d for d in public["disclosures"] if d["member_id"] in allowed_ids]
    events = [e for e in public["events"] if not e["member_ids"] or allowed_ids.intersection(e["member_ids"])]
    referenced = {d["source_id"] for d in disclosures} | {e["source_id"] for e in events} | adjustment_sources
    # 机构汇总可来自独立原件；仅纳入已公开目录中实际可核对的来源，不借前十来源兜底。
    for member in member_rows:
        for report in member['holder_reports']['reports']:
            institution = report['institution']
            for basis in (institution, institution['previous']):
                if basis:
                    referenced.update(ref for ref in (basis['source_id'], basis['denominator_source_id']) if ref)
    for source in evidence.sources:
        if source.object_id in referenced:
            source_map[digest(asdict(source))] = asdict(source)
    rule_public = next(r for r in calc.config.raw["rule_versions"] if r["version"] == rule.version)
    return {"schema_version": "etf-flow-view-v3", "snapshot_id": snapshot, "formula_version": FORMULA_VERSION,
        **({"daily_end": calc.end} if shared else {}),
        "mode": mode, "end": end, "period": period, "group_id": group,
        "selection_at": calc.selection_at, "selected_member_ids": evaluation["valid_ids"] if evaluation else [],
        "pool_version": pool.version, "rule_version": rule.version, "input_version": calc.input_version,
        "calculated_at": calculated_at, "server_day": day(server_day),
        "groups": groups, "members": member_rows,
        "summary": {"evaluation": evaluation, "amount_5": cumulative(complete_tail, 5),
                    "amount_20": cumulative(complete_tail, 20), "streak": streak(complete_tail, rule, calc.selection_at)},
        "series": series,
        "disclosures": disclosures, "events": events, "sources": list(source_map.values()),
        "rule": rule_public, "pool": {"version": pool.version, "hash": pool.hash, "effective_date": pool.effective_date,
                                     "confirmed_at": pool.confirmed_at, "change": pool.change},
        "context": select_context(repository.store.get_json(context_ref), end, {m.index_id for m in members if m.index_id}),
        "data_status": {"state": evaluation["state"] if evaluation else "insufficient",
                        "input_basis": material_mode, "evidence_version": evidence.version,
                        "history_first": dates[0], "history_last": dates[-1],
                        "complete_amount_through": complete_amount_through,
                        "parameters_confirmed": rule.confirmed(calc.selection_at)
                            and all(x is not None for x in (rule.k, rule.min_in, rule.min_out, rule.direction_ratio, rule.streak_days)),
                        "required_days": rule.required_days}}
