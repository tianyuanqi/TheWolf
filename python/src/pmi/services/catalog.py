"""沪深目录统一检索。搜索与浏览记录分开调用，读取不会写偏好。"""

import json
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from sqlite3 import Connection, Row

from pmi.sources.fields import symbol

from . import etf
from .common import days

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
    change_pct: Decimal | None = None
    short_name: str | None = None
    tracking_index: str | None = None
    cached: bool | None = None
    latest_assets_yuan: Decimal | None = None


def _security(row: Row) -> Security:
    return Security(row["kind"], row["sid"], row["name"], row["pinyin"],
                    date.fromisoformat(row["listed_on"]) if row["listed_on"] else None,
                    short_name=row["short_name"],
                    tracking_index=row["tracking_index"] or (etf.TRACKING.get(row["sid"]) if row["kind"] == "etf" else None))


def _latest_stock_quotes(db: Connection) -> tuple[dict[str, tuple[Decimal, date, Decimal | None]], set[str]]:
    """一次性读出全部已缓存个股最新有效收盘、涨跌幅与缓存标记。"""
    quotes = {}
    for row in db.execute("""
        WITH dedup AS (
            SELECT market, code, as_of_date, close, previous_close, sf,
                   row_number() OVER (PARTITION BY market, code, as_of_date ORDER BY published_at DESC, version DESC) AS rn
            FROM stock_daily_price WHERE source='mairui.hsstock.history'
        ),
        valid AS (
            SELECT market, code, as_of_date, close, previous_close,
                   row_number() OVER (PARTITION BY market, code ORDER BY as_of_date DESC) AS drn
            FROM dedup WHERE rn=1 AND coalesce(sf, 0)=0 AND close IS NOT NULL
        )
        SELECT code||'.'||market AS sid, close, previous_close, as_of_date FROM valid WHERE drn=1
    """):
        close = Decimal(row["close"])
        prev = Decimal(row["previous_close"]) if row["previous_close"] is not None else None
        chg = (close - prev) * 100 / prev if prev and prev > 0 else None
        quotes[row["sid"]] = (close, date.fromisoformat(row["as_of_date"]), chg)
    cached = {r[0] for r in db.execute("""
        SELECT DISTINCT code||'.'||market FROM stock_daily_price
        UNION
        SELECT DISTINCT code||'.'||market FROM stock_capital
    """)}
    return quotes, cached


def _latest_etf_quotes(db: Connection) -> tuple[dict[str, tuple[Decimal, date, Decimal | None]], set[str]]:
    """一次性读出全部已缓存 ETF 最新有效场内收盘、相对前一日涨跌幅与缓存标记。"""
    quotes = {}
    pairs: dict[str, list[tuple[Decimal, date]]] = {}
    for row in db.execute("""
        WITH dedup AS (
            SELECT market, code, as_of_date, close,
                   row_number() OVER (PARTITION BY market, code, as_of_date ORDER BY published_at DESC, version DESC) AS rn
            FROM etf_daily_fact WHERE kind='price' AND close IS NOT NULL
        ),
        ranked AS (
            SELECT market, code, as_of_date, close,
                   row_number() OVER (PARTITION BY market, code ORDER BY as_of_date DESC) AS drn
            FROM dedup WHERE rn=1
        )
        SELECT code||'.'||market AS sid, close, as_of_date FROM ranked WHERE drn <= 2 ORDER BY sid, drn
    """):
        pairs.setdefault(row["sid"], []).append((Decimal(row["close"]), date.fromisoformat(row["as_of_date"])))
    for sid, items in pairs.items():
        close, on = items[0]
        chg = None
        # 与单只详情共用可比性口径：相邻交易日且无已核实/待核实折算或反向跳变才输出日涨跌幅
        if len(items) == 2 and items[1][0] > 0:
            chg = etf.day_change_pct(db, sid, items[1][1], on, items[1][0], close)
        quotes[sid] = (close, on, chg)
    cached = {r[0] for r in db.execute("""
        SELECT DISTINCT code||'.'||market FROM etf_daily_fact WHERE kind IN ('price','shares','nav')
        UNION
        SELECT DISTINCT code||'.'||market FROM etf_report_fact WHERE kind='profile'
    """)}
    return quotes, cached


