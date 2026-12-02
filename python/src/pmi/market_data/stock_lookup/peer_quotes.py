"""按行业发布同一交易日的 F10 行情批次。"""

from datetime import datetime, time, timedelta
import json
import zlib
from hashlib import sha256

from pmi.market_data.activity.three_market import bse_dates
from pmi.market_data.activity.model import ActivityError
from pmi.market_data.index_history_calendar import CALENDAR_VERSION, period_calendar
from pmi.market_data.storage.database import canonical, digest
from pmi.market_data.storage.documents import Documents
from pmi.market_data.storage.originals import Originals
from pmi.market_data.storage.schema import PEER_QUOTE_SCHEMA
from .sources import SHANGHAI, day, invalid


def sessions(market, end):
    first = end - timedelta(days=30)
    if market == "BJ":
        try:
            return bse_dates(str(first), str(end + timedelta(days=1)))
        except ActivityError as exc:
            raise invalid("北交所交易日历尚未核验至该日") from exc
    dates = period_calendar(first, end, CALENDAR_VERSION)
    if not dates:
        raise invalid("沪深交易日历尚未核验至该日")
    return dates


def close_time(trade_day):
    return datetime.combine(day(trade_day), time(15), SHANGHAI)


def latest_closed(market, now):
    local = now.astimezone(SHANGHAI)
    return next(date for date in reversed(sessions(market, local.date())) if close_time(date) <= local)


def post_close(retrieved_at, trade_day, now):
    observed = datetime.fromisoformat(retrieved_at)
    return observed.tzinfo is not None and close_time(trade_day) <= observed <= now


def check_quote_day(market, trade_day, refs, now):
    if trade_day not in sessions(market, day(trade_day)):
        raise invalid(f"{trade_day} 不是已核验的交易日")
    if not all(post_close(ref["retrieved_at"], trade_day, now) for ref in refs.values()):
        raise invalid(f"{trade_day} 的同行行情尚未在收盘后取得")


def current_quote(c, industry):
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='stock_peer_quote_current'").fetchone():
        return None
    row = c.execute("SELECT batch,fingerprint FROM stock_peer_quote_current WHERE industry=?", (industry,)).fetchone()
    if row:
        group = json.loads(row[0])
        if digest(group) != row[1] or group["industry"] != industry:
            raise invalid("本地同行行情版本无法核对")
        return group
    return None


def metric_document(group, key):
    item, source = group["metrics"][key], group["sources"][key]
    return dict(industry=group["industry"], membership=group["membership"], key=key,
                date=item["date"], median=item["median"], rows=item["rows"],
                url=source["url"], original=source["object_id"],
                **{field: group[field] for field in ("close_check", "names") if field in group})


def retain_references(store, c, old):
    """只有保存在工作库的固定引用才把滚动行情转存为不可变依据。"""
    docs = Documents(c)
    versions = [digest(old), *(m["version"] for m in old["metrics"].values())]
    if not any(docs.contains_reference(v) for v in versions):
        return
    data = c.execute("SELECT source_files FROM stock_peer_quote_current WHERE industry=?", (old["industry"],)).fetchone()
    files = json.loads(zlib.decompress(data[0]))
    pool = Originals(store.db)
    price_source = old.get("close_check", {}).get("object_id")
    objects = {price_source} if price_source else set()
    for key, ref in old["sources"].items():
        body = files[key].encode("utf-8")
        if sha256(body).hexdigest() != ref["object_id"]:
            raise invalid("已引用的同行原件校验失败，保留原批次")
        objects.add(pool.put(body, "application/json"))
        version = docs.put(metric_document(old, key))
        if version != old["metrics"][key]["version"]:
            raise invalid("已引用的同行指标版本无法核对")
        evidence = [ref["object_id"]] + ([price_source] if price_source else [])
        c.executemany("INSERT OR IGNORE INTO document_original VALUES(?,?)",
                      ((version, obj) for obj in evidence))
    group_id = docs.put(old)
    c.executemany("INSERT OR IGNORE INTO document_original VALUES(?,?)", ((group_id, obj) for obj in objects))
    day_key = "f10-quote:" + old["industry"] + ":" + old["metrics"]["market_value"]["date"]
    if store.read(c, day_key) is None:
        store.write(c, day_key, old)


def publish_quote(store, c, membership, metrics, refs, raw, proof=None):
    industry = membership["industry"]
    trade_day = metrics["market_value"]["date"]
    rolling = current_quote(c, industry)
    old = rolling or store.read(c, "f10-quote:" + industry)
    if old and max(v["date"] for v in old["metrics"].values()) > trade_day:
        raise invalid("来源行情日期早于已保存的同行行情")
    result = {k: dict(date=trade_day, median=item["median"], rows=item["rows"]) for k, item in metrics.items()}
    group = dict(industry=industry, membership=membership["version"], metrics=result, sources=refs)
    if proof is not None:
        group["close_check"] = proof
    if "names" in metrics["market_value"]:
        group["names"] = metrics["market_value"]["names"]
    for name, item in metrics.items():
        result[name]["version"] = digest(metric_document(group, name))
    if old and old["membership"] == membership["version"] and old["metrics"] == result:
        return
    if old and old.get("sources") and trade_day == old["metrics"]["market_value"]["date"]:
        if any(datetime.fromisoformat(refs[k]["retrieved_at"]) <
               datetime.fromisoformat(old["sources"][k]["retrieved_at"]) for k in refs):
            raise invalid("已保存该交易日较晚核验的同行行情")
    if rolling:
        retain_references(store, c, rolling)
    # 原始字节与三个指标同行业、同事务替换。已有估值／研究固定的不可变文档独立保留。
    files = zlib.compress(canonical({k: data.decode("utf-8") for k, data in raw.items()}))
    c.execute(PEER_QUOTE_SCHEMA)
    c.execute("""INSERT INTO stock_peer_quote_current(industry,trade_date,fingerprint,batch,source_files)
                 VALUES(?,?,?,?,?) ON CONFLICT(industry) DO UPDATE SET
                 trade_date=excluded.trade_date, fingerprint=excluded.fingerprint,
                 batch=excluded.batch, source_files=excluded.source_files""",
              (industry, trade_day, digest(group), canonical(group), files))
