"""首次导入已核对的沪深普通A股目录；只读本地来源，不执行日更或单股下载。"""

import argparse
from datetime import date, datetime
from pathlib import Path

from pmi.market_data.stock_lookup.catalog import decode_market
from pmi.market_data.stock_lookup.repository import StockRepository
from pmi.market_data.stock_lookup.sources import SHANGHAI, StockError, day
from pmi.market_data.storage import Database


def seed(db: Database, inputs: Path, as_of: date, sh_count: int, sz_count: int) -> int:
    if as_of > datetime.now(SHANGHAI).date():
        raise ValueError("目录日期不能在未来")
    stamp = as_of.isoformat()
    stocks = []
    for market, expected in (("SH", sh_count), ("SZ", sz_count)):
        rows, _ = decode_market(inputs, market, stamp)
        if len(rows) != expected or expected < 1:
            raise ValueError(f"{market}普通A股条数与独立核对数不符")
        stocks.extend(rows)
    stocks.sort(key=lambda row: row["id"])
    store = StockRepository(db)
    with store.transaction() as c:
        previous = store.catalog_data(c)
        old = {item["id"]: item for item in previous["stocks"]}
        if old.keys() - {item["id"] for item in stocks}:
            raise ValueError("新目录缺少已登记股票，停止首次导入")
        for item in stocks:
            prior = old.get(item["id"])
            if prior and prior["name"] == item["name"] and not item["pinyin"]:
                item["pinyin"] = prior["pinyin"]
        batch = dict(stocks=stocks, as_of=stamp, complete=False, updated_at=None,
                     sources={"SH": "R19a", "SZ": "R19b"})
        if store.read(c, "catalog") is not None:
            if previous == batch:
                return len(stocks)
            raise StockError("stock_catalog_exists", "已有其他目录批次，不能用首次导入覆盖")
        store.ensure_domain(c)
        store.write(c, "catalog", batch)
        store.write(c, "catalog-issue", f"已收录沪深普通A股（截至 {stamp}）：沪市 {sh_count} 只、深市 {sz_count} 只。北交所目录待补。")
        # 不写 catalog-day：同日仍可由正常的三市完整批次接替。
    return len(stocks)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db-root", type=Path, required=True)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--as-of", type=day, required=True)
    parser.add_argument("--sh-count", type=int, required=True)
    parser.add_argument("--sz-count", type=int, required=True)
    args = parser.parse_args()
    print(seed(Database(args.db_root), args.inputs, args.as_of, args.sh_count, args.sz_count))
