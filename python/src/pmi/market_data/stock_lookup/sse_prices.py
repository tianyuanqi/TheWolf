"""上交所官网 A 股日 K 原始成交价、股数和元金额，限定所选股票和指定日期窗口。"""

from datetime import datetime
from decimal import Decimal
import json
import re
from urllib.parse import urlencode

from .price_segments import PriceWindow
from .sources import StockError, day, invalid, source_number

PRICE_HOST = "yunhq.sse.com.cn"
FIELDS = ("date", "open", "high", "low", "close", "volume", "amount")


def price_url(sid, first, last):
    params = dict(begin=first.strftime("%Y%m%d"), end=last.strftime("%Y%m%d"), period="day", select=",".join(FIELDS))
    return f"https://{PRICE_HOST}:32042/v1/sh1/dayk/{sid[:6]}?" + urlencode(params)


def _empty_close(raw, sid):
    data = json.loads(raw)
    return (isinstance(data, dict) and data.get("code") == sid[:6] and data.get("kline") == []
            and all(type(data.get(k)) is int for k in ("begin", "end", "total"))
            and 0 <= data["begin"] == data["end"] <= data["total"])


def price_rows(raw, sid, first, last):
    data = json.loads(raw, parse_float=Decimal)
    rows = data.get("kline")
    if (data.get("code") != sid[:6] or not isinstance(rows, list) or not rows
            or any(type(data.get(k)) is not int for k in ("begin", "end", "total"))
            or not 0 <= data["begin"] < data["end"] <= data["total"] or data["end"] - data["begin"] != len(rows)):
        raise invalid("上交所日行情的股票、条数或返回区间不符")
    result = []
    previous = None
    for row in rows:
        if not isinstance(row, list) or not row or not re.fullmatch(r"[0-9]{8}", str(row[0])):
            raise invalid("上交所日行情日期无法识别")
        stamp = datetime.strptime(str(row[0]), "%Y%m%d").date()
        if not first <= stamp <= last or previous and previous >= stamp:
            raise invalid("上交所日行情日期超出本次窗口或顺序有误")
        previous = stamp
        values = [source_number(value) for value in row[1:]]
        if len(row) != len(FIELDS) or None in values:
            continue
        result.append(dict(zip(FIELDS, [stamp.isoformat(), *(format(v, "f") for v in values)])))
    if not result:
        raise invalid("上交所日行情的量额或价格字段不全")
    return result


def read_sse_prices(inputs, sid, last, material, previous=None):
    window = PriceWindow(inputs, sid, last, material, previous, "sse_day_k")
    attempted = set()
    failures = 0

    def fetch(span):
        nonlocal failures
        start, end = day(span.start), day(span.end)
        url = price_url(sid, start, end)
        if url in attempted or failures >= 3:
            return
        attempted.add(url)
        stage = "request"
        try:
            raw = window.fetch_prices(url, 2 * 1024 * 1024, span.dates, lambda data: _empty_close(data, sid))
            stage = "parse"
            rows = price_rows(raw, sid, start, end)
        except (StockError, ValueError, TypeError, KeyError) as exc:
            if isinstance(exc, StockError) and stage == "request" and (
                    exc.code != "stock_material_unavailable" or exc.upstream_status in (400, 401, 403, 404, 429)):
                raise
            failures += 1
            window.failed_ranges.append(dict(source=PRICE_HOST, first=span.start, last=span.end, stage=stage,
                code=getattr(exc, "code", "invalid_response"), reason=str(exc)))
            return
        window.accept(rows, span.dates, url, raw, "application/json")
        failures = 0

    def resume():
        nonlocal failures
        failures = 0
        for gap in reversed(window.gaps()):
            fetch(gap)

    return window.collect(fetch, order_gaps=reversed, resume=resume if inputs.plan.get("first_click_at") else None)
