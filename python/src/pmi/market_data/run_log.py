"""仅记录结构化运行事件。原始响应、配置、请求地址及异常正文不进入日志。"""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
import json
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import re
import stat
import sys
from time import monotonic
from typing import Iterator
from urllib.error import URLError

_LOG = logging.getLogger("pmi.runtime")
_LOG.propagate = False
_CONTEXT: ContextVar[dict] = ContextVar("runtime_operation", default={})
_WORD = re.compile(r"[A-Za-z][A-Za-z0-9_.-]{0,75}")
_ID = re.compile(r"[a-f0-9]{32}|[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}")
_ASSET = re.compile(r"\d{6}\.(?:SH|SZ|BJ)|(?:sse|szse|csi):\d{6}:price|cn-a-turnover(?:-sse-szse)?")
_DAY = re.compile(r"\d{4}-\d\d-\d\d")
_FIELDS = {"operation": _WORD, "stage": _WORD, "kind": _WORD, "state": _WORD, "code": _WORD,
           "host": _WORD, "request": _ID, "asset": _ASSET, "first": _DAY, "last": _DAY, "reported": _DAY,
           "exception": _WORD, "cause": _WORD, "instance": _ID}
_COUNTS = {"elapsed_ms", "status", "attempt", "count", "saved", "failed", "bytes", "port", "wait_ms"}


# 较早的交易日历、预算和行情代码用 ValueError 抛出固定枚举。只允许已知枚举，绝不记录任意异常消息。
_REASONS = frozenset({
    "empty_or_duplicate_dates", "incomplete_source_calendar",
    "manual_date_outside_grant", "calendar_uncovered", "network_budget_exhausted",
    "periodic_daily_exhausted", "periodic_monthly_exhausted", "periodic_batch_too_large",
    "storage_writer_busy", "periodic_busy", "stale_window", "wrong_index_identity", "invalid_ohlc",
    "unsupported_price_precision", "unexpected_trade_dates", "update_interrupted", "storage_unavailable",
})


class _PrivateLog(RotatingFileHandler):
    def _open(self):
        fd = os.open(self.baseFilename, os.O_CREAT | os.O_APPEND | os.O_WRONLY | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.getuid()
                or info.st_mode & 0o077):
            os.close(fd)
            raise ValueError("本地日志文件须为当前用户私有普通文件")
        return os.fdopen(fd, "a", encoding="utf-8")

    def handleError(self, record):
        # 磁盘不足不能令已经提交的订单被重发。
        print("本地运行日志暂时无法写入", file=sys.stderr)


def configure(directory: Path) -> None:
    """仅在服务进程开启轮换日志，退出监护后仍可查。"""
    if not directory.is_absolute() or directory.resolve() != directory:
        raise ValueError("日志目录不能使用链接或相对路径")
    directory.mkdir(mode=0o700, exist_ok=True)
    info = directory.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError("日志目录须由当前用户独占")
    sink = _PrivateLog(directory / "backend.log", maxBytes=5 * 1024 * 1024, backupCount=4, encoding="utf-8")
    for prior in list(_LOG.handlers):
        _LOG.removeHandler(prior)
        prior.close()
    _LOG.addHandler(sink)
    _LOG.setLevel(logging.INFO)


def event(name: str, *, error: BaseException | None = None, **fields: object) -> None:
    """只接受业务枚举、日期和计数。保留代码位置，禁止格式化异常和任意文本。"""
    if not _LOG.handlers or not _WORD.fullmatch(name):
        return
    record = dict(time=datetime.now(timezone.utc).isoformat(timespec="milliseconds"), pid=os.getpid(), event=name)
    if error is not None:
        fields["exception"] = type(error).__name__
        cause = error.__cause__ or error.__context__
        if cause:
            # urllib 常把超时或断连包在 URLError 内，只记底层异常类别，绝不展开地址及消息。
            if isinstance(cause, URLError) and isinstance(cause.reason, BaseException):
                cause = cause.reason
            fields["cause"] = type(cause).__name__
        if "stage" in vars(error):
            fields.setdefault("stage", vars(error)["stage"])
        if "code" in vars(error):
            fields.setdefault("code", vars(error)["code"])
        elif len(error.args) == 1 and type(error.args[0]) is str and error.args[0] in _REASONS:
            fields.setdefault("code", error.args[0])
        if "reported" in vars(error):
            fields.setdefault("reported", vars(error)["reported"])
        if "upstream_status" in vars(error):
            fields.setdefault("status", vars(error)["upstream_status"])
        frames = []
        trace = error.__traceback__
        while trace:
            frame = trace.tb_frame.f_code
            module = trace.tb_frame.f_globals.get("__name__", "")
            if module.startswith("pmi.") and _WORD.fullmatch(module):
                frames.append(f"{module}:{trace.tb_lineno}")
            trace = trace.tb_next
        if frames:
            record["at"] = frames[-4:]
    for key, value in (_CONTEXT.get() | fields).items():
        if key in _FIELDS and isinstance(value, str) and _FIELDS[key].fullmatch(value):
            record[key] = value
        elif key in _COUNTS and type(value) is int:
            record[key] = value
    _LOG.info(json.dumps(record, ensure_ascii=False, separators=(",", ":")))


@contextmanager
def fields(**values: object) -> Iterator[None]:
    """本次来源的资料类别可细于所在任务。收发、重试与异常沿用同一组字段。"""
    token = _CONTEXT.set(_CONTEXT.get() | values)
    try:
        yield
    finally:
        _CONTEXT.reset(token)


@contextmanager
def operation(name: str, **context: object) -> Iterator[dict]:
    """在实际后台线程内关联开始、分段、校验与终态，异常继续交原业务边界处理。"""
    with fields(**context, operation=name):
        started = monotonic()
        result = {"state": "completed"}
        event("job.start")
        try:
            yield result
        except Exception as exc:
            result.update(state="failed", error=exc)
            raise
        finally:
            event("job.end", elapsed_ms=round((monotonic() - started) * 1000), **result)
