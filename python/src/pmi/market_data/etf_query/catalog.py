"""沪深挂牌 ETF 目录。两市名单与同日统计全部核对后，在一个事务内发布。"""
from __future__ import annotations

import argparse
from datetime import date, datetime
from hashlib import sha256
from html import unescape
import json
from pathlib import Path
import re

from ..stock_lookup.exchanges import SH_API, SZ_API, excel_rows, get
from ..stock_lookup.repository import StockRepository
from ..stock_lookup.sources import SHANGHAI, local_bytes
from ..storage.database import now

SHA_LIST = "https://query.sse.com.cn/commonSoaQuery.do"
SH_PAGE = "https://www.sse.com.cn/assortment/fund/etf/list/"
SZ_PAGE = "https://fund.szse.cn/marketdata/etf/"
SH_STATS = "COMMON_SSE_SJ_GPSJ_CJGK_MRGK_C"
SZ_STATS = "1803_sczm"
SH_TYPES = {
    "01": "单市场股票ETF", "02": "单市场债券ETF", "03": "跨市场股票ETF", "04": "跨境ETF",
    "05": "交易型货币基金", "06": "黄金ETF", "07": "交易型货币基金", "08": "跨市场股票ETF",
    "09": "科创板股票ETF", "31": "跨市场科创板股票ETF", "32": "跨市场债券ETF",
    "33": "跨境ETF", "34": "多市场跨境ETF", "35": "多市场跨境ETF",
    "36": "跨市场债券ETF", "37": "现金申赎类债券ETF", "38": "商品期货ETF",
}
CATALOG_KEY = "etf-catalog"
LIMIT = 12 * 1024 * 1024
MAX_SH_PAGES = 24


def _text(value: object) -> str | None:
    if not isinstance(value, str) or value.strip() in {"", "-", "--"}:
        return None
    return value.strip()


def _one(rows: list, field: str, key: str) -> dict:
    matches = [row for row in rows if row.get(field) == key]
    if len(matches) != 1:
        raise ValueError(f"目录校验未唯一匹配 {field}={key}")
    return matches[0]


def _tab(tables: list, catalog: str, title: str) -> dict:
    table, = [t for t in tables if t["metadata"]["tabkey"] == "tab1"]
    meta = table["metadata"]
    if meta["catalogid"] != catalog or meta["name"] != title:
        raise ValueError("深市目录报表名称或标识不符")
    return table


def _sse_count(reply: dict) -> tuple[date, int]:
    if reply.get("sqlId") != SH_STATS or reply.get("actionErrors") or reply.get("fieldErrors"):
        raise ValueError("沪市基金分类统计不可用")
    stats = _one(reply["result"], "PRODUCT_CODE", "13")
    return date.fromisoformat(stats["TRADE_DATE"]), int(stats["LIST_NUM"])


def _read_sheet(body: bytes, names: tuple[str, ...]) -> list[dict]:
    iterator = iter(excel_rows(body))
    header = next(iterator)
    mapping = {}
    for field in names:
        col, = [k for k, (name, _) in header.items() if name == field]
        mapping[field] = col
    return [{field: cells.get(col, ("", None))[0].strip() for field, col in mapping.items()} for cells in iterator
            if any(value for value, _ in cells.values())]


def _fund(code: str, market: str, name: str, listed: date, **fields) -> dict:
    if not re.fullmatch(r"[0-9]{6}", code) or not _text(name):
        raise ValueError("基金交易代码或简称缺失")
    return dict(id=f"{code}.{market}", code=code, market=market, name=name, listed_on=listed.isoformat(),
                full_name=None, **fields)


