"""量额有限取数：固定URL、不跟随跳转、持久预留预算，失败不退预算。"""
from __future__ import annotations

from contextlib import nullcontext
from contextvars import ContextVar
from datetime import datetime, timezone
from http.client import IncompleteRead
from ssl import SSLError
from urllib.parse import urlsplit
from pathlib import Path
from threading import Event
from time import monotonic
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from pmi.market_data.storage.database import Database
from pmi.market_data.storage.tasks import task_writer
from pmi.market_data.storage import state as states
from .model import ActivityError, MAX_BYTES, MARKET_MAX_BYTES, THREE_SOURCE_KEYS, Options, Original, canonical, load, rule
from .sources import url, market_url, parse_index
from pmi.market_data.periodic_budget import Lease
from .. import run_log
from ..overview_transport import retry_after, retry_delay


_STREAM = ContextVar('daily_stream', default=None)


class DailyStream:
    """一个站点一条可复用连接。按发送时刻平滑大批请求，单日更新无需预等。"""
    def __init__(self, market, cancel, count):
        self.market, self.cancel, self.count = market, cancel, count
        self.session = None
        self.last_start = None
        self.sent = 0

    def __enter__(self):
        if self.count > 1:
            import requests
            self.session = requests.Session()
        return self

    def __exit__(self, *_):
        if self.session:
            self.session.close()

    def obtain(self, day, options, lease):
        if self.last_start is not None:
            interval = 0.35
            if self.market == 'szse' and self.count > 45:
                interval = 8 if self.sent % 40 == 0 else 1.2
            delay = max(0, self.last_start + interval - monotonic())
            if delay > 0 and self.cancel.wait(delay):
                raise ActivityError('activity_cancelled')
        self.last_start = monotonic()
        self.sent += 1
        token = _STREAM.set(self.session)
        try:
            return fetch(self.market+'-a-json', [day], options, self.cancel, lease=lease)
        finally:
            _STREAM.reset(token)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ActivityError('source_redirect_rejected')


def _budget(options: Options, attempts: int, count: int, *, write: bool) -> None:
    """既有额度保存在同一库；只改已授权周期，不通过迁址初始化额度。"""
    database = Database(options.root)
    if options.budget_ledger != database.path:
        raise ActivityError('activity_budget_invalid')
    info = database.path.stat()
    if (info.st_dev, info.st_ino) != options.ledger_identity:
        raise ActivityError('activity_budget_invalid')
    with (task_writer(options.root) if write else nullcontext()):
        with (database.transaction() if write else database.read()) as connection:
            ledger = states.read(connection, 'activity', 'network-budget')
            if (not isinstance(ledger, dict) or set(ledger) != {'cycle', 'attempts', 'bytes', 'limit_attempts', 'limit_bytes'}
                    or ledger['cycle'] != options.budget_cycle):
                raise ActivityError('activity_budget_invalid')
            if any(type(ledger[k]) is not int or ledger[k] < 0 for k in ('attempts', 'bytes', 'limit_attempts', 'limit_bytes')):
                raise ActivityError('activity_budget_invalid')
            if ledger['attempts'] + attempts > min(options.max_attempts, ledger['limit_attempts']) or ledger['bytes'] + count > min(options.max_bytes, ledger['limit_bytes']):
                raise ActivityError('activity_budget_exhausted')
            if write:
                ledger['attempts'] += attempts
                ledger['bytes'] += count
                states.write(connection, 'activity', 'network-budget', ledger)


def preflight(options: Options, attempts: int, count: int, lease: Lease | None = None) -> None:
    """整批余额预检；不足时零网络，实际扣额仍逐请求持锁执行。"""
    if attempts < 0 or count < 0 or (attempts > 2200 and not (lease and lease.manual_overview)):
        raise ActivityError('activity_budget_exhausted')
    if lease is not None:
        lease.ensure()
        return
    if attempts:
        _budget(options, attempts, count, write=False)


def reserve(options: Options, limit: int = MAX_BYTES) -> None:
    """按固定来源响应硬限预留，不退款；无来源参数的既有调用仍扣1MiB。"""
    if limit not in (MAX_BYTES, MARKET_MAX_BYTES):
        raise ActivityError('activity_budget_invalid')
    _budget(options, 1, limit, write=True)


