"""可显式调用的美债到期更新；不依赖HTTP服务，不自行安装或启动代理。"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import hashlib
from pathlib import Path
from typing import Callable

from pmi.market_data.storage.database import CommitUncertain, digest, identifier, location, fsync_directory
from pmi.market_data.storage.documents import Documents
from pmi.market_data.storage.originals import Originals
from .daily_state import State, MonthlyDownloads, BudgetStop, daily_slot, monthly_slot, week_slot, read_json, NEW_YORK, SHANGHAI
from .daily_backup import Protection, fingerprints
from .daily_fred import IncrementalFred, SCOPE as FRED_SCOPE
from .download import request, treasury_url
from .model import SERIES, START, SourceFile, YieldError, earliest, months_since
from .parsing import treasury, inspect_treasury
from .store import TreasuryStore
from .retention import rotate


def next_month(period: str) -> str:
    year, month = int(period[:4]), int(period[4:])
    return f'{year + int(month == 12):04d}{1 if month == 12 else month + 1:02d}'


def month_end(period: str) -> str:
    following = next_month(period)
    return (date(int(following[:4]), int(following[4:]), 1) - timedelta(days=1)).isoformat()


def coverage(rows: list, last: dict[str, str], end: str, calendar: dict) -> dict:
    """只查新增区间：开市缺行和无证据日期不能据两源空值当休市。"""
    values = {r.observed: r for r in rows if r.observed <= end}
    newest = max(values, default=min(last.values()))
    absent, unknown, closed, nulls = [], [], [], []
    point = date.fromisoformat(min(last.values())) + timedelta(days=1)
    while point.isoformat() <= end:
        observed = point.isoformat()
        evidence = calendar.get(observed, {})
        row = values.get(observed)
        known = evidence.get('status') in ('open', 'closed') and bool(evidence.get('source'))
        if row:
            if known and evidence['status'] == 'closed':
                raise YieldError('已知休市日出现新增收益率')
            if row.ten is None or row.thirty is None:
                nulls.append(observed)
        elif known and evidence['status'] == 'closed' or point.weekday() > 4:
            closed.append(observed)
        elif known:
            absent.append(observed)
        else:
            unknown.append(observed)
        point += timedelta(days=1)
    blocking = [d for d in absent + unknown if d <= newest]
    return {'closed': closed, 'open_but_absent': absent, 'calendar_unverified': unknown,
            'source_nulls': nulls, 'blocked': bool(blocking or nulls),
            'awaiting_source': [d for d in absent + unknown if d > newest]}


class Daily:
    """一次持任务锁，按月提交；同轮失败不重复联网，额度停顿保留断点。"""

    def __init__(self, state: State, backup_parent: Path, calendar_path: Path,
                 clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc), transport: Callable = request):
        self.state, self.clock = state, clock
        self.calendar = read_json(calendar_path)
        self.downloads = MonthlyDownloads(state, clock, transport)
        self.incremental_fred = IncrementalFred(state, self.downloads, clock)
        self.protection = Protection(state, backup_parent, clock)
        self.store = TreasuryStore(state.database)

    def tick(self) -> dict:
        """仅到期才取数；失败、部分提交和报告失败分别保留真实状态。"""
        with self.state.lock():
            if not self.state.value['cleanup_ready']:
                raise YieldError('首次原件清理尚未完成，日常真实更新保持关闭')
            if self.state.value.get('commit_uncertain'):
                raise YieldError('上次提交结果不确定，须核对事实与进度后再运行')
            self.initialize_fred_scope()
            today = daily_slot(self.clock())
            monthly = monthly_slot(self.clock())
            result = {'daily': {'status': 'not_due'}, 'fred': {'status': 'not_due'}}
            daily_due = (self.state.value.get('daily_done') or '') < today
            fred_job = self.due_fred_job(monthly, today)
            completed_fred = self.fred_reports_by_job()
            pending_fred = any(a.get('status') == 'complete' and a.get('kind') == 'fred'
                               and a['job'] in completed_fred
                               and (self.state.root / a['file']).exists() for a in self.state.value['attempts'])
            if not (daily_due or fred_job or pending_fred or self.state.value.get('pending_objects') or self.state.value.get('pending_month')
                    or self.state.value.get('pending_discards') or self.state.value.get('backup_pending')
                    or self.state.value.get('restore_pending') or self.state.value.get('restore_week') != week_slot(self.clock())):
                result['requests_used'] = self.downloads.used()
                result['requests_remaining'] = 60 - result['requests_used']
                return result
            # 即便当日已跑完，逾期周恢复也在下一次可运行时补做；不产生网络请求。
            self.protection.ensure(changing=False)
            # 原回执仍在下载暂存；先回收上次未登记字节，再续写，避免登记后丢掉临时文件归属。
            with self.state.database.writer():
                self.cleanup_unpublished()
            if self.state.value.get('pending_month'):
                try:
                    result['recovery'] = self.finish_month()
                except CommitUncertain:
                    self.state.value['commit_uncertain'] = True; self.state.save()
                    raise
                daily_due = (self.state.value.get('daily_done') or '') < today
            self.clear_completed_downloads()
            if daily_due:
                try:
                    result['daily'] = self.update(today)
                    self.state.value['daily_done'] = today
                except BudgetStop:
                    result['daily'] = {'status': 'budget_wait', 'progress': self.state.value.get('month_cursor')}
                    self.state.value['daily_done'] = today
                except CommitUncertain:
                    self.state.value['commit_uncertain'] = True; self.state.save()
                    raise
                except (OSError, ValueError) as error:
                    result['daily'] = {'status': 'failed', 'error': type(error).__name__,
                                       'message': str(error) if isinstance(error, YieldError) else '本地操作失败，保留现场核对'}
                    self.state.value['daily_done'] = today
                self.state.value['last_daily'] = result['daily']; self.state.save()
            # 停机跨过新到期月时合并核对，旧半轮仍留下未完成结论再清临时CSV。
            previous = {a['job'] for a in self.state.value['attempts']
                        if a.get('kind') == 'fred' and a['job'].startswith('fred-')}
            for job in sorted(previous):
                slot = job[5:12]
                if slot < monthly and job not in completed_fred:
                    self.save_fred_report(slot, {'status': 'incomplete', 'passed': False,
                                                'reason': 'superseded_by_due_month', 'merged_into': monthly}, job)
            # 报告先落盘，之后清理；中断后补清同月缓存，不再取同轮FRED。
            for completed in self.fred_reports_by_job():
                self.clear_fred_downloads(completed)
            if fred_job:
                self.incremental_fred.prepare(monthly, fred_job)
                try:
                    result['fred'] = self.incremental_fred.run()
                except BudgetStop:
                    result['fred'] = {'status': 'budget_wait'}
                    self.state.value['fred_wait_month'] = self.downloads.month()
                except (OSError, ValueError) as error:
                    result['fred'] = {'status': 'failed', 'error': type(error).__name__}
                    retry_date = self.fred_timeout_retry_date(fred_job)
                    if retry_date:
                        result['fred']['next_retry_at'] = retry_date + 'T08:00:00+08:00'
                if result['fred']['status'] != 'budget_wait':
                    self.state.value['fred_done'] = monthly
                    self.state.value.pop('fred_wait_month', None)
                    if monthly not in self.state.value['fred_closed']:
                        self.state.value['fred_closed'].append(monthly)
                    self.save_fred_report(monthly, result['fred'], fred_job)
                    self.state.value.pop('fred_active', None)
                self.state.value['last_fred'] = result['fred']; self.state.save()
                if result['fred']['status'] != 'budget_wait':
                    self.clear_fred_downloads(fred_job)
            result['requests_used'] = self.downloads.used()
            result['requests_remaining'] = 60 - result['requests_used']
            return result

    def update(self, slot: str) -> dict:
        """按美国当前日为上界；月表从旧到新，完整一个月才推进补漏指针。"""
        end = self.clock().astimezone(NEW_YORK).date().isoformat()
        start_month = self.state.value.get('month_cursor')
        first_prior = (date.fromisoformat(earliest(end)) - timedelta(days=1)).isoformat()
        periods = months_since(self.store.last_dates(), end)
        if start_month:
            periods = [p for p in periods if p >= start_month]
        results = []
        for period in periods:
            last = {s: max(d, first_prior) for s, d in self.store.last_dates().items()}
            after = min(last.values())
            limit = min(end, month_end(period))
            point = self.clock().isoformat()
            url = treasury_url(period)
            def parse(raw: bytes) -> list:
                return treasury(SourceFile(raw, url, point, point, period, 'xml', after))
            raw, receipt = self.downloads.fetch(url, 'daily-' + slot, 'treasury', parse)
            source = SourceFile(raw, url, receipt['started_at'], receipt['retrieved_at'], period, 'xml', after)
            rows, dates = inspect_treasury(source)
            if any(r.observed > end for r in rows):
                raise YieldError('来源返回美国观察日上界之后的数据')
            report = coverage(rows, last, limit, self.calendar)
            if report['blocked']:
                self.state.value['last_gap'] = report; self.state.save()
                raise YieldError('新增区间有缺行、缺值或日历待核，当前月未写入')
            if not dates:
                # 月初可能只有合法空feed；不能用它替换最后一份有效原件。
                self.downloads.discard(receipt)
                results.append({'new_records': 0, 'period': period, 'coverage': report,
                                'original': {'unchanged': True}, 'empty_month': True})
                break
            preview = self.store.preview([source], START, limit, mode='append')
            waiting = bool(report['awaiting_source'])
            current_month = end[:7].replace('-', '')
            self.state.value['pending_month'] = {
                'job': slot, 'source': source.metadata(), 'receipt': {k: receipt[k] for k in ('file', 'sha256')},
                'limit': limit, 'coverage': report, 'base_publication': preview['base_publication'],
                'next_cursor': next_month(period) if period < current_month and not waiting else period,
                'terminal': waiting or period == current_month}
            # 从事务之前覆盖所有中断点；跨到期日仍先续完同一回执，不重新联网。
            self.state.save()
            results.append(self.finish_month())
            if waiting:
                break
        return {'status': 'awaiting_source' if results and results[-1]['coverage']['awaiting_source'] else
                'published' if any(r['new_records'] for r in results) else 'no_new_data',
                'months': results, 'last_dates': self.store.last_dates()}

    def finish_month(self) -> dict:
        """从已保存回执续完同一月批次；识别自己的提交，拒绝越过他人的新发布。"""
        pending = self.state.value['pending_month']
        meta, receipt = pending['source'], pending['receipt']
        cache = self.state.root / receipt['file']
        if cache.exists():
            location(cache)
            raw = cache.read_bytes()
        else:
            raw = Originals(self.state.database).get(meta['object_id'])
        source = SourceFile(raw, meta['url'], meta['started_at'], meta['retrieved_at'], meta['period'], meta['format'], meta.get('parse_after'))
        if source.sha256 != meta['object_id'] or source.sha256 != receipt['sha256']:
            raise YieldError('待完成月批次的原件指纹改变，停止续跑')
        preview = self.store.preview([source], START, pending['limit'], mode='append')
        if preview['base_publication'] != pending['base_publication']:
            with self.state.database.read() as connection:
                manifest = Documents(connection).get(preview['base_publication'])
            if (manifest.get('base') != pending['base_publication'] or manifest.get('operation') != 'append'
                    or manifest.get('sources') != [digest(source.metadata())] or preview['new_records']):
                raise YieldError('待完成月批次后出现其他美债发布，停止续跑')
        baseline = self.protection.ensure(changing=bool(preview['new_records']))
        with self.state.database.writer():
            if fingerprints(self.state.database) != baseline:
                raise YieldError('保护基线之后工作库改变，本月未写入')
            self.track_original(source)
            committed = self.store.ingest([source], START, pending['limit'], mode='append', expected=preview['base_publication'])
            previous_commit = self.state.value.get('last_month_commit', {})
            if committed['new_records'] or (previous_commit.get('job'), previous_commit.get('period')) != (pending['job'], source.period):
                self.state.value['last_month_commit'] = {'job': pending['job'], 'period': source.period, **committed}
            self.state.save()
            rotation = rotate(self.state.database, source)
            self.cleanup_unpublished()
            self.state.value['month_cursor'] = pending['next_cursor']
            if receipt not in self.state.value.setdefault('pending_discards', []):
                self.state.value['pending_discards'].append(receipt)
            self.protection.remember_own_change()
            self.clear_completed_downloads()
            result = {**committed, 'period': source.period, 'coverage': pending['coverage'], 'original': rotation}
            if pending['terminal']:
                self.state.value['daily_done'] = max(self.state.value.get('daily_done') or '', pending['job'])
                self.state.value['last_daily'] = {'status': 'awaiting_source' if pending['coverage']['awaiting_source'] else committed['status'],
                                                'months': [result], 'last_dates': self.store.last_dates()}
            self.state.value.pop('pending_month')
            self.state.save()
        return result

    def clear_completed_downloads(self) -> None:
        """补清已提交月份的下载副本；清理中断不丢月断点，也不另取来源。"""
        pending = self.state.value.get('pending_discards', [])
        while pending:
            self.downloads.discard(pending[0])
            pending.pop(0)
            self.state.save()

    def track_original(self, source: SourceFile) -> None:
        """写字节之前记录本任务新建对象；已有文件和其他任务暂存不取得清理权。"""
        database = self.state.database
        with database.read() as connection:
            registered = connection.execute('SELECT 1 FROM original_object WHERE id=?', (source.sha256,)).fetchone()
        path = database.root / 'objects' / source.sha256
        incoming = list((database.root / 'incoming').glob('.object-' + source.sha256 + '-*'))
        if not registered and not path.exists() and not incoming:
            self.state.value.setdefault('pending_objects', {})[source.sha256] = len(source.raw)
            self.state.save()

    def cleanup_unpublished(self) -> None:
        """仅在写租约内回收本任务未登记字节；已提交或被其他领域接纳的对象不删除。"""
        database = self.state.database
        if not database.is_writer:
            raise YieldError('回收未发布原件需要当前写租约')
        pending = self.state.value.get('pending_objects', {})
        for identity, size in list(pending.items()):
            identifier(identity)
            with database.read() as connection:
                registered = connection.execute('SELECT 1 FROM original_object WHERE id=?', (identity,)).fetchone()
            if not registered:
                target = database.root / 'objects' / identity
                if target.exists():
                    originals = Originals(database)
                    originals._finish_own_link(identity)
                    raw = originals._bytes(target, size)
                    if len(raw) != size or hashlib.sha256(raw).hexdigest() != identity:
                        raise YieldError('本任务未发布原件指纹改变，停止回收')
                    target.unlink()
                for path in (database.root / 'incoming').glob('.object-' + identity + '-*'):
                    if location(path).st_size > size:
                        raise YieldError('本任务未完成原件长度改变，停止回收')
                    path.unlink()
                fsync_directory(database.root / 'objects'); fsync_directory(database.root / 'incoming')
            pending.pop(identity)
            self.state.save()

    def initialize_fred_scope(self) -> None:
        """切换到新增范围，旧超时/半轮仅留历史，不再触发全段取数。"""
        if not self.incremental_fred.initialize():
            return
        reports = self.fred_reports_by_job()
        jobs = {a['job'] for a in self.state.value['attempts'] if a.get('kind') == 'fred'}
        for job in sorted(jobs):
            if job not in reports:
                self.save_fred_report(job[5:12], {'status': 'incomplete', 'passed': False,
                                                'reason': 'superseded_by_incremental_scope'}, job)
        self.state.value.pop('fred_active', None)
        self.state.value.pop('fred_wait_month', None)
        self.state.value['last_fred'] = {'status': 'scope_changed', 'scope': FRED_SCOPE,
                                        'baseline_excluded_through': self.state.value['fred_incremental']['baseline']}
        self.state.value['fred_incremental']['activated'] = True
        self.state.save()

    def fred_reports_by_job(self) -> dict[str, dict]:
        """兼容旧月报；按实际轮次保留结论，次日重试不覆盖前次证据。"""
        reports = dict(self.state.value.get('fred_round_reports', {}))
        for slot, report in self.state.value.get('fred_reports', {}).items():
            reports.setdefault(report.get('job', 'fred-' + slot), report)
        return reports

    def fred_timeout_retry_date(self, job: str) -> str | None:
        """只对以超时结束的轮次安排次日，依据实际失败的北京时间日期。"""
        attempts = [a for a in self.state.value['attempts'] if a['job'] == job and a.get('kind') == 'fred']
        if attempts:
            last = attempts[-1]
            if last['status'] == 'failed' and (last.get('timed_out') or last.get('error') == 'TimeoutError'):
                failed = datetime.fromisoformat(last['retrieved_at']).astimezone(SHANGHAI)
                return (failed.date() + timedelta(days=1)).isoformat()
        return None

    def due_fred_job(self, slot: str, today: str) -> str | None:
        """月核仍在5日到期；超时次日08:00再开一轮，同轮重启继续原计数。"""
        waiting = self.state.value.get('fred_wait_month')
        month = self.downloads.month()
        if waiting and (waiting == month or today[:7] < month):
            return None
        active = self.state.value.get('fred_active', {})
        if (active.get('slot') == slot and active.get('scope') == FRED_SCOPE
                and active['job'] not in self.fred_reports_by_job()):
            return active['job']
        if (self.state.value.get('fred_done') or '') < slot:
            return 'fred-' + slot + '-incremental'
        report = self.state.value.get('fred_reports', {}).get(slot, {})
        if report.get('scope') == FRED_SCOPE and report.get('status') == 'failed':
            retry_date = self.fred_timeout_retry_date(report.get('job', 'fred-' + slot))
            if retry_date and retry_date <= today:
                return 'fred-' + slot + '-incremental-retry-' + today
        return None

    def save_fred_report(self, slot: str, result: dict, job: str) -> None:
        """月报指向最近轮次，前次结论和证据保留；均先落盘再清响应字节。"""
        reports = self.state.value.setdefault('fred_reports', {})
        rounds = self.state.value.setdefault('fred_round_reports', {})
        if slot in reports:
            old = reports[slot]
            rounds.setdefault(old.get('job', 'fred-' + slot), old)
        active = self.state.value.get('fred_active', {})
        detail = ({'scope': active['scope'], 'cutoff': active['cutoff'], 'publication': active['publication'],
                   'batches': active['completed']} if active.get('job') == job and active.get('scope') == FRED_SCOPE else {})
        report = {
            **detail, **result, 'job': job, 'checked_at': self.clock().isoformat(),
            'evidence': [{k: a[k] for k in ('url', 'retrieved_at', 'sha256', 'bytes')}
                         for a in self.state.value['attempts']
                         if a['job'] == job and a['status'] == 'complete']}
        reports[slot] = report
        rounds[job] = report
        self.state.save()

    def clear_fred_downloads(self, job: str) -> None:
        for receipt in self.state.value['attempts']:
            if receipt['job'] == job and receipt['status'] == 'complete':
                self.downloads.discard(receipt)
