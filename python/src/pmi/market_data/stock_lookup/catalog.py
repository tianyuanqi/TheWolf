"""合并三所已取得的普通 A 股目录页。同一批次取齐，才向本地读者发布。"""

from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

from .sources import StockError, day, decode, identity, local_bytes

# 一个市场独立维护自己的名单。来源适配器的分页清单保留总页数、原表总行数与证券品种。
BOARDS = {
    "SH": ("R19a", {"主板", "科创板"}, "sse.com.cn"),
    "SZ": ("R19b", {"主板", "创业板"}, "szse.cn"),
    "BJ": ("R19c", {"北交所"}, "bse.cn"),
}
MARKETS = {"SH": "沪市", "SZ": "深市", "BJ": "北市"}


def official(url: str, domain: str) -> bool:
    u = urlsplit(url)
    return (
        u.scheme == "https"
        and u.hostname is not None
        and (u.hostname == domain or u.hostname.endswith("." + domain))
    )


def decode_market(root: Path, market: str, batch_day: str) -> tuple[list, dict]:
    source, boards, domain = BOARDS[market]
    data = decode(local_bytes(root / ("catalog-" + market + ".json"), 10 * 1024 * 1024))
    if (
        data["source_id"] != source
        or data["as_of"] != batch_day
        or not official(data["source_url"], domain)
    ):
        raise ValueError("来源或日期不一致")
    if not isinstance(data["boards"], dict) or set(data["boards"]) != boards:
        raise ValueError("板块不全")
    stocks = []
    for listing in data["boards"].values():
        pages = listing["pages"]
        if (
            type(listing["page_count"]) is not int
            or listing["page_count"] < 1
            or len(pages) != listing["page_count"]
            or [page["number"] for page in pages] != list(range(1, len(pages) + 1))
        ):
            raise ValueError("名录缺页")
        rows = [row for page in pages for row in page["rows"]]
        if type(listing["total"]) is not int or len(rows) != listing["total"] or not rows:
            raise ValueError("公布总数与取得记录数不一致")
        for row in rows:
            if row["security_type"] not in {"普通A股", "B股", "存托凭证", "优先股", "基金", "其他"}:
                raise ValueError("证券品种未识别")
            if row["security_type"] == "普通A股":
                stocks.append(
                    identity(
                        {"id": row["code"] + "." + market, "name": row["name"], "pinyin": row.get("pinyin")}
                    )
                )
    if not stocks or len({s["id"] for s in stocks}) != len(stocks):
        raise ValueError("普通A股名录为空或含重复身份")
    aliases = {}
    if market == "BJ":
        for entry in data.get("code_changes", []):
            old, new = (entry[key] + ".BJ" for key in ("old", "new"))
            if (
                len(entry["old"]) != 6
                or not entry["old"].isascii()
                or not entry["old"].isdigit()
                or new not in {s["id"] for s in stocks}
                or old in {s["id"] for s in stocks}
                or old in aliases
                or new in aliases.values()
                or not official(entry["source_url"], domain)
                or day(entry["effective"]) > day(batch_day)
            ):
                raise ValueError("换码对照无法核对")
            aliases[old] = new
    return stocks, aliases


def read_catalog(root: Path, today: date) -> dict:
    all_stocks = []
    aliases = {}
    for market in BOARDS:
        try:
            stocks, mapped = decode_market(root, market, today.isoformat())
        except (StockError, ValueError, OSError, KeyError, TypeError, AttributeError) as exc:
            raise StockError(
                "stock_catalog_incomplete", MARKETS[market] + "名录缺页、来源或日期无法核对"
            ) from exc
        all_stocks.extend(stocks)
        aliases.update(mapped)
    return {"stocks": all_stocks, "as_of": today.isoformat(), "complete": True, "aliases": aliases}
