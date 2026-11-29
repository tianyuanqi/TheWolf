"""固定工作库绑定的运行状态和按北京时间自然月计数的串行下载。"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timedelta
import fcntl
import hashlib
import json
import os
from pathlib import Path
from typing import Callable, Iterator
from urllib.error import URLError
from zoneinfo import ZoneInfo

from pmi.market_data.storage import Database
from pmi.market_data.storage.database import location, fsync_directory
from pmi.market_data.storage.documents import Documents
from .download import request, MAX_BYTES
from .model import DOMAIN, YieldError

SHANGHAI = ZoneInfo('Asia/Shanghai')
NEW_YORK = ZoneInfo('America/New_York')
BINDING = 'daily-runtime-v1'


def atomic_json(path: Path, value: dict) -> None:
    """同目录原子替换并刷盘；拒绝文件链接，不把未计账请求发到网络。"""
    location(path.parent, directory=True)
    if path.exists() or path.is_symlink():
        location(path)
    pending = path.with_suffix('.pending')
    descriptor = os.open(pending, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, 'w', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, sort_keys=True, allow_nan=False)
        stream.flush(); os.fsync(stream.fileno())
    pending.replace(path)
    fsync_directory(path.parent)


def read_json(path: Path) -> dict:
    """只读规范私有普通文件；缺失或损坏状态不能自动重建。"""
    location(path)
    value = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(value, dict):
        raise YieldError('运行记录格式不正确')
    return value


def daily_slot(point: datetime) -> str:
    """08:00以前只到期昨日任务，不受宿主时区和美国夏令时影响。"""
    if point.utcoffset() is None:
        raise YieldError('运行时钟必须有时区')
    local = point.astimezone(SHANGHAI)
    return (local.date() - timedelta(days=int(local.hour < 8))).isoformat()


def monthly_slot(point: datetime) -> str:
    """返回最近已到期的每月5日08:00所在月份，漏跑合并为一次。"""
    local = point.astimezone(SHANGHAI)
    value = local.date().replace(day=1)
    if local.day < 5 or local.day == 5 and local.hour < 8:
        value = (value - timedelta(days=1)).replace(day=1)
    return value.strftime('%Y-%m')


def week_slot(point: datetime) -> str:
    local = point.astimezone(SHANGHAI).date()
    return (local - timedelta(days=local.weekday())).isoformat()


class BudgetStop(YieldError):
    """当月额度或FRED预留耗尽；保留已成功的进度，后续到期再检查。"""


class State:
    """唯一工作库绑定；换下载目录不能建立一份新的额度账。"""

    def __init__(self, database: Database, root: Path):
        location(root, directory=True)
        if root == database.root or database.root in root.parents or root in database.root.parents:
            raise YieldError('运行目录必须独立于工作库')
        self.database, self.root = database, root
        self.path = root / 'state.json'
        self.value = read_json(self.path)
        with database.read() as connection:
            row = connection.execute('SELECT revision FROM state WHERE domain_id=? AND key=?', (DOMAIN, BINDING)).fetchone()
            store_id = connection.execute('SELECT store_id FROM store_identity').fetchone()[0]
            wanted = {'store_id': store_id, 'database': str(database.root), 'state': str(root)}
            if row is None or Documents(connection).get(row[0]) != wanted or self.value.get('binding') != wanted:
                raise YieldError('运行目录与工作库不匹配，不能另建账本绕过额度')
        if self.value.get('format') != BINDING or not isinstance(self.value.get('attempts'), list):
            raise YieldError('运行账本不完整，停止取数')

    @classmethod
    def prepare(cls, database: Database, root: Path) -> 'State':
        """显式初始化空运行目录并绑定工作库；不会联网、删原件或安装调度。"""
        location(root, directory=True)
        if root == database.root or database.root in root.parents or root in database.root.parents:
            raise YieldError('运行目录必须独立于工作库')
        with database.writer() as connection:
            existing = connection.execute('SELECT revision FROM state WHERE domain_id=? AND key=?', (DOMAIN, BINDING)).fetchone()
            if existing:
                return cls(database, root)
            if any(root.iterdir()):
                raise YieldError('首次运行目录必须为空；不覆盖已有账本')
            store_id = connection.execute('SELECT store_id FROM store_identity').fetchone()[0]
            binding = {'store_id': store_id, 'database': str(database.root), 'state': str(root)}
            if connection.execute('SELECT 1 FROM domain WHERE id=?', (DOMAIN,)).fetchone() is None:
                raise YieldError('先完成美债历史初始化')
            atomic_json(root / 'state.json', {'format': BINDING, 'binding': binding,
                'attempts': [], 'fred_closed': [], 'daily_done': None, 'fred_done': None,
                'month_cursor': None, 'backups': [], 'restore_week': None, 'cleanup_ready': False})
            (root / 'run.lock').touch(mode=0o600, exist_ok=False)
            with database.transaction():
                reference = Documents(connection).put(binding)
                connection.execute('INSERT INTO state VALUES(?,?,?)', (DOMAIN, BINDING, reference))
        return cls(database, root)

    def save(self) -> None:
        atomic_json(self.path, self.value)

    @contextmanager
    def lock(self) -> Iterator[None]:
        location(self.root / 'run.lock')
        descriptor = os.open(self.root / 'run.lock', os.O_RDWR | os.O_NOFOLLOW)
        try:
            try:
                fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as error:
                raise YieldError('美债任务正在运行，本次不重复触发') from error
            self.value = State(self.database, self.root).value
            yield
        finally:
            os.close(descriptor)


class MonthlyDownloads:
    """锁由整轮任务持有；HTTP、失败和重试共享每月60次，无自动转跳。"""

    def __init__(self, state: State, clock: Callable[[], datetime], transport: Callable = request):
        self.state, self.clock, self.transport = state, clock, transport

    def month(self) -> str:
        return self.clock().astimezone(SHANGHAI).strftime('%Y-%m')

    def used(self) -> int:
        return sum(a['month'] == self.month() for a in self.state.value['attempts'])

    def fetch(self, url: str, job: str, kind: str, validate: Callable[[bytes], object]) -> tuple[bytes, dict]:
        """先持久计账，成功暂存可重用；同轮同资源跨重启最多两次尝试。"""
        from .download import treasury_url, fred_url
        import urllib.parse
        parsed = urllib.parse.urlparse(url)
        query = urllib.parse.parse_qs(parsed.query)
        if kind == 'treasury':
            period = query.get('field_tdr_date_value_month', [''])[0]
            allowed = treasury_url(period) == url and len(period) == 6
        elif kind == 'fred':
            allowed = fred_url(query.get('id', [''])[0], query.get('cosd', [''])[0], query.get('coed', [''])[0]) == url
        else:
            allowed = False
        if not allowed:
            raise YieldError('日常请求超出两条美债来源范围')
        # 次日重试使用独立暂存名，旧轮清理不能碰到同URL的新响应；原月轮兼容旧回执。
        cache_key = job + '\0' + url if kind == 'fred' and ('-retry-' in job or '-incremental' in job) else url
        cache = self.state.root / ('pending-' + kind + '-' + hashlib.sha256(cache_key.encode()).hexdigest() + '.raw')
        attempts = self.state.value['attempts']
        previous = [a for a in attempts if a['job'] == job and a['url'] == url]
        for item in reversed(previous):
            if item['status'] == 'complete' and cache.exists():
                location(cache)
                raw = cache.read_bytes()
                if len(raw) != item['bytes'] or hashlib.sha256(raw).hexdigest() != item['sha256']:
                    raise YieldError('续跑文件指纹不一致')
                validate(raw)
                return raw, item
        while len(previous) < 2:
            reserve = 4 if kind == 'treasury' and self.month() not in self.state.value['fred_closed'] else 0
            if self.used() >= 60 - reserve:
                raise BudgetStop('已到当月额度或FRED预留边界，保留进度等待后续到期')
            point = self.clock().isoformat()
            item = {'month': self.month(), 'job': job, 'url': url, 'kind': kind,
                    'started_at': point, 'status': 'started', 'retry': bool(previous)}
            attempts.append(item); previous.append(item); self.state.save()
            try:
                raw, media = self.transport(url)
                if not raw or len(raw) > MAX_BYTES:
                    raise YieldError('响应为空或超过32MB')
                validate(raw)
                descriptor = os.open(cache, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
                with os.fdopen(descriptor, 'wb') as stream:
                    stream.write(raw); stream.flush(); os.fsync(stream.fileno())
                fsync_directory(cache.parent)
                item.update(status='complete', retrieved_at=self.clock().isoformat(), sha256=hashlib.sha256(raw).hexdigest(),
                            bytes=len(raw), file=cache.name, media_type=media)
                self.state.save()
                return raw, item
            except (OSError, ValueError) as error:
                item.update(status='failed', error=type(error).__name__, retrieved_at=self.clock().isoformat())
                if isinstance(error, TimeoutError) or isinstance(error, URLError) and isinstance(error.reason, TimeoutError):
                    item['timed_out'] = True
                self.state.save()
        raise YieldError('本轮该资源的两次尝试已用完，等待下次到期')

    def discard(self, receipt: dict) -> None:
        """只删当前固定目录内已核指纹的自有下载副本，不清理任意目录。"""
        name = receipt.get('file', '')
        if not name.startswith('pending-') or Path(name).name != name or not name.endswith('.raw'):
            raise YieldError('下载副本位置不正确')
        path = self.state.root / name
        if path.exists():
            location(path)
            if hashlib.sha256(path.read_bytes()).hexdigest() != receipt['sha256']:
                raise YieldError('下载副本改变，未删除')
            path.unlink(); fsync_directory(path.parent)
