"""固定报告的持有人占比与比较；主体分类必须来自确认资料，不能猜姓名。"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from decimal import Decimal, localcontext
from typing import Any

from .institutions import InstitutionHolding, calculate_institution
from .model import FlowError, SHANGHAI, Source, day, decimal, exact, identifier, instant, number, object_id, text


@dataclass(frozen=True)
class ReportHolder:
    subject_id: str
    name: str
    shares: Decimal
    identity_confirmed: bool
    identity_basis: str | None
    identity_source_id: str | None
    classification: str
    classification_basis: str | None
    classification_source_id: str | None

    @classmethod
    def parse(cls, raw: Any) -> ReportHolder:
        """保留披露原名；稳定身份及归类分别需要可定位依据。"""
        v = exact(raw, set(cls.__dataclass_fields__))
        classification = v['classification']
        if classification not in {'included', 'excluded', 'unknown'}:
            raise FlowError('etf_invalid_holder_classification', 422)
        basis, source = v['classification_basis'], v['classification_source_id']
        if (classification == 'unknown') != (basis is None and source is None):
            raise FlowError('etf_invalid_holder_classification', 422)
        if classification != 'unknown' and (basis is None or source is None):
            raise FlowError('etf_invalid_holder_classification', 422)
        identity_basis, identity_source = v['identity_basis'], v['identity_source_id']
        if type(v['identity_confirmed']) is not bool or (v['identity_confirmed'] != (identity_basis is not None and identity_source is not None)):
            raise FlowError('etf_invalid_holder_identity', 422)
        if not v['identity_confirmed'] and (identity_basis is not None or identity_source is not None):
            raise FlowError('etf_invalid_holder_identity', 422)
        return cls(identifier(v['subject_id']), text(v['name']), decimal(v['shares'], minimum=Decimal(0)),
            v['identity_confirmed'], text(identity_basis, 1000) if identity_basis is not None else None,
            object_id(identity_source) if identity_source is not None else None, classification,
            text(basis, 1000) if basis is not None else None, object_id(source) if source is not None else None)


@dataclass(frozen=True)
class HolderReport:
    id: str
    member_id: str
    label: str
    report_date: str
    published_date: str | None
    version: str
    total_shares: Decimal | None
    denominator_basis: str | None
    completeness: str
    previous_report_id: str | None
    comparable: bool
    comparability_basis: str | None
    supersedes: str | None
    source_id: str
    locator: str
    rows: tuple[ReportHolder, ...]
    institution: InstitutionHolding | None = None

    @classmethod
    def parse(cls, raw: Any, *, institutions: bool = False) -> HolderReport:
        """报告完整性不由旧holders字段或日度份额反推；矛盾输入拒绝。"""
        fields = set(cls.__dataclass_fields__) - {'institution'}
        if institutions and isinstance(raw, dict) and 'institution' in raw:
            fields.add('institution')
        v = exact(raw, fields)
        institution = InstitutionHolding.parse(v['institution']) if v.get('institution') is not None else None
        report = day(v['report_date'])
        published = day(v['published_date']) if v['published_date'] is not None else None
        if published is not None and published < report:
            raise FlowError('etf_invalid_holder_report_time', 422)
        if not isinstance(v['rows'], list) or v['completeness'] not in {'complete', 'partial', 'unverified'}:
            raise FlowError('etf_invalid_holder_report', 422)
        rows = tuple(ReportHolder.parse(row) for row in v['rows'])
        if len(rows) > 10 or (v['completeness'] == 'complete' and len(rows) != 10):
            raise FlowError('etf_invalid_top_ten_completeness', 422)
        if len({row.subject_id for row in rows}) != len(rows):
            raise FlowError('etf_duplicate_holder_subject', 422)
        # 同名多主体须有不同的明确身份定位，不能复制同一依据冒充已区分。
        identities = {(row.name, row.identity_source_id, row.identity_basis) for row in rows}
        if len(identities) != len(rows):
            raise FlowError('etf_ambiguous_holder_identity', 422)
        total = decimal(v['total_shares'], minimum=Decimal(0)) if v['total_shares'] is not None else None
        if institution is not None and institution.shares is not None and total is not None and institution.shares > total:
            raise FlowError('etf_institution_shares_exceed_total', 422)
        basis = text(v['denominator_basis'], 1000) if v['denominator_basis'] is not None else None
        if (total is None) != (basis is None):
            raise FlowError('etf_invalid_report_denominator', 422)
        with localcontext() as context:
            context.prec = 180
            if total is not None and sum((row.shares for row in rows), Decimal(0)) > total:
                raise FlowError('etf_holder_shares_exceed_total', 422)
        if type(v['comparable']) is not bool or (v['comparable'] and v['comparability_basis'] is None):
            raise FlowError('etf_invalid_report_comparability', 422)
        return cls(identifier(v['id']), identifier(v['member_id']), text(v['label']), report, published,
            identifier(v['version']), total, basis, v['completeness'],
            identifier(v['previous_report_id']) if v['previous_report_id'] is not None else None,
            v['comparable'], text(v['comparability_basis'], 1000) if v['comparability_basis'] is not None else None,
            identifier(v['supersedes']) if v['supersedes'] is not None else None,
            object_id(v['source_id']), text(v['locator'], 1000), rows, institution)


def validate_reports(reports: tuple[HolderReport, ...], members: set[str], sources: dict[str, Source]) -> None:
    """核对冻结包内的来源、身份和同一期修订链；不补全缺失上期。"""
    by_id = {report.id: report for report in reports}
    if len(by_id) != len(reports):
        raise FlowError('etf_duplicate_holder_report', 422)
    successors: set[str] = set()
    roots: set[tuple[str, str]] = set()
    versions: set[tuple[str, str, str]] = set()
    for report in reports:
        version = report.member_id, report.report_date, report.version
        if version in versions:
            raise FlowError('etf_duplicate_holder_report_version', 422)
        versions.add(version)
        refs = {report.source_id}
        if report.institution is not None:
            refs.add(report.institution.source_id)
        for row in report.rows:
            if row.identity_source_id is not None:
                refs.add(row.identity_source_id)
            if row.classification_source_id is not None:
                refs.add(row.classification_source_id)
        if report.member_id not in members or not refs <= sources.keys():
            raise FlowError('etf_invalid_holder_report_reference', 422)
        source_day = instant(sources[report.source_id].retrieved_at).astimezone(SHANGHAI).date().isoformat()
        published = sources[report.source_id].published_at
        public_day = instant(published).astimezone(SHANGHAI).date().isoformat() if published is not None else None
        if report.published_date is not None and (report.published_date > source_day
                or public_day is not None and report.published_date < public_day):
            raise FlowError('etf_invalid_holder_report_time', 422)
        if report.previous_report_id is not None:
            previous = by_id.get(report.previous_report_id)
            if previous is not None and (previous.member_id != report.member_id or previous.report_date >= report.report_date):
                raise FlowError('etf_invalid_previous_report', 422)
        if report.supersedes is None:
            key = report.member_id, report.report_date
            if key in roots:
                raise FlowError('etf_forked_holder_report', 422)
            roots.add(key)
            continue
        old = by_id.get(report.supersedes)
        if (old is None or old.member_id != report.member_id or old.report_date != report.report_date
                or old.version == report.version or old.id == report.id or old.id in successors
                or old.published_date is None or report.published_date is None
                or old.published_date > report.published_date):
            raise FlowError('etf_invalid_holder_report_revision', 422)
        successors.add(old.id)
    for report in reports:
        visited = set()
        cursor = report
        while cursor.supersedes is not None:
            if cursor.id in visited:
                raise FlowError('etf_cyclic_holder_report', 422)
            visited.add(cursor.id)
            cursor = by_id[cursor.supersedes]


def visible_reports(reports: tuple[HolderReport, ...], member: str, on: str) -> list[HolderReport]:
    """只取观察日已公开的每一期最后修订，未知公开日不成为可选项。"""
    day(on)
    visible = [report for report in reports if report.member_id == member
               and report.published_date is not None and report.published_date <= on]
    replaced = {report.supersedes for report in visible}
    return sorted((report for report in visible if report.id not in replaced), key=lambda r: r.report_date, reverse=True)


def _source_known(source: Source, report: HolderReport, on: str) -> bool:
    published = (instant(source.published_at).astimezone(SHANGHAI).date().isoformat()
                 if source.published_at is not None else report.published_date if source.object_id == report.source_id else None)
    return published is not None and published <= on


def _comparison_reason(report: HolderReport, previous: HolderReport | None, on: str,
                       sources: dict[str, Source]) -> str | None:
    if report.previous_report_id is None or previous is None:
        return 'previous_report_missing'
    if previous.published_date is None or previous.published_date > on:
        return 'previous_report_not_public'
    if report.completeness != 'complete' or previous.completeness != 'complete':
        return 'report_incomplete'
    if not report.total_shares or not previous.total_shares:
        return 'denominator_invalid'
    if not report.comparable or not previous.comparable:
        return 'comparability_unconfirmed'
    return None


def _identity_known(row: ReportHolder, report: HolderReport, on: str, sources: dict[str, Source]) -> bool:
    return row.identity_confirmed and _source_known(sources[row.identity_source_id], report, on)


def _change(current: Decimal, previous: Decimal | None, reason: str | None) -> dict[str, str | None]:
    if reason is not None:
        return {'state': 'unavailable', 'value': None, 'reason': reason}
    if previous is None:
        return {'state': 'new', 'value': None, 'reason': None}
    if previous == 0:
        return {'state': 'unavailable', 'value': None, 'reason': 'zero_comparison_base'}
    value = current / previous - 1
    return {'state': 'unchanged' if current == previous else 'increase' if current > previous else 'decrease',
            'value': number(value), 'reason': None}


def calculate_report(report: HolderReport, reports: tuple[HolderReport, ...], sources: dict[str, Source],
                     on: str) -> dict[str, Any]:
    """圆环和明细共用原值计算；比例是小数比值，缺失绝不补零。

    输入已经由Evidence验证；此函数不读文件。上一比较版本严格按ID，
    即使另有更正也不自动替换；可比性及主体身份来自确认资料。
    """
    if report.published_date is None or report.published_date > day(on):
        raise FlowError('etf_holder_report_not_public', 404)
    previous = next((item for item in reports if item.id == report.previous_report_id), None)
    reason = _comparison_reason(report, previous, on, sources)
    prior = {row.subject_id: row for row in previous.rows} if previous is not None else {}
    denominator = report.total_shares if report.total_shares is not None and report.total_shares > 0 else None
    with localcontext() as context:
        context.prec = 180
        rows = []
        classification_known = True
        national = Decimal(0)
        for row in report.rows:
            identity_known = _identity_known(row, report, on, sources)
            # 本期明确排除不依赖跨期身份；计入主体仍须确认身份，环比另行判断。
            known = (row.classification != 'unknown'
                     and (row.classification == 'excluded' or identity_known)
                     and _source_known(sources[row.classification_source_id], report, on))
            classification_known = classification_known and known
            if known and row.classification == 'included':
                national += row.shares
            old_row = prior.get(row.subject_id)
            row_reason = reason
            if row_reason is None and (not identity_known or old_row is not None and not _identity_known(old_row, previous, on, sources)):
                row_reason = 'identity_unconfirmed'
            if row_reason is None and old_row is None and any(not _identity_known(item, previous, on, sources) for item in prior.values()):
                row_reason = 'previous_identity_unconfirmed'
            rows.append({**asdict(row), 'shares': number(row.shares), 'ratio': number(row.shares / denominator) if denominator else None,
                'identity_confirmed': identity_known,
                'identity_basis': row.identity_basis if identity_known else None,
                'identity_source_id': row.identity_source_id if identity_known else None,
                'classification': row.classification if known else 'unknown',
                'classification_basis': row.classification_basis if known else None,
                'classification_source_id': row.classification_source_id if known else None,
                'change': _change(row.shares, old_row.shares if old_row is not None else None, row_reason)})
        total = sum((row.shares for row in report.rows), Decimal(0)) if report.completeness == 'complete' else None
        old_total = sum((row.shares for row in previous.rows), Decimal(0)) if previous is not None and previous.completeness == 'complete' else None
        national_reason = ('report_incomplete' if report.completeness != 'complete' else
                           'denominator_invalid' if denominator is None else
                           'classification_unconfirmed' if not classification_known else None)
        refs = {report.source_id, *(row['identity_source_id'] for row in rows if row['identity_source_id'] is not None)}
        refs.update(row['classification_source_id'] for row in rows if row['classification_source_id'] is not None)
        if previous is not None and previous.published_date is not None and previous.published_date <= on:
            refs.add(previous.source_id)
            refs.update(row.identity_source_id for row in previous.rows if _identity_known(row, previous, on, sources))
        public_previous = previous if previous is not None and previous.published_date is not None and previous.published_date <= on else None
        return {'id': report.id, 'member_id': report.member_id, 'label': report.label, 'report_date': report.report_date,
            'published_date': report.published_date, 'version': report.version, 'source_id': report.source_id,
            'locator': report.locator, 'retrieved_at': sources[report.source_id].retrieved_at,
            'total_shares': number(report.total_shares), 'denominator_basis': report.denominator_basis,
            'completeness': report.completeness, 'national_ratio': number(national / denominator) if national_reason is None else None,
            'national_reason': national_reason, 'rows': rows, 'top_ten_shares': number(total),
            'top_ten_ratio': number(total / denominator) if total is not None and denominator else None,
            'change': _change(total or Decimal(0), old_total, reason), 'comparison_reason': reason,
            'previous_report_id': public_previous.id if public_previous else None,
            'previous_report_date': public_previous.report_date if public_previous else None,
            'comparability_basis': report.comparability_basis,
            'comparison_note': '两期前十名名单可能变化；环比不等同相同主体净买卖，新进仅指新入前十名。',
            'classification_note': '按本次确认资料归类，仅统计该报告前十名中已确认主体；非全部持仓或日度买卖。',
            'sources': [asdict(sources[ref]) for ref in sorted(refs)]}


def report_catalog(reports: tuple[HolderReport, ...], sources: dict[str, Source], member: str, on: str) -> dict[str, Any]:
    """首页仅带可选期和圆环摘要，明细通过固定报告GET按需获取。"""
    items = []
    for report in visible_reports(reports, member, on):
        result = calculate_report(report, reports, sources, on)
        items.append({**{key: result[key] for key in ('id', 'label', 'report_date', 'published_date', 'version',
            'national_ratio', 'national_reason', 'completeness')},
            'institution': calculate_institution(report, reports, sources, on)})
    return {'reports': items, 'default_report_id': items[0]['id'] if items else None,
            'reason': None if items else 'no_public_report'}
