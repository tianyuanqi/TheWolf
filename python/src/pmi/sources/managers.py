"""四家官网只按缺日补净值。仅使用独立的官网参数与原表解析。"""

from datetime import date
from pathlib import Path

from pmi.store import facts, read
from pmi.store.facts import EtfReport, FactKey

from .core import Point, Request
from .fields import Invalid, check, day, missing, symbol
from .mairui import NAV_SOURCE, nav_value
from .manager_tables import SOURCES, currency_code, harvest_id, product_page


def harvest_product(sid: str) -> Request:
    """用嘉实产品页核对交易代码与净值接口所需的产品编号。"""
    code, market = symbol(sid)

    def parse(raw, at):
        try:
            product = harvest_id(raw, code)
        except ValueError:
            raise Invalid("嘉实产品页的代码或内部编号无法核对") from None
        yield Point(FactKey(market, at.date(), code, "manager", "harvest", "product_id"),
                    EtfReport(text_value=product))

    return Request("harvest.product", sid, product_page(code), {}, parse)


def gap(root: Path, sid: str, on: date, manager: str) -> Request | None:
    """只在主源缺日或缺一项时返回补缺请求。嘉实先通过官网产品页核对编号。"""
    code, market = symbol(sid)
    check(manager in SOURCES, "未接入该管理人")
    key = FactKey(market, on, code, "nav")
    with read(root) as db:
        main = facts.latest(db, facts.EtfDaily, key, source=NAV_SOURCE)
        fields = ("unit_nav", "cumulative_nav")
        if main and all(main[name] is not None for name in fields):
            return None
        saved = facts.latest(db, facts.EtfDaily, key, source=manager + ".nav")
        if saved and all(saved[name] is not None or (main and main[name] is not None) for name in fields):
            return None
        product = code
        if manager == "harvest":
            identity = db.execute("""SELECT text_value FROM etf_report_fact
                WHERE market=? AND code=? AND source='harvest.product' AND kind='manager'
                AND item='harvest' AND metric='product_id' ORDER BY as_of_date DESC,version DESC LIMIT 1""",
                                  (market, code)).fetchone()
            check(identity, "需先核对嘉实产品页的内部编号")
            product = identity[0]
    source = SOURCES[manager]
    stamp = on.isoformat()
    url, body = source.request(product, stamp)

    def parse(raw, at):
        check(on <= at.date(), "净值归属日晚于取得日")
        try:
            pages, total, rows = source.parse(raw, code, product, stamp)
        except (KeyError, ValueError, TypeError, IndexError):
            raise Invalid(source.label + "官网净值产品、区间或分页不符") from None
        check(pages <= 1 and len(rows) <= 1 and total in (None, len(rows)), "单日净值重复或分页不全")
        for date_text, unit, acc, currency in rows:
            check(day(date_text) == on, "管理人返回了其他归属日")
            converted = currency_code(currency) if not missing(currency) else None
            check(missing(currency) or converted, "管理人净值币种无法核对")
            if main:
                check(not main["currency"] or not converted or main["currency"] == converted, "补缺币种与麦蕊不符")
                if main["unit_nav"] is not None:
                    unit = None
                if main["cumulative_nav"] is not None:
                    acc = None
                if missing(unit) and missing(acc):
                    continue
            yield Point(key, nav_value(unit, acc, converted))

    return Request(manager + ".nav", sid, url, {"date": stamp}, parse, body=body,
                   referer=source.reference.format(code=code) if source.reference else None)
