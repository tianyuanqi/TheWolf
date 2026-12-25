"""沪深 ETF 场内日 K、逐日总份额和沪深北三市 A 股日报。"""

import re
from datetime import date
from decimal import Decimal
from html import unescape
from itertools import groupby
from urllib.parse import urlencode

from pmi.store.facts import EtfDaily, FactKey, MarketTurnover

from .calendar import is_session
from .core import Point, Request
from .fields import Invalid, check, day, decode, number, prices, records, symbol, window

SH = "https://query.sse.com.cn/commonQuery.do?"
SZ = "https://www.szse.cn/api/report/ShowReport/data?"
SCALE = "COMMON_SSE_ZQPZ_ETFZL_ETFJBXX_JJGM_SEARCH_L"
SZ_CURRENT = "szse.1815_stock_snapshot"
SZ_ARCHIVE = "szse.1815_stock"
SZ_SHARES = "szse.scsj_fund_jjgm"
SNAPSHOT_DAYS = 5
REFERERS = {"SH": "https://www.sse.com.cn/", "SZ": "https://www.szse.cn/",
            "BJ": "https://www.bse.cn/static/statisticdata.html"}


def _clean(value):
    return re.sub(r"<[^>]*>|\s+", "", unescape(str(value))).replace("（", "(").replace("）", ")")


def _sz_tab(raw, catalog, tab):
    matches = [t for t in records(decode(raw)) if t.get("metadata", {}).get("tabkey") == tab]
    check(len(matches) == 1 and not matches[0].get("error"), "深交所报表缺失、重复或返回错误")
    meta = matches[0]["metadata"]
    check(meta.get("catalogid") == catalog and isinstance(meta.get("cols"), dict), "深交所报表标识或表头不符")
    return meta, records(matches[0].get("data"))


def _field(items, names, *, optional=False):
    found = [items[name] for name in names if name in items]
    if not found and optional:
        return None
    check(len(found) == 1, f"深交所 {names[0]} 列缺失或冲突")
    return found[0]


def _scaled(items, names, unit):
    cols = [(items[k], scale) for name in names for factor, scale in (("", 1), ("万", 10000))
            if (k := f"{name}({factor}{unit})") in items]
    check(len(cols) == 1, f"深交所 {names[0]} 单位缺失或冲突")
    value, scale = cols[0]
    return number(value, names[0], scale=scale)


