"""报告披露的全部机构汇总；独立于具名前十、主体归类及其完整性。"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, localcontext
from typing import TYPE_CHECKING, Any

from .model import FlowError, SHANGHAI, Source, decimal, exact, instant, number, object_id, text

if TYPE_CHECKING:
    from .holders import HolderReport


def combine_institution_shares(reported: str | None, feeder: str | None,
                               relationship: str) -> str | None:
    """按已核实的包含关系归并目标ETF份额，不穿透联接基金持有人。

    Args:
        reported: 报告机构栏原始份额，缺失不能当零。
        feeder: 报告单列联接持有的目标ETF份额；已包含时不重复加。
        relationship: separately_excluded、already_included、no_separate_feeder
            或unknown，必须由报告表格及脚注核实，不能按比例差额推断。
    Returns:
        归并份额的十进制字符串；关系或必要原值未知时返回None。
    """
    if relationship not in {'separately_excluded', 'already_included', 'no_separate_feeder', 'unknown'}:
        raise FlowError('etf_invalid_feeder_relationship', 422)
    institution = decimal(reported, minimum=Decimal(0)) if reported is not None else None
    separate = decimal(feeder, minimum=Decimal(0)) if feeder is not None else None
    if relationship == 'no_separate_feeder' and feeder is not None:
        raise FlowError('etf_invalid_feeder_relationship', 422)
    if institution is None or relationship == 'unknown':
        return None
    if relationship == 'already_included' and separate is not None and separate > institution:
        raise FlowError('etf_invalid_feeder_relationship', 422)
    if relationship == 'separately_excluded':
        if separate is None:
            return None
        with localcontext() as context:
            context.prec = 100
            return number(institution + separate)
    return number(institution)


@dataclass(frozen=True)
class InstitutionHolding:
    """同报告期、同份额类别的机构汇总原值与独立可比依据。"""
    shares: Decimal | None
    status: str
    source_id: str
    locator: str
    comparable: bool
    comparability_basis: str | None

    @classmethod
    def parse(cls, raw: Any) -> InstitutionHolding:
        """校验披露状态；未披露/未核实时不接受可用于计算的份额。"""
        v = exact(raw, set(cls.__dataclass_fields__))
        if v['status'] not in {'disclosed', 'not_disclosed', 'unverified'}:
            raise FlowError('etf_invalid_institution_holding', 422)
        if (v['status'] == 'disclosed') != (v['shares'] is not None):
            raise FlowError('etf_invalid_institution_holding', 422)
        if type(v['comparable']) is not bool or (v['comparable'] and v['comparability_basis'] is None):
            raise FlowError('etf_invalid_institution_comparability', 422)
        return cls(decimal(v['shares'], minimum=Decimal(0)) if v['shares'] is not None else None,
                   v['status'], object_id(v['source_id']), text(v['locator'], 1000), v['comparable'],
                   text(v['comparability_basis'], 1000) if v['comparability_basis'] is not None else None)


def calculate_institution(report: HolderReport, reports: tuple[HolderReport, ...],
                          sources: dict[str, Source], on: str) -> dict[str, Any]:
    """用原始Decimal分别计算占比、百分点和份额变化；不可见来源不输出原值。

    Args:
        report: 已经按观察日筛选的当前报告。
        reports: 当前固定证据版本中的报告，比较严格按关联ID。
        sources: 已校验的来源目录。
        on: 观察日，不允许使用未来披露或更正。
    Returns:
        主表机构摘要，比例/变化率为小数比值，points为百分点；各值独立缺失。
    """
    previous = next((item for item in reports if item.id == report.previous_report_id), None)
    public_previous = previous if previous and previous.published_date and previous.published_date <= on else None

    def holding_reason(item: HolderReport | None) -> str | None:
        if item is None or item.institution is None:
            return 'institution_not_disclosed'
        if item.published_date is None or item.published_date > on:
            return 'institution_not_public'
        holding = item.institution
        source = sources[holding.source_id]
        published = (instant(source.published_at).astimezone(SHANGHAI).date().isoformat()
                     if source.published_at else item.published_date if holding.source_id == item.source_id else None)
        if published is None or published > on:
            return 'institution_not_public'
        return {'disclosed': None, 'not_disclosed': 'institution_not_disclosed',
                'unverified': 'institution_unverified'}[holding.status]

    def basis(item: HolderReport) -> dict[str, Any]:
        """实际参与比较的固定修订原值，不从可选目录找同一期替代版本。"""
        why = holding_reason(item)
        public = item.published_date is not None and item.published_date <= on
        return {'shares': number(item.institution.shares) if why is None else None,
                'source_id': item.institution.source_id if item.institution and why != 'institution_not_public' else None,
                'locator': item.institution.locator if item.institution and why != 'institution_not_public' else None,
                'total_shares': number(item.total_shares) if public else None,
                'denominator_basis': item.denominator_basis if public else None,
                'denominator_source_id': item.source_id if public else None,
                'denominator_locator': item.locator if public else None}

    def ratio_reason(item: HolderReport, reason: str | None) -> str | None:
        return reason or ('denominator_invalid' if not item.total_shares else None)

    reason = holding_reason(report)
    current = report.institution.shares if reason is None else None
    ratio_error = ratio_reason(report, reason)
    comparison_error = ('previous_report_missing' if previous is None else
                        'previous_report_not_public' if public_previous is None else None)
    comparison_error = comparison_error or reason or holding_reason(public_previous)
    if comparison_error is None and (not report.institution.comparable or not public_previous.institution.comparable):
        comparison_error = 'comparability_unconfirmed'
    points_error = comparison_error or ratio_error
    if points_error is None:
        points_error = ratio_reason(public_previous, None)
    change_error = comparison_error
    if change_error is None and public_previous.institution.shares == 0:
        change_error = 'zero_comparison_base'
    with localcontext() as context:
        context.prec = 180
        ratio = current / report.total_shares if ratio_error is None else None
        points = (ratio - public_previous.institution.shares / public_previous.total_shares) * 100 if points_error is None else None
        change = current / public_previous.institution.shares - 1 if change_error is None else None
    previous_basis = ({'id': public_previous.id, 'label': public_previous.label,
                       'report_date': public_previous.report_date, 'published_date': public_previous.published_date,
                       'version': public_previous.version, **basis(public_previous)} if public_previous else None)
    return {**basis(report), 'ratio': number(ratio), 'ratio_reason': ratio_error,
            'points': number(points), 'points_reason': points_error,
            'change_rate': number(change), 'change_reason': change_error,
            'previous_report_id': public_previous.id if public_previous else None,
            'previous_report_date': public_previous.report_date if public_previous else None,
            'previous_label': public_previous.label if public_previous else None,
            'previous': previous_basis}