def sh_funds(pages: list[dict], end: date, expected: int) -> list[dict]:
    """覆盖全部官方基金子类，按上市日剔除统计日之后新挂牌的基金。"""
    records = {}
    total = None
    for index, reply in enumerate(pages, 1):
        page = reply["pageHelp"]
        if (reply.get("sqlId") != "FUND_LIST" or reply.get("actionErrors") or reply.get("fieldErrors")
                or int(page["pageNo"]) != index or int(page["pageCount"]) != len(pages)
                or (total is not None and total != int(page["total"]))):
            raise ValueError("沪市 ETF 分页、总数或查询标识不符")
        total = int(page["total"])
        for row in reply["result"]:
            code, sub = row["fundCode"], row["subClass"]
            if code in records or sub not in SH_TYPES or row["fundType"] != "00":
                raise ValueError("沪市 ETF 代码重复或基金类别无法核验")
            listed = date.fromisoformat(row["listingDate"])
            expanded = _text(row.get("secNameFull"))
            records[code] = _fund(code, "SH", row["fundAbbr"], listed,
                                  aliases=[expanded] if expanded else [], manager=_text(row.get("companyName")),
                                  tracking_index=_text(row.get("INDEX_NAME")), index_code=_text(row.get("INDEX_CODE")),
                                  fund_type=SH_TYPES[sub])
    eligible = [row for row in records.values() if row["listed_on"] <= end.isoformat()]
    if len(records) != total or not eligible or len(eligible) != expected:
        raise ValueError("沪市 ETF 全分页与同日挂牌总数不符")
    return eligible


def sz_funds(meta: list, funds_meta: list, etfs: bytes, all_funds: bytes,
             stats: list, end: date, observed: date) -> list[dict]:
    """用 ETF 专表和全基金表核实同一代码集合，再按挂牌日与证券类别统计交叉核数。"""
    etf_meta = _tab(meta, "fund_etf", "ETF列表")["metadata"]
    all_meta = _tab(funds_meta, "1000_lf", "基金列表")["metadata"]
    stat = _tab(stats, SZ_STATS, "证券类别统计")
    listed_date = date.fromisoformat(etf_meta["subname"].strip())
    if (not end <= listed_date <= observed or listed_date.isoformat() != all_meta["subname"].strip()
            or end.isoformat() != stat["metadata"]["subname"].strip()):
        raise ValueError("深市 ETF 名单日期与同日口径无法核对")
    count, = [int(r["zqsl"].replace(",", "")) for r in stat["data"] if unescape(r["lbmc"]).strip() == "ETF"]
    listing = _read_sheet(etfs, ("证券代码", "证券简称", "拟合指数", "基金管理人"))
    rows = _read_sheet(all_funds, ("基金代码", "基金简称", "基金类别", "投资类别", "上市日期", "基金管理人"))
    detail = {r["基金代码"]: r for r in rows if r["基金类别"] == "ETF"}
    codes = {r["证券代码"] for r in listing}
    if (len(listing) != int(etf_meta["recordcount"]) or len(rows) != int(all_meta["recordcount"])
            or len(listing) != len(codes) or len({r["基金代码"] for r in rows}) != len(rows)
            or detail.keys() != codes):
        raise ValueError("深市 ETF 导出清单、公告行数及全基金分类不一致")
    result = []
    for r in listing:
        code, name, manager = r["证券代码"], r["证券简称"], _text(r["基金管理人"])
        fund = detail[code]
        if fund["基金简称"] != name or _text(fund["基金管理人"]) != manager:
            raise ValueError("深市两个目录对同一交易代码的名称或管理人不同")
        listed = date.fromisoformat(fund["上市日期"])
        if listed <= end:
            result.append(_fund(code, "SZ", name, listed, aliases=[], manager=manager,
                                tracking_index=None, index_code=_text(r["拟合指数"]), fund_type=fund["投资类别"]))
    if not result or len(result) != count:
        raise ValueError("深市 ETF 名单与同日挂牌数量不符")
    return result


def build_catalog(folder: Path, observed: date) -> dict:
    """只读一轮已取响应并复核分页、日期、分类及身份，输出本地可搜索的字段。"""
    hashes = {}

    def read(filename: str, raw: bool = False):
        data = local_bytes(folder / filename, LIMIT)
        hashes[filename] = sha256(data).hexdigest()
        return data if raw else json.loads(data.decode("utf-8-sig"))

    end, expected = _sse_count(read("sh-count.json"))
    if end > observed:
        raise ValueError("统计日晚于观察日")
    first = read("sh-list.json")
    count = int(first["pageHelp"]["pageCount"])
    if not 1 <= count <= MAX_SH_PAGES:
        raise ValueError("沪市 ETF 分页数量异常")
    sh = sh_funds([first, *[read(f"sh-list-{n}.json") for n in range(2, count + 1)]], end, expected)
    sz = sz_funds(read("sz-list-meta.json"), read("sz-funds-meta.json"), read("sz-list.xlsx", True),
                  read("sz-funds.xlsx", True), read("sz-count.json"), end, observed)
    return {"as_of": end.isoformat(), "complete": True, "counts": {"SH": len(sh), "SZ": len(sz)},
            "sources": {"SH": SH_PAGE, "SZ": SZ_PAGE}, "sha256": hashes,
            "funds": sorted(sh + sz, key=lambda f: f["id"])}


