"""麦蕊主源。按证券请求，所有沪深 ETF 共用同一净值和档案接口。"""

from bisect import bisect_right
from datetime import date
from urllib.parse import urlencode

from pmi.store.facts import EtfDaily, EtfReport, FactKey, IndexPrice, StockCapital, StockFinance, StockPrice

from .calendar import is_session, sessions
from .core import Listing, Point, Request
from .fields import (Incomplete, Invalid, check, day, decode, missing, number, prices, publication,
                     records, symbol, text, window)

HOST = "https://api.mairuiapi.com"
# 其余三条指数的基日均早于本项目的交易日历起点。
INDICES = {"000001.SH": None, "000688.SH": date(2019, 12, 31), "399001.SZ": None, "399006.SZ": None}
NAV_SOURCE = "mairui.jj.lsjz"
FINANCE = {
    "income": ("yyzsr yysr gsmgsyzzdjlr jlrhfcjcx jlr yycb jbmgsy lxzc sxfjyjzc yyzcb yylr "
               "lxsr sxfjyjsr tzsy gyjzbdsy hdsy qtywsr qtsy fldzcczsy").split(),
    "pershareindex": "jqjzcsyl jbmgsy mgjyhdxjl xsmlv xsjlv".split(),
    "cashflow": "jyhdcsdxjlxj jyhdxjlrxj jyhdxjlcxj".split(),
    "balance": "gsmgdqsyhj zczj fzhj j_kcg".split(),
}
UNITS = {"jbmgsy": "元/股", "mgjyhdxjl": "元/股", "jqjzcsyl": "%", "xsmlv": "%", "xsjlv": "%",
         "send": "元/10股", "give": "股/10股", "change": "股/10股"}


def _url(path, first, last):
    return HOST + "/" + path + "?" + urlencode({"st": first.strftime("%Y%m%d"), "et": last.strftime("%Y%m%d")})


def _rows(raw, sid=None, *, profile=False):
    try:
        doc = decode(raw)
    except Invalid:
        for word in ("访问频率", "次数超限", "无权限", "证书过期", "证书无效"):
            if word.encode() in raw:
                raise Invalid("麦蕊请求失败，" + word) from None
        raise
    if isinstance(doc, dict):
        if "error" in doc or "msg" in doc:
            code = doc.get("code")
            detail = f"（错误码 {code}）" if type(code) is int else ""
            raise Invalid("麦蕊接口返回错误" + detail)
        if profile:
            doc = [doc]
    for original in records(doc):
        row = {k.strip().lower(): v for k, v in original.items()}
        check(len(row) == len(original), "麦蕊字段名冲突")
        if sid:
            identities = (sid, sid[:6], sid[-2:] + sid[:6], sid[-2:] + "." + sid[:6])
            for field in ("dm", "stock_id", "zqdm", "jjdm"):
                if field in row:
                    check(str(row[field]).strip().upper() in identities, "返回证券代码与请求不符")
            check(str(row.get("jys", sid[-2:])).upper() == sid[-2:], "返回市场与请求不符")
        yield row


# GBK 中按拼音排列的一级汉字，各首字母区间从这些字开始。
_INITIALS = "ABCDEFGHJKLMNOPQRSTWXYZ"
_STARTS = tuple(c.encode("gbk") for c in "啊芭擦搭蛾发噶哈击喀垃妈拿哦啪期然撒塌挖昔压匝")


def _initials(name: str) -> str | None:
    result = []
    for char in name:
        if char.isascii() and char.isalnum():
            result.append(char.upper())
            continue
        code = char.encode("gbk", errors="ignore")
        if _STARTS[0] <= code <= b"\xd7\xf9" and code[1] >= 0xa1:
            result.append(_INITIALS[bisect_right(_STARTS, code) - 1])
    return "".join(result) or None


def catalog(kind: str) -> Request:
    """生成沪深股票或 ETF 全表请求，代码始终按文本处理。"""
    check(kind in ("stock", "etf"), "目录类型不支持")
    path = "hslt/list" if kind == "stock" else "fd/list/etf"

    def parse(raw, at):
        seen = set()
        for row in _rows(raw):
            dm = text(row.get("dm"), "目录代码").upper()
            code, _, suffix = dm.partition(".")
            market = suffix if missing(row.get("jys")) else text(row["jys"], "目录市场").upper()
            check(market, "目录缺少市场标识")
            check(not suffix or suffix == market, "目录市场标记冲突")
            if market == "BJ":
                continue
            code, market = symbol(f"{code}.{market}")
            check((market, code) not in seen, "目录代码重复")
            seen.add((market, code))
            name = text(row.get("mc"), "证券简称")
            pinyin = _initials(name) if missing(row.get("py")) else text(row["py"], "拼音")
            yield Listing(market, code, name, pinyin, day(row.get("ssrq"), "上市日", optional=True))

    return Request("mairui." + path.replace("/", "."), kind, HOST + "/" + path, {}, parse)


