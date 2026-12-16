"""ETF固定输入发布与按需回算；保留旧信号和档案，不再新增每日结果。"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from .calendar import preceding_window, trading_dates
from .calculation import Admission, Calculator, Evaluation, adjustment_document
from .evidence import Evidence
from .holders import calculate_report, visible_reports
from .context import empty as empty_context, validate as validate_context
from .model import (Adjustment, Configuration, FlowError, FORMULA_VERSION, Input, SHANGHAI, Source,
                    adjustment_for, canonical, day, digest, exact, instant, number, object_id)
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from pmi.market_data.storage.etf_store import Store

SNAPSHOT_FIELDS = {"format", "scope", "parent", "operation_key", "configuration_ref", "evidence_ref", "dataset_ref",
                   "admission_refs", "signal_refs", "archive_ref", "context_ref", "selection_at", "end", "pool_hash", "rule_hash", "formula_version"}
SIGNAL_FIELDS = {"format", "date", "recorded_at", "configuration_ref", "evidence_ref", "dataset_ref", "admission_refs", "context_ref", "evaluations"}


@dataclass(frozen=True)
class Loaded:
    id: str
    manifest: dict[str, Any]
    config: Configuration
    evidence: Evidence
    inputs: tuple[Input, ...]
    admissions: tuple[Admission, ...]
    calculator: Calculator


def group_ids(config: Configuration, at: str) -> list[str | None]:
    pool, _ = config.selected(at)
    return [None, *sorted({m.group_id for m in pool.members})]


class Repository:
    """只在显式发布用例追加必要依据；普通读取不写结果或原信号。"""

    def __init__(self, store: Store, *, verify_reads: bool = True):
        self.store = store
        self.verify_reads = verify_reads

    def _dataset(self, reference: str) -> tuple[Input, ...]:
        value = self._dataset_identity(reference)
        refs = value['input_refs']
        values = self.store.get_many(refs)
        return tuple(Input.parse(values[ref]) for ref in refs)

    def _dataset_identity(self, reference: str) -> dict[str, Any]:
        value = exact(self.store.get_json(reference), {"format", "input_refs", "input_version"})
        if value["format"] != "etf-flow-dataset-v1" or not isinstance(value["input_refs"], list):
            raise FlowError("etf_invalid_dataset")
        refs = value["input_refs"]
        if len(set(refs)) != len(refs) or digest(sorted(refs)) != value["input_version"]:
            raise FlowError("etf_invalid_dataset")
        for ref in refs:
            object_id(ref)
        return value

    def window_calculator(self, config: Configuration, evidence: Evidence, admission_refs: list[str],
                          dataset: str, *, selection_at: str, end: str, view_end: str, period: int,
                          group: str | None, original: bool = False, read_inputs: bool = True) -> Calculator:
        """调用者先验证所属发布；准备凭据读SQL，窗口计算不再重放准备原件。"""
        identity = self._dataset_identity(dataset)
        admissions = tuple(Admission.parse(self.store.get_json(ref)) for ref in admission_refs)
        metadata = Calculator(config, (), evidence.adjustments, admissions, selection_at=selection_at, end=end)
        pool, _ = metadata._original_configuration(view_end) if original else (metadata.pool, metadata.rule)
        members = {m.id for m in pool.members if group is None or m.group_id == group} if read_inputs else set()
        # 先查完整目录边界，不读取数值；有限历史开头保留真实基准不足。
        _, bounds = self.store.input_window(identity['input_refs'], view_end, view_end, set())
        calendar = trading_dates(bounds[0] if bounds else end, max(bounds[1] if bounds else end, end))
        dates = [on for on in calendar if on <= view_end]
        count = max(period, 60, metadata.rule.streak_days or 2)
        first = max(0, len(dates) - count)
        evaluation_start = dates[first] if dates else view_end
        start = dates[max(0, first - metadata.rule.window - 1)] if dates else view_end
        refs, bounds = self.store.input_window(identity['input_refs'], start, view_end, members)
        values = self.store.get_many(refs)
        inputs = tuple(Input.parse(values[ref]) for ref in refs)
        return Calculator.from_window(config, inputs, evidence.adjustments, admissions,
            selection_at=selection_at, end=end, input_version=identity['input_version'], bounds=bounds,
            evaluation_window=None if original else (evaluation_start, view_end, group))

    def _admission(self, reference: str) -> Admission:
        """回读原准备窗的实际输入和调整，防止损坏布尔标记冒充321日齐备。"""
        proof = Admission.parse(self.store.get_json(reference))
        values = self.store.get_many(list(proof.input_refs))
        rows = tuple(Input.parse(values[ref]) for ref in proof.input_refs)
        dates = preceding_window(proof.end, proof.required_days)
        if (tuple(x.date for x in rows) != dates or dates[0] != proof.start
                or any(x.member_id != proof.member_id or x.value("shares") is None or x.value("nav") is None for x in rows)
                or digest(sorted(proof.input_refs)) != proof.input_version
                or any(instant(f.source.retrieved_at) > instant(proof.checked_at) for x in rows for f in x.fields.values())):
            raise FlowError("etf_invalid_admission")
        adjustments = tuple(Adjustment.parse(self.store.get_json(ref)) for ref in proof.adjustment_refs)
        if any(adjustment_for(adjustments, proof.member_id, on, proof.checked_at) is None for on in dates[1:]):
            raise FlowError("etf_invalid_admission")
        for source in {f.source.object_id for row in rows for f in row.fields.values()} | {s for a in adjustments for s in a.source_ids}:
            self.store.get(source)
        return proof

    def load(self, identifier: str, *, verify: bool | None = None,
             window: tuple[str | None, int, str | None, str] | None = None, metadata_only: bool = False) -> Loaded:
        """装配固定SQL版本；发布/维护verify重放来源，普通读取依赖已验证凭据。"""
        verify = self.verify_reads if verify is None else verify
        if (window is not None or metadata_only) and verify:
            raise FlowError('etf_incomplete_calculation_inputs')
        if not verify:
            self.store.require_published(identifier)
        manifest = exact(self.store.get_json(object_id(identifier)), SNAPSHOT_FIELDS)
        if (manifest["format"] not in {"etf-flow-snapshot-v1", "etf-flow-snapshot-v2"} or manifest["scope"] != self.store.scope
                or manifest["formula_version"] != FORMULA_VERSION
                or not isinstance(manifest["admission_refs"], list) or not isinstance(manifest["signal_refs"], list)):
            raise FlowError("etf_invalid_snapshot")
        if manifest['format'] == 'etf-flow-snapshot-v2':
            if manifest['archive_ref'] is not None:
                raise FlowError('etf_invalid_snapshot')
        else:
            object_id(manifest['archive_ref'])
        for ref in manifest['admission_refs'] + manifest['signal_refs']:
            object_id(ref)
        if manifest["parent"] is not None:
            object_id(manifest["parent"])
        object_id(manifest["operation_key"])
        config = Configuration.parse(self.store.get_json(manifest["configuration_ref"]))
        members = {m.id for p in config.pools for m in p.members}
        evidence = Evidence.parse(self.store.get_json(manifest["evidence_ref"]), members)
        if instant(evidence.confirmed_at) > instant(manifest["selection_at"]):
            raise FlowError("etf_future_evidence")
        if window is None:
            inputs = () if metadata_only else self._dataset(manifest["dataset_ref"])
            admissions = tuple(self._admission(ref) if verify else Admission.parse(self.store.get_json(ref))
                               for ref in manifest["admission_refs"])
            calc = Calculator(config, inputs, evidence.adjustments, admissions, selection_at=manifest["selection_at"], end=manifest["end"])
        else:
            requested_end, period, group, mode = window
            view_end = day(requested_end) if requested_end is not None else manifest['end']
            if view_end > manifest['end'] or preceding_window(view_end, 1)[-1] != view_end:
                raise FlowError('etf_invalid_evaluation_date', 422)
            recorded = mode == 'original' and any(self._signal(ref)['date'] == view_end for ref in manifest['signal_refs'])
            calc = self.window_calculator(config, evidence, manifest['admission_refs'], manifest['dataset_ref'],
                selection_at=manifest['selection_at'], end=manifest['end'], view_end=view_end,
                period=period, group=group, read_inputs=not recorded)
            inputs, admissions = tuple(calc.inputs.values()), calc.admissions
        if calc.pool.hash != manifest["pool_hash"] or calc.rule.hash != manifest["rule_hash"]:
            raise FlowError("etf_snapshot_config_mismatch")
        source_ids = {s.object_id for s in evidence.sources} | {f.source.object_id for x in inputs for f in x.fields.values()}
        if verify:
            for ref in source_ids:
                self.store.get(ref)
        validate_context(self.store.get_json(manifest["context_ref"]))
        return Loaded(identifier, manifest, config, evidence, inputs, admissions, calc)

    def _signal(self, reference: str) -> dict[str, Any]:
        record = exact(self.store.get_json(reference), SIGNAL_FIELDS)
        if record["format"] != "etf-flow-signal-v1" or not isinstance(record["evaluations"], list):
            raise FlowError("etf_invalid_signal")
        day(record["date"])
        instant(record["recorded_at"])
        for evaluation in record["evaluations"]:
            if (evaluation.get("date") != record["date"] or evaluation.get("mode") != "original"
                    or evaluation.get("calculated_at") != record["recorded_at"]):
                raise FlowError("etf_invalid_signal")
        return record

    def publish(self, config: Configuration, evidence: Evidence, inputs: tuple[Input, ...], *,
                end: str, selection_at: str, operation_key: str, expected: str | None,
                allow_daily_signal: bool = False, context: dict[str, Any] | None = None) -> str:
        """原子发布输入/配置及准入依据；兼容旧调用参数但不再新增每日结果。

        allow_daily_signal仅保留调用兼容性，不授予生成原信号的能力。
        历史信号引用原样继承，已有v1档案通过旧快照仍可解析。
        """
        self.store._require_writer()
        if self.store.current_id() != expected:
            raise FlowError("etf_snapshot_changed")
        old = self.load(expected) if expected else None
        if old is not None and not config.extends(old.config):
            raise FlowError("etf_config_history_changed")
        if old is not None and (end < old.manifest["end"] or instant(selection_at) < instant(old.manifest["selection_at"])):
            raise FlowError("etf_time_regressed")
        pool, rule = config.selected(selection_at)
        if instant(evidence.confirmed_at) > instant(selection_at):
            raise FlowError("etf_future_evidence")
        if old is not None:
            incoming = {(x.member_id, x.date) for x in inputs}
            if not {(x.member_id, x.date) for x in old.inputs} <= incoming:
                raise FlowError("etf_input_history_removed")
            if evidence.version == old.evidence.version and evidence.hash != old.evidence.hash:
                raise FlowError("etf_evidence_history_changed")
            reports = {report['id']: report for report in evidence.raw.get('holder_reports', [])}
            if any(reports.get(report['id']) != report for report in old.evidence.raw.get('holder_reports', [])):
                raise FlowError('etf_holder_report_history_changed')
        calc = Calculator(config, inputs, evidence.adjustments, old.admissions if old else (), selection_at=selection_at, end=end)
        source_ids = {s.object_id for s in evidence.sources} | {f.source.object_id for x in inputs for f in x.fields.values()}
        for ref in source_ids:
            self.store.get(ref)
        input_refs = [self.store.put_json(x.raw) for x in inputs]
        configuration_ref = self.store.put_json(config.raw)
        evidence_ref = self.store.put_json(evidence.raw)
        dataset_ref = self.store.put_json({"format": "etf-flow-dataset-v1", "input_refs": input_refs, "input_version": calc.input_version})
        for adjustment in evidence.adjustments:
            self.store.put_json(adjustment_document(adjustment))
        admissions = calc.qualify()
        admission_refs = [self.store.put_json(asdict(a)) for a in admissions]
        context_ref = self.store.put_json(validate_context(context if context is not None else empty_context()))
        signal_refs = list(old.manifest["signal_refs"]) if old else []
        manifest = {"format": "etf-flow-snapshot-v2", "scope": self.store.scope, "parent": expected,
                    "operation_key": object_id(operation_key), "configuration_ref": configuration_ref, "evidence_ref": evidence_ref,
                    "dataset_ref": dataset_ref, "admission_refs": admission_refs, "signal_refs": signal_refs,
                    "archive_ref": None, "context_ref": context_ref, "selection_at": selection_at, "end": end,
                    "pool_hash": pool.hash, "rule_hash": rule.hash, "formula_version": FORMULA_VERSION}
        snapshot = self.store.put_json(manifest)
        self.load(snapshot, verify=True)
        self.store.publish(snapshot, expected)
        return snapshot

    def configuration_pending(self, loaded: Loaded, config: Configuration, now: str) -> bool:
        """到期未发布只标明待发布；不改变固定快照的名单或重算身份。"""
        pool, rule = config.selected(now)
        frozen_day = instant(loaded.manifest["selection_at"]).astimezone(SHANGHAI).date().isoformat()
        live_day = instant(now).astimezone(SHANGHAI).date().isoformat()
        frozen_members = sorted(m.id for m in loaded.calculator.pool.members if m.active(frozen_day))
        live_members = sorted(m.id for m in pool.members if m.active(live_day))
        return (config.hash != loaded.config.hash or pool.hash != loaded.manifest["pool_hash"]
                or rule.hash != loaded.manifest["rule_hash"] or frozen_members != live_members)

    def archived_evaluations(self, loaded: Loaded, mode: str, group: str | None) -> dict[str, Evaluation]:
        """只用于历史引用和维护核验；v2没有新回算档案，不能伪造旧记录。"""
        if mode == "current":
            if loaded.manifest['format'] == 'etf-flow-snapshot-v2':
                return {}
            archive = exact(self.store.get_json(loaded.manifest["archive_ref"]),
                            {"format", "selection_at", "pool_hash", "rule_hash", "input_version", "evaluations"})
            if (archive["format"] != "etf-flow-recalculation-v1" or archive["selection_at"] != loaded.manifest["selection_at"]
                    or archive["pool_hash"] != loaded.manifest["pool_hash"] or archive["rule_hash"] != loaded.manifest["rule_hash"]
                    or archive["input_version"] != loaded.calculator.input_version):
                raise FlowError("etf_invalid_recalculation")
            values = archive["evaluations"]
        elif mode == "original":
            values = [value for ref in loaded.manifest["signal_refs"] for value in self._signal(ref)["evaluations"]]
        else:
            raise FlowError("etf_invalid_mode", 422)
        rows = [v for v in values if v["group_id"] == group]
        if len({r["date"] for r in rows}) != len(rows):
            raise FlowError("etf_duplicate_signal")
        return {row["date"]: row for row in rows}

    def evaluations(self, loaded: Loaded, mode: str, group: str | None, *,
                    end: str | None = None, count: int = 260) -> dict[str, Evaluation]:
        """按固定输入计算当前口径；旧original仅供内部固定引用读取。"""
        if mode == 'original':
            return self.archived_evaluations(loaded, mode, group)
        if mode != 'current':
            raise FlowError('etf_invalid_mode', 422)
        calc = loaded.calculator
        end = day(end) if end is not None else calc.end
        if type(count) is not int or count < 1 or end > calc.end:
            raise FlowError('etf_invalid_view', 422)
        dates = [on for on in calc.calendar if on <= end][-count:]
        return {on: calc.evaluate(on, group) for on in dates}

    def complete_amount_through(self, loaded: Loaded, group: str | None, end: str,
                                evaluations: dict[str, Evaluation]) -> str | None:
        """找所选日前最近完整日；必要时向前按60日块查，不永久保存结果。

        查找范围受固定输入日历约束，缺口不压缩；没有完整日返回None。
        每块均加载规则前置日及差分起点，不因上一屏缺失而直接报无数据。
        """
        complete = [on for on, row in evaluations.items() if on <= end and row['amount'] is not None and not row['partial']]
        if complete:
            return max(complete)
        boundary = min(evaluations, default=end)
        dates = [on for on in loaded.calculator.calendar if on < boundary and on <= end]
        while dates:
            block = dates[-60:]
            calc = loaded.calculator if loaded.calculator.shared else self.window_calculator(loaded.config, loaded.evidence, loaded.manifest['admission_refs'],
                loaded.manifest['dataset_ref'], selection_at=loaded.manifest['selection_at'],
                end=loaded.manifest['end'], view_end=block[-1], period=len(block), group=group)
            for on in reversed(block):
                row = calc.evaluate(on, group)
                if row['amount'] is not None and not row['partial']:
                    return on
            dates = dates[:-60]
        return None

    def sources(self, loaded: Loaded) -> dict[str, list[Source]]:
        """仅导出此快照及其原信号实际引用的来源，不开放任意对象读取。"""
        source_map: dict[str, list[Source]] = {}

        def add(source: Source) -> None:
            existing = source_map.setdefault(source.object_id, [])
            if source not in existing:
                existing.append(source)

        datasets = [loaded.inputs]
        evidence = [loaded.evidence]
        for ref in loaded.manifest["signal_refs"]:
            record = self._signal(ref)
            datasets.append(self._dataset(record["dataset_ref"]))
            config = Configuration.parse(self.store.get_json(record["configuration_ref"]))
            evidence.append(Evidence.parse(self.store.get_json(record["evidence_ref"]), {m.id for p in config.pools for m in p.members}))
        for rows in datasets:
            for row in rows:
                for field in row.fields.values():
                    add(field.source)
        for bundle in evidence:
            for source in bundle.sources:
                add(source)
        return source_map

    def evidence(self, snapshot: str, source_id: str) -> dict[str, Any]:
        loaded = self.load(snapshot)
        sources = self.sources(loaded).get(object_id(source_id))
        if sources is None:
            raise FlowError("etf_evidence_not_found", 404)
        raw = self.store.get(source_id)
        return {"snapshot_id": snapshot, "object_id": source_id, "bytes": len(raw),
                "references": [asdict(s) for s in sources]}

    def holder_report(self, snapshot: str, member: str, report_id: str, on: str, *, daily_end: str | None = None) -> dict[str, Any]:
        """只读固定发布的可见报告；不读取日度数值、原件或替换请求的报告。"""
        self.store.require_published(object_id(snapshot))
        manifest = exact(self.store.get_json(snapshot), SNAPSHOT_FIELDS)
        if manifest['format'] not in {'etf-flow-snapshot-v1', 'etf-flow-snapshot-v2'} or day(on) > (daily_end or manifest['end']):
            raise FlowError('etf_invalid_evaluation_date', 422)
        if preceding_window(on, 1)[-1] != on:
            raise FlowError('etf_invalid_evaluation_date', 422)
        config = Configuration.parse(self.store.get_json(manifest['configuration_ref']))
        pool, _ = config.selected(manifest['selection_at'])
        if member not in {item.id for item in pool.members}:
            raise FlowError('etf_member_not_found', 404)
        evidence = Evidence.parse(self.store.get_json(manifest['evidence_ref']), {m.id for p in config.pools for m in p.members})
        report = next((item for item in visible_reports(evidence.holder_reports, member, on) if item.id == report_id), None)
        if report is None:
            raise FlowError('etf_holder_report_not_found', 404)
        return {'schema_version': 'etf-holder-report-v1', 'snapshot_id': snapshot, 'member_id': member,
            'observation_date': on, 'evidence_version': evidence.version, 'confirmed_at': evidence.confirmed_at,
            'confirmation': evidence.confirmation, 'report': calculate_report(report, evidence.holder_reports,
                {source.object_id: source for source in evidence.sources}, on)}
