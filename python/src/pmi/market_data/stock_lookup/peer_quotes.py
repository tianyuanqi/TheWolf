"""按行业发布一份盘后行情。行情原值取自 F10，交易所收盘价只用于核验。"""

from datetime import datetime, time, timedelta
from decimal import Decimal
import json
import zlib
from hashlib import sha256

from pmi.market_data.activity.three_market import bse_dates
from pmi.market_data.activity.model import ActivityError
from pmi.market_data.index_history_calendar import CALENDAR_VERSION, period_calendar
from pmi.market_data.storage import StorageError
from pmi.market_data.storage.database import canonical, digest
from pmi.market_data.storage.documents import Documents
from pmi.market_data.storage.originals import Originals
from pmi.market_data.storage.schema import PEER_QUOTE_SCHEMA
from . import bse_prices
from .sources import SHANGHAI, StockError, day, invalid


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


def close_evidence(store, c, sid, dates, now):
    """优先读已校验的日 K。北交所按已绑定的 URL 复核原件中超出个股展示窗口的收盘行。"""
    current, saved = store.stock_keys(c, sid)
    quote = store.read(c, "api-prices:" + current)
    if quote and post_close(quote["acquired"], dates[-1], now):
        data = quote["data"]
        if data["stock_id"] in (current, saved) and data["price_type"] == "不复权" and data["currency"] == "CNY":
            prices = {r["date"]: r["close"] for r in data["rows"] if r["date"] in dates}
            if set(prices) == set(dates):
                return dict(stock_id=sid, receipt=digest(quote), object_id=quote["version"],
                            start=dates[0], start_close=prices[dates[0]], end=dates[-1], close=prices[dates[-1]])
    record = store.read(c, "download:" + saved) or {}
    receipt = record.get("receipts", {}).get("prices")
    if not receipt:
        return None
    proof = Documents(c).get(receipt)
    if (proof.get("stock_id") not in (current, saved) or proof.get("kind") != "prices"
            or not post_close(proof["retrieved_at"], dates[-1], now)):
        return None
    info = proof["evidence"]
    objects = Originals(store.db)
    obj = info["sha256"]
    if dates[-1] in info.get("dates", ()):
        data = json.loads(objects.get(obj))
        if (data.get("stock_id") != proof["stock_id"] or data.get("kind") != "prices"
                or data.get("price_type") != "不复权" or data.get("currency") != "CNY"):
            return None
        rows = data["rows"]
    elif sid.endswith(".BJ") and info.get("source_url") == bse_prices.price_url(sid):
        url = info["source_url"]
        locator = digest([proof["stock_id"], proof["as_of"], "bse-periodic", url])
        original = store.read(c, "report-input:" + locator) or {}
        obj = next((r["object_id"] for r in original.get("files", ())
                    if r["url"] == url and r["object_id"] in proof.get("source_objects", ())), None)
        if not obj:
            return None
        rows = bse_prices.price_rows(objects.get(obj), day(dates[0]), day(dates[-1]))
    else:
        return None
    prices = {r["date"]: r["close"] for r in rows if r["date"] in dates}
    if set(prices) == set(dates):
        return dict(stock_id=sid, receipt=receipt, object_id=obj,
                    start=dates[0], start_close=prices[dates[0]], end=dates[-1], close=prices[dates[-1]])
    return None


def verify_closes(store, c, stock, membership, metrics, refs, now):
    dates = {item["date"] for item in metrics.values()}
    if len(dates) != 1:
        raise invalid("三项同行行情的来源交易日不一致")
    trade_day = dates.pop()
    if not all(post_close(ref["retrieved_at"], trade_day, now) for ref in refs.values()):
        raise invalid(f"{trade_day} 的同行行情尚未核实为盘后数据")
    source_rows = {r["id"]: r["value"] for r in metrics["change_rate_5_days"]["rows"]}
    for sid in dict.fromkeys([stock["id"], *membership["members"]]):
        value = source_rows.get(sid)
        if value is None:
            continue
        trading = sessions(sid[-2:], day(trade_day))[-6:]
        if len(trading) != 6 or trading[-1] != trade_day:
            continue
        try:
            proof = close_evidence(store, c, sid, trading, now)
        except (StockError, StorageError, ValueError, KeyError, TypeError):
            continue
        if not proof:
            continue
        before, close = Decimal(proof["start_close"]), Decimal(proof["close"])
        if before > 0 and close > 0:
            change = (close / before - 1) * 100
            # 考虑来源末位舍入，最大容差为四舍五入到 0.01 个百分点所需的半个末位。
            reported = Decimal(value)
            tolerance = min(Decimal("0.005"), max(Decimal("1e-12"), Decimal(5).scaleb(reported.as_tuple().exponent-1)))
            if abs(change - reported) <= tolerance:
                return dict(proof, f10_change=value)
    raise invalid(f"{trade_day} 同行行情尚缺相符的收盘核验依据")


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
                url=source["url"], original=source["object_id"], close_check=group["close_check"])


def retain_references(store, c, old):
    """只有保存在工作库的固定引用才把滚动行情转存为不可变依据。"""
    docs = Documents(c)
    versions = [digest(old), *(m["version"] for m in old["metrics"].values())]
    if not any(docs.contains_reference(v) for v in versions):
        return
    data = c.execute("SELECT source_files FROM stock_peer_quote_current WHERE industry=?", (old["industry"],)).fetchone()
    files = json.loads(zlib.decompress(data[0]))
    pool = Originals(store.db)
    objects = {old["close_check"]["object_id"]}
    for key, ref in old["sources"].items():
        body = files[key].encode("utf-8")
        if sha256(body).hexdigest() != ref["object_id"]:
            raise invalid("已引用的同行原件校验失败，保留原批次")
        objects.add(pool.put(body, "application/json"))
        version = docs.put(metric_document(old, key))
        if version != old["metrics"][key]["version"]:
            raise invalid("已引用的同行指标版本无法核对")
        c.executemany("INSERT OR IGNORE INTO document_original VALUES(?,?)",
                      ((version, obj) for obj in (ref["object_id"], old["close_check"]["object_id"])))
    group_id = docs.put(old)
    c.executemany("INSERT OR IGNORE INTO document_original VALUES(?,?)", ((group_id, obj) for obj in objects))
    day_key = "f10-quote:" + old["industry"] + ":" + old["close_check"]["end"]
    if store.read(c, day_key) is None:
        store.write(c, day_key, old)


def publish_quote(store, c, membership, metrics, refs, raw, proof):
    industry = membership["industry"]
    trade_day = proof["end"]
    rolling = current_quote(c, industry)
    old = rolling or store.read(c, "f10-quote:" + industry)
    if old and max(v["date"] for v in old["metrics"].values()) > trade_day:
        raise invalid("来源行情日期早于已保存的同行行情")
    result = {k: dict(date=trade_day, median=item["median"], rows=item["rows"]) for k, item in metrics.items()}
    group = dict(industry=industry, membership=membership["version"], metrics=result, sources=refs, close_check=proof)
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