def _history(sid, first, last, *, index):
    code, market = symbol(sid)
    path = "hsindex/history" if index else "hsstock/history"
    url = _url(f"{path}/{sid}/d" + ("" if index else "/n"), first, last)

    def parse(raw, at):
        seen = set()
        for row in _rows(raw, sid):
            on = day(row.get("t"), "交易日", trading=True)
            if on == at.date() and at.hour < 15:
                continue
            check(first <= on <= last and on <= at.date(), "行情日期超出请求区间或晚于取得日")
            check(on not in seen, "交易日重复")
            seen.add(on)
            sf = number(row.get("sf"), "sf", optional=index)
            check(sf in ((None, 0) if index else (0, 1)), "停牌标记 sf 无效")
            key = FactKey(market, on, code)
            vol = number(row.get("v"), "成交量", optional=sf == 1)
            amt = number(row.get("a"), "成交额", optional=sf == 1)
            # 两个 history 的 pc 都是来源前收，可能与相邻 K 线收盘不同。指数前收保留在原件中。
            pc = row.get("pc")
            previous = number(row.get("preclose") if missing(pc) else pc, "前收", optional=True, positive=True)
            if sf == 1:
                check(not vol and not amt, "停牌标记与非零成交冲突")
                yield Point(key, StockPrice(sf=1, volume_lots=vol, amount_yuan=amt, previous_close=previous), on)
                continue
            values = prices(row.get(k) for k in "ohlc")
            check(row.get("volume_unit", "手") == "手" and row.get("amount_unit", "元") == "元",
                  "日 K 量额单位不符")
            if index:
                check(vol > 0 and amt > 0, "指数成交量额应为正数")
                value = IndexPrice(**values, volume=vol, volume_unit="手", amount_yuan=amt)
            else:
                value = StockPrice(**values, sf=0, volume_lots=vol, amount_yuan=amt, previous_close=previous)
            yield Point(key, value, on)
        if index and seen:
            # 科创 50 的历史从基日起算，上市前的日期不构成缺口。
            start = max(first, INDICES[sid] or first)
            if start <= last:
                gaps = set(sessions(start, last)) - seen
                # 今日尚未发布不影响历史入库，收盘前返回的当日快照也不算完整日线。
                gaps.discard(at.date())
                if gaps:
                    raise Incomplete(f"指数日 K 缺 {len(gaps)} 个交易日，首个缺日 {min(gaps)}")

    return Request("mairui." + path.replace("/", "."), sid, url, window(first, last), parse,
                   last_session=last if is_session(last) else None)


def stock_history(sid: str, first: date, last: date) -> Request:
    """请求沪深不复权日线，单独保留 sf 停牌依据。"""
    return _history(sid, first, last, index=False)


def index_history(sid: str, first: date, last: date) -> Request:
    """核对四大指数日 K，逐日检查有无空缺。"""
    check(sid in INDICES, "仅启用总览四大指数")
    return _history(sid, first, last, index=True)


def capital(sid: str, first: date, last: date) -> Request:
    """请求股本生效记录，保留窗口前基准和独立披露日期。"""
    code, market = symbol(sid)
    # 一次取回窗口前的股本变动，基准日用 bdrq 选，不用披露日替代生效日。
    url = _url(f"hsstock/financial/capital/{sid}", date(1990, 1, 1), last)

    def parse(raw, at):
        for row in _rows(raw, sid):
            on = day(row.get("bdrq"), "股本变动日")
            if on > last:
                continue  # 已披露但尚未生效
            published = publication(row.get("plrq"), at)
            total = number(row.get("zgb"), "总股本", integer=True, positive=True)
            free = number(row.get("ysltag"), "流通 A 股", optional=True, integer=True)
            locked = number(row.get("xsltgf"), "限售股", optional=True, integer=True)
            check((free or 0) + (locked or 0) <= total, "分项股数超过总股本")
            yield Point(FactKey(market, on, code),
                        StockCapital(total_shares=total, tradable_a_shares=free, restricted_shares=locked),
                        published)

    return Request("mairui.hsstock.financial.capital", sid, url, window(first, last), parse)


def finance(sid: str, table: str, first: date, last: date) -> Request:
    """按财报类型选列，金额、每股指标和比率使用各自单位。"""
    code, market = symbol(sid)
    check(table in FINANCE, "未知财务表")
    url = _url(f"hsstock/financial/{table}/{sid}", first, last)

    def parse(raw, at):
        for row in _rows(raw, sid):
            period = day(row.get("jzrq"), "报告期")
            if not first <= period <= last:
                continue  # 接口按披露日筛选时，可能同时带回上年年报
            published = publication(row.get("plrq"), at, since=period)
            check(any(k in row for k in FINANCE[table]), "财务表未返回任何约定字段")
            for k in FINANCE[table]:
                if k in row:
                    value = number(row[k], k, optional=True, signed=True)
                    yield Point(FactKey(market, period, code, table, k),
                                StockFinance(value=value, unit=UNITS.get(k, "元")), published)

    return Request("mairui.hsstock.financial." + table, sid, url, window(first, last), parse)


