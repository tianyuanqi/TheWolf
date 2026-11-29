"""同花顺公开 F10 的指定三级成员表、六项来源列表和财报披露日。"""

from decimal import Decimal, InvalidOperation
from html.parser import HTMLParser
import json
import re
from urllib.parse import urlencode

from .sources import day, invalid
from pmi.market_data.storage.database import digest

HOST = "basic.10jqka.com.cn"
BASE = "https://" + HOST
ROUTES = {
    "market_value": "quote",
    "change_rate_5_days": "iwencai",
    "pe_ttm": "quote",
    "operating_income_total": "finance",
    "parent_holder_net_profit": "finance",
    "index_weighted_avg_roe": "finance",
}
UNITS = {
    "market_value": "元",
    "pe_ttm": "倍",
    "operating_income_total": "元",
    "parent_holder_net_profit": "元",
    "change_rate_5_days": "%",
    "index_weighted_avg_roe": "%",
}
MARKETS = {"17": "SH", "22": "SH", "33": "SZ", "35": "SZ", "151": "BJ"}


class FieldPage(HTMLParser):
    def __init__(self, raw):
        super().__init__()
        self.title = self.scope = self.period = ""
        self.table = self.row = self.cell = None
        self.section = None
        self.tables = {}
        self.feed(raw.decode("utf-8-sig"))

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


def compact_name(name):
    return "".join(name.split()) if isinstance(name, str) else ""


def issuer_title(title, stock):
    name = compact_name(stock["name"])
    return bool(name and re.search(re.escape(name) + r"[（(]" + stock["code"] + r"[)）]", compact_name(title)))


def member_table(raw, stock, catalog):
    page = FieldPage(raw)
    if not issuer_title(page.title, stock):
        raise invalid("F10 行业页的公司与所选股票不一致")
    match = re.search(r"([^（）\n]*--[^（）\n]*--[^（）\n]*)\s*（共\s*(\d+)\s*家）", page.scope)
    tables = page.tables.get("hy3_table_1", [])
    if not match or len(tables) != 1:
        raise invalid("F10 三级行业或指定成员表无法核对")
    levels = [s.strip() for s in re.sub(r"^三级行业分类[：:]\s*", "", match[1].strip()).split("--")]
    if len(levels) != 3 or not all(levels):
        raise invalid("F10 三级行业路径不完整")
    period = day(page.period.strip()).isoformat()
    members = []
    for row in tables[0]:
        if not row or row[0] in ("代码", "股票代码", "证券代码"):
            continue
        if len(row) < 2 or not re.fullmatch(r"[0-9]{6}", row[0]):
            raise invalid("F10 成员表内的代码无法核对")
        candidate = catalog.get(row[0])
        if not candidate or compact_name(candidate["name"]) != compact_name(row[1]) or candidate["id"] in members:
            raise invalid("F10 同行身份尚待核对：" + row[0] + " " + row[1])
        members.append(candidate["id"])
    if stock["id"] not in members:
        raise invalid("所选股票未列在 F10 指定成员表中")
    return dict(
        provider="同花顺 F10",
        industry="ths-l3-" + digest(["同花顺 F10", *levels])[:24],
        levels=levels,
        path=" / ".join(levels),
        members=members,
        table_id="hy3_table_1",
        table_period=period,
        headline_count=int(match[2]),
        actual_count=len(members),
        representative=stock["id"],
    )


def metric_url(code, key):
    return (
        BASE
        + "/basicapi/index/industry/detail?"
        + urlencode({"code": code, "index": key, "source": ROUTES[key]})
    )


def decimal_value(value):
    if value is None:
        return None
    try:
        if isinstance(value, str) and Decimal(value).is_finite():
            return value
    except InvalidOperation:
        pass
    raise invalid("F10 指标值或行业中值格式无法核对")


