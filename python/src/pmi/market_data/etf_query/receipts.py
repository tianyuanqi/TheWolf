"""基金来源共用的批次、日期和上交所分页回执。"""
from datetime import date
import json
import re
from urllib.parse import urlencode

from ..stock_lookup.sources import StockError
from .reports import numeric

SSE = "https://query.sse.com.cn/commonQuery.do"
PAGE = 100
SOURCE_ERRORS = (StockError, ValueError, KeyError, IndexError, TypeError, AttributeError, OSError)


def _date(value) -> str:
    value = str(value)
    if re.fullmatch(r"\d{8}", value):
        value = value[:4] + "-" + value[4:6] + "-" + value[6:]
    stamp = date.fromisoformat(value)
    return stamp.isoformat()


def _amount(value, multiplier=1, *, positive=False):
    v = numeric(str(value))
    if v is None or any(mark in str(value) for mark in ("%", "％")) or v < 0 or positive and v <= 0:
        return None
    return format(v * multiplier, "f")


def fact(kind, on, public, url, data, *, first_seen=False):
    row = dict(kind=kind, date=on, public=public, source=url, data=data)
    if first_seen:
        row["first_seen"] = True
    return row


class Batch(list):
    """原件和该原件提取的事实在同一发布动作内关联。"""

    def __init__(self, rows, raw, document=None):
        super().__init__(rows)
        self.raw = raw
        self.document = document
        self.checkpoint = None
        self.issues = []

    def problem(self, kind, source, first, last, reason, *, error=None, code="request_failed", stage=None):
        if stage is None:
            stage = "request" if isinstance(error, OSError) or isinstance(error, StockError) and error.code != "stock_input_invalid" else "parse"
        if error is not None:
            detail = error.message if isinstance(error, StockError) else str(error) if isinstance(error, ValueError) else type(error).__name__
            reason = f"{reason}（{detail[:160]}）"
        self.issues.append(dict(kind=kind, source=source, first=first, last=last,
                                code=code, stage=stage, reason=reason))
        return self, reason


def _params(sql, params, page=None, *, page_size=PAGE):
    p = {"sqlId": sql, **params, "isPagination": "true" if page else "false"}
    if page:
        p.update(
            {
                "pageHelp.pageSize": page_size,
                "pageHelp.pageNo": page,
                "pageHelp.beginPage": page,
                "pageHelp.endPage": page,
                "pageHelp.cacheSize": 1,
            }
        )
    return SSE + "?" + urlencode(p)


def sse_page(doc: dict, sql: str, page: int, page_size: int, total: int | None = None) -> tuple[int, list]:
    """新请求和本地原件共用页号、总数和实收行数校验。"""
    meta = doc.get("pageHelp", {})
    current = int(meta["total"])
    rows = doc.get("result")
    if (
        doc.get("sqlId") != sql
        or doc.get("actionErrors")
        or doc.get("fieldErrors")
        or int(meta["pageNo"]) != page
        or int(meta["pageSize"]) != page_size
        or not isinstance(rows, list)
        or len(rows) != min(page_size, max(0, current - (page - 1) * page_size))
        or total not in (None, current)
        or not 0 <= current <= 100000
    ):
        raise ValueError("上交所分页、总数或证券资料不一致")
    return current, rows


def _sse_list(get, sql, params, *, page_size=PAGE):
    page = 1
    total = None
    while True:
        url = _params(sql, params, page, page_size=page_size)
        raw = get(url)
        current, rows = sse_page(json.loads(raw), sql, page, page_size, total)
        yield url, raw, rows
        total = current
        if page * page_size >= current:
            break
        page += 1