def search(db: Connection, query: str = "", kind: str | None = None) -> list[Security]:
    """按代码、麦蕊名称、拼音缩写和交易所别名查本地目录。"""
    sql = f"""SELECT * FROM ({CATALOG}) WHERE (? IS NULL OR kind=?) AND
        (instr(upper(sid), ?) OR instr(upper(name), ?) OR instr(upper(pinyin), ?)
         OR instr(upper(short_name), ?) OR instr(upper(extended_name), ?)
         OR (kind='etf' AND instr(upper(tracking_index), ?)))
        ORDER BY code, market"""
    q = query.strip().upper()
    rows = db.execute(sql, (kind, kind, q, q, q, q, q, q)).fetchall()
    etf_quotes, etf_cached = _latest_etf_quotes(db) if kind != "stock" else ({}, set())
    stock_quotes, stock_cached = _latest_stock_quotes(db) if kind != "etf" else ({}, set())
    if kind != "etf":
        result = []
        for row in rows:
            sid = row["sid"]
            is_stock = row["kind"] == "stock"
            quote = stock_quotes.get(sid) if is_stock else etf_quotes.get(sid)
            is_cached = sid in (stock_cached if is_stock else etf_cached)
            result.append(Security(
                row["kind"], sid, row["name"], row["pinyin"],
                date.fromisoformat(row["listed_on"]) if row["listed_on"] else None,
                close=quote[0] if quote else None, traded_on=quote[1] if quote else None,
                change_pct=quote[2] if quote else None, short_name=row["short_name"],
                tracking_index=row["tracking_index"] or (etf.TRACKING.get(sid) if not is_stock else None),
                cached=is_cached))
        return result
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
        quote = etf_quotes.get(sid)
        result.append(Security("etf", sid, row["name"], row["pinyin"], _security(row).listed,
                               close=quote[0] if quote else None, traded_on=quote[1] if quote else None,
                               change_pct=quote[2] if quote else None, short_name=row["short_name"],
                               tracking_index=row["tracking_index"] or etf.TRACKING.get(sid),
                               cached=sid in asset_dates or sid in etf_cached, latest_assets_yuan=assets))
    return result


def names_by_sid(db: Connection, sids: list[str]) -> dict[str, str]:
    """按最新目录批量反查沪深证券简称，不跨市场猜测。"""
    if not sids:
        return {}
    keys = {s.upper() for s in sids if s}
    result = {}
    for row in db.execute(f"SELECT sid, name FROM ({CATALOG})"):
        if row["sid"] in keys:
            result[row["sid"]] = row["name"]
    return result


def sids_by_code(db: Connection, codes: list[str], *, kind: str = "stock") -> dict[str, str]:
    """将 6 位证券代码映射为沪深目录内唯一 sid（重仓证券跳转使用）。"""
    wanted = {c.strip() for c in codes if c and len(c.strip()) == 6 and c.strip().isdigit()}
    if not wanted:
        return {}
    table = "stock_catalog" if kind == "stock" else "etf_catalog"
    matches: dict[str, list[str]] = {}
    for row in db.execute(f"""SELECT code, code||'.'||market AS sid FROM {table}
                              WHERE batch_id=(SELECT batch_id FROM {table}
                                              ORDER BY CAST(batch_id AS INTEGER) DESC LIMIT 1)"""):
        if row["code"] in wanted:
            matches.setdefault(row["code"], []).append(row["sid"])
    return {code: sids[0] for code, sids in matches.items() if len(sids) == 1}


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
    stock_quotes, stock_cached = _latest_stock_quotes(db)
    etf_quotes, etf_cached = _latest_etf_quotes(db)
    items = []
    for sid in _ids(db, name):
        code, market = symbol(sid)
        row = db.execute(f"SELECT * FROM ({CATALOG}) WHERE market=? AND code=?", (market, code)).fetchone()
        if not row:
            continue
        is_stock = row["kind"] == "stock"
        quote = stock_quotes.get(sid) if is_stock else etf_quotes.get(sid)
        is_cached = sid in (stock_cached if is_stock else etf_cached)
        items.append(Security(
            row["kind"], sid, row["name"], row["pinyin"],
            date.fromisoformat(row["listed_on"]) if row["listed_on"] else None,
            close=quote[0] if quote else None, traded_on=quote[1] if quote else None,
            change_pct=quote[2] if quote else None, short_name=row["short_name"],
            tracking_index=row["tracking_index"] or (etf.TRACKING.get(sid) if not is_stock else None),
            cached=is_cached))
    return items
