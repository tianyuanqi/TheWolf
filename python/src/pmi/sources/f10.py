"""经营三维及同花顺三级行业快照。当前成员只归属于本次取得日。"""

import re
from datetime import date
from html.parser import HTMLParser
from urllib.parse import urlencode

from pmi.store.facts import FactKey, StockSupplement

from .core import Point, Request
from .fields import Invalid, check, day, decode, number, records, symbol, text

THS = "https://basic.10jqka.com.cn"
FIELD_URL = THS + "/{code}/field.html"
METRICS = {
    "market_value": ("quote", "元"), "change_rate_5_days": ("iwencai", "%"), "pe_ttm": ("quote", "倍"),
    "operating_income_total": ("finance", "元"), "parent_holder_net_profit": ("finance", "元"),
    "index_weighted_avg_roe": ("finance", "%"),
}
# 17 沪A / 18 沪B / 19 沪市退市 / 22 沪市其他 / 33 深A / 34 深B / 35 深市风险警示/退市 / 36 深市退市/老三板 / 151 北交所
MARKETS = {"17": "SH", "18": "SH", "19": "SH", "22": "SH",
           "33": "SZ", "34": "SZ", "35": "SZ", "36": "SZ", "151": "BJ"}


def _ths(doc, period):
    check(str(doc.get("status_code")) == "0", "同花顺经营分析接口返回错误")
    for group in records(doc.get("data")):
        kind = {"product": "product", "industry": "industry", "area": "region"}.get(group.get("analysis_type"))
        if not kind:
            continue
        for frame in records(group.get("time_operate_index_item_list")):
            if day(frame.get("time"), "经营报告期") != period:
                continue
            for item in records(frame.get("product_index_item_list")):
                if str(item.get("level")) != "1":
                    continue
                for metric in records(item.get("index_analysis_list")):
                    if metric.get("index_id") != "income":
                        continue
                    factor = {"元": 1, "万元": 10000, "亿元": 100000000}.get(metric.get("index_unit"))
                    check(factor and metric.get("index_currency") in ("CNY", "人民币"), "经营收入单位或币种不符")
                    yield kind, item.get("product_name"), metric.get("index_value"), factor, metric.get("account")


def _em(doc, sid, period):
    rows = doc.get("zygcfx") if isinstance(doc, dict) else doc
    for item in records(rows):
        check((item.get("SECUCODE"), item.get("SECURITY_CODE")) == (sid, sid[:6]), "东财经营分析证券不符")
        if day(item.get("REPORT_DATE"), "经营报告期") != period:
            continue
        kind = {"1": "industry", "2": "product", "3": "region"}.get(str(item.get("MAINOP_TYPE")))
        if kind:
            yield kind, item.get("ITEM_NAME"), item.get("MAIN_BUSINESS_INCOME"), 1, item.get("MBI_RATIO")


def business(sid: str, period: date, *, eastmoney=False) -> Request:
    """按披露期读取经营三维，东财作为独立可选请求。"""
    code, market = symbol(sid)
    if eastmoney:
        url = "https://emweb.securities.eastmoney.com/PC_HSF10/BusinessAnalysis/PageAjax?code=" + market + code
    else:
        url = THS + "/basicapi/operate/index/v1/product_index_query/?" + urlencode(dict(
            code=code, market=17 if market == "SH" else 33, type="stock", account=1, timeField="date",
            analysisTypes="product,area,industry", sortIndex="income", currency="CNY", level=1,
            expands="product_introduction", locale="zh_CN", date=period), safe=",")

    def parse(raw, at):
        check(period <= at.date(), "经营报告期晚于取得日")
        doc = decode(raw)
        rows = _em(doc, sid, period) if eastmoney else _ths(doc, period)
        if not eastmoney and isinstance(doc, dict):
            intro = doc.get("product_introduction")
            if isinstance(intro, str) and intro.strip():
                yield Point(FactKey(market, period, code, "introduction", intro.strip(), "text"),
                            StockSupplement(value=None, unit=None, report_date=period))
        seen = set()
        for kind, label, amount, scale, ratio in rows:
            name = text(label, "经营分项")
            check((kind, name) not in seen, "经营分项重复")
            seen.add((kind, name))
            # 同花顺 account 与东财 MBI_RATIO 原始值均为 0~1 小数，需乘 100 转为百分数；抵销/抵消行不输出占比
            raw_ratio = None if ("抵销" in name or "抵消" in name) else ratio
            for metric, value, factor, unit in (("income", amount, scale, "元"), ("ratio", raw_ratio, 100, "%")):
                parsed = number(value, metric, signed=True, optional=True, scale=factor)
                if parsed is not None:
                    yield Point(FactKey(market, period, code, kind, name, metric),
                                StockSupplement(value=parsed, unit=unit, report_date=period))

    return Request("eastmoney.business" if eastmoney else "ths.business", sid, url,
                   {"period": period.isoformat()}, parse, referer=THS + f"/{code}/operate/" if not eastmoney else None)