def earlier_quantity(index, span, options: Options, cancel: Event):
    """无周期租约的单项更新沿用量额账本，只能补登记的深市旧日量额。"""
    from ..index_series_fetch import _transfer
    from ..index_series_contract import source_url
    from ..overview_klines import exchange
    if exchange(index) != 'szse' or index.index_id not in options.write_series:
        raise ActivityError('activity_update_disabled', 403)
    target = source_url(index, 'eastmoney', span)
    if cancel.wait(1):
        raise ActivityError('activity_cancelled')
    reserve(options)
    return _transfer(index, 'eastmoney', span, {'url': target, 'started_at': datetime.now(timezone.utc).isoformat()}, cancel)


def fetch(series: str, dates: list[str], options: Options, cancel: Event, *, lease: Lease | None = None,
          history_batch_paced: bool = False) -> Original:
    """手动更新只补试暂时断连的同一缺口。拒绝、重定向、正文超限或校验不符不会换源。"""
    if not rule(series).admitted:
        raise ActivityError('source_unverified')
    if series in THREE_SOURCE_KEYS:
        from .three_market import daily_url
        if len(dates) != 1:
            raise ActivityError('source_date_mismatch')
        target = daily_url(series.split('-')[0], dates[0])
        limit = MARKET_MAX_BYTES
    else:
        target = market_url(series, dates[0]) if series == "sse" and len(dates) == 1 else url(series, dates)
        limit = MAX_BYTES
    # 显式历史工具仍由其批次调度，日常更新不再每次预等一分钟。
    if type(history_batch_paced) is not bool or (history_batch_paced and (series != 'bse-a-json' or lease is not None)):
        raise ActivityError('invalid_history_pacing')
    wait = 0 if history_batch_paced or series == 'bse-a-json' or (lease and lease.manual_overview) else 1
    if cancel.wait(wait):
        raise ActivityError('activity_cancelled')
    headers = {'Accept': 'application/json', 'User-Agent': 'TheWolf/0.1', 'Accept-Encoding': 'identity'}
    if series in ('sse', 'sse-a-json'):
        headers['Referer'] = 'https://www.sse.com.cn/market/stockdata/overview/day/' + (
            'index_his.shtml' if dates[0] <= '2021-12-24' else '')
    elif series == 'szse-a-json':
        headers['Referer'] = 'https://www.szse.cn/market/overview/index.html'
    elif series == 'bse-a-json':
        headers['Referer'] = 'https://www.bse.cn/static/statisticdata.html'
    mime = ('text/html', 'text/plain', 'application/json') if series in THREE_SOURCE_KEYS else ('application/json',)
    attempt = 0
    with run_log.fields(host=urlsplit(target).hostname, kind=series if series in THREE_SOURCE_KEYS else 'volume',
                        first=dates[0], last=dates[-1]):
        while True:
            if cancel.is_set():
                raise ActivityError('activity_cancelled')
            attempt += 1
            identifier = lease.charge(target, limit) if lease else reserve(options, limit)
            content = bytearray()
            start = monotonic()
            started = datetime.now(timezone.utc).isoformat()
            success, delay = False, None
            run_log.event('source.send', attempt=attempt)
            try:
                _read(target, headers, mime, content, limit, cancel)
                item = Original(rule(series).source, bytes(content), target, started, datetime.now(timezone.utc).isoformat())
                run_log.event('source.received', attempt=attempt, bytes=len(content), elapsed_ms=round((monotonic()-start)*1000))
                if lease and lease.manual_overview and series in THREE_SOURCE_KEYS:
                    from .three_market import original_parts
                    # 只有格式、来源、日期都通过的空报表才可能是迟发，错日和错标的直接失败。
                    if not original_parts(item, item.source, dates[0]):
                        raise ActivityError('source_not_ready')
                if (lease and lease.manual_overview and item.source == 'cnindex-raw' and len(dates) == 1
                        and not parse_index(series, item, dates, check_empty=True)):
                    run_log.event('activity.pending', asset=series, status=200, count=0)
                    raise ActivityError('close_not_ready')
                success = True
                return item
            except ActivityError as error:
                status = vars(error).get('upstream_status')
                delay = retry_delay(lease, attempt, error.code, status, vars(error).get('retry_after'),
                                    bulk=_STREAM.get() is not None)
                run_log.event('source.failed', error=error, attempt=attempt, elapsed_ms=round((monotonic()-start)*1000))
                if delay is None:
                    if error.code == 'source_not_ready':
                        # 保留空报表作缺失依据，不能按零成交或已补齐发布。
                        return item
                    raise
            finally:
                if lease:
                    lease.settle(identifier, len(content) if len(content) <= limit else None, success, retry=delay is not None)
            run_log.event('source.retry', attempt=attempt+1, wait_ms=round(delay*1000))
            if cancel.wait(delay):
                raise ActivityError('activity_cancelled')


