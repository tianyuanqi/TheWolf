"""指数单请求受控传输：父根持久预算、固定期限及父退出回收。"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import threading
import time
from typing import Callable, TYPE_CHECKING

if TYPE_CHECKING:
    from pmi.market_data.periodic_budget import Lease
from urllib.parse import parse_qs, urlsplit

from pmi.market_data import SnapshotError, _code_root, run_log
from pmi.market_data.overview_transport import retry_after, retry_delay
from pmi.market_data.index_catalog import IndexDefinition, get_index
from pmi.market_data.index_history_calendar import TradingRange, history_range
from pmi.market_data.overview_klines import EXCHANGE_HOSTS, OVERVIEW_IDS, exchange
from pmi.market_data.index_series_contract import Original, canonical, source_url, utc, awaiting_dates
from pmi.market_data.storage.index_store import record_network, network_entries, load_json
from pmi.market_data.read_only import checked_path, read_bytes

MAX_RESPONSE_BYTES = 1024 * 1024
MIN_HOST_INTERVAL_SECONDS = 5
DEADLINE_SECONDS = 45
_FAILURE_CODES = frozenset({"source_http_rejected", "source_encoding_rejected", "source_length_rejected",
                            "source_incomplete_body", "source_body_limit", "source_network_error",
                            "source_timeout", "source_tls_error", "source_disconnected", "source_empty_body",
                            "source_local_failure"})


@dataclass(frozen=True)
class NetworkBudget:
    """由可信门面冻结的父根累计预算；进程重启不清零。"""

    max_attempts: int = 16
    max_bytes: int = 16 * MAX_RESPONSE_BYTES
    lease: Lease | None = None
    defer_close: str | None = None

    def __post_init__(self) -> None:
        if (type(self.max_attempts) is not int or type(self.max_bytes) is not int
                or not 0 <= self.max_attempts <= 160 or not 0 <= self.max_bytes <= 160 * MAX_RESPONSE_BYTES):
            raise ValueError("invalid_index_network_budget")


class FetchInterrupted(SnapshotError):
    """所属 Runtime 停止；调用者不得开始下一个来源。"""


class PriceDatesPending(SnapshotError):
    """HTTP 请求成功且身份与格式正确，但尚未收到所需交易日。"""

    def __init__(self, source: str, window: TradingRange, missing: tuple[str, ...]):
        super().__init__("source_not_ready")
        self.code = "source_not_ready"
        self.source = source
        self.missing = missing
        self.count = len(window.dates) - len(missing)
        self.reported = window.dates[self.count - 1] if self.count else None
        self.upstream_status = 200

    def defer(self, budget: NetworkBudget) -> bool:
        """只有手动总览缺收盘日一行时，交外层在释放写锁后复查。"""
        return bool(budget.lease and budget.lease.manual_overview and self.source in ("cnindex", "sse", "szse", "eastmoney")
                    and self.missing == (budget.defer_close,))


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _entries(parent: Path) -> list[dict]:
    return network_entries(parent)


def _totals(entries: list[dict]) -> tuple[dict[str, dict], dict[str, int]]:
    attempts: dict[str, dict] = {}
    settled: dict[str, int] = {}
    for entry in entries:
        try:
            attempt_id = entry["attempt_id"]
            if not isinstance(attempt_id, str) or not attempt_id:
                raise ValueError("id")
            if entry["event"] == "attempt":
                if attempt_id in attempts or entry["reserved_bytes"] != MAX_RESPONSE_BYTES:
                    raise ValueError("reservation")
                index = get_index(entry["index_id"])
                hosts = {"csindex": "www.csindex.com.cn", "cnindex": "hq.cnindex.com.cn",
                         "eastmoney": "push2his.eastmoney.com", **EXCHANGE_HOSTS}
                allowed = index.sources + ((exchange(index),) if index.index_id in OVERVIEW_IDS else ())
                if entry["source"] not in allowed or entry["host"] != hosts[entry["source"]]:
                    raise ValueError("source")
                utc(entry["started_at"])
                attempts[attempt_id] = entry
            elif entry["event"] == "finished":
                prior = attempts[attempt_id]
                if attempt_id in settled or any(entry[key] != prior[key] for key in ("index_id", "source", "job_id")):
                    raise ValueError("settlement")
                count = entry["charged_bytes"]
                if type(count) is not int or not 0 <= count <= MAX_RESPONSE_BYTES or type(entry["success"]) is not bool:
                    raise ValueError("bytes")
                if not entry["success"] and count != MAX_RESPONSE_BYTES:
                    raise ValueError("failed_reservation")
                settled[attempt_id] = count
            else:
                raise ValueError("event")
        except (KeyError, TypeError, ValueError) as error:
            raise SnapshotError("invalid_network_ledger") from error
    return attempts, settled


def reserve(parent: Path, index: IndexDefinition, source: str, window: TradingRange, job_id: str,
            budget: NetworkBudget, stop: threading.Event) -> dict:
    """父 EX 锁内在出站前 fsync 一整响应预留，失败或中断均不返还。"""
    import uuid

    url = source_url(index, source, window)
    entries = _entries(parent)
    attempts, settled = _totals(entries)
    used = sum(settled.get(identifier, MAX_RESPONSE_BYTES) for identifier in attempts)
    if budget.lease is None and (len(attempts) >= budget.max_attempts or used + MAX_RESPONSE_BYTES > budget.max_bytes):
        raise SnapshotError("network_budget_exhausted")
    host = urlsplit(url).hostname
    same_host = [entry for entry in attempts.values() if entry["host"] == host]
    if same_host:
        stamp = datetime.fromisoformat(utc(same_host[-1]["started_at"]).replace("Z", "+00:00"))
        elapsed = (datetime.now(timezone.utc) - stamp).total_seconds()
        if elapsed < 0:
            raise SnapshotError("network_clock_regressed")
        if (not (budget.lease and budget.lease.manual_overview)
                and elapsed < MIN_HOST_INTERVAL_SECONDS and stop.wait(MIN_HOST_INTERVAL_SECONDS - elapsed)):
            raise FetchInterrupted("update_interrupted")
    if stop.is_set():
        raise FetchInterrupted("update_interrupted")
    entry = {"event": "attempt", "attempt_id": uuid.uuid4().hex, "index_id": index.index_id,
             "job_id": job_id, "source": source, "url": url, "host": host,
             "started_at": _now(), "reserved_bytes": MAX_RESPONSE_BYTES}
    if budget.lease is not None:
        if budget.lease.budget.root != parent:
            raise SnapshotError("periodic_scope_mismatch")
        entry["periodic_attempt"] = budget.lease.charge(url, MAX_RESPONSE_BYTES)
    record_network(parent, entry)
    return entry


def _reap(process: subprocess.Popen) -> None:
    """所有路径均关闭父存活管道并有界 terminate/kill/wait。"""
    try:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=1)
    finally:
        if process.stdin:
            process.stdin.close()


def fetch_bounded(parent: Path, index: IndexDefinition, source: str, window: TradingRange, job_id: str, *,
                  budget: NetworkBudget, guard: Callable[[], None] | None = None,
                  stop: threading.Event | None = None, quantity_only: bool = False) -> Original:
    """手动总览仅重试临时失败的这一个来源；每次传输单独受控并结算。"""
    if quantity_only and (source != "eastmoney" or exchange(index) != "szse"):
        raise SnapshotError("wrong_source")
    stop = stop or threading.Event()
    attempt = 0
    with run_log.fields(asset=index.index_id, kind=source, first=window.start, last=window.end,
                        host=urlsplit(source_url(index, source, window)).hostname):
        while True:
            if guard:
                guard()
            reserving = time.monotonic()
            entry = reserve(parent, index, source, window, job_id, budget, stop)
            attempt += 1
            started = time.monotonic()
            success, delay, charged = False, None, MAX_RESPONSE_BYTES
            run_log.event("source.send", attempt=attempt, wait_ms=round((started-reserving)*1000))
            try:
                item = _transfer(index, source, window, entry, stop)
                if budget.lease and budget.lease.manual_overview and not quantity_only:
                    missing = awaiting_dates(index, window, item)
                    if missing:
                        raise PriceDatesPending(source, window, missing)
                success, charged = True, len(item.content)
                run_log.event("source.received", attempt=attempt, bytes=charged,
                              elapsed_ms=round((time.monotonic()-started)*1000))
                return item
            except SnapshotError as error:
                code = str(error)
                # 官方响应只缺末日时交由总览放锁后复查，最后一轮也不连续发送空请求。
                if not (isinstance(error, PriceDatesPending) and source in ("cnindex", "sse", "szse")
                        and error.missing == (window.end,)):
                    delay = retry_delay(budget.lease, attempt, code, vars(error).get("upstream_status"),
                                        vars(error).get("retry_after"))
                run_log.event("source.failed", error=error, code=code, attempt=attempt,
                              count=error.count if isinstance(error, PriceDatesPending) else None,
                              elapsed_ms=round((time.monotonic()-started)*1000))
                if delay is None:
                    raise
            finally:
                if budget.lease is not None:
                    budget.lease.settle(entry["periodic_attempt"], charged if success else None, success, retry=delay is not None)
                if guard:
                    guard()
                record_network(parent, {
                    "event": "finished", "attempt_id": entry["attempt_id"], "index_id": index.index_id,
                    "job_id": job_id, "source": source, "success": success, "charged_bytes": charged, "finished_at": _now()})
            run_log.event("source.retry", attempt=attempt+1, wait_ms=round(delay*1000))
            if stop.wait(delay):
                raise FetchInterrupted("update_interrupted")


def _transfer(index, source, window, entry, stop) -> Original:
    process = None
    with tempfile.TemporaryDirectory(prefix="thewolf-index-v2-fetch-") as directory:
        output = Path(directory).resolve()
        try:
            if stop.is_set():
                raise FetchInterrupted("update_interrupted")
            process = subprocess.Popen([sys.executable, "-B", "-m", "pmi.market_data.index_series_fetch",
                "--index-id", index.index_id, "--source", source, "--start", window.start, "--end", window.end, "--output", str(output)],
                cwd=_code_root() / "python/src", stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            deadline = time.monotonic() + DEADLINE_SECONDS
            while process.poll() is None:
                if stop.is_set():
                    raise FetchInterrupted("update_interrupted")
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise SnapshotError("source_deadline_exceeded")
                try:
                    process.wait(timeout=min(.1, remaining))
                except subprocess.TimeoutExpired:
                    continue
            if process.returncode != 0:
                failure = output / "failure.json"
                detail = load_json(read_bytes(failure)) if failure.exists() else {}
                code = detail.get("code")
                error = SnapshotError(code if code in _FAILURE_CODES else "source_fetch_failed")
                status = detail.get("status")
                if type(status) is int and 100 <= status <= 599:
                    error.upstream_status = status
                error.retry_after = detail.get("retry_after")
                raise error
            receipt = load_json(read_bytes(output / "receipt.json"))
            content = read_bytes(output / "original")
            if receipt.get("bytes") != len(content) or len(content) > MAX_RESPONSE_BYTES or receipt.get("complete") is not True:
                raise SnapshotError("invalid_fetch_receipt")
            completed = utc(receipt["completed_at"])
            if datetime.fromisoformat(completed.replace("Z", "+00:00")) < datetime.fromisoformat(entry["started_at"].replace("Z", "+00:00")):
                raise SnapshotError("invalid_fetch_time")
            return Original(source, content, entry["started_at"], completed, entry["url"])
        finally:
            if process is not None:
                _reap(process)


def fetch_once(url: str, output: Path) -> None:
    """子进程单请求：保留系统代理与 TLS，拒绝重定向、压缩及超限正文。"""
    import requests

    size = 0
    address = urlsplit(url)
    headers = {"User-Agent": "TheWolf-index-series/2", "Accept-Encoding": "identity",
               "Accept": "application/json, */*; q=0.1"}
    if address.hostname == EXCHANGE_HOSTS["sse"]:
        headers["Referer"] = "https://www.sse.com.cn/market/price/trends/"
    elif address.hostname == EXCHANGE_HOSTS["szse"]:
        code = parse_qs(address.query)["code"][0]
        headers.update({"Referer": "https://www.szse.cn/market/trend/index.html?code=" + code,
                        "X-Requested-With": "XMLHttpRequest", "Accept": "application/json, text/javascript, */*; q=0.01"})
    with requests.get(url, stream=True, timeout=(7, 24), allow_redirects=False, headers=headers) as response:
        if response.status_code != 200:
            error = SnapshotError("source_http_rejected")
            error.upstream_status = response.status_code
            error.retry_after = retry_after(response.headers)
            raise error
        if response.headers.get("Content-Encoding", "identity").strip().lower() not in ("identity", ""):
            raise SnapshotError("source_encoding_rejected")
        length = response.headers.get("Content-Length")
        if length is not None and (not length.isascii() or not length.isdigit() or int(length) > MAX_RESPONSE_BYTES):
            raise SnapshotError("source_length_rejected")
        with (output / "original").open("xb") as stream:
            # 上面已拒绝压缩。通过 requests 的流式接口统一处理分块中断与超时。
            for chunk in response.iter_content(chunk_size=8192):
                size += len(chunk)
                if size > MAX_RESPONSE_BYTES:
                    raise SnapshotError("source_body_limit")
                stream.write(chunk)
            if not size:
                raise SnapshotError("source_empty_body")
            if size == MAX_RESPONSE_BYTES and length != str(MAX_RESPONSE_BYTES):
                raise SnapshotError("source_body_limit")
            if length is not None and size != int(length):
                raise SnapshotError("source_incomplete_body")
            stream.flush()
            os.fsync(stream.fileno())
    (output / "receipt.json").write_bytes(canonical({"bytes": size, "complete": True, "completed_at": _now()}))


def _watch_parent() -> None:
    while True:
        try:
            if not os.read(sys.stdin.fileno(), 1):
                break
        except InterruptedError:
            continue
        except OSError:
            break
    os.kill(os.getpid(), signal.SIGTERM)


def _failure(error: Exception) -> dict:
    """只传递已登记的错误分类及重试信号，异常文本可能包含代理或地址。"""
    import requests

    if isinstance(error, SnapshotError):
        code = str(error) if str(error) in _FAILURE_CODES else "source_local_failure"
    elif isinstance(error, requests.exceptions.SSLError):
        code = "source_tls_error"
    elif isinstance(error, (requests.Timeout, TimeoutError)):
        code = "source_timeout"
    elif isinstance(error, (requests.ConnectionError, requests.exceptions.ChunkedEncodingError, ConnectionError)):
        code = "source_disconnected"
    elif isinstance(error, requests.RequestException):
        code = "source_network_error"
    else:
        code = "source_local_failure"
    status, delay = vars(error).get("upstream_status"), vars(error).get("retry_after")
    return {"code": code, "status": status if type(status) is int else None,
            "retry_after": delay if type(delay) is int else None}


def main() -> None:
    """子进程只接受登记身份和已覆盖窗口，拒绝任意 URL。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index-id", required=True)
    parser.add_argument("--source", required=True)
    parser.add_argument("--start", required=True)
    parser.add_argument("--end", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    threading.Thread(target=_watch_parent, daemon=True).start()
    try:
        index = get_index(args.index_id)
        window = history_range(args.start, args.end)
        fetch_once(source_url(index, args.source, window), args.output)
    except Exception as error:
        try:
            (args.output / "failure.json").write_bytes(canonical(_failure(error)))
        except OSError:
            pass
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
