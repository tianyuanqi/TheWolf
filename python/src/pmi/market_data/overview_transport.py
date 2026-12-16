"""总览手动补数的短暂故障处理。只重试原请求，不改来源或业务校验。"""
from __future__ import annotations

from email.utils import parsedate_to_datetime
from math import ceil
from time import time

# 只对批量下载中可恢复的连接故障延长等待。拒绝访问、证书、数据错误均不重试。
RETRY_DELAYS = (0.5, 1.5, 3.0)
BULK_DELAYS = RETRY_DELAYS + (30, 120, 300, 900, 1800)
TRANSIENT = frozenset({"source_network_error", "source_deadline_exceeded", "source_incomplete_body",
                       "source_timeout", "source_disconnected", "source_empty_body", "source_not_ready"})


def retry_after(headers) -> int | None:
    raw = (headers.get("Retry-After") or "").strip() if headers else ""
    if not raw:
        return None
    try:
        return int(raw) if raw.isascii() and raw.isdecimal() else max(0, ceil(parsedate_to_datetime(raw).timestamp() - time()))
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def retry_delay(lease, attempt: int, code: str, status: int | None = None, after: int | None = None,
                *, bulk: bool = False) -> float | None:
    delays = BULK_DELAYS if bulk and code != "source_not_ready" else RETRY_DELAYS
    if lease is None or not lease.manual_overview or not 1 <= attempt <= len(delays):
        return None
    if after is not None and (type(after) is not int or not 0 <= after <= (1800 if bulk else 30)):
        return None
    if code == "source_http_rejected":
        if status not in (408, 500, 502, 503, 504) and not (status == 429 and after is not None):
            return None
    elif code not in TRANSIENT:
        return None
    return max(delays[attempt - 1], after or 0)
