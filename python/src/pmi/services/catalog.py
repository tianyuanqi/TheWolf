"""沪深目录统一检索。搜索与浏览记录分开调用，读取不会写偏好。"""

import json
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from sqlite3 import Connection, Row

from pmi.sources.fields import symbol

from . import etf

# 这是覆盖起点而非官方上市日。完整日线优先，净值、档案或股本作补充。
AVAILABILITY = """
    SELECT target, coalesce(
        min(start) FILTER (WHERE kind IN ('mairui.hsstock.history','sse.yunhq')),
        min(start) FILTER (WHERE kind='mairui.jj.lsjz'), min(start)) AS first
    FROM (SELECT target,kind,json_extract(scope,'$.available_from') AS start
          FROM jobs WHERE json_valid(scope) AND scope LIKE '%"available_from"%')
    WHERE start IS NOT NULL GROUP BY target
"""

CATALOG = """
    SELECT 'stock' AS kind, code||'.'||market AS sid, name, pinyin, listed_on,
           NULL AS short_name, NULL AS extended_name, batch_id, market, code, NULL AS tracking_index
    FROM stock_catalog WHERE batch_id=(SELECT batch_id FROM stock_catalog
                                      ORDER BY CAST(batch_id AS INTEGER) DESC LIMIT 1)
    UNION ALL
    SELECT 'etf', code||'.'||market, name, pinyin, listed_on,
           short_name, extended_name, batch_id, market, code, tracking_index
    FROM etf_catalog WHERE batch_id=(SELECT batch_id FROM etf_catalog
                                    ORDER BY CAST(batch_id AS INTEGER) DESC LIMIT 1)
"""


@dataclass(frozen=True)
class Security:
    kind: str
    sid: str
    name: str
    pinyin: str | None
    listed: date | None
    close: Decimal | None = None
    traded_on: date | None = None
    short_name: str | None = None
    tracking_index: str | None = None
    cached: bool | None = None
    latest_assets_yuan: Decimal | None = None


def _security(row: Row) -> Security:
    return Security(row["kind"], row["sid"], row["name"], row["pinyin"],
                    date.fromisoformat(row["listed_on"]) if row["listed_on"] else None)


def search(db: Connection, query: str = "", kind: str | None = None) -> list[Security]:
    """按代码、麦蕊名称、拼音缩写和交易所别名查本地目录。"""
    sql = f"""SELECT * FROM ({CATALOG}) WHERE (? IS NULL OR kind=?) AND
        (instr(upper(sid), ?) OR instr(upper(name), ?) OR instr(upper(pinyin), ?)
         OR instr(upper(short_name), ?) OR instr(upper(extended_name), ?)
         OR (?='etf' AND instr(upper(tracking_index), ?)))
        ORDER BY code, market"""
    q = query.strip().upper()
    rows = db.execute(sql, (kind, kind, q, q, q, q, q, kind, q))
    if kind != "etf":
        return [_security(r) for r in rows]
    # 任一日值即算已缓存。规模只取份额、单位净值同日齐备的最近一天，场内价先到不换日。
    asset_dates = dict(db.execute("""
        WITH daily AS (
            SELECT market, code, as_of_date,
                   max(kind='shares' AND total_shares IS NOT NULL) AS has_shares,
                   max(kind='nav' AND unit_nav IS NOT NULL) AS has_nav
            FROM etf_daily_fact WHERE kind IN ('price','shares','nav')
            GROUP BY market, code, as_of_date
        )
        SELECT code||'.'||market, max(as_of_date) FILTER (WHERE has_shares AND has_nav)
        FROM daily GROUP BY market, code
    """))
    result = []
    for row in rows:
        sid = row["sid"]
        last = asset_dates.get(sid)
        assets = None
        if last:
            # 规模复用单只同日份额与净值的选版规则。
            day = date.fromisoformat(last)
            values = etf.series(db, sid, day, day)
            if values:
                assets = values[0].estimated_assets
        result.append(Security("etf", sid, row["name"], row["pinyin"], _security(row).listed,
                               short_name=row["short_name"], tracking_index=row["tracking_index"] or etf.TRACKING.get(sid),
                               cached=sid in asset_dates, latest_assets_yuan=assets))
    return result


def find(db: Connection, sid: str) -> Security | None:
    code, market = symbol(sid)
    row = db.execute(f"SELECT * FROM ({CATALOG}) WHERE market=? AND code=?", (market, code)).fetchone()
    return _security(row) if row else None


def lookup(db: Connection, sid: str) -> Security:
    item = find(db, sid)
    if not item:
        raise ValueError("当前沪深目录中没有该标的，请先更新目录")
    return item


def available_from(db: Connection, item: Security) -> date | None:
    if item.listed:
        return item.listed
    return coverage_start(db, item.sid)


def coverage_start(db: Connection, sid: str) -> date | None:
    row = db.execute(f"SELECT first FROM ({AVAILABILITY}) WHERE target=?", (sid,)).fetchone()
    return date.fromisoformat(row[0]) if row else None


def _ids(db: Connection, name: str) -> list[str]:
    if name not in ("favorites", "recent"):
        raise ValueError("只支持自选和最近浏览")
    row = db.execute("SELECT value_json FROM user_prefs WHERE name=?", (name,)).fetchone()
    return json.loads(row[0]) if row else []


def remember(db: Connection, sid: str, name: str, enabled: bool = True) -> None:
    """浏览移至最近一位，重复收藏不产生重复项。"""
    items = [item for item in _ids(db, name) if item != sid]
    if enabled:
        lookup(db, sid)
        items.insert(0, sid)
    db.execute("""INSERT INTO user_prefs VALUES (?,?)
                  ON CONFLICT(name) DO UPDATE SET value_json=excluded.value_json""",
               (name, json.dumps(items)))


def watchlist(db: Connection, name: str) -> list[Security]:
    """只用最近有效成交价，停牌和历史补入不改变它的日期。"""
    items = []
    for sid in _ids(db, name):
        code, market = symbol(sid)
        row = db.execute(f"SELECT * FROM ({CATALOG}) WHERE market=? AND code=?", (market, code)).fetchone()
        if not row:
            continue
        stock = row["kind"] == "stock"
        table = "stock_daily_price" if stock else "etf_daily_fact"
        condition = "" if stock else "AND kind='price'"
        price = db.execute(f"""SELECT close, as_of_date FROM (
            SELECT *, row_number() OVER (PARTITION BY as_of_date ORDER BY published_at DESC,version DESC) AS rn
            FROM {table} WHERE market=? AND code=? {condition})
            WHERE rn=1 AND close IS NOT NULL ORDER BY as_of_date DESC LIMIT 1""", (market, code)).fetchone()
        items.append(Security(row["kind"], sid, row["name"], row["pinyin"],
                              date.fromisoformat(row["listed_on"]) if row["listed_on"] else None,
                              Decimal(price[0]) if price else None, date.fromisoformat(price[1]) if price else None))
    return items
