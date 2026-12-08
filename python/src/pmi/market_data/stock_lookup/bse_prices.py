"""北交所个股日 K 的原始四价、成交股数和成交额。"""

from datetime import datetime
from decimal import Decimal
import json
import re
from urllib.parse import urlencode

from .price_segments import PriceWindow
from .bse_reports import BASE
from .sources import day, invalid, price_start

FIELDS = {"open": "jrkp", "high": "drzd", "low": "drzx", "close": "jrsp", "volume": "cjl", "amount": "cjje"}


def price_url(sid):
    query = urlencode(dict(begin=0, end=-1, type="dayKline", xxfcbj=2, callback="wolfBars"))
    return f"{BASE}/companyEchartsController/getKLine/list/{sid[:6]}.do?{query}"


def price_rows(raw, first, last, codes=()):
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
    def check_code(item):
        if codes and any(str(item[k]) not in codes for k in ("code", "companyCode", "zqdm") if k in item):
            raise invalid("北交所返回的证券代码与所请求的股票不符")
    check_code(data)
    rows = []
    previous = None
    for row in data["data"]:
        stamp = row.get("jsrq") if isinstance(row, dict) else None
        if not isinstance(stamp, str) or not re.fullmatch(r"[0-9]{8}", stamp):
            raise invalid("北交所日 K 日期不符")
        check_code(row)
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


def read_bse_prices(inputs, reader, sid, last, material, previous=None):
    declared = material.spec.get("previous_code")
    origin = inputs.saved_price_origin("bse_day_k")
    saved = previous or origin
    if declared and saved.get("previous_code") and declared != saved["previous_code"]:
        raise invalid("既有换码资料与本次北交所证券代码不符")
    for key in ("listed_on", "listing_evidence", "previous_code", "listing_object", "mapping_object"):
        if key in saved:
            material.spec[key] = saved[key]
    for key in ("listing_object", "mapping_object"):
        if key in saved:
            material.retained.add(saved[key])
    check_mapping = not saved or bool(declared and not saved.get("previous_code"))
    if previous and not (saved.get("turnover_basis") or saved.get("listed_on") or reader.listing_dates):
        # 早期正式行情只保存四价量额。若开头缺日期，先找回官方上市和换码依据。
        expected = inputs.source.expected_price_dates(sid, price_start(last), last, material.spec)
        check_mapping = check_mapping or bool(expected and previous["rows"] and expected[0] < previous["rows"][0]["date"])
    if check_mapping and (declared or inputs.plan.get("manual") and inputs.plan.get("issuer")):
        material.spec["mapping_object"] = reader.verify_old_code("prices", inputs.plan["issuer"], required=bool(declared))
        if declared and reader.old_code != declared:
            raise invalid("北交所日行情的新旧代码对应关系不符")
        material.retained.update(reader.index_objects)
        if reader.old_code:
            material.spec["previous_code"] = reader.old_code
    if len(reader.listing_dates) > 1:
        raise invalid("北交所已核实的上市日期互相冲突")
    if reader.listing_dates:
        stamp, (reference, version) = next(iter(reader.listing_dates.items()))
        if material.spec.get("listed_on", stamp) != stamp:
            raise invalid("北交所上市日期与已存的依据不符")
        material.spec.update(listed_on=stamp, listing_evidence=reference, listing_object=version)
        material.retained.add(version)
    window = PriceWindow(inputs, sid, last, material, previous, "bse_day_k", origin=origin)

    def fetch(span):
        if previous or window.rows:
            raise invalid("北交所按缺日取数尚未核实，已保留原行情")
        url = price_url(sid)
        raw = inputs.fetch("prices", url, 2 * 1024 * 1024)
        codes = {sid[:6], material.spec.get("previous_code")} - {None}
        rows = price_rows(raw, day(window.expected[0]), last, codes)
        window.accept(rows, window.expected, url, raw, "application/javascript")

    return window.collect(fetch)