def _read_stream(session, target, headers, mime, content, limit, cancel):
    """批量日报复用 HTTPS，保留身份、大小、重定向、完整性与超时边界。"""
    import requests
    deadline = monotonic() + 60
    try:
        with session.get(target, headers=headers, timeout=(7, 20), allow_redirects=False, stream=True) as response:
            if response.status_code != 200:
                error = ActivityError('source_http_rejected')
                error.upstream_status = response.status_code
                error.retry_after = retry_after(response.headers)
                raise error
            if (response.url != target or response.headers.get('Content-Type', '').partition(';')[0].strip().lower() not in mime
                    or response.headers.get('Content-Encoding', 'identity').lower() not in ('', 'identity')):
                raise ActivityError('invalid_source_response')
            size = response.headers.get('Content-Length')
            if size is not None and (not size.isascii() or not size.isdecimal() or len(size) > 20 or int(size) > limit):
                raise ActivityError('source_size_exceeded')
            for chunk in response.iter_content(8192):
                if cancel.is_set():
                    raise ActivityError('activity_cancelled')
                if monotonic() > deadline:
                    raise ActivityError('source_deadline_exceeded')
                content.extend(chunk)
                if len(content) > limit:
                    raise ActivityError('source_size_exceeded')
            if size is not None and len(content) != int(size):
                raise ActivityError('source_incomplete_body')
            if not content.strip():
                raise ActivityError('source_empty_body')
    except requests.exceptions.SSLError as exc:
        raise ActivityError('source_tls_error') from exc
    except requests.Timeout as exc:
        raise ActivityError('source_timeout') from exc
    except requests.exceptions.ChunkedEncodingError as exc:
        raise ActivityError('source_incomplete_body') from exc
    except requests.RequestException as exc:
        raise ActivityError('source_network_error') from exc


def _read(target, headers, mime, content, limit, cancel):
    session = _STREAM.get()
    if session is not None:
        return _read_stream(session, target, headers, mime, content, limit, cancel)
    deadline = monotonic() + 60
    try:
        with build_opener(NoRedirect()).open(Request(target, headers=headers), timeout=15) as response:
            if response.status != 200 or response.geturl() != target or response.headers.get_content_type() not in mime:
                raise ActivityError('invalid_source_response')
            length = response.headers.get("Content-Length")
            if length is not None:
                if not length.isascii() or not length.isdecimal() or len(length) > 20:
                    raise ActivityError('invalid_source_response')
                length = int(length)
                if length > limit:
                    raise ActivityError('source_size_exceeded')
            while True:
                if cancel.is_set():
                    raise ActivityError('activity_cancelled')
                if monotonic() > deadline:
                    raise ActivityError('source_deadline_exceeded')
                chunk = response.read(min(65536, limit + 1 - len(content)))
                if not chunk:
                    break
                content.extend(chunk)
                if len(content) > limit:
                    raise ActivityError('source_size_exceeded')
            if length is not None and length != len(content):
                raise ActivityError('source_incomplete_body')
            if not content.strip():
                raise ActivityError('source_empty_body')
    except HTTPError as exc:
        error = ActivityError('source_http_rejected')
        error.upstream_status = exc.code
        error.retry_after = retry_after(exc.headers)
        exc.close()
        raise error from exc
    except (OSError, IncompleteRead) as exc:
        cause = exc.reason if isinstance(exc, URLError) else exc
        if isinstance(cause, SSLError):
            code = 'source_tls_error'
        elif isinstance(cause, TimeoutError):
            code = 'source_timeout'
        elif isinstance(cause, (ConnectionError, IncompleteRead)):
            code = 'source_disconnected'
        else:
            code = 'source_network_error'
        raise ActivityError(code) from exc
