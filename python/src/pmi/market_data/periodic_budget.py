"""服务内周期预算：固定根账本、跨进程整批预留、出站前扣额及未知保护。"""
from __future__ import annotations

from contextlib import contextmanager

from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
import hashlib
import json
import re
from pathlib import Path
import threading
from typing import Callable, TypedDict, Literal

from pmi.market_data import SnapshotError
from pmi.market_data.activity.model import ActivityError, MARKET
from pmi.market_data.storage.database import Database, StorageError, digest
from pmi.market_data.storage.documents import Documents, Reference
from pmi.market_data.storage.publications import Publications
from pmi.market_data.storage.tasks import Task, task_writer
from pmi.market_data.storage import state as states
from pmi.market_data.index_history_calendar import SHANGHAI

MIB = 1024 * 1024
LEDGER = 'overview-periodic-ledger.json'
INDEX_IDS = ('sse:000001:price', 'sse:000688:price', 'szse:399001:price', 'szse:399006:price')
MARKET_ID = 'cn-a-turnover-sse-szse'


class Counter(TypedDict):
    requests: int
    bytes: int


class Batch(TypedDict):
    id: str
    target: str
    automatic: bool
    day: str
    state: Literal['running', 'completed', 'failed']
    remaining: list[list[str | int]]
    reason: str | None


class Attempt(TypedDict):
    id: str
    batch: str
    key: str
    day: str
    limit: int
    actual_bytes: int | None
    success: bool | None


class Ledger(TypedDict):
    version: str
    scope_id: str
    last_day: str | None
    days: dict[str, Counter]
    months: dict[str, Counter]
    batches: list[Batch]
    attempts: list[Attempt]