def publish_catalog(repo: StockRepository, folder: Path, observed: date) -> dict:
    """整批校验在写锁外完成；重复同一批不改指针，较旧或不完整批次不能覆盖现有目录。"""
    batch = build_catalog(folder, observed)
    with repo.transaction() as c:
        repo.ensure_domain(c)
        previous = repo.read(c, CATALOG_KEY)
        if previous:
            if previous["as_of"] > batch["as_of"]:
                raise ValueError("ETF 目录日期较已存版本早")
            if previous.get("sha256") == batch["sha256"]:
                return {k: previous[k] for k in ("as_of", "updated_at", "counts")}
        batch["updated_at"] = now()
        repo.write(c, CATALOG_KEY, batch)
    return {k: batch[k] for k in ("as_of", "updated_at", "counts")}


def collect_catalog(folder: Path) -> None:
    """显式获取当次官方清单，已有响应可重放；没有自动调度或单只基金详情请求。"""
    sh_pages = dict(sqlId="FUND_LIST", isPagination="true", fundType="00", subClass=",".join(SH_TYPES))
    def sse(n: int):
        args = {**sh_pages, "pageHelp.pageSize": 1000, "pageHelp.pageNo": n,
                "pageHelp.beginPage": n, "pageHelp.endPage": n, "pageHelp.cacheSize": 1}
        return get(folder, "sh-list.json" if n == 1 else f"sh-list-{n}.json", SHA_LIST, SH_PAGE, args)

    totals = get(folder, "sh-count.json", SH_API, SH_PAGE,
                 {"sqlId": SH_STATS, "PRODUCT_CODE": "13", "type": "inParams"})
    end, _ = _sse_count(json.loads(totals))
    page_count = int(json.loads(sse(1))["pageHelp"]["pageCount"])
    if not 1 <= page_count <= MAX_SH_PAGES:
        raise ValueError("沪市 ETF 页数超出本轮范围")
    for n in range(2, page_count + 1):
        sse(n)
    for prefix, catalog in (("sz-list", "fund_etf"), ("sz-funds", "1000_lf")):
        base = {"CATALOGID": catalog, "TABKEY": "tab1"}
        get(folder, prefix + "-meta.json", SZ_API + "/data", SZ_PAGE, {**base, "SHOWTYPE": "JSON", "PAGENO": 1})
        get(folder, prefix + ".xlsx", SZ_API, SZ_PAGE, {**base, "SHOWTYPE": "xlsx"})
    get(folder, "sz-count.json", SZ_API + "/data", SZ_PAGE,
        {"CATALOGID": SZ_STATS, "TABKEY": "tab1", "SHOWTYPE": "JSON", "PAGENO": 1, "txtQueryDate": end.isoformat()})


def _command(configuration) -> None:
    parser = argparse.ArgumentParser(description="核对两所同日 ETF 名单，显式发布到本地查询目录")
    parser.add_argument("--evidence", required=True, type=Path)
    parser.add_argument("--config", type=Path, help="指定后将核对成功的目录写入该配置的工作库")
    parser.add_argument("--collect", action="store_true", help="从交易所取一轮目录，须使用尚不存在的新目录")
    args = parser.parse_args()
    if args.collect:
        args.evidence.mkdir(mode=0o700, parents=True, exist_ok=False)
        collect_catalog(args.evidence)
    observed = datetime.now(SHANGHAI).date()
    if args.config:
        config = configuration(args.config)
        config.check_write_paths()
        result = publish_catalog(config.market_data._stock_lookup.store, args.evidence, observed)
    else:
        batch = build_catalog(args.evidence, observed)
        result = {k: batch[k] for k in ("as_of", "counts")}
    print(json.dumps(result, ensure_ascii=False))


def main() -> None:
    from pmi.market_commands import configuration
    return _command(configuration)


if __name__ == "__main__":
    main()
