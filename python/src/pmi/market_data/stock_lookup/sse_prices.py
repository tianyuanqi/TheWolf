"""上交所官网 A 股日 K 原始成交价、股数和元金额，限定所选股票和三年日期窗口。"""

from datetime import datetime
from decimal import Decimal
import json
from urllib.parse import urlencode

from pmi.market_data.storage.database import canonical
from .sources import invalid, price_start

PRICE_HOST = "yunhq.sse.com.cn"
FIELDS = ("date", "open", "high", "low", "close", "volume", "amount")


def price_url(sid, first, last):
    params = dict(begin=first.strftime("%Y%m%d"), end=last.strftime("%Y%m%d"), period="day", select=",".join(FIELDS))
    return f"https://{PRICE_HOST}:32042/v1/sh1/dayk/{sid[:6]}?" + urlencode(params)


def price_rows(raw, sid, first, last):
    data = json.loads(raw, parse_float=Decimal)
    rows = data.get("kline")
    if (data.get("code") != sid[:6] or not isinstance(rows, list) or not rows
            or any(type(data.get(k)) is not int for k in ("begin", "end", "total"))
            or not 0 <= data["begin"] < data["end"] <= data["total"] or data["end"] - data["begin"] != len(rows)):
        raise invalid("上交所日行情的股票、条数或返回区间不符")
    result = []
    for row in rows:
        if (not isinstance(row, list) or len(row) != len(FIELDS) or type(row[0]) is not int
                or any(type(v) not in (int, Decimal) for v in row[1:])):
            raise invalid("上交所日行情的日期、量额或价格字段不全")
        stamp = datetime.strptime(str(row[0]), "%Y%m%d").date()
        if not first <= stamp <= last or result and result[-1]["date"] >= stamp.isoformat():
            raise invalid("上交所日行情日期超出本次窗口或顺序有误")
        result.append(dict(zip(FIELDS, [stamp.isoformat(), *(format(v, "f") if isinstance(v, Decimal)
                                                               else str(v) for v in row[1:])])))
    return result


def read_sse_prices(inputs, sid, last, material):
    first = price_start(last)
    url = price_url(sid, first, last)
    raw = inputs.fetch("prices", url, 2 * 1024 * 1024)
    rows = price_rows(raw, sid, first, last)
    inputs.source.check_price_dates(sid, first, last, [r["date"] for r in rows], material.spec)
    refs = inputs.save("prices", url, [(url, raw)], "application/json", reusable=False)
    material.retained.add(refs[0]["object_id"])
    material.spec["source_url"] = url
    return canonical(dict(stock_id=sid, kind="prices", price_type="不复权", currency="CNY", turnover_basis="sse_day_k",
                          volume_unit="股", amount_unit="元", coverage_start=str(first), coverage_end=str(last), rows=rows))