def _dividend_row(row, at, market, code):
    """预案可能先于期末公告。未标报告期的分派只按有依据的事件日记录。"""
    period = day(row.get("rdate"), "分红报告期", optional=True)
    published = publication(row.get("sdate"), at)
    dates = {k: day(row.get(k), k, optional=True) for k in ("cdate", "edate", "hdate")}
    on = period or dates["cdate"] or dates["edate"] or dates["hdate"] or day(row.get("sdate"), optional=True)
    check(on, "分红记录缺少报告期及可定位的事件日期")
    kind = "dividends" if period else "dividend_event"
    values = {}
    for k in ("send", "give", "change"):
        if k in row:
            values[k] = StockFinance(value=number(row[k], k, optional=True), unit=UNITS[k])
    if "line" in row:
        values["line"] = StockFinance(text_value=None if missing(row["line"]) else text(row["line"], "分红进度"))
    for k, stamp in dates.items():
        if k in row:
            values[k] = StockFinance(text_value=stamp.isoformat() if stamp else None)
    check(values, "分红记录缺少约定字段")
    return [Point(FactKey(market, on, code, kind, k), value, published) for k, value in values.items()]


def dividends(sid: str) -> Request:
    """独立校验各条分派，整表都无法定位时保留失败原因。"""
    code, market = symbol(sid)

    def parse(raw, at):
        accepted = False
        error = None
        for row in _rows(raw, sid):
            try:
                points = _dividend_row(row, at, market, code)
            except Invalid as exc:
                error = exc
                continue
            accepted = True
            yield from points
        if error and not accepted:
            raise error

    return Request("mairui.hscp.jnfh", sid, f"{HOST}/hscp/jnfh/{code}", {}, parse,
                   empty_is_complete=True)


def nav_value(unit, cumulative, currency=None) -> EtfDaily:
    nav = number(unit, "单位净值", positive=True, optional=True)
    acc = number(cumulative, "累计净值", positive=True, optional=True)
    if missing(currency):
        currency = None
    elif currency in ("人民币", "人民币元", "元"):
        currency = "CNY"
    else:
        check(isinstance(currency, str) and len(currency) == 3 and currency.isascii()
              and currency.isalpha(), "净值币种格式不符")
        currency = currency.upper()
    check(nav is not None or acc is not None, "单位净值和累计净值同时缺失")
    return EtfDaily(unit_nav=nav, cumulative_nav=acc, currency=currency)


def nav(sid: str, first: date, last: date) -> Request:
    """按净值归属日截取历史，保留来源实际披露的币种。"""
    code, market = symbol(sid)

    def parse(raw, at):
        seen = set()
        for row in _rows(raw, sid):
            on = day(row.get("jzrq") or row.get("t"), "净值归属日")
            if not first <= on <= last:
                continue  # 该端点可返回成立以来的完整历史
            check(on <= at.date() and on not in seen, "净值日期重复或晚于取得日")
            seen.add(on)
            if row.get("jzrq") and row.get("t"):
                check(day(row["t"]) == on, "净值归属日期冲突")
            value = nav_value(row.get("dwjz"), row.get("ljjz"), row.get("currency", row.get("bz")))
            yield Point(FactKey(market, on, code, "nav"), value, publication(row.get("plrq"), at, since=on))

    return Request(NAV_SOURCE, sid, _url(f"jj/lsjz/{code}", first, last), window(first, last), parse)


def profile(sid: str) -> Request:
    """按取得日保留单只 ETF 档案，不据此推算逐日份额。"""
    code, market = symbol(sid)

    def parse(raw, at):
        rows = list(_rows(raw, sid, profile=True))
        check(len(rows) <= 1, "同一 ETF 返回多份档案")
        for row in rows:
            fields = "qc jc lx pub gm glr tgr glfv tgfl bjjz gzbd ljfh".split()
            check(any(k in row for k in fields), "ETF 档案缺少约定字段")
            for k in fields:
                if not missing(row.get(k)):
                    # 档案是取得日快照，费率保留原文，季报规模不作逐日份额。
                    yield Point(FactKey(market, at.date(), code, "profile", k, "text"),
                                EtfReport(text_value=str(row[k]).strip()))

    return Request("mairui.jj.jjgk", sid, f"{HOST}/jj/jjgk/{code}", {}, parse)
