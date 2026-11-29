"""串行、有总额度的公开资料下载；先留原件，成功文件支持断点复用。"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import time
from typing import Iterator
import urllib.error
import urllib.parse
import urllib.request

from .model import YieldError

HOSTS = {'home.treasury.gov', 'fred.stlouisfed.org', 'api.stlouisfed.org', 'www.federalreserve.gov', 'www.sifma.org', 'www.opm.gov', 'www.newyorkfed.org'}
MAX_BYTES = 32 * 1024 * 1024


def _time() -> str:
    return datetime.now(timezone.utc).isoformat()


def _url(value: str) -> str:
    parsed = urllib.parse.urlparse(value)
    if (parsed.scheme != 'https' or parsed.hostname not in HOSTS or parsed.username
            or parsed.password or parsed.port is not None or parsed.fragment
            or any(key.lower() in ('api_key', 'key', 'token', 'password')
                   for key, _ in urllib.parse.parse_qsl(parsed.query))):
        raise YieldError('下载地址不在获准的公开来源内，或包含凭据')
    return value


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def request(url: str, *, fred_key: str | None = None) -> tuple[bytes, str]:
    """每次仅一个HTTP请求；不跟随转跳，不隐式重试。"""
    _url(url)
    if fred_key is not None:
        parsed = urllib.parse.urlparse(url)
        if (parsed.hostname != 'api.stlouisfed.org' or parsed.path != '/fred/series/observations'
                or re.fullmatch(r'[a-zA-Z0-9]{32}', fred_key) is None):
            raise YieldError('FRED密钥格式或接口地址不正确')
        # 实际带密钥的地址仅存在于内存；账本、原件说明和异常均不保存它。
        url += '&api_key=' + fred_key
    req = urllib.request.Request(url, headers={'User-Agent': 'TheWolf-local-research/1.0'})
    with urllib.request.build_opener(NoRedirect()).open(req, timeout=25) as response:
        if response.status != 200:
            raise YieldError('来源没有返回完整下载文件')
        raw = response.read(MAX_BYTES + 1)
        if not raw or len(raw) > MAX_BYTES:
            raise YieldError('下载文件为空或超过32MB限制')
        if fred_key and fred_key.encode() in raw:
            raise YieldError('来源响应包含凭据，已拒绝留档')
        return raw, response.headers.get('Content-Type', 'application/octet-stream')


class Downloads:
    """独立于工作库的下载账本；任何请求先计账，断点续跑不重置额度。"""

    def __init__(self, root: Path):
        if not root.is_absolute() or root.resolve() != root or not root.is_dir():
            raise YieldError('下载目录必须是已存在的独立绝对路径')
        self.root = root
        self.path = root / 'requests.json'
        if not self.path.is_file() or self.path.is_symlink():
            raise YieldError('缺少已有请求账本，不能自动重置额度')

    def read(self) -> dict:
        try:
            data = json.loads(self.path.read_text())
            if (type(data['limit']) is not int or not 0 < data['limit'] <= 100
                    or type(data['prior_document_queries']) is not int or data['prior_document_queries'] < 0
                    or not isinstance(data['attempts'], list)):
                raise ValueError()
            return data
        except (ValueError, KeyError, OSError) as error:
            raise YieldError('请求账本缺失或损坏，不能继续取数') from error

    def _save(self, data: dict) -> None:
        pending = self.path.with_suffix('.pending')
        with pending.open('w') as stream:
            os.chmod(pending, 0o600)
            json.dump(data, stream, ensure_ascii=False, indent=2)
            stream.flush(); os.fsync(stream.fileno())
        pending.replace(self.path)
        descriptor = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)

    @contextmanager
    def _lock(self) -> Iterator[None]:
        descriptor = os.open(self.root / '.download.lock', os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        try:
            try:
                fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as error:
                raise YieldError('另一个下载正在进行，请等待结束；不并发取数') from error
            yield
        finally:
            os.close(descriptor)

    def raw(self, record: dict) -> bytes:
        """复用下载时重新验证原字节指纹，不能把损坏缓存当成功。"""
        name = record.get('file', '')
        if not re.fullmatch(r'[a-zA-Z0-9_.-]+', name):
            raise YieldError('原件文件名不正确')
        path = self.root / name
        if path.is_symlink():
            raise YieldError('原件不能是文件链接')
        raw = path.read_bytes()
        if len(raw) != record['bytes'] or hashlib.sha256(raw).hexdigest() != record['sha256']:
            raise YieldError('暂存原件校验失败，请保留文件并检查')
        return raw

    def fetch(self, url: str, label: str, *, refresh: bool = False, fred_key: str | None = None) -> dict:
        """至多重试一次；累计最多十次重试，失败和转跳均消费总额度。"""
        _url(url)
        if not re.fullmatch(r'[a-zA-Z0-9_-]+', label):
            raise YieldError('下载名称不正确')
        with self._lock():
            ledger = self.read()
            same = [a for a in ledger['attempts'] if a['url'] == url]
            if not refresh:
                complete = [a for a in same if a['state'] == 'complete']
                if complete:
                    self.raw(complete[-1])
                    return complete[-1]
            # 上次中断或失败也占用尝试；续跑不能规避同一资源两次上限。
            failures = 0
            for item in reversed(same):
                if item['state'] == 'complete':
                    break
                failures += 1
            for retry in range(failures, 2):
                used = ledger['prior_document_queries'] + len(ledger['attempts'])
                if used >= ledger['limit']:
                    raise YieldError('已到本次100次请求上限，请先取得新授权')
                retries = sum(bool(a.get('retry')) for a in ledger['attempts'])
                if retry and retries >= 10:
                    raise YieldError('已到十次累计重试上限，请先取得新授权')
                item = {'url': url, 'label': label, 'started_at': _time(), 'state': 'started', 'retry': bool(retry)}
                ledger['attempts'].append(item); self._save(ledger)
                try:
                    raw, content_type = request(url, fred_key=fred_key)
                    identity = hashlib.sha256(raw).hexdigest()
                    name = identity + '.raw'
                    path = self.root / name
                    if path.exists():
                        if path.is_symlink() or path.read_bytes() != raw:
                            raise YieldError('原件冲突，请保留现场检查')
                    else:
                        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
                        with os.fdopen(descriptor, 'wb') as stream:
                            stream.write(raw); stream.flush(); os.fsync(stream.fileno())
                    item.update(state='complete', status=200, file=name, sha256=identity,
                                bytes=len(raw), content_type=content_type, retrieved_at=_time())
                    self._save(ledger)
                    return item
                except urllib.error.HTTPError as error:
                    item.update(state='failed', error='HTTP ' + str(error.code))
                except (OSError, YieldError, ValueError) as error:
                    item.update(state='failed', error=type(error).__name__)
                item['retrieved_at'] = _time(); self._save(ledger)
                if retry == 0:
                    time.sleep(1)
            raise YieldError('下载失败，已用完该资源的两次尝试；成功原件已保留，事实库未写入')


def treasury_url(period: str) -> str:
    """财政部名义收益率按年或月的公开原表，不选择其他利率系列。"""
    if not re.fullmatch(r'\d{4}(?:\d{2})?', period):
        raise YieldError('下载期间须为年份或年月')
    key = 'field_tdr_date_value_month' if len(period) == 6 else 'field_tdr_date_value'
    return 'https://home.treasury.gov/resource-center/data-chart-center/interest-rates/pages/xml?' + urllib.parse.urlencode({'data': 'daily_treasury_yield_curve', key: period})


def fred_url(series: str, start: str, end: str) -> str:
    from .model import day, START
    day(start); day(end)
    if series not in ('DGS10', 'DGS30') or not START <= start <= end:
        raise YieldError('FRED期间或序列超出范围')
    return 'https://fred.stlouisfed.org/graph/fredgraph.csv?' + urllib.parse.urlencode({'id': series, 'cosd': start, 'coed': end})


def fred_api_url(series: str, start: str, end: str) -> str:
    """生成可留档的公开参数部分；密钥只在发出请求时加入。"""
    fred_url(series, start, end)
    return 'https://api.stlouisfed.org/fred/series/observations?' + urllib.parse.urlencode({
        'series_id': series, 'observation_start': start, 'observation_end': end,
        'file_type': 'json', 'limit': 100000, 'sort_order': 'asc'})


def private_key(path: Path) -> str:
    """只读调用者指定的本人私有文件，缺密钥时不发送请求。"""
    try:
        if path.is_symlink() or path.stat().st_mode & 0o077 or path.stat().st_uid != os.getuid():
            raise YieldError('FRED配置必须是本人可读写的私有普通文件')
        value = json.loads(path.read_text()).get('fred_api_key')
    except (OSError, ValueError) as error:
        raise YieldError('FRED私有配置不存在或格式不正确') from None
    if not isinstance(value, str) or re.fullmatch(r'[a-zA-Z0-9]{32}', value) is None:
        raise YieldError('尚未配置有效FRED密钥；请在私有配置填写，不要发送到聊天或日志')
    return value