class FieldPage(HTMLParser):
    def __init__(self, raw):
        super().__init__()
        self.title = self.scope = self.period = ""
        self.table = self.row = self.cell = None
        self.section = None
        self.tables = {}
        try:
            html = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            try:
                html = raw.decode("gb18030")
            except UnicodeDecodeError:
                raise Invalid("同花顺行业页无法按 UTF-8 或 GB18030 解码") from None
        self.feed(html)

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if tag == "title":
            self.section = "title"
        if tag == "p" and "threecate" in attrs.get("class", "").split():
            self.section = "scope"
        if tag == "a" and attrs.get("targ") == "hy3_1":
            self.section = "period"
        if tag == "table":
            self.table = []
            self.tables.setdefault(attrs.get("id", ""), []).append(self.table)
        if self.table is not None and tag == "tr":
            self.row = []
        if self.row is not None and tag in ("td", "th"):
            self.cell = []

    def handle_data(self, value):
        if self.section:
            setattr(self, self.section, getattr(self, self.section) + value)
        if self.cell is not None:
            self.cell.append(value)

    def handle_endtag(self, tag):
        if (tag, self.section) in (("title", "title"), ("p", "scope"), ("a", "period")):
            self.section = None
        if tag in ("td", "th") and self.cell is not None:
            self.row.append("".join(self.cell).strip())
            self.cell = None
        if tag == "tr" and self.row is not None:
            self.table.append(self.row)
            self.row = None
        if tag == "table":
            self.table = None


def industry(sid: str) -> Request:
    """核对同花顺三级行业路径和本股所在的成员表。"""
    code, market = symbol(sid)

    def parse(raw, at):
        page = FieldPage(raw)
        check(re.search(r"[（(]" + code + r"[)）]", page.title), "同花顺行业页证券代码不符")
        match = re.search(r"([^（）()]+?--[^（）()]+?--[^（）()]+?)\s*[（(]共\s*(\d+)\s*家[）)]", page.scope)
        check(match, "缺少同花顺三级行业路径")
        levels = re.sub(r"^三级行业分类[：:]\s*", "", match[1].strip()).split("--")
        check(len(levels) == 3 and all(s.strip() for s in levels), "三级行业层级不完整")
        tables = page.tables.get("hy3_table_1", [])
        check(len(tables) == 1, "三级行业成员表不唯一")
        members = [r[0] for r in tables[0] if r and re.fullmatch(r"\d{6}", r[0])]
        check(code in members and len(members) == len(set(members)), "行业成员表缺本股或代码重复")
        period = day(page.period.strip(), "成员表报告期", optional=True)
        path = " / ".join(s.strip() for s in levels)
        for member in members:
            yield Point(FactKey(market, at.date(), code, "industry_members", path, member),
                        StockSupplement(value=None, unit=None, report_date=period))

    return Request("ths.industry", sid, FIELD_URL.format(code=code), {}, parse)


def peers(sid: str, industry_name: str, metric: str) -> Request:
    """读取一项行业指标，保留同批成员值、排名、行业中值和指标日期。"""
    code, market = symbol(sid)
    check(metric in METRICS, "未登记的行业指标")
    route, unit = METRICS[metric]
    url = THS + "/basicapi/index/industry/detail?" + urlencode(dict(code=code, index=metric, source=route))

    def parse(raw, at):
        doc = decode(raw)
        check(str(doc.get("status_code")) == "0", "同花顺行业接口返回错误")
        rank = doc["data"]["rank"]
        owner, group, meta = rank["that"], rank["industry"], rank["index"]
        check(owner["code"] == code and MARKETS.get(str(owner["market_id"])) == market,
              f"行业指标证券不符（{owner.get('code')}/{owner.get('market_id')}）")
        check(group["name"].removesuffix("Ⅲ") == industry_name.removesuffix("Ⅲ"), "三级行业名称不符")
        implicit = metric == "pe_ttm" and (meta.get("unit") is None or
                    meta["unit"] == "" and meta.get("standard") == "VALUATION_NEGATIVE_NORMAL")
        check(meta["key"] == metric and (meta.get("unit") == unit or implicit), "行业指标或单位不符")
        finance = route == "finance"
        period = day(rank["version"]["that"]["id" if finance else "name"], "指标日期", trading=not finance)
        check(period <= at.date() and (not finance or period.strftime("%m%d") in ("0331", "0630", "0930", "1231")),
              "行业指标日期不符")
        batch = f"{industry_name}/{metric}/{at.isoformat()}"

        def point(item, value, suffix, label):
            return Point(FactKey(market, at.date(), code, "peers", item, metric + suffix),
                         StockSupplement(value=value, unit=label, batch_id=batch, report_date=period))

        seen = set()
        for row in records(rank["detail"]):
            row_code = row.get("code")
            exchange = MARKETS.get(str(row.get("market_id")))
            # 同业列表可能夹带非沪深北代码（如港股/境外）或未登记边缘市场码；仅跳过边缘同行行，不阻断整批 6 项对比。
            # 本股由上方 owner 校验与下方 sid in seen 严格兜底，保留成员维持同花顺原排名与原中位数。
            if not exchange or not isinstance(row_code, str) or not re.fullmatch(r"[0-9]{6}", row_code):
                continue
            member = f"{row_code}.{exchange}"
            check(member not in seen, f"行业对比成员重复（{member}）")
            seen.add(member)
            val = number(row.get("value"), metric, optional=True, signed=True)
            place = number(row.get("rank"), "排名", positive=True, optional=True, integer=True)
            if member == sid:
                check(val == number(owner.get("value"), metric, optional=True, signed=True)
                      and place == owner.get("rank"), "本股值或名次与行业列表不一致")
            yield point(member, val, "", unit)
            yield point(member, place, ".rank", "名")
        # 行业总家数可能包含没有本项读数的成员，明细按实收行保留。
        check(sid in seen, f"行业指标明细缺少本股（{sid}）")
        yield point(industry_name, number(group.get("median_value"), "中值", optional=True, signed=True),
                    ".median", unit)

    return Request("ths.peers", sid, url, {"kind": metric, "industry": industry_name}, parse,
                   referer=FIELD_URL.format(code=code))
