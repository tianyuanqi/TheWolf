"""FRED只请求切换边界之后的新增待核日期，按序列保存进度与缺失日期。"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Callable

from pmi.market_data.storage.publications import Publications
from .audit import difference
from .daily_state import State, MonthlyDownloads
from .download import fred_url
from .model import earliest
from .model import DOMAIN, SERIES, YieldError, day
from .parsing import fred
from .store import TreasuryStore, current

SCOPE = 'new-dates-v1'


def following(observed: str) -> str:
    return (date.fromisoformat(observed) + timedelta(days=1)).isoformat()


def consecutive(dates: list[str]) -> list[list[str]]:
    """缺失日期只合并相邻段，不能为补一个缺口重新请求已完成的中间日期。"""
    groups: list[list[str]] = []
    for observed in sorted(dates):
        if not groups or following(groups[-1][-1]) != observed:
            groups.append([])
        groups[-1].append(observed)
    return groups


class IncrementalFred:
    def __init__(self, state: State, downloads: MonthlyDownloads, clock: Callable[[], datetime]):
        self.state, self.downloads, self.clock = state, downloads, clock

    def initialize(self) -> bool:
        """仅首次记录已有日期为免重复边界，不把历史数据标记为核对通过。"""
        if 'fred_incremental' in self.state.value:
            value = self.state.value['fred_incremental']
            if (value.get('scope') != SCOPE or set(value.get('progress', {})) != set(SERIES)
                    or set(value.get('baseline', {})) != set(SERIES)):
                raise YieldError('FRED新增日期进度不完整，不能重建边界')
            for series in SERIES:
                baseline, progress = day(value['baseline'][series]), value['progress'][series]
                through = day(progress.get('through'))
                pending = progress.get('pending')
                if (through < baseline or not isinstance(pending, list)
                        or any(not baseline < day(d) <= through for d in pending)
                        or pending != sorted(set(pending))):
                    raise YieldError('FRED新增日期进度越过原边界或缺失，停止核对')
            return not value.get('activated', False)
        previous = [self.state.value.get('last_fred', {}), self.state.value.get('fred_active', {}),
                    *self.state.value.get('fred_reports', {}).values(),
                    *self.state.value.get('fred_round_reports', {}).values()]
        if (any(r.get('scope') == SCOPE for r in previous)
                or any('-incremental' in a['job'] for a in self.state.value['attempts'] if a.get('kind') == 'fred')):
            raise YieldError('FRED新增日期进度丢失，不能重新划定边界')
        baseline = TreasuryStore(self.state.database).last_dates()
        if set(baseline) != set(SERIES):
            raise YieldError('FRED新增核对需要两序列已有入库边界')
        self.state.value['fred_incremental'] = {
            'scope': SCOPE, 'activated': False, 'initialized_at': self.clock().isoformat(), 'baseline': baseline,
            'baseline_reason': 'existing_dates_excluded_by_user',
            'progress': {series: {'through': end, 'pending': []} for series, end in baseline.items()}}
        self.state.save()
        return True

    def prepare(self, slot: str, job: str) -> None:
        """冻结本轮日期及发布；跨进程续跑使用原计划，已完成日期不再请求。"""
        active = self.state.value.get('fred_active', {})
        if active.get('job') == job:
            if active.get('scope') != SCOPE:
                raise YieldError('FRED活动轮次仍是旧全段核对，不能续跑')
            return
        cutoff = (date.fromisoformat(slot + '-01') - timedelta(days=1)).isoformat()
        first = earliest(cutoff)
        batches = []
        with self.state.database.read() as connection:
            head = Publications(connection).head(DOMAIN, DOMAIN)
            if head is None:
                raise YieldError('FRED核对没有已发布的主源数据')
            for series in SERIES:
                progress = self.state.value['fred_incremental']['progress'][series]
                pending = [d for d in progress['pending'] if first <= d <= cutoff]
                for dates in consecutive(pending):
                    batches.append({'series': series, 'start': dates[0], 'end': dates[-1], 'dates': dates})
                start = max(first, following(progress['through']))
                if start <= cutoff:
                    stored = current(connection, head[0], start=start, end=cutoff, series=series)
                    dates = sorted(d for _, d in stored)
                    if dates:
                        batches.append({'series': series, 'start': dates[0], 'end': dates[-1], 'dates': dates})
        self.state.value['fred_active'] = {'slot': slot, 'job': job, 'scope': SCOPE, 'cutoff': cutoff,
                                           'publication': head[0], 'batches': batches, 'completed': []}
        self.state.save()

    def run(self) -> dict:
        """只比较计划内的新日期；每段报告和进度原子落盘，超时不丢已核结果。"""
        active = self.state.value['fred_active']
        for index, batch in enumerate(active['batches']):
            if index < len(active['completed']):
                continue
            series, start, end = batch['series'], batch['start'], batch['end']
            with self.state.database.read() as connection:
                stored = current(connection, active['publication'], start=start, end=end, series=series)
            if any((series, d) not in stored for d in batch['dates']):
                raise YieldError('待核新增日期已不在固定发布中，保留进度核查')
            fred_series = 'DGS10' if series == SERIES[0] else 'DGS30'
            raw, receipt = self.downloads.fetch(fred_url(fred_series, start, end), active['job'], 'fred',
                                                lambda b: fred(b, fred_series, start, end))
            references = fred(raw, fred_series, start, end)
            differences, expected, pending, checked = [], [], [], []
            for observed in batch['dates']:
                value, reference = stored[(series, observed)].value, references.get(observed)
                if reference is None:
                    pending.append(observed)
                    continue
                checked.append(observed)
                if value != reference:
                    item = difference(series, observed, value, reference)
                    (expected if item.get('kind') == 'suspension_reference_estimate' else differences).append(item)
            result = {**batch, 'checked_dates': checked, 'pending_dates': pending, 'differences': differences,
                      'expected_differences': expected,
                      'evidence': {k: receipt[k] for k in ('url', 'retrieved_at', 'sha256', 'bytes')}}
            progress = self.state.value['fred_incremental']['progress'][series]
            progress['through'] = max(progress['through'], end)
            progress['pending'] = sorted((set(progress['pending']) - set(batch['dates'])) | set(pending))
            active['completed'].append(result)
            self.state.save()
        completed = active['completed']
        if not completed:
            return {'status': 'no_new_data', 'scope': SCOPE, 'cutoff': active['cutoff'], 'comparisons': 0}
        differences = [d for b in completed for d in b['differences']]
        expected = [d for b in completed for d in b['expected_differences']]
        # 报告只认这次冻结的批次。重启后即使缩短年限，也不能把未核对的日期报成通过。
        pending = {s: sorted({d for batch in completed if batch['series'] == s
                              for d in batch['pending_dates']}) for s in SERIES}
        passed = not differences and not any(pending.values())
        return {'scope': SCOPE, 'cutoff': active['cutoff'], 'status': 'passed' if passed else 'incomplete',
                'passed': passed, 'comparisons': sum(len(b['checked_dates']) for b in completed),
                'differences': differences, 'difference_count': len(differences),
                'expected_differences': expected, 'expected_difference_count': len(expected),
                'awaiting_fred_dates': pending}
