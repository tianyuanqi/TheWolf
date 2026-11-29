"""独立网页抽样与FRED全段核对；不能拿导入文件自证验收。"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from html.parser import HTMLParser
import random
import re

from .model import SERIES, START, STOP_START, STOP_END, SourceFile, YieldError
from .parsing import treasury, rate

FIXED = {'1990-01-02': ('7.94', '8.00'), '2026-11-10': ('4.98', '5.35'), '2026-11-12': ('5.10', '5.43')}


def source_values(sources: list[SourceFile]) -> dict[str, tuple[str | None, str | None]]:
    values = {}
    for source in sources:
        for row in treasury(source):
            pair = (row.ten, row.thirty)
            if row.observed in values and values[row.observed] != pair:
                raise YieldError('财政部原件之间有冲突')
            values[row.observed] = pair
    return values


def sample_dates(values: dict, *, seed: int = 20261115) -> list[str]:
    """种子和抽中日期留档；20个随机日期之外另加三个固定日期。"""
    pool = sorted(set(values) - set(FIXED))
    if len(pool) < 20 or not set(FIXED) <= values.keys():
        raise YieldError('历史范围不足，不能完成规定抽样')
    return sorted(random.Random(seed).sample(pool, 20) + list(FIXED))


class _Table(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows, self.row, self.cell = [], None, None
        self.keys, self.row_keys, self.cell_key = [], [], ''

    def handle_starttag(self, tag, attrs):
        if tag == 'tr':
            self.row = []
            self.row_keys = []
        elif tag in ('td', 'th') and self.row is not None:
            self.cell = []
            attributes = dict(attrs)
            self.cell_key = attributes.get('headers') or attributes.get('id') or ''

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in ('td', 'th') and self.cell is not None and self.row is not None:
            self.row.append(' '.join(''.join(self.cell).split()))
            self.row_keys.append(self.cell_key)
            self.cell = None
        elif tag == 'tr' and self.row is not None:
            self.rows.append(self.row); self.keys.append(self.row_keys); self.row = None


def webpage(raw: bytes) -> dict[str, tuple[str | None, str | None]]:
    """从财政部网页的显示表格读取，不使用CSV/XML解析或缓存值。"""
    table = _Table(); table.feed(raw.decode('utf-8'))
    columns = None
    result = {}
    identities = ('view-field-tdr-date-table-column', 'view-field-bc-10year-table-column', 'view-field-bc-30year-table-column')
    for row, keys in zip(table.rows, table.keys):
        names = [value.lower() for value in row]
        if all(key in keys for key in identities):
            columns = [keys.index(key) for key in identities]
        elif all(names.count(key) == 1 for key in ('date', '10 yr', '30 yr')):
            columns = [names.index(key) for key in ('date', '10 yr', '30 yr')]
            continue
        if columns is None or len(row) <= max(columns):
            continue
        observed, ten, thirty = [row[i] for i in columns]
        if not re.fullmatch(r'\d{2}/\d{2}/\d{4}', observed):
            continue
        observed = datetime.strptime(observed, '%m/%d/%Y').date().isoformat()
        value = (rate(ten), rate(thirty))
        if observed in result and result[observed] != value:
            raise YieldError('核对网页存在同日冲突')
        result[observed] = value
    if not result:
        raise YieldError('核对网页没有可识别的收益率显示表')
    return result


def difference(series: str, observed: str, value: str | None, reference: str | None,
               *, treasury_present: bool = True) -> dict:
    """统一单值差异口径；停发期估算例外仍须存在主源空值记录。"""
    item = {'series': series, 'date': observed, 'treasury': value, 'fred': reference}
    if (series == SERIES[1] and STOP_START <= observed <= STOP_END and treasury_present
            and value is None and reference is not None):
        return {**item, 'kind': 'suspension_reference_estimate', 'reason': '停发期：财政部空、FRED 有估算值'}
    return {**item, 'reason': '待核实，不自动改库'}


def reconcile(values: dict, fred10: dict, fred30: dict, end: str) -> dict:
    """停发期主源空值与FRED估算值单列预期差异，其余差异仍阻断。"""
    if not fred10 or not fred30:
        raise YieldError('FRED两条序列不齐，不能完成全段对账')
    ends = {SERIES[0]: min(end, max(fred10)), SERIES[1]: min(end, max(fred30))}
    joint_end = min(ends.values())
    differences, expected_differences, comparisons = [], [], 0
    for index, other in enumerate((fred10, fred30)):
        for observed in sorted(set(values) | set(other)):
            if not START <= observed <= ends[SERIES[index]]:
                continue
            value = values.get(observed, (None, None))[index]
            reference = other.get(observed)
            if value is not None or reference is not None:
                comparisons += 1
            if value != reference:
                item = difference(SERIES[index], observed, value, reference, treasury_present=observed in values)
                if item.get('kind') == 'suspension_reference_estimate':
                    # 本人2026-11-16确认的核对例外；不据此填主源或认定每日估算公式已验证。
                    expected_differences.append(item)
                else:
                    differences.append(item)
    return {'overlap_start': START, 'overlap_end': joint_end, 'overlap_end_by_series': ends, 'comparisons': comparisons,
            'policy': 'treasury-fred-suspension-expected-v1',
            'expected_differences': expected_differences, 'expected_difference_count': len(expected_differences),
            'differences': differences, 'difference_count': len(differences),
            'awaiting_fred_dates': {series: sorted(d for d in values if limit < d <= end) for series, limit in ends.items()},
            'passed': not differences}


def gaps(values: dict, start: str, end: str, calendar: dict[str, dict]) -> dict:
    """只凭明确日历证据区分休市和开市缺值，未知日期单列。"""
    absent, unknown, closed, nulls, conflicts = [], [], [], [], []
    observed = date.fromisoformat(start)
    while observed <= date.fromisoformat(end):
        key = observed.isoformat()
        evidence = calendar.get(key, {})
        if key in values and evidence.get('status') == 'closed' and evidence.get('source'):
            conflicts.append({'date': key, 'source_values': values[key], **evidence})
        if observed.weekday() < 5 and key not in values:
            if evidence.get('status') == 'closed' and evidence.get('source'):
                closed.append({'date': key, **evidence})
            elif evidence.get('status') == 'open' and evidence.get('source'):
                absent.append({'date': key, **evidence})
            else:
                unknown.append(key)
        observed += timedelta(days=1)
    for observed, pair in values.items():
        for series, value in zip(SERIES, pair):
            if value is None and not (series == SERIES[1] and '2002-02-18' <= observed <= '2006-02-08'):
                nulls.append({'series': series, 'date': observed, 'reason': 'source_missing'})
    return {'closed': closed, 'open_but_absent': absent, 'calendar_unverified': unknown,
            'source_nulls': nulls, 'published_on_closed_date': conflicts}
