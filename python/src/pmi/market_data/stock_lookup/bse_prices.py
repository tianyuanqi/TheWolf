"""北交所个股日 K 的原始四价、成交股数和成交额。"""

from datetime import datetime
from decimal import Decimal
import json
import re
from urllib.parse import urlencode

from pmi.market_data.storage.database import canonical
from .bse_reports import BASE
from .sources import day, invalid, price_start

FIELDS = {"open": "jrkp", "high": "drzd", "low": "drzx", "close": "jrsp", "volume": "cjl", "amount": "cjje"}


def price_url(sid):
    query = urlencode(dict(begin=0, end=-1, type="dayKline", xxfcbj=2, callback="wolfBars"))
    return f"{BASE}/companyEchartsController/getKLine/list/{sid[:6]}.do?{query}"


def price_rows(raw, first, last):
    wrapped = re.fullmatch(rb"wolfBars\((.*)\);?", raw.strip(), re.S)
    if not wrapped:
        raise invalid("北交所日 K 未返回指定图表数据")
    data = json.loads(wrapped[1], parse_float=Decimal)
    if (
        not isinstance(data, dict)
        or type(data.get("status")) is not int
        or data["status"] != 0
        or not isinstance(data.get("data"), list)
    ):
        raise invalid("北交所日 K 返回状态或字段不符")
    rows = []
    previous = None
    for row in data["data"]:
        stamp = row.get("jsrq") if isinstance(row, dict) else None
        if not isinstance(stamp, str) or not re.fullmatch(r"[0-9]{8}", stamp):
            raise invalid("北交所日 K 日期不符")
        trade = datetime.strptime(stamp, "%Y%m%d").date()
        if previous and trade <= previous:
            raise invalid("北交所日 K 日期重复或倒序")
        previous = trade
        if not first <= trade <= last:
            continue
        values = {key: row.get(field) for key, field in FIELDS.items()}
        if any(type(v) not in (int, Decimal) or not Decimal(v).is_finite() for v in values.values()):
            raise invalid("北交所日 K 缺少四价或成交量额")
        if values["volume"] != int(values["volume"]):
            raise invalid("北交所日 K 成交股数无法核对")
        rows.append(dict(date=trade.isoformat(), **{k: format(Decimal(v), "f") for k, v in values.items()}))
    if not rows:
        raise invalid("北交所指定三年窗口没有已核验的日行情")
    return rows


def read_bse_prices(inputs, reader, sid, last, material):
    declared = material.spec.get("previous_code")
    if declared:
        reader.verify_old_code("prices", inputs.plan["issuer"])
        if reader.old_code != declared:
            raise invalid("北交所日行情的新旧代码对应关系不符")
        material.retained.update(reader.index_objects)
    first = price_start(last)
    start = first
    if inputs.plan.get("manual") and len(reader.listing_dates) == 1:
        stamp, (reference, version) = next(iter(reader.listing_dates.items()))
        listed = day(stamp)
        if listed > first:
            start = listed
            material.spec.update(listed_on=stamp, listing_evidence=reference)
            material.retained.add(version)
    url = price_url(sid)
    raw = inputs.fetch("prices", url, 2 * 1024 * 1024)
    rows = price_rows(raw, start, last)
    inputs.source.check_price_dates(sid, first, last, [r["date"] for r in rows], material.spec)
    refs = inputs.save("prices", url, [(url, raw)], "application/javascript", reusable=False)
    material.retained.add(refs[0]["object_id"])
    material.spec["source_url"] = url
    return canonical(
        dict(
            stock_id=sid,
            kind="prices",
            price_type="不复权",
            currency="CNY",
            volume_unit="股",
            amount_unit="元",
            coverage_start=str(first),
            coverage_end=str(last),
            rows=rows,
        )
    )