def metric_batch(raw, key, stock, membership, catalog, cutoff):
    data = json.loads(raw)
    rank = data["data"]["rank"]
    meta, group, owner, source = rank["index"], rank["industry"], rank["that"], rank["version"]["that"]
    if (
        data.get("status_code") != 0
        or meta["key"] != key
        or owner["code"] != stock["code"]
        or compact_name(owner["name"]) != compact_name(stock["name"])
        or MARKETS.get(str(owner["market_id"])) != stock["market"]
    ):
        raise invalid("F10 指标的公司或市场身份不符")
    finance = ROUTES[key] == "finance"
    date = day(source["id" if finance else "name"]).isoformat()
    if finance and (date > cutoff or date != membership["table_period"]):
        raise invalid(f"F10 财务报告期为 {date}，与本次成员表或截至日不符")
    # F10 以估值字段的标准类型标识无量纲倍数，实际响应的 unit 也可能为空字符串。
    implicit_pe = key == "pe_ttm" and (
        meta["unit"] is None or (meta["unit"] == "" and meta.get("standard") == "VALUATION_NEGATIVE_NORMAL")
    )
    if meta["unit"] != UNITS[key] and not implicit_pe:
        raise invalid("F10 指标的来源单位无法核对")
    if group["name"].removesuffix("Ⅲ") != membership["levels"][-1].removesuffix("Ⅲ"):
        raise invalid("F10 指标行业与三级成员表不符")
    rows = []
    for item in rank["detail"]:
        code = item["code"]
        market = MARKETS.get(str(item["market_id"]))
        if (market is None and str(item["market_id"]) == "19" and isinstance(code, str)
                and re.fullmatch(r"6(?:00|01|03|05|88)[0-9]{3}", code) and code not in catalog
                and "退" in str(item.get("name", "")) and item.get("value") is None and item.get("rank") is None):
            # 沪市退市证券仍可能占据一条 F10 原始空行，不进入当前成员名单。
            market = "SH"
        if not re.fullmatch(r"\d{6}", code) or not market:
            raise invalid("F10 指标股票的市场代码待核")
        sid = code + "." + market
        value, place = decimal_value(item["value"]), item["rank"]
        if (place is not None and (type(place) is not int or place < 1)) or (
            value is not None
            and (not catalog.get(code) or catalog[code]["id"] != sid or compact_name(catalog[code]["name"]) != compact_name(item["name"]))
        ):
            raise invalid("F10 行业指标行的身份或原始排名待核")
        rows.append(dict(id=sid, value=value, rank=place))
    ids = {r["id"] for r in rows}
    own = next((row for row in rows if row["id"] == stock["id"]), None)
    if (
        len(ids) != len(rows)
        or len(rows) != group["total"]
        or not set(membership["members"]) <= ids
        or not own
        or (own["value"], own["rank"]) != (owner["value"], owner["rank"])
    ):
        raise invalid("F10 行业列表覆盖或本股读数待核")
    return dict(
        key=key,
        date=date,
        median=decimal_value(group["median_value"]),
        rows=rows,
        source_industry=[str(group["market_id"]), group["code"]],
        unit=UNITS[key],
        route=ROUTES[key],
    )


def disclosed(raw, period, cutoff, stock, *, include_revisions=False):
    page = FieldPage(raw)
    if not issuer_title(page.title, stock):
        raise invalid("披露记录所属公司与该行证券不一致")
    term = {"03-31": "一季报", "06-30": "中报", "09-30": "三季报", "12-31": "年报"}[period[5:]]
    label = period[:4] + "年" + term
    matches, revisions = set(), set()
    for tables in page.tables.values():
        for table in tables:
            for row in table:
                if len(row) < 2:
                    continue
                content = "".join("".join(row[1:]).split())
                if label not in content:
                    continue
                if any(w in content for w in ("更正", "修订", "补充")):
                    revised = day(row[0]).isoformat()
                    if revised > cutoff:
                        raise invalid("该财报在截至日之后有版本变更")
                    revisions.add(revised)
                elif "业绩披露" in content and "预计" not in content and re.fullmatch(r"\d{4}-\d\d-\d\d", row[0]):
                    matches.add(day(row[0]).isoformat())
    if len(matches) != 1 or not period < min(matches) <= cutoff:
        raise invalid("未核实该财报在指定日之前的实际披露日期")
    published = matches.pop()
    return dict(published=published, effective=max({published, *revisions})) if include_revisions else published