def _sz_etf(sid, first, last, *, shares, page, archive=False):
    code, market = symbol(sid)
    catalog = "scsj_fund_jjgm" if shares else ("1815_stock" if archive else "1815_stock_snapshot")
    tab = "tab1" if shares else "tab2"
    check(page > 0, "页码应为正数")
    query = dict(SHOWTYPE="JSON", CATALOGID=catalog, TABKEY=tab, PAGENO=page)
    if shares:
        query.update(jjlb="ETF", txtDm=code, txtStart=first, txtEnd=last)
    else:
        query.update(txtDMorJC=code, txtBeginDate=first)
        if not archive:
            check((last - first).days < SNAPSHOT_DAYS, "深市现行行情一次最多查五个自然日")
            query.update(txtEndDate=last)

    def boundary(raw):
        """只从本次基金栏取分界。回显的代码、日期或两种分界互相冲突时拒绝采信。"""
        meta, _ = _sz_tab(raw, catalog, tab)
        conditions = meta.get("conditions") or []
        if isinstance(conditions, list):
            echoed = {c["name"]: c.get("defaultValue", c.get("value")) for c in conditions}
            check(len(echoed) == len(conditions), "深交所查询条件重复")
        else:
            echoed = conditions
        for key in ("txtDMorJC", "txtBeginDate", "txtEndDate"):
            if key in query and echoed.get(key):
                check(echoed[key] == str(query[key]), "深交所回显的基金或日期不符")
        values = {day(data[k], "深交所归档分界") for data in (meta, echoed)
                  for k in ("txtHistoryMaxDate", "archiveDate") if data.get(k)}
        check(len(values) <= 1, "深交所报表归档日期相互冲突")
        return next(iter(values), None)

    def parse(raw, at):
        meta, rows = _sz_tab(raw, catalog, tab)
        n, pages, current = (int(meta[k]) for k in ("recordcount", "pagecount", "pageno"))
        check(current == page and len(rows) <= n and
              (0 < page <= pages and rows or not n and page == 1), "深交所页次或记录数异常")
        if "pagesize" in meta:
            size = int(meta["pagesize"])
            check(size > 0 and len(rows) == min(size, n - (page - 1) * size)
                  and (not n or pages == (n + size - 1) // size), "深交所分页不完整")
        cols = {k: _clean(re.split(r'<span[^>]+class=[\'"]?tip', v, flags=re.I)[0])
                for k, v in meta["cols"].items()}
        seen = set()
        for row in rows:
            items = {label: _clean(row.get(k, "")) for k, label in cols.items()}
            check(_field(items, ("基金代码", "证券代码", "交易代码", "代码")) == code, "深交所基金代码不符")
            on = day(_field(items, ("交易日期", "交易日", "日期", "统计日期")), trading=True)
            if archive and on > last:
                continue
            check(first <= on <= min(last, at.date()) and on not in seen, "深交所日期越界或重复")
            seen.add(on)
            if shares:
                total = _scaled(items, ("基金份额", "基金总份额", "总份额", "规模", "基金规模", "期末份额", "份额"), "份")
                value = EtfDaily(total_shares=total)
            else:
                ohlc = [_field(items, (name, name + "(元)", name + "价(元)")) for name in ("开盘", "最高", "最低")]
                ohlc.append(_field(items, ("收盘价(元)", "今收(元)", "收盘(元)", "今收")))
                ref = _field(items, ("前收", "前收(元)", "前收盘价", "前收盘价(元)"), optional=True)
                currency = items.get("交易币种") or items.get("交易货币")
                check(currency in (None, "元", "人民币", "CNY"), "交易币种不符")
                value = EtfDaily(**prices(ohlc), reference_price=number(ref, "前收", optional=True, positive=True),
                                 volume_shares=_scaled(items, ("成交量",), "份"),
                                 amount_yuan=_scaled(items, ("成交额", "成交金额"), "元"),
                                 currency="CNY" if currency else None)
            yield Point(FactKey(market, on, code, "shares" if shares else "price"), value, None if shares else on)

    return Request("szse." + catalog, sid, SZ + urlencode(query), dict(window(first, last), page=page),
                   parse, referer=REFERERS[market], archive_date=None if shares else boundary,
                   pagination=lambda raw: (int(_sz_tab(raw, catalog, tab)[0]["pagecount"]), None))


def etf_history(sid: str, first: date, last: date, *, page=1, archive=False) -> Request:
    """按市场构造上交所日 K 或深交所 1815 指定页。"""
    code, market = symbol(sid)
    if market == "SZ":
        return _sz_etf(sid, first, first if archive else last, shares=False, page=page, archive=archive)
    url = f"https://yunhq.sse.com.cn:32042/v1/sh1/dayk/{code}?" + urlencode(dict(
        begin=first.strftime("%Y%m%d"), end=last.strftime("%Y%m%d"), period="day",
        select="date,open,high,low,close,volume,amount"))

    def parse(raw, at):
        doc = decode(raw)
        check(isinstance(doc, dict) and doc.get("code") == code, "上交所行情代码不符")
        rows = doc.get("kline")
        check(isinstance(rows, list) and all(type(doc.get(k)) is int for k in ("begin", "end", "total"))
              and 0 <= doc["begin"] <= doc["end"] <= doc["total"]
              and doc["end"] - doc["begin"] == len(rows), "上交所日 K 条数或区间不符")
        previous = None
        for row in rows:
            check(isinstance(row, list) and len(row) == 7, "上交所日 K 缺列")
            on = day(row[0], trading=True)
            check(first <= on <= min(last, at.date()) and (not previous or previous < on), "上交所日期越界或乱序")
            previous = on
            value = EtfDaily(**prices(row[1:5]), volume_shares=number(row[5], "成交量"),
                             amount_yuan=number(row[6], "成交额"))
            yield Point(FactKey(market, on, code, "price"), value, on)

    return Request("sse.yunhq", sid, url, window(first, last), parse, referer=REFERERS[market])


def sz_price_requests(sid: str, dates: tuple[date, ...], boundary: date | None) -> list[Request]:
    """由近及远，归档截至日当天也逐日查。现行表区间包含首尾和休市日。"""
    requests = []
    stop = len(dates)
    while stop:
        i = stop - 1
        end = dates[i]
        archive = boundary is not None and end <= boundary
        if not archive:
            while (i and (end - dates[i - 1]).days < SNAPSHOT_DAYS
                   and (not boundary or dates[i - 1] > boundary)):
                i -= 1
        requests.append(etf_history(sid, dates[i], end, archive=archive))
        stop = i
    return requests


def shares(sid: str, on: date) -> Request:
    """按代码与日期核实 ETF 日终总份额，万份换成份。"""
    code, market = symbol(sid)
    check(is_session(on), "日终份额仅核对交易日")
    if market == "SZ":
        return _sz_etf(sid, on, on, shares=True, page=1)
    url = SH + urlencode(dict(sqlId=SCALE, isPagination="false", SEC_CODE=code, STAT_DATE=on))

    def parse(raw, at):
        doc = decode(raw)
        check(doc.get("sqlId") == SCALE and not doc.get("actionErrors") and not doc.get("fieldErrors"),
              "上交所份额接口返回错误或报表不符")
        rows = records(doc.get("result"))
        check(len(rows) <= 1, "上交所日终份额重复")
        for row in rows:
            check(row.get("SEC_CODE") == code and day(row.get("STAT_DATE")) == on <= at.date(), "份额代码或日期不符")
            total = number(row.get("TOT_VOL"), "上交所万份", scale=10000)
            yield Point(FactKey(market, on, code, "shares"), EtfDaily(total_shares=total))

    return Request("sse.JJGM_SEARCH_L", sid, url, {"date": on.isoformat()}, parse, referer=REFERERS[market])


def share_requests(sid: str, dates: tuple[date, ...]) -> list[Request]:
    """沪市逐日取，深市按连续缺段分月取第一页，后续按原表页数补齐。"""
    _, market = symbol(sid)
    if market == "SH":
        return [shares(sid, on) for on in reversed(dates)]
    return [_sz_etf(sid, month[0], month[-1], shares=True, page=1)
            for _, dates_in_month in groupby(dates, key=lambda d: (d.year, d.month))
            if (month := list(dates_in_month))]


def next_page(request: Request, page: int) -> Request:
    """保留原深市报表类别和日期。"""
    p = request.params
    return _sz_etf(request.target, date.fromisoformat(p["start"]), date.fromisoformat(p["end"]),
                   shares=request.source == SZ_SHARES, page=page,
                   archive=request.source == SZ_ARCHIVE)


def _board_sum(rows, key, amount, required):
    if not rows:
        return None
    labels = [_clean(r.get(key)) for r in rows]
    selected = [r for r, label in zip(rows, labels) if label in required]
    if len(selected) != len(required) or not required.issubset(labels):
        # 只显示短板块名或沪市类别码，不能把任意远端文本写入更新记录。
        visible = [s if re.fullmatch(r"[\u4e00-\u9fffAB]{1,16}|ETF|LOF|ABS|[0-9]{1,2}", s) else "未知"
                   for s in labels[:20]]
        raise Invalid(f"A 股板块缺失或重复（收到：{'、'.join(visible)}）")
    values = [number(r.get(amount), "板块成交金额") for r in selected]
    check(all(x == x.quantize(Decimal("0.01")) for x in values), "板块金额超出亿元两位精度")
    return sum(values) * 100000000


def turnover(market: str, on: date) -> Request:
    """取一个市场的一天 A 股日报，统一存为元。"""
    check(is_session(on) and market in REFERERS, "非沪深北交易日或市场不符")
    legacy = on <= date(2021, 12, 24)
    if market == "SH":
        query = (dict(searchDate=on, sqlId="COMMON_SSE_SJ_GPSJ_CJGK_DAYCJGK_C", stockType="90") if legacy
                 else dict(sqlId="COMMON_SSE_SJ_GPSJ_CJGK_MRGK_C", PRODUCT_CODE="01,02,03,11,17",
                           type="inParams", SEARCH_DATE=on))
        url = SH + urlencode(query)
    elif market == "SZ":
        url = SZ + urlencode(dict(SHOWTYPE="JSON", CATALOGID="1803_sczm", TABKEY="tab1", txtQueryDate=on))
    else:
        check(on >= date(2021, 11, 15), "北交所开市前不计入")
        url = "https://www.bse.cn/marketStatController/dailyReport.do?HQJSRQ=" + on.strftime("%Y%m%d")

    def parse(raw, at):
        check(on <= at.date(), "成交额日期晚于取得日")
        if market == "SH":
            doc = decode(raw)
            check(not doc.get("actionErrors") and doc.get("sqlId", query["sqlId"]) == query["sqlId"], "沪市报表不符")
            rows = records(doc.get("result"))
            check(all(day(r.get("CAL_DATE" if legacy else "TRADE_DATE")) == on for r in rows), "沪市日报日期不符")
            if legacy:
                codes = {"1", "48"} if on >= date(2019, 7, 22) else {"1"}
                amount = _board_sum(rows, "PRODUCT_TYPE", "TX_AMOUNT", codes)
            else:
                amount = _board_sum(rows, "PRODUCT_CODE", "TRADE_AMT", {"01", "03"})
        elif market == "SZ":
            meta, rows = _sz_tab(raw, "1803_sczm", "tab1")
            check(meta.get("subname") == on.isoformat() or not rows and not meta.get("subname"), "深市日报日期不符")
            check(_clean(meta["cols"].get("cjje")) == "成交金额(亿元)"
                  and meta["cols"].get("lbmc") == "证券类别", "深市日报成交额单位不符")
            boards = {"主板A股", "创业板A股"}
            if on < date(2021, 4, 6):
                # 两板合并前中小板独立列示，不同表头下仅计入一次。
                boards.add("中小板")
                for row in rows:
                    label = _clean(row.get("lbmc"))
                    if label == "创业板":
                        row["lbmc"] = "创业板A股"
                    elif label in ("中小板A股", "中小企业板", "中小企业板A股"):
                        row["lbmc"] = "中小板"
            amount = _board_sum(rows, "lbmc", "cjje", boards)
        else:
            body = raw.strip()
            check(body.startswith(b"null(") and body.endswith(b")"), "北交所日报格式不符")
            rows = records(decode(body[5:-1]))
            check(all(day(r.get("rq")) == on for r in rows), "北交所日报日期不符")
            stocks = [r for r in rows if str(r.get("xxzrlx")) == "2"]
            check(len(stocks) <= 1, "北交所股票分项重复")
            amount = number(stocks[0].get("hqcjje"), "北市元金额", optional=True) if stocks else None
        if amount is not None:
            yield Point(FactKey(market, on), MarketTurnover(amount_yuan=amount), on)

    return Request(market.lower() + ".turnover", market, url, {"date": on.isoformat()},
                   parse, referer=REFERERS[market])
