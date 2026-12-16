"""目录与单股资料的来源边界。只使用本机指定的发行目录及其中明确列出的对象。"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from email.utils import parsedate_to_datetime
from http.client import HTTPException, HTTPSConnection, IncompleteRead, RemoteDisconnected
import errno
import hashlib
import json
import os
from pathlib import Path
import subprocess
import socket
from select import select
from tempfile import TemporaryFile
from threading import Lock
from time import monotonic, sleep, time
import re
import unicodedata
from urllib.error import URLError, HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler, HTTPSHandler
from zoneinfo import ZoneInfo

from pmi.market_data.history_config import history_start, history_years
from pmi.market_data import _code_root, run_log
from pmi.market_data.storage.database import location

SHANGHAI = ZoneInfo("Asia/Shanghai")
KINDS = ("prices", "finance", "annual", "interim")
STOCK_ID = re.compile(r"[0-9]{6}\.(SH|SZ|BJ)")
MAX_FILE = 32 * 1024 * 1024
TRANSFER_TIMEOUT_SECONDS = 90
RETIRED_SZSE_CHART_PATH = "/api/market/ssjjhq/getHistoryData"


class StockError(Exception):
    """可向页面公开的错误，不暴露私有输入路径。"""

    def __init__(self, code: str, message: str, status: int = 409, *, upstream_status: int | None = None,
                 transient=False, retry_after=None, connection_failure=False):
        self.code, self.message, self.status = code, message, status
        self.upstream_status = upstream_status
        self.transient = transient or upstream_status in (408, 500, 502, 503, 504)
        self.retry_after = retry_after
        self.connection_failure = connection_failure
        super().__init__(message)

    @property
    def stops_source(self):
        return (self.code in ("stock_connection_paused", "stock_source_paused", "stock_budget")
                or self.upstream_status in (401, 403, 429))


def network_error(exc, code="stock_material_unavailable", label="来源"):
    """只保留可公开的错误类型，含证书的请求地址不进入回执。"""
    if isinstance(exc, HTTPError):
        hint = (exc.headers.get("Retry-After") or "").strip() if exc.headers else ""
        delay = None
        if hint:
            try:
                delay = int(hint) if hint.isascii() and hint.isdecimal() else max(0, parsedate_to_datetime(hint).timestamp() - time())
            except (TypeError, ValueError, OverflowError, OSError):
                pass
        exc.close()
        return StockError(code, f"{label}返回 HTTP {exc.code}", upstream_status=exc.code,
                          transient=exc.code == 429 and delay is not None, retry_after=delay)
    cause = exc.reason if isinstance(exc, URLError) else exc
    if isinstance(cause, TimeoutError):
        return StockError(code, f"{label}文件暂时无法取得（网络读取超时）", transient=True, connection_failure=True)
    transient = (isinstance(cause, (TimeoutError, RemoteDisconnected, ConnectionError, IncompleteRead))
                 or getattr(cause, "errno", None) in (errno.ENETUNREACH, errno.EHOSTUNREACH, errno.ETIMEDOUT, socket.EAI_AGAIN))
    return StockError(code, f"{label}连接失败（{type(cause).__name__}）", transient=transient, connection_failure=transient)


@dataclass
class _Connection:
    failures: int = 0
    retry_at: float = 0


@dataclass
class _HostConnection:
    lock: Lock = field(default_factory=Lock)
    channels: dict[str, _Connection] = field(default_factory=lambda: defaultdict(_Connection))


class SourceRequests:
    """同一任务只有一层重试。较长的来源限流直接暂缓，保留给下一次获准的更新。"""
    CAPITAL_LIMIT = 5
    CONNECTION_LIMIT = 5
    CONNECTION_COOLDOWN = 8
    _connections = defaultdict(_HostConnection)
    _cooldowns = {}
    _lock = Lock()
    _order = ContextVar("source_request_order", default=None)

    @staticmethod
    @contextmanager
    def order():
        """一笔控制台或个股订单可创建多个读取器，共用本单的暂停和探测记录。"""
        token = SourceRequests._order.set(SourceRequests._order.get() or ({}, set(), {}))
        try:
            yield
        finally:
            SourceRequests._order.reset(token)

    def __init__(self, stop=None, *, store=None, check_writes=None):
        self.stop, self.store, self.check_writes = stop, store, check_writes
        self.loaded_hosts = set()
        self.paused, self.probed, self.capital_sends = self._order.get() or ({}, set(), {})
        self.exhausted = {}

    @classmethod
    def capital_remaining(cls, sid):
        order = cls._order.get()
        return cls.CAPITAL_LIMIT - (order[2].get(sid, 0) if order else 0)

    def wait(self, delay):
        if self.stop is None:
            sleep(delay)
        elif self.stop.wait(delay):
            raise InterruptedError("下载已取消")

    def retry_deadline(self, host, delay=None):
        key = (str(self.store.db.root) if self.store else None, host)
        state = "source-retry-after:" + host
        until = 0
        if delay:
            until = min(253402300799, int(time()) + min(delay, 253402300799) + 1)
            if self.store:
                def save(c):
                    if self.check_writes:
                        self.check_writes()
                    deadline = max(until, self.store.read(c, state) or 0)
                    self.store.write(c, state, deadline)
                    return deadline
                until = self.store.save_response(save)
        elif self.store and host not in self.loaded_hosts:
            with self.store.db.read() as c:
                until = self.store.read(c, state) or 0
            self.loaded_hosts.add(host)
        with self._lock:
            if until:
                self._cooldowns[key] = max(until, self._cooldowns.get(key, 0))
            return self._cooldowns.get(key, 0)

    def _check_stop(self):
        if self.stop is not None and self.stop.is_set():
            raise InterruptedError("下载已取消")

    def _attempt(self, host, lock, connection, channel_key, send, reserve):
        # 一个主机同一时间只准入一次发送。不同主机独立，等待退避时释放主机锁。
        while not lock.acquire(timeout=0.2):
            self._check_stop()
        try:
            self._check_stop()
            deadline = self.retry_deadline(host)
            remaining = deadline - time()
            if remaining > 30:
                raise StockError("stock_source_paused", "来源要求稍后再访问", retry_after=remaining)
            if remaining > 0:
                self.wait(remaining)
                self._check_stop()
                extended = self.retry_deadline(host)
                if extended > deadline and extended > time():
                    raise StockError("stock_source_paused", "来源延长了等待时间，本轮暂缓访问",
                                     retry_after=extended - time())
            probe = connection.retry_at != 0
            if probe and (monotonic() < connection.retry_at or channel_key in self.probed):
                raise StockError("stock_connection_paused", "来源连接暂缓，未发送，剩余范围待补")
            if reserve:
                reserve()
            try:
                result = send()
            except InterruptedError:
                raise
            except (StockError, OSError, URLError, IncompleteRead) as exc:
                error = exc if isinstance(exc, StockError) else network_error(exc)
                failed_on_wire = error.connection_failure or error.upstream_status is not None
                if probe and failed_on_wire:
                    self.probed.add(channel_key)
                if error.retry_after or error.upstream_status == 429 and error.retry_after is None:
                    self.retry_deadline(host, error.retry_after or 60)
                if error.connection_failure:
                    connection.failures += 1
                    if connection.failures >= self.CONNECTION_LIMIT:
                        connection.retry_at = monotonic() + self.CONNECTION_COOLDOWN
                        error = StockError("stock_connection_paused", error.message + "。来源连续断连，本轮暂缓该接口")
                elif error.upstream_status is not None:
                    connection.failures = 0
                    connection.retry_at = 0
                if probe and failed_on_wire and error.code != "stock_input_invalid":
                    connection.retry_at = monotonic() + self.CONNECTION_COOLDOWN
                    if not error.stops_source:
                        error = StockError("stock_source_paused", error.message + "。恢复探测未成功，本轮暂缓该来源",
                                           upstream_status=error.upstream_status, retry_after=error.retry_after)
                    self.paused[channel_key] = error
                raise error from None
            if probe:
                self.probed.add(channel_key)
            connection.failures = 0
            connection.retry_at = 0
            return result
        finally:
            lock.release()

    def run(self, host, send, *, reserve=None, attempts=5, key=None, channel="default", pending=None):
        attempts = min(attempts, 5)
        scope = (str(self.store.db.root) if self.store else None, host)
        channel_key = host, channel
        # 连接故障只暂停对应接口。发送互斥及服务器明确的 Retry-After 仍对整站生效。
        with self._lock:
            site = self._connections[scope]
            connection = site.channels[channel]
        for attempt in range(attempts):
            self._check_stop()
            if host in self.paused:
                raise self.paused[host]
            if channel_key in self.paused:
                raise self.paused[channel_key]
            if key is not None and key in self.exhausted:
                raise self.exhausted[key]
            # 前一单触发的断连冷却只需等一次。休眠期间不占来源锁，醒后仍在锁内复核并限一次探测。
            remaining = connection.retry_at - monotonic() if connection.retry_at else 0
            if remaining > 0 and channel_key not in self.probed and self.stop is not None:
                run_log.event("source.cooldown", host=host, wait_ms=round(remaining * 1000))
                self.wait(remaining)
            started = monotonic()
            try:
                response = self._attempt(host, site.lock, connection, channel_key, send, reserve)
                run_log.event("source.received", host=host, attempt=attempt+1,
                              bytes=len(response) if isinstance(response, bytes) else None,
                              elapsed_ms=round((monotonic()-started)*1000))
                if pending is None or not pending(response):
                    return response
                # 当日空表与网络重试共用同一发送预算。最后一次仍为空时交回业务层记录缺日。
                run_log.event("source.pending", host=host, attempt=attempt+1, code="not_published")
                if attempt + 1 == attempts:
                    return response
                wait = 0.5 * 2**attempt
            except StockError as error:
                run_log.event("source.failed", host=host, attempt=attempt+1, error=error,
                              elapsed_ms=round((monotonic()-started)*1000))
                if host in self.paused or error.code in ("stock_connection_paused", "stock_source_paused"):
                    raise
                interval = 0.5 * 2**attempt
                wait = max(interval, error.retry_after or 0)
                if (error.upstream_status == 429 and (not error.transient or attempt + 1 == attempts)
                        or error.retry_after is not None and (wait > 30 or attempt + 1 == attempts)):
                    self.paused[host] = error
                    raise
                if not error.transient or attempt + 1 == attempts:
                    if key is not None:
                        self.exhausted[key] = StockError(error.code, error.message, error.status,
                                                         upstream_status=error.upstream_status)
                    raise
            run_log.event("source.retry", host=host, attempt=attempt+2, wait_ms=round(wait*1000))
            self.wait(wait)


def invalid(message: str = "资料格式或期间无法核对") -> StockError:
    return StockError("stock_input_invalid", message)


def decode(raw: bytes, *, parse_float=float) -> dict:
    def unique(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise invalid("来源含重复字段")
        return result

    try:
        result = json.loads(raw, object_pairs_hook=unique, parse_float=parse_float)
    except (UnicodeError, ValueError, RecursionError) as exc:
        raise invalid() from exc
    if not isinstance(result, dict):
        raise invalid()
    return result


def local_bytes(path: Path, limit: int) -> bytes:
    """有界读取受控文件，只接受真实的本地文件，目录读取不发起网络请求。"""
    info = location(path)
    if info.st_size > limit:
        raise invalid("资料超过本次允许的大小")
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as stream:
        opened = os.fstat(stream.fileno())
        if (info.st_dev, info.st_ino) != (opened.st_dev, opened.st_ino):
            raise invalid("资料在读取中发生变化")
        raw = stream.read(limit + 1)
    after = location(path)
    if (after.st_ino, after.st_mtime_ns, len(raw)) != (info.st_ino, info.st_mtime_ns, info.st_size):
        raise invalid("资料在读取中发生变化")
    return raw


def day(value: str) -> date:
    try:
        result = date.fromisoformat(value)
        if result.isoformat() != value:
            raise ValueError
        return result
    except (ValueError, TypeError) as exc:
        raise invalid("资料日期无效") from exc


def price_start(as_of: date) -> date:
    # 保持股票按目标收盘日向前的开闭区间 (D−N年, D]。
    return history_start(as_of) + timedelta(days=1)


def exchange_sessions(market: str, first: date, last: date) -> list[str] | None:
    from pmi.market_data.index_history_calendar import period_calendar
    from pmi.market_data.overview_policy import HISTORY_CALENDAR
    if market == "BJ":
        from pmi.market_data.activity.three_market import bse_dates
        from pmi.market_data.activity.model import ActivityError
        try:
            return bse_dates(str(first), str(last + timedelta(days=1)))
        except ActivityError:
            return None
    sessions = []
    cursor = first
    while cursor <= last:
        end = min(last, cursor + timedelta(days=30))
        group = period_calendar(cursor, end, HISTORY_CALENDAR)
        if group is None:
            return None
        sessions.extend(group)
        cursor = end + timedelta(days=1)
    return sessions


def identity(record: dict) -> dict:
    """从市场加代码确定唯一身份，保留前导零及来源提供的已核对缩写。"""
    stock_id, name, pinyin = record["id"], record["name"], record.get("pinyin")
    if not isinstance(stock_id, str) or not STOCK_ID.fullmatch(stock_id):
        raise invalid("股票市场或代码无效")
    if not isinstance(name, str) or not name.strip() or name != name.strip() or len(name) > 80:
        raise invalid("股票名称无效")
    if pinyin is not None and (
        not isinstance(pinyin, str) or not re.fullmatch("[A-Za-z0-9]{1,80}", pinyin)
    ):
        raise invalid("目录拼音缩写无效")
    return {"id": stock_id, "code": stock_id[:6], "market": stock_id[7:], "name": name, "pinyin": pinyin}


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class _ReportHTTPS(HTTPSHandler):
    """同一批次只保留一条直连。代理仍用标准处理器，所有重试都由 SourceRequests 计数。"""

    connection = None

    def https_open(self, req):
        if (req.host != urlsplit(req.full_url).netloc or req.has_proxy()
                or req.has_header("Proxy-authorization")):
            return super().https_open(req)
        if self.connection is None or self.connection.timeout != req.timeout:
            self.close()
            self.connection = HTTPSConnection(req.host, timeout=req.timeout, context=self._context)
        self.connection.request("GET", req.selector, headers=dict(req.header_items()))
        response = self.connection.getresponse()
        response.url, response.msg = req.full_url, response.reason
        return response

    def close(self):
        if self.connection is not None:
            self.connection.close()
            self.connection = None


_report_batch = ContextVar("stock_report_batch", default=None)


@contextmanager
def report_connection(endpoint):
    """限定在本单指定的报表 GET，股本、公告及其他来源不共享连接。"""
    handler = _ReportHTTPS()
    token = _report_batch.set((endpoint, handler, build_opener(_NoRedirect, handler)))
    try:
        yield
    finally:
        _report_batch.reset(token)
        handler.close()


@contextmanager
def _open_response(request, timeout):
    batch = _report_batch.get()
    if batch and request.get_method() == "GET" and request.full_url.partition("?")[0] == batch[0]:
        _, handler, opener = batch
    else:
        handler, opener = None, build_opener(_NoRedirect)
    try:
        with opener.open(request, timeout=timeout) as response:
            yield response
    except Exception:
        # 超限、半包、HTTP 错误和取消均不复用原套接字，避免残余字节影响下一日。
        if handler is not None:
            handler.close()
        raise


@dataclass(frozen=True)
class StockSource:
    """只接收配置文件指定的来源目录。网络对象须与固定域名、摘要和授权次数同时匹配。"""

    root: Path
    daily_at: str | None = None
    hosts: tuple[str, ...] = ()
    before_send: Callable[[str], None] | None = None

    def __post_init__(self):
        location(self.root, directory=True)
        if self.daily_at is not None and not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", self.daily_at):
            raise ValueError("股票目录更新时间无效")
        if any(not isinstance(host, str) or not re.fullmatch(r"[a-z0-9.-]+", host) for host in self.hosts):
            raise ValueError("股票来源域名无效")

    def config_identity(self) -> str:
        return hashlib.sha256(
            json.dumps([str(self.root), self.daily_at, sorted(self.hosts)]).encode()
        ).hexdigest()

    def check_url(self, url: str) -> None:
        u = urlsplit(url)
        if u.hostname == "www.szse.cn" and u.path == RETIRED_SZSE_CHART_PATH:
            raise invalid("深交所旧个股走势图接口已停用，日行情使用证券历史行情报表")
        if (
            u.scheme != "https"
            or u.hostname not in self.hosts
            or u.username
            or u.password
            or (u.port not in (443, None) and not (u.netloc == "yunhq.sse.com.cn:32042"
                                                    and re.fullmatch(r"/v1/sh1/dayk/[0-9]{6}", u.path)))
        ):
            raise invalid("网络来源未获本配置允许")

    def catalog(self, today: date) -> dict:
        from .catalog import read_catalog

        return read_catalog(self.root, today)

    def plan(self, stock_id: str, as_of: date, pinned: str | None = None, *, catalog_member=False) -> dict:
        """预览只读本地范围。市场资料在点击后逐项定位，已有单股清单仍按原额度核对。"""
        if not STOCK_ID.fullmatch(stock_id):
            raise invalid()
        from .market_sources import market_scope

        scope = market_scope(self.root, stock_id, as_of, pinned, hosts=self.hosts, catalog_member=catalog_member)
        try:
            plan = decode(local_bytes(self.root / stock_id / "plan.json", 2 * 1024 * 1024))
        except FileNotFoundError:
            return scope
        plan.pop("market", None)  # 市场批次标识只能由本地服务从已登记来源生成。
        if (pinned or scope["configured"]) and plan.get("as_of") != scope["as_of"]:
            return scope
        if (
            plan.get("stock_id") != stock_id
            or day(plan["as_of"]) > as_of
            or not isinstance(plan.get("parts"), dict)
        ):
            raise invalid("下载清单的股票或截至日期与本次范围不一致")
        as_of = day(plan["as_of"])
        if set(plan["parts"]) - set(KINDS):
            raise invalid()
        quota = plan.get("max_requests", 0)
        if type(quota) is not int or not 0 <= quota <= 1000:
            raise invalid("本次网络请求额度无效")
        try:
            index = self.disclosures(stock_id, as_of)
        except (ValueError, StockError, TypeError, KeyError, OSError):
            index = None
        clean, issues = {}, {}
        for kind, spec in plan["parts"].items():
            try:
                self.check_part(stock_id, as_of, kind, spec, plan, index)
                clean[kind] = spec
            except StockError as exc:
                issues[kind] = exc.message
            except (ValueError, TypeError, KeyError, OSError, AttributeError):
                issues[kind] = "本项资料清单无法核对"
        return dict(plan, parts=clean, issues=issues)

    def disclosures(self, sid: str, as_of: date) -> tuple[list[dict], set[str]]:
        """使用在资料清单外核对的公开披露索引，识别最新报告及其原件。"""
        index = decode(local_bytes(self.root / sid / "disclosures.json", 2 * 1024 * 1024))
        return self.check_disclosures(index, sid, as_of)

    @staticmethod
    def check_disclosures(index: dict, sid: str, as_of: date) -> tuple[list[dict], set[str]]:
        if index["stock_id"] != sid or day(index["as_of"]) != as_of:
            raise invalid()
        endings = {"annual": (12, 31), "interim": (6, 30), "q1": (3, 31), "q3": (9, 30)}
        reports = []
        hashes = {}
        editions = {}
        issues = set()
        for row in index["reports"]:
            if not isinstance(row, dict) or row.get("kind") not in endings:
                raise invalid("正式披露索引中存在无法分类的报告")
            kind = row["kind"]
            try:
                end, disclosed = day(row["period_end"]), day(row["published_at"])
                evidence = urlsplit(row["evidence"])
                if (
                    row["stock_id"] != sid
                    or (end.month, end.day) != endings[kind]
                    or end > disclosed
                    or not re.fullmatch("[0-9a-f]{64}", row["sha256"])
                    or not evidence.hostname
                    or evidence.scheme != "https"
                ):
                    raise invalid()
            except (StockError, ValueError, TypeError, KeyError, AttributeError):
                issues.add(kind)
                continue
            if disclosed > as_of:
                continue
            identity = (kind, row["period_end"])
            prior = hashes.get(row["sha256"])
            if prior and prior != identity:
                issues.update((prior[0], kind))
            hashes[row["sha256"]] = identity
            edition = (identity, row["published_at"])
            version = (row["sha256"], row.get("tables_sha256"))
            if edition in editions and editions[edition] != version:
                issues.add(kind)
            editions[edition] = version
            reports.append(row)
        return sorted(reports, key=lambda row: (row["period_end"], row["published_at"])), issues

    def check_part(self, sid: str, as_of: date, kind: str, spec: dict, plan: dict, index, *, retained_from: date | None = None) -> None:
        if (
            not isinstance(spec, dict)
            or not isinstance(spec.get("source"), str)
            or not spec["source"].strip()
        ):
            raise invalid()
        if (
            not re.fullmatch("[a-f0-9]{64}", spec.get("sha256", ""))
            or type(spec.get("bytes")) is not int
            or not 0 < spec["bytes"] <= MAX_FILE
        ):
            raise invalid("原件摘要或大小缺失")
        if ("file" in spec) == ("url" in spec):
            raise invalid("每项资料须指定一个取得位置")
        if "file" in spec and not re.fullmatch(r"[a-zA-Z0-9_-]+\.(?:pdf|json)", spec["file"]):
            raise invalid("本地来源文件名无效")
        if "url" in spec:
            self.check_url(spec["url"])
            if not plan.get("max_requests") or day(plan.get("valid_until")) < datetime.now(SHANGHAI).date():
                raise invalid("这项资料的网络额度未启用或已到期")
        if kind in ("annual", "interim"):
            end, public = day(spec["period_end"]), day(spec["published_at"])
            if (end.month, end.day) != (
                (12, 31) if kind == "annual" else (6, 30)
            ) or not end <= public <= as_of:
                raise invalid("报告期或披露时间与资料类型不符")
            if index is None:
                raise invalid("尚缺已核对的正式披露索引")
            if kind in index[1]:
                raise invalid("该类别的正式披露索引无法核对")
            reports = [r for r in index[0] if r["kind"] == kind]
            latest = max(reports, key=lambda r: (r["period_end"], r["published_at"]), default=None)
            if not latest or any(
                spec.get(key) != latest[key] for key in ("sha256", "period_end", "published_at")
            ):
                raise invalid("报告与该股最新已披露原件的摘要或期间不符")
            spec["disclosure"] = latest
        else:
            dates = spec.get("dates")
            if not isinstance(dates, list) or not dates or dates != sorted(set(dates)):
                raise invalid("缺少可核对的日期清单")
            if kind == "prices" and "price_as_of" in plan["parts"][kind]:
                closed = day(plan["parts"][kind]["price_as_of"])
                if closed > as_of:
                    raise invalid("行情截至日晚于单股任务的资料日期")
                as_of = closed
            first = price_start(as_of) if kind == "prices" else date(as_of.year - history_years(), 1, 1)
            if kind == "prices":
                if "price_from" in plan["parts"][kind]:
                    first = day(plan["parts"][kind]["price_from"])
                if retained_from is not None:
                    first = min(first, retained_from)
            ends = {date(year, 12, 31).isoformat() for year in range(as_of.year - history_years(), as_of.year)}
            if kind == "finance":
                if index is None:
                    raise invalid("尚缺已核对的正式披露索引")
                if index[1]:
                    raise invalid("财务所需的正式披露期次未能核全")
                if spec.get("listed_on") and spec.get("listing_evidence"):
                    first = max(first, day(spec["listed_on"]))
                    ends = {on for on in ends if on >= first.isoformat()}
                expected = {r["period_end"] for r in index[0] if day(r["period_end"]) >= first}
                gaps = set(spec.get("finance_gaps", {})) if "market" in plan else set()
                pending = set(spec.get("pending_reports", {})) if "market" in plan else set()
                verified = set(dates)
                if (gaps & expected or pending & (verified | gaps) or pending - (expected | ends)
                        or not ends.issubset(verified | gaps | pending) or verified != expected - pending):
                    raise invalid("财务期间与配置的完整年度及已披露各期不符")
                spec["disclosed"] = {r["period_end"]: r["published_at"] for r in index[0]}
            if kind == "prices" and (
                spec.get("coverage_start") != first.isoformat()
                or spec.get("coverage_end") != as_of.isoformat()
            ):
                raise invalid("日行情窗口与本次下载范围或目标收盘日不符")
            if kind == "prices":
                self.check_price_dates(sid, first, as_of, dates, spec)
            if any(not first <= day(value) <= as_of for value in dates):
                raise invalid("日期超出首次下载的范围")

    def expected_price_dates(self, sid: str, first: date, last: date, spec: dict) -> tuple[str, ...]:
        """按交易所日历、上市日期和有公告依据的停牌确定应有交易日。"""
        if spec.get("listed_on"):
            if not spec.get("listing_evidence"):
                raise invalid("上市日期缺少依据")
            first = max(first, day(spec["listed_on"]))
            if first > last:
                return ()
        market = sid[-2:]
        sessions = exchange_sessions(market, first, last) if market != "BJ" or spec.get("provider") == "bse-prices" else None
        if sessions is None:
            if spec.get("provider") == "bse-prices":
                raise invalid("该日期尚缺北交所完整交易日历")
            calendar = decode(local_bytes(self.root / ("calendar-" + sid[-2:] + ".json"), 2 * 1024 * 1024))
            if (
                calendar["market"] != sid[-2:]
                or day(calendar["start"]) > first
                or day(calendar["end"]) < last
                or not calendar.get("source")
            ):
                raise invalid("尚缺本市场已核对的完整交易日历")
            sessions = [d for d in calendar["dates"] if first <= day(d) <= last]
        expected = set(sessions)
        for row in spec.get("suspensions", []):
            if not row.get("evidence") or row["date"] not in expected:
                raise invalid("停牌日缺少可核对的公告或与日历不符")
            expected.remove(row["date"])
        return tuple(sorted(expected))

    def check_price_dates(self, sid: str, first: date, last: date, dates: list, spec: dict) -> None:
        expected = self.expected_price_dates(sid, first, last, spec)
        if len(dates) != len(expected) or set(dates) != set(expected):
            raise invalid("日行情交易日与上市日期、停牌记录和市场日历不符")

    def read_url(self, url: str, limit: int, *, json_body: dict | None = None, form_body: dict | None = None,
                 source_page: str | None = None,
                 total_timeout_seconds: float | None = TRANSFER_TIMEOUT_SECONDS) -> bytes:
        """按字节和空闲时限读取 HTTPS 原件；隔离调试可单独关闭累计传输时限。"""
        self.check_url(url)
        target = urlsplit(url)
        host = target.hostname
        headers = {"Accept-Encoding": "identity"}
        if host == "basic.10jqka.com.cn" and target.path == "/basicapi/operate/index/v1/product_index_query/":
            headers["User-Agent"] = "Mozilla/5.0"
        if host in {"query.sse.com.cn", "www.sse.com.cn", "static.sse.com.cn", "yunhq.sse.com.cn"}:
            headers["Referer"] = "https://www.sse.com.cn/"
        if host in {"www.szse.cn", "disc.static.szse.cn"}:
            headers["Referer"] = "https://www.szse.cn/"
        body = None
        if json_body is not None:
            if url != "https://www.szse.cn/api/disc/announcement/annList":
                raise invalid("该来源未登记公告查询请求")
            headers["Content-Type"] = "application/json"
            body = json.dumps(json_body, ensure_ascii=False).encode()
        if form_body is not None:
            from urllib.parse import urlencode
            from ..etf_query.manager import FORM_ENDPOINTS
            if json_body is not None or url not in FORM_ENDPOINTS:
                raise invalid("该来源未登记基金净值查询")
            headers["Content-Type"] = "application/x-www-form-urlencoded"
            headers["Referer"] = "https://" + host + "/"
            body = urlencode(form_body).encode()
        if source_page is not None:
            page = urlsplit(source_page)
            if page.scheme != "https" or page.netloc != target.netloc:
                raise invalid("净值请求与基金产品页来源不符")
            headers.update({"User-Agent": "TheWolf/1.0", "Accept": "application/json", "Referer": source_page})
        request = Request(url, headers=headers, data=body)
        if self.before_send:
            self.before_send(target.hostname)
        phase = "connect"
        try:
            # 交易所查询的首包和空闲读无需等到大文件的超时。总时限从连接之前算起。
            query = (host == "www.szse.cn" and target.path.startswith("/api/")
                     or host in ("query.sse.com.cn", "yunhq.sse.com.cn"))
            idle = 10 if query else 45
            idle_timeout = min(idle, total_timeout_seconds) if total_timeout_seconds else idle
            deadline = None if total_timeout_seconds is None else monotonic() + total_timeout_seconds
            with _open_response(request, idle_timeout) as response:
                phase = "read"
                length = getattr(response, "length", None)
                raw = bytearray()
                while len(raw) <= limit:
                    if deadline is not None and monotonic() > deadline:
                        raise StockError("stock_material_unavailable", "来源响应超过本次时限", transient=True, connection_failure=True)
                    chunk = response.read1(min(65536, limit + 1 - len(raw)))
                    if not chunk:
                        break
                    raw.extend(chunk)
                if type(length) is int and len(raw) < min(length, limit + 1):
                    raise IncompleteRead(b"", length - len(raw))
                if not raw.strip():
                    raise StockError("stock_material_unavailable", "来源返回空响应", transient=True,
                                     upstream_status=getattr(response, "status", None))
                if len(raw) > limit:
                    raise StockError("stock_input_invalid", "来源原件超过允许的大小",
                                     upstream_status=getattr(response, "status", None))
            return bytes(raw)
        except (OSError, URLError, HTTPException) as exc:
            failure = network_error(exc)
            failure.stage = phase
            raise failure from None

    @staticmethod
    def read_exchange_browser(url: str, limit: int, *, before_send=None) -> bytes:
        return StockSource.read_browser_document("stock_exchange_read.cjs", "交易所官网", url, limit,
                                                 before_send=before_send)

    @staticmethod
    def read_browser_document(reader: str, provider: str, url: str, limit: int, *, before_send=None) -> bytes:
        script = _code_root() / "tools" / reader
        args = ["node", str(script), url, str(limit)]
        if before_send:
            args.append("--meter")
        deadline = monotonic() + 65
        message = b""
        with TemporaryFile() as output:
            try:
                process = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=output, stderr=subprocess.PIPE, bufsize=0)
            except FileNotFoundError:
                raise StockError("stock_material_unavailable", provider + "缺少 Node 运行环境") from None
            except OSError:
                raise StockError("stock_material_unavailable", provider + "浏览器不可用") from None
            with process:
                try:
                    while True:
                        if not select([process.stderr], [], [], max(0, deadline - monotonic()))[0]:
                            raise TimeoutError
                        line = process.stderr.readline(256)
                        if not line:
                            break
                        if line == b"SEND\n" and before_send:
                            before_send()
                            process.stdin.write(b"1")
                        else:
                            message = line.strip()
                    process.wait(timeout=max(0, deadline - monotonic()))
                except (TimeoutError, subprocess.TimeoutExpired):
                    raise StockError("stock_material_unavailable", provider + "读取超时", transient=True, connection_failure=True) from None
                finally:
                    if process.poll() is None:
                        process.stdin.close()
                        try:
                            process.wait(timeout=1)
                        except subprocess.TimeoutExpired:
                            process.kill()
            if process.returncode:
                if message in (b"Playwright unavailable", b"Chrome unavailable"):
                    component = message.split()[0].decode("ascii")
                    raise StockError("stock_material_unavailable", provider + "的 " + component + " 不可用，未发送请求")
                status = re.fullmatch(rb"HTTP ([0-9]{3})(?: RETRY (.{1,50}))?", message)
                if status:
                    headers = {"Retry-After": status[2].decode("ascii")} if status[2] else {}
                    raise network_error(HTTPError("", int(status[1]), "", headers, None), label=provider)
                raise StockError("stock_material_unavailable", provider + "未能读取指定资料", transient=message == b"TEMPORARY",
                                 connection_failure=message == b"TEMPORARY")
            output.seek(0)
            raw = output.read(limit + 1)
        if not 0 < len(raw) <= limit:
            raise invalid("来源响应为空或超过本次大小范围")
        return raw

    def fetch(self, stock_id: str, spec: dict) -> bytes:
        """旧清单继续使用已固定大小和摘要的本地文件或网络对象。"""
        if "file" not in spec:
            return self.read_url(spec["url"], spec["bytes"])
        try:
            return local_bytes(self.root / stock_id / spec["file"], spec["bytes"])
        except OSError as exc:
            raise StockError("stock_material_unavailable", "来源文件暂时无法取得") from exc


def _number(value) -> Decimal:
    if not isinstance(value, str) or not re.fullmatch(r"-?\d{1,24}(?:\.\d{1,16})?", value):
        raise invalid("金融值需要带单位的十进制原值")
    try:
        return Decimal(value)
    except InvalidOperation as exc:
        raise invalid() from exc


PRICE_FIELDS = [
    ("open", "开盘", "元"),
    ("high", "最高", "元"),
    ("low", "最低", "元"),
    ("close", "收盘", "元"),
    ("volume", "成交量", "股"),
    ("amount", "成交额", "元"),
]


def source_number(value):
    """供应商的数值或数字文本，支持明确的千分位格式。"""
    if type(value) not in (Decimal, int, str) or len(str(value)) > 128:
        return None
    if isinstance(value, str):
        value = unicodedata.normalize("NFKC", value).strip()
        if re.fullmatch(r"[-+]?\d{1,3}(?:,\d{3})+(?:\.\d+)?", value):
            value = value.replace(",", "")
    try:
        result = Decimal(value)
        if result.is_finite() and abs(result.as_tuple().exponent) <= 128 and abs(result.adjusted()) <= 128:
            return result
    except InvalidOperation:
        pass
    return None


def validate_price_row(row: dict) -> None:
    vals = {key: _number(row[key]) for key, _, _ in PRICE_FIELDS}
    if (
        min(vals.values()) < 0
        or vals["low"] <= 0
        or not vals["low"]
        <= min(vals["open"], vals["close"])
        <= max(vals["open"], vals["close"])
        <= vals["high"]
        or vals["volume"] != vals["volume"].to_integral_value()
    ):
        raise invalid("行情高低价、成交量或金额无效")


def verify_material(
    raw: bytes, stock_id: str, kind: str, spec: dict, as_of: date, *, verified_prices: dict | None = None
) -> tuple[int, list[dict]]:
    """核对原件身份、日期、披露时点与单位，返回可读取的条数和最近一期原值。"""
    if len(raw) != spec["bytes"] or hashlib.sha256(raw).hexdigest() != spec["sha256"]:
        raise invalid("取得的原件大小或摘要与已核对清单不符")
    if kind in ("annual", "interim"):
        from .reports import readable_pdf

        if not readable_pdf(raw):
            raise invalid("报告原件格式无法核对")
        return 1, [
            {"label": "报告期末", "value": spec["period_end"], "unit": ""},
            {"label": "披露日", "value": spec["published_at"], "unit": ""},
        ]
    data = decode(raw)
    rows = data.get("rows")
    if (
        data.get("stock_id") != stock_id
        or data.get("kind") != kind
        or not isinstance(rows, list)
        or [r["date"] for r in rows] != spec["dates"]
    ):
        raise invalid("股票、资料类型或实际日期与清单不一致")
    if kind == "prices" and (
        data.get("currency") != "CNY"
        or data.get("volume_unit") != "股"
        or data.get("amount_unit") != "元"
        or not isinstance(data.get("price_type"), str)
        or not data["price_type"].strip()
    ):
        raise invalid("行情单位或价格口径缺失")
    display = []
    for row in rows:
        if kind == "prices":
            if verified_prices is not None and row is not rows[-1] and row == verified_prices.get(row["date"]):
                continue
            validate_price_row(row)
            display = [{"label": label, "value": row[key], "unit": unit} for key, label, unit in PRICE_FIELDS]
        else:
            if (
                spec["disclosed"].get(row["date"]) != row["published_at"]
                or not day(row["date"]) <= day(row["published_at"]) <= as_of
                or not isinstance(row.get("values"), list)
                or not row["values"]
            ):
                raise invalid("财务披露时点或指标缺失")
            display = []
            labels = set()
            for field in row["values"]:
                if (
                    not isinstance(field, dict)
                    or any(
                        not isinstance(field.get(k), str) or not field[k].strip() for k in ("label", "unit")
                    )
                    or field["label"] in labels
                ):
                    raise invalid("财务指标名称或单位无效")
                _number(field["value"])
                labels.add(field["label"])
                display.append({k: field[k] for k in ("label", "value", "unit")})
    if kind == "prices":
        display.append({"label": "价格口径", "value": data["price_type"], "unit": ""})
    return len(rows), [
        {"label": "最早一期", "value": rows[0]["date"], "unit": ""},
        {"label": "最近一期", "value": rows[-1]["date"], "unit": ""},
        *display,
    ]