def _unique(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate_ledger_key')
        result[key] = value
    return result


def _day(value: str) -> bool:
    try:
        return isinstance(value, str) and date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


class BudgetError(ActivityError, SnapshotError):
    """只携带稳定码；不把本机路径或原始异常发送给页面。"""
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class ManualGrant:
    """手动补数只限定来源、对象与收盘日范围，逐次记账。"""
    since: str
    first_day: str

    def __post_init__(self):
        if not _day(self.since) or not _day(self.first_day) or self.first_day < '2026-11-06' or self.since < '2026-12-13':
            raise ValueError('invalid_manual_dates')

    @classmethod
    def parse(cls, value):
        # 兼容旧启动配置。废止的三个手动上限不再下发或参与检查。
        keys = {'since', 'first_day'}
        legacy = {'index_requests', 'activity_requests', 'daily_requests'}
        if not isinstance(value, dict) or set(value) not in (keys, keys | legacy):
            raise ValueError('invalid_manual_policy')
        if any(type(value[k]) is not int or value[k] <= 0 for k in legacy & value.keys()):
            raise ValueError('invalid_manual_limits')
        return cls(value['since'], value['first_day'])


@dataclass(frozen=True)
class PeriodicOptions:
    """可信服务的固定周期策略；默认值为本人批准额度。"""
    daily_requests: int = 80
    daily_bytes: int = 32 * MIB
    monthly_requests: int = 500
    monthly_bytes: int = 512 * MIB
    manual: ManualGrant | None = None

    def __post_init__(self) -> None:
        for value in (self.daily_requests, self.daily_bytes, self.monthly_requests, self.monthly_bytes):
            if type(value) is not int or value <= 0:
                raise ValueError('invalid_periodic_limits')
        if self.daily_requests > 80 or self.daily_bytes > 32 * MIB or self.monthly_requests > 500 or self.monthly_bytes > 512 * MIB:
            raise ValueError('periodic_limits_exceed_approved_policy')
        if self.daily_requests > self.monthly_requests or self.daily_bytes > self.monthly_bytes:
            raise ValueError('invalid_periodic_limits')

    def public(self) -> dict:
        return {**({'manual': asdict(self.manual)} if self.manual else {}), 'version': 'overview-periodic-v1', 'timezone': 'Asia/Shanghai', 'check_time': '07:00',
                'daily_requests': self.daily_requests, 'daily_bytes': self.daily_bytes,
                'monthly_requests': self.monthly_requests, 'monthly_bytes': self.monthly_bytes,
                'charging': 'response-limit-no-refund', 'ledger_version': 'overview-periodic-ledger-v1'}


def _canonical(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def scope_id(root: Path, activity_root: Path) -> str:
    """额度身份来自已迁入领域；物理迁址不重新生成额度。"""
    if root != activity_root:
        raise BudgetError('periodic_scope_mismatch')
    with Database(root).read() as connection:
        row = connection.execute("SELECT logical_scope FROM domain WHERE id='periodic' AND initialized=1").fetchone()
        if row is None:
            raise BudgetError('periodic_not_initialized')
        return row[0]


def initialize(root: Path, activity_root: Path) -> None:
    """只供明确初始化；已有领域或额度不能被覆盖。"""
    if root != activity_root:
        raise BudgetError('periodic_scope_mismatch')
    database = Database(root)
    with task_writer(root), database.transaction() as connection:
        if connection.execute("SELECT 1 FROM domain WHERE id='periodic'").fetchone() is not None:
            raise BudgetError('periodic_already_initialized')
        identity = connection.execute('SELECT store_id FROM store_identity').fetchone()[0]
        scope = digest({'store': identity, 'domain': 'periodic'})
        Publications(connection).domain('periodic', scope)
        initial = {'version': 'overview-periodic-ledger-v1', 'scope_id': scope,
                   'last_day': None, 'days': {}, 'months': {}, 'batches': [], 'attempts': []}
        states.write(connection, 'periodic', 'ledger', initial)
        connection.execute('INSERT INTO budget_scope VALUES(?,?,?,?)', ('periodic', scope, None, 'ledger'))


_MANUAL_HEAD = 'manual-progress'
_MANUAL_ROWS = 'manual-attempt:'


def _resume_attempts(connection, data) -> None:
    """取出进行中手动批次的增量，按实际发送顺序核对并还原计数及待发送计划。"""
    head = states.read(connection, 'periodic', _MANUAL_HEAD)
    if head is None:
        return
    if not data['batches']:
        raise ValueError()
    batch = data['batches'][-1]
    if (batch['state'] != 'running' or batch['automatic'] or not batch['target'].startswith('manual-overview:')
            or batch['id'] != head['batch']):
        raise ValueError()
    records = connection.execute("""SELECT key, revision FROM state
        WHERE domain_id='periodic' AND key GLOB ? ORDER BY key""", (_MANUAL_ROWS+'*',)).fetchall()
    if len(records) != head['count']:
        raise ValueError()
    docs = Documents(connection).get_many([r[1] for r in records])
    from collections import Counter
    planned = Counter(tuple(request) for request in batch['remaining'])
    for seq, (key, ref) in enumerate(records, 1):
        entry = docs[ref]
        # 按主键校对，避免每次看进度都把整批请求和历史尝试交叉扫描。
        if not connection.execute("""SELECT 1 FROM attempt WHERE domain_id='periodic'
                AND scope_id=? AND attempt_id=? AND revision=?""", (data['scope_id'], entry['id'], ref)).fetchone():
            raise ValueError()
        prefix = f'{_MANUAL_ROWS}{seq:08d}:'
        if (key not in (prefix+'0', prefix+'1') or entry['batch'] != batch['id']
                or entry['day'] < data['last_day']):
            raise ValueError()
        request = entry['key'], entry['limit']
        if planned[request] < 1 or (key.endswith(':1') and entry['success'] is not False):
            raise ValueError()
        if key.endswith(':0'):
            planned[request] -= 1
        data['attempts'].append(entry)
        data['last_day'] = entry['day']
        for group, period in (('days', entry['day']), ('months', entry['day'][:7])):
            counts = data[group].setdefault(period, {'requests': 0, 'bytes': 0})
            counts['requests'] += 1
            counts['bytes'] += entry['limit']
    if data['days'][data['last_day']] != head['day_totals']:
        raise ValueError()
    batch['remaining'] = [list(key) for key in planned.elements()]


class Budget:
    """一根一个账本；整个批次持排他锁，GET遇到未完整写入会受控拒绝。"""
    def __init__(self, root: Path, activity_root: Path, options: PeriodicOptions,
                 clock: Callable[[], datetime] | None = None):
        self.root, self.database, self.options = root, Database(root), options
        self.path = self.database.path
        self.scope = scope_id(root, activity_root)
        self.clock = clock or (lambda: datetime.now(SHANGHAI))
        self._mutex = threading.RLock()
        self.active: Lease | None = None
        self.read()

    def read(self) -> Ledger:
        """状态读取不建账、不加写锁、不恢复、不续额落盘。"""
        self.database.check()
        try:
            with self.database.read() as connection:
                data = states.read(connection, 'periodic', 'ledger')
                _resume_attempts(connection, data)
            if data['version'] != 'overview-periodic-ledger-v1' or data['scope_id'] != self.scope:
                raise ValueError()
            if set(data) != {'version', 'scope_id', 'last_day', 'days', 'months', 'batches', 'attempts'}:
                raise ValueError()
            for groups in (data['days'], data['months']):
                if not isinstance(groups, dict): raise ValueError()
                for value in groups.values():
                    if set(value) != {'requests', 'bytes'} or any(type(n) is not int or n < 0 for n in value.values()): raise ValueError()
            if not isinstance(data['batches'], list) or not isinstance(data['attempts'], list): raise ValueError()
            batch_ids = set()
            for row in data['batches']:
                if set(row) != {'id', 'target', 'automatic', 'day', 'state', 'remaining', 'reason'}:
                    raise ValueError()
                if not isinstance(row['id'], str) or not re.fullmatch('[a-f0-9]{32}', row['id']) or row['id'] in batch_ids:
                    raise ValueError()
                batch_ids.add(row['id'])
                if not _day(row['day']) or type(row['automatic']) is not bool or not isinstance(row['target'], str):
                    raise ValueError()
                if row['state'] not in {'running', 'completed', 'failed'} or not isinstance(row['remaining'], list):
                    raise ValueError()
                if row['reason'] is not None and (not isinstance(row['reason'], str) or not re.fullmatch('[a-z_]{1,100}', row['reason'])):
                    raise ValueError()
                if row['state'] != 'running' and row['remaining']:
                    raise ValueError()
                for item in row['remaining']:
                    if not isinstance(item, list) or len(item) != 2 or not isinstance(item[0], str) or type(item[1]) is not int or item[1] not in (MIB, 65536):
                        raise ValueError()
            if sum(row['state'] == 'running' for row in data['batches']) > 1:
                raise ValueError()
            if data['last_day'] is not None and (not _day(data['last_day']) or any(row['day'] > data['last_day'] for row in data['batches'])):
                raise ValueError()
            # 持久计数须能从每个已扣请求重放；不能删历史请求而保留较小计数。
            days, months = {}, {}
            ids = set()
            for item in data['attempts']:
                if set(item) != {'id', 'batch', 'key', 'day', 'limit', 'actual_bytes', 'success'} or item['batch'] not in batch_ids:
                    raise ValueError()
                if not _day(item['day']) or data['last_day'] is None or item['day'] > data['last_day'] or not isinstance(item['key'], str):
                    raise ValueError()
                if not isinstance(item['id'], str) or not re.fullmatch('[a-f0-9]{32}', item['id']) or item['success'] is not None and type(item['success']) is not bool:
                    raise ValueError()
                if item['id'] in ids or item['limit'] not in (MIB, 65536) or item['actual_bytes'] is not None and (type(item['actual_bytes']) is not int or not 0 <= item['actual_bytes'] <= item['limit']): raise ValueError()
                ids.add(item['id'])
                for groups, key in ((days, item['day']), (months, item['day'][:7])):
                    value = groups.setdefault(key, {'requests': 0, 'bytes': 0}); value['requests'] += 1; value['bytes'] += item['limit']
            if days != data['days'] or months != data['months']: raise ValueError()
            return data
        except (KeyError, TypeError, ValueError, UnicodeDecodeError) as error:
            raise BudgetError('periodic_ledger_invalid') from error

    def day(self) -> str:
        now = self.clock()
        if now.tzinfo is None: raise BudgetError('periodic_clock_invalid')
        return now.astimezone(SHANGHAI).date().isoformat()

    def _check_time(self, data: dict, day: str) -> None:
        if data['last_day'] and day < data['last_day']:
            raise BudgetError('periodic_clock_regressed')

    def _enough(self, data: dict, day: str, requests: int, count: int, target: str, automatic: bool) -> None:
        self._check_time(data, day)
        if target.startswith('manual-overview:'):
            grant = self.options.manual
            if not grant or automatic or day < grant.since:
                raise BudgetError('periodic_disabled')
            category, _, item = target.removeprefix('manual-overview:').partition(':')
            if category == 'activity' and item in (*INDEX_IDS, MARKET):
                return
            if category == 'index' and grant.first_day <= item <= day and _day(item):
                return
            raise BudgetError('periodic_plan_invalid')
        for group, key, max_requests, max_bytes in (
            ('months', day[:7], self.options.monthly_requests, self.options.monthly_bytes),
            ('days', day, self.options.daily_requests, self.options.daily_bytes)):
            used = data[group].get(key, {'requests': 0, 'bytes': 0})
            if requests + used['requests'] > max_requests or count + used['bytes'] > max_bytes:
                raise BudgetError('periodic_' + ('daily' if group == 'days' else 'monthly') + '_exhausted')

    def begin(self, plan: list[tuple[str, int]], *, target: str, automatic: bool,
              cancel: threading.Event | None = None) -> Lease:
        """整批先获锁、核对策略及计划，失败不创建批次，不产生网络尝试。"""
        import uuid
        with self._mutex:
            if self.active is not None: raise BudgetError('periodic_busy')
            task = None
            try:
                task = Task.acquire(self.root, cancel=cancel)
                data = self.read(); day = self.day()
                for prior in data['batches']:
                    if prior['state'] != 'running':
                        continue
                    # 已重新独占同一工作库，旧进程不再持锁。仅显式再点击时关闭中断的手动单。
                    # 不恢复定时单、结果未确认的提交，不退还既有尝试。
                    if (not automatic and not prior['automatic'] and not prior['reason'] and self.options.manual
                            and target.startswith('manual-overview:') and prior['target'].startswith('manual-overview:')):
                        prior.update(state='failed', reason='update_interrupted', remaining=[])
                    else:
                        raise BudgetError('periodic_unresolved_batch')
                if automatic and any(row['automatic'] and row['day'] == day and row['target'] == target for row in data['batches']): raise BudgetError('periodic_already_attempted')
                if any(type(limit) is not int or limit not in (MIB, 65536) or not isinstance(key, str) for key, limit in plan): raise BudgetError('periodic_plan_invalid')
                self._enough(data, day, len(plan), sum(limit for _, limit in plan), target, automatic)
                row = {'id': uuid.uuid4().hex, 'target': target, 'automatic': automatic, 'day': day,
                       'state': 'running', 'remaining': [list(x) for x in plan], 'reason': None}
                data['last_day'] = day; data['batches'].append(row)
                lease = Lease(self, task, data, row); lease._save(); self.active = lease
                return lease
            except StorageError as error:
                if task is not None: task.close()
                raise BudgetError('periodic_busy' if str(error) == 'storage_writer_busy' else 'periodic_storage_unavailable') from error
            except BaseException:
                if task is not None: task.close()
                raise

    def status(self) -> dict:
        data = self.read(); day = self.day(); self._check_time(data, day)
        daily = data['days'].get(day, {'requests': 0, 'bytes': 0}); monthly = data['months'].get(day[:7], {'requests': 0, 'bytes': 0})
        now = self.clock().astimezone(SHANGHAI); tomorrow = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
        month_end = (now.replace(day=28, hour=0, minute=0, second=0, microsecond=0) + timedelta(days=4)).replace(day=1)
        result = {'day': day, 'month': day[:7], 'daily': daily, 'monthly': monthly,
                  'daily_resets_at': tomorrow.isoformat(), 'monthly_resets_at': month_end.isoformat(),
                  'warning': any(value >= limit * .8 for value, limit in ((daily['requests'], self.options.daily_requests), (daily['bytes'], self.options.daily_bytes), (monthly['requests'], self.options.monthly_requests), (monthly['bytes'], self.options.monthly_bytes))),
                  'active': next((row for row in reversed(data['batches']) if row['state'] == 'running'), None),
                  'last_batch': data['batches'][-1] if data['batches'] else None}
        return result


    @contextmanager
    def recover_etf_zero(self, target: str, batch_id: str | None):
        """仅显式恢复ETF零请求租约；调用者先持ETF根锁，不触及其他业务或计数。"""
        if not isinstance(target, str) or not re.fullmatch(r'etf-flow:[a-f0-9]{64}:[a-f0-9]{64}', target):
            raise BudgetError('periodic_recovery_target_invalid')
        if batch_id is not None and (not isinstance(batch_id, str) or not re.fullmatch('[a-f0-9]{32}', batch_id)):
            raise BudgetError('periodic_recovery_target_invalid')
        if not self._mutex.acquire(blocking=False):
            raise BudgetError('periodic_busy')
        task, lease = None, None
        try:
            if self.active is not None:
                raise BudgetError('periodic_busy')
            try:
                task = Task.acquire(self.root)
            except StorageError as error:
                raise BudgetError('periodic_busy') from error
            data = self.read()  # 包含scope/inode、全部尝试及日/月计数的重新核验。
            matches = [row for row in data['batches'] if row['target'] == target]
            if len(matches) > 1 or (batch_id is not None and (not matches or matches[0]['id'] != batch_id)):
                raise BudgetError('periodic_recovery_target_invalid')
            if any(row['state'] == 'running' and row['target'] != target for row in data['batches']):
                raise BudgetError('periodic_unresolved_batch')
            if matches:
                row = matches[0]
                if row['automatic'] or row['remaining'] or any(a['batch'] == row['id'] for a in data['attempts']):
                    raise BudgetError('periodic_recovery_not_zero')
                if row['state'] == 'running':
                    lease = Lease(self, task, data, row)
                    self.active = lease
                    task = None  # Lease唯一负责释放此任务引用。
            yield lease
        finally:
            try:
                if lease is not None and not lease.closed:
                    lease.finish('periodic_unresolved_batch')
                if task is not None:
                    task.close()
            finally:
                self._mutex.release()


class Lease:
    """仅由持排他锁的Budget创建；各传输层消费同一份已批准出站计划。"""
    def __init__(self, budget: Budget, task: Task, data: Ledger, row: Batch):
        self.budget, self.task, self.data, self.row = budget, task, data, row
        self._mutex = threading.RLock(); self.closed = False
        self._sequence: dict[str, int] = {}

    @property
    def manual_overview(self) -> bool:
        return self.row['target'].startswith('manual-overview:') and not self.row['automatic']

    def _save(self, changed: Attempt | None = None, *, retry: bool = False) -> None:
        # 额度、尝试索引在同一事务提交；普通GET只读上一完整提交。
        with self.task.use(), self.budget.database.transaction() as connection:
            if changed is not None:
                reference = Documents(connection).put(changed)
                connection.execute("INSERT INTO attempt VALUES(?,?,?,?) ON CONFLICT(domain_id,scope_id,attempt_id) DO UPDATE SET revision=excluded.revision",
                    ('periodic', self.budget.scope, changed['id'], reference))
                if self.manual_overview:
                    # 不为每一份日报重写余下数千条计划。扣额和实收结果与进度指针同事务。
                    seq = self._sequence.setdefault(changed['id'], len(self._sequence) + 1)
                    key = f'{_MANUAL_ROWS}{seq:08d}:'
                    connection.execute("DELETE FROM state WHERE domain_id='periodic' AND key=?", (key+'0',))
                    connection.execute("INSERT INTO state VALUES('periodic',?,?)", (key+str(int(retry)), reference))
                    states.write(connection, 'periodic', _MANUAL_HEAD, {
                        'batch': self.row['id'], 'count': len(self._sequence),
                        'day_totals': self.data['days'][self.data['last_day']]})
                    return
            if self.manual_overview:
                connection.execute("DELETE FROM state WHERE domain_id='periodic' AND (key=? OR key GLOB ?)",
                                   (_MANUAL_HEAD, _MANUAL_ROWS+'*'))
            # 按本事务中登记的内容摘要复用已存尝试，旧库缺少索引的条目仍完整编码。
            # 引用只在当前事务有效，不跨回滚缓存 SQLite 节点号。
            rows = connection.execute("""SELECT a.attempt_id, d.id, d.root FROM attempt a
                JOIN document d ON d.id=a.revision AND d.canonical_sha256=d.id AND d.kind='metadata'
                WHERE a.domain_id='periodic' AND a.scope_id=?""", (self.budget.scope,))
            saved = {key: (revision, root) for key, revision, root in rows}

            def reuse(value):
                if isinstance(value, dict) and 'batch' in value:
                    previous = saved.get(value.get('id'))
                    if previous and previous[0] == digest(value):
                        return Reference(previous[1])
                return None

            states.write(connection, 'periodic', 'ledger', self.data, transform=reuse)

    def ensure(self) -> None:
        if self.closed or self.budget.active is not self: raise BudgetError('periodic_lease_invalid')

    def charge(self, key: str, limit: int) -> str:
        """每次出站前持久扣额；跨日月按剩余整批重新预检，不重复扣月额。"""
        import uuid
        with self._mutex:
            self.ensure(); wanted = [key, limit]
            if wanted not in self.row['remaining']: raise BudgetError('periodic_unplanned_request')
            day = self.budget.day(); remaining = self.row['remaining']
            self.budget._enough(self.data, day, len(remaining), 0 if self.manual_overview else sum(x[1] for x in remaining),
                                self.row['target'], self.row['automatic'])
            self.row['remaining'].remove(wanted)
            identifier = uuid.uuid4().hex
            self.data['attempts'].append({'id': identifier, 'batch': self.row['id'], 'key': key,
                                          'day': day, 'limit': limit, 'actual_bytes': None, 'success': None})
            for group, period in (('days', day), ('months', day[:7])):
                count = self.data[group].setdefault(period, {'requests': 0, 'bytes': 0}); count['requests'] += 1; count['bytes'] += limit
            self.data['last_day'] = day
            self._save(self.data['attempts'][-1])
            return identifier

    def settle(self, identifier: str, actual_bytes: int | None, success: bool, *, retry: bool = False) -> None:
        """实际字节单列，不冲减按硬限已扣额度；未知仍保持已扣。"""
        with self._mutex:
            self.ensure()
            row = next((x for x in reversed(self.data['attempts']) if x['id'] == identifier), None)
            if (not row or row['batch'] != self.row['id'] or row['success'] is not None
                    or type(success) is not bool or (retry and (success or not self.manual_overview))):
                raise BudgetError('periodic_receipt_invalid')
            if actual_bytes is not None and (type(actual_bytes) is not int or not 0 <= actual_bytes <= row['limit']): raise BudgetError('periodic_receipt_invalid')
            row.update(actual_bytes=actual_bytes, success=success)
            if retry:
                # 仅能重试本批刚失败的同一请求，下一次实发前仍须重新记账。
                self.row['remaining'].append([row['key'], row['limit']])
            self._save(row, retry=retry)

    def finish(self, reason: str | None = None) -> None:
        """只释放能证明尚未出站的计划；已扣尝试永久保留，崩溃不自动调用。"""
        with self._mutex, self.budget._mutex:
            if self.closed: return
            if reason == 'periodic_unresolved_batch':
                # 无法确认发布或工作线程终态时，只释放操作系统锁，持久占位继续阻断新请求。
                self.row.update(state='running', reason=reason)
            else:
                self.row.update(state='failed' if reason else 'completed', reason=reason, remaining=[])
            try: self._save()
            finally:
                self.closed = True; self.budget.active = None; self.task.close()
