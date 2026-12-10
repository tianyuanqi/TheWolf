"""同花顺公开 F10 的指定三级成员表、六项来源列表。"""

from decimal import Decimal, InvalidOperation
from html.parser import HTMLParser
import json
import re
from urllib.parse import urlencode

from .sources import StockError, day, invalid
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
    scope = re.sub(r"[\s\u00a0]+", " ", page.scope).strip()
    match = re.search(r"([^（）()]+?--[^（）()]+?--[^（）()]+?)\s*[（(]共\s*(\d+)\s*家[）)]", scope)
    tables = page.tables.get("hy3_table_1", [])
    if not match:
        raise invalid("F10 三级行业无法核对")
    levels = [s.strip() for s in re.sub(r"^三级行业分类[：:]\s*", "", match[1].strip()).split("--")]
    if len(levels) != 3 or not all(levels):
        raise invalid("F10 三级行业路径不完整")
    try:
        period = day(page.period.strip()).isoformat()
    except StockError:
        period = None
    members = []
    for row in tables[0] if len(tables) == 1 and period else ():
        if not row or row[0] in ("代码", "股票代码", "证券代码"):
            continue
        candidate = catalog.get(row[0])
        if (not candidate or len(row) < 2 or compact_name(candidate["name"]) != compact_name(row[1])
                or candidate["id"] in members):
            members = []
            break
        members.append(candidate["id"])
    if stock["id"] not in members:
        members = []
    return dict(
        provider="同花顺 F10",
        industry="ths-l3-" + digest(["同花顺 F10", *levels])[:24],
        levels=levels,
        path=" / ".join(levels),
        members=members,
        table_id="hy3_table_1",
        headline_count=int(match[2]),
        actual_count=len(members),
        representative=stock["id"],
        **({"table_period": period} if period else {}),
    )


def metric_url(code, key):
    return (
        BASE
        + "/basicapi/index/industry/detail?"
        + urlencode({"code": code, "index": key, "source": ROUTES[key]})
    )


def decimal_value(value):
    if value in (None, "", "-", "--", "—"):
        return None
    try:
        if type(value) in (int, str, Decimal) and Decimal(value).is_finite():
            return str(value).strip()
    except InvalidOperation:
        pass
    raise invalid("F10 指标值或行业中值格式无法核对")


def metric_batch(raw, key, stock, membership, catalog, cutoff):
    data = json.loads(raw, parse_float=Decimal)
    rank = data["data"]["rank"]
    meta, group, owner, source = rank["index"], rank["industry"], rank["that"], rank["version"]["that"]
    if (
        str(data.get("status_code")) != "0"
        or meta["key"] != key
        or owner["code"] != stock["code"]
        or compact_name(owner["name"]) != compact_name(stock["name"])
        or MARKETS.get(str(owner["market_id"])) != stock["market"]
    ):
        raise invalid("F10 指标的公司或市场身份不符")
    finance = ROUTES[key] == "finance"
    date = day(source["id" if finance else "name"]).isoformat()
    if finance:
        if date[5:] not in ("03-31", "06-30", "09-30", "12-31"):
            raise invalid("F10 财务报告期格式无法核对")
        if date > cutoff:
            raise invalid(f"F10 财务报告期 {date} 晚于本次截至日")
    # F10 以估值字段的标准类型标识无量纲倍数，实际响应的 unit 也可能为空字符串。
    implicit_pe = key == "pe_ttm" and (
        meta["unit"] is None or (meta["unit"] == "" and meta.get("standard") == "VALUATION_NEGATIVE_NORMAL")
    )
    if meta["unit"] != UNITS[key] and not implicit_pe:
        raise invalid("F10 指标的来源单位无法核对")
    if group["name"].removesuffix("Ⅲ") != membership["levels"][-1].removesuffix("Ⅲ"):
        raise invalid("F10 指标行业与三级成员表不符")
    rows, names = [], {}
    for item in rank["detail"]:
        code = item["code"]
        market_id = str(item["market_id"])
        market = MARKETS.get(market_id)
        name = compact_name(item.get("name"))
        if (market_id == "19" and isinstance(code, str)
                and re.fullmatch(r"6(?:00|01|03|05|88)[0-9]{3}", code) and code not in catalog
                and ("退" in name or name.startswith("*ST"))
                and item.get("value") is None and item.get("rank") is None):
            # F10 的沪市退市空行可能保留原 *ST 简称，仍按来源行保留其空值和空名次。
            market = "SH"
        if not isinstance(code, str) or not re.fullmatch(r"[0-9]{6}", code) or not market:
            raise invalid("F10 指标股票的市场代码待核")
        sid = code + "." + market
        value, place = decimal_value(item["value"]), item["rank"]
        listed = catalog.get(code)
        if (not name or place is not None and (type(place) is not int or place < 1)
                or listed and listed["id"] != sid):
            raise invalid("F10 行业指标行的身份或原始排名待核")
        rows.append(dict(id=sid, value=value, rank=place))
        names[sid] = item["name"].strip()
    ids = {r["id"] for r in rows}
    own = next((row for row in rows if row["id"] == stock["id"]), None)
    owner_value = decimal_value(owner["value"])
    own_value = own["value"] if own else None
    if (
        len(ids) != len(rows)
        or type(group["total"]) is not int or len(rows) != group["total"]
        or not own
        or compact_name(names[stock["id"]]) != compact_name(owner["name"])
        or own["rank"] != owner["rank"]
        or (Decimal(own_value) if own_value is not None else None) !=
           (Decimal(owner_value) if owner_value is not None else None)
    ):
        raise invalid("F10 行业列表覆盖或本股读数待核")
    return dict(
        key=key,
        date=date,
        median=decimal_value(group["median_value"]),
        rows=rows,
        names=names,
        source_industry=[str(group["market_id"]), group["code"]],
        unit=UNITS[key],
        route=ROUTES[key],
    )
