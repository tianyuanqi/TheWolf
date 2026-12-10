"""个股页与盘后任务共用的日 K 校验和发布。"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
import sqlite3
from uuid import uuid4

from pmi.market_data.close_results import UpdateResult, record_update, update_result
from pmi.market_data.storage.database import CommitUncertain, digest
from pmi.market_data.storage.documents import Documents
from pmi.market_data.storage.originals import Originals
from pmi.market_data.storage.tasks import task_writer
from .market_sources import MarketDownload, Material
from .peer_quotes import latest_closed
from .price_segments import PriceGap
from .repository import DOMAIN, StockRepository
from .sources import SHANGHAI, StockError, day, decode, exchange_sessions, invalid, price_start, verify_material
from .szse import DAY_K_BASIS, REPORT_BASIS

PRICE_BASES = {"SH": "sse_day_k", "SZ": REPORT_BASIS, "BJ": "bse_day_k"}


@dataclass
class PriceUpdate:
    quote: dict
    previous: str | None
    days: tuple[str, ...]
    material: Material | None
    added_days: tuple[str, ...] = ()
    reused: int = 0


def quote_basis(quote):
    data = quote.get("data", {})
    if data.get("turnover_basis"):
        return data["turnover_basis"]
    legacy = {("SZ", "深交所官网个股日行情"): REPORT_BASIS, ("BJ", "北交所官网个股日 K"): "bse_day_k"}
    return legacy.get((data.get("stock_id", "")[-2:], quote.get("source")))


def saved_price_segments(conn, sid):
    """只读当前证券、当前交易所口径已提交的分段。"""
    prefix = f"price-segment:{sid}:{PRICE_BASES[sid[-2:]]}:"
    refs = [r[0] for r in conn.execute("SELECT revision FROM state WHERE domain_id=? AND key GLOB ?",
                                        (DOMAIN, prefix + "*"))]
    return Documents(conn).get_many(refs).values()


def read_price_progress(store, conn, ids, price_id, quote, job):
    if quote:
        progress = store.read(conn, "price-gap:" + price_id)
        return progress if progress and progress.get("base") == quote.get("version") else None
    _, progress = store.stock_material(conn, ids, "price-gap:")
    if progress and progress.get("base") is not None:
        progress = None
    # 首单可在已提交分段与发布缺项摘要之间中断。页面可从这些分段恢复同口径原值。
    segments = [segment for sid in reversed(ids) for segment in saved_price_segments(conn, sid)]
    if not segments:
        return progress
    sid = ids[0]
    prior = (progress or {}).get("data", {})
    basis = PRICE_BASES[sid[-2:]]
    rows = {r["date"]: r for r in prior.get("rows", ())} if prior.get("turnover_basis") == basis else {}
    original = rows.copy()
    target = job.get("price_day") or (progress or {}).get("target")
    listed, suspended = None, set()
    for segment in sorted(segments, key=lambda item: item.get("saved_at") or ""):
        history = segment.get("history", {})
        listed = history.get("listed_on") or listed
        suspended.update(r["date"] for r in history.get("suspensions", ()) if r.get("evidence"))
        rows.update((r["date"], r) for r in segment["rows"] if not target or r["date"] <= target)
    if not rows or progress and rows == original and target == progress.get("target"):
        return progress
    first = min(segment["first"] for segment in segments)
    start = max(first, listed or first)
    target = target or max(rows)
    sessions = exchange_sessions(sid[-2:], day(start), day(target))
    ordered = [rows[d] for d in sorted(rows) if start <= d <= target and d not in suspended]
    if not ordered or sessions is None:
        return progress
    missing = sorted(set(sessions) - rows.keys() - suspended)
    source = next((p["source"] for p in job.get("materials", ()) if p["kind"] == "prices" and p.get("source")), "")
    note = f"已核实 {len(ordered)} 天，待补 {len(missing)} 天" if missing else "各日分段已保存，整段行情待发布"
    data = dict(stock_id=sid, kind="prices", price_type="不复权", currency="CNY", turnover_basis=basis,
                volume_unit="股", amount_unit="元", rows=ordered, coverage_start=ordered[0]["date"], coverage_end=ordered[-1]["date"])
    return dict(data=data, base=None, source=source or (progress or {}).get("source", ""), note=note, missing=missing, target=target)


def price_fill_dates(store, conn, sid, now, scope):
    """以当前来源计算缺日。旧行情可以提供最近交易日的起点。"""
    market = sid[-2:]
    target = day(latest_closed(market, now))
    quote = store.read(conn, "api-prices:" + sid) or {}
    data = quote.get("data", {})
    known_rows = {row["date"] for row in data.get("rows", ())}
    suspended = {row["date"] for row in data.get("suspensions", ()) if row.get("evidence")}
    basis = PRICE_BASES[market]
    history_first = price_start(target)
    if data.get("listed_on") and data.get("listing_evidence"):
        history_first = max(history_first, day(data["listed_on"]))
    first = history_first
    if scope == "daily":
        # 单股切换口径后从旧缓存的下一日起积累。已到目标日时也可核对目标日。
        previous = day(max(known_rows)) if known_rows else None
        first = min(previous + timedelta(days=1), target) if previous else target
        first = max(first, history_first)
    observed = known_rows if quote_basis(quote) == basis else set()
    history_dates = set(exchange_sessions(market, history_first, target) or ()) - suspended
    unresolved = history_dates - observed
    if unresolved:
        prefix = f"price-segment:{sid}:{basis}:"
        for (key,) in conn.execute("SELECT key FROM state WHERE domain_id=? AND key GLOB ? ORDER BY key",
                                   (DOMAIN, prefix + "*")):
            start, end = key[len(prefix):].split(":")
            if any(start <= on <= end for on in unresolved):
                segment = store.read(conn, key)
                unresolved.difference_update(row["date"] for row in segment["rows"])
    return str(first), str(target), tuple(sorted(on for on in unresolved if on >= str(first))), len(unresolved)



def price_status(quote, progress, target, *, job=None):
    """页面用行情自己的最近核验结果，首单和盘后补数共用。"""
    if progress and progress.get("base") == quote.get("version"):
        rows = progress["data"]["rows"]
        period = f"{rows[0]['date']} 至 {rows[-1]['date']}" if rows else "尚无已核实行情"
        note = progress["note"]
        failure = (job or {}).get("failures", {}).get("prices", {})
        if failure.get("stage") == "save" and progress.get("target") == target:
            note += "；上次行情本地保存未完成"
            if failure.get("ranges"):
                interval = failure["ranges"][-1]
                note += f"（{interval['first']} 至 {interval['last']}）"
        return dict(state="failed", coverage="partial", period=period, count=len(rows), note=note)
    if quote.get("calendar_checked") and quote["through"] >= target:
        rows = quote["data"]["rows"]
        return dict(state="ready", coverage="complete", count=len(rows), object_id=quote["version"],
                    values=quote["values"], note=None, period=f"{rows[0]['date']} 至 {rows[-1]['date']}（含成交量、成交额）")
    if quote.get("data", {}).get("turnover_basis") == DAY_K_BASIS:
        rows = quote["data"]["rows"]
        if rows:
            return dict(state="failed", coverage="partial", count=len(rows), period=f"{rows[0]['date']} 至 {rows[-1]['date']}",
                        note="本地保留深交所旧日 K，三年股票报表待补")
    return {}


def prepare_prices(store: StockRepository, market: MarketDownload, plan: dict) -> PriceUpdate:
    sid, target = plan["stock_id"], plan["price_day"]
    if "prices" not in plan["parts"]:
        raise invalid(plan["issues"].get("prices") or "交易所日行情尚未配置")
    with store.db.read() as conn:
        old = store.read(conn, "api-prices:" + sid)
        if sid.endswith(".SZ"):
            market.previous_price_gap = store.read(conn, "price-gap:" + sid)
    previous = old.get("version") if old else None
    if old and old.get("through", "") > target:
        raise invalid("本地已保存了更新日期的行情")
    data = old.get("data", {}) if old else {}
    basis = quote_basis(old or {})
    trusted_basis = PRICE_BASES[sid[-2:]]
    same_source = (data.get("stock_id") == sid and data.get("kind") == "prices" and data.get("price_type") == "不复权"
                   and data.get("currency") == "CNY" and data.get("volume_unit") == "股" and data.get("amount_unit") == "元"
                   and basis == trusted_basis)
    if same_source:
        if previous != digest(data):
            raise invalid("本地行情与已保存的版本对不上")
        market.previous_prices = data
    elif (sid.endswith(".SZ") and data.get("stock_id") == sid and basis == DAY_K_BASIS and previous == digest(data)):
        market.previous_prices = {k: data[k] for k in ("listed_on", "listing_evidence", "listing_object", "suspensions") if k in data}
        market.previous_prices["rows"] = []
    # 记录本次开始前已落库的同口径分段，把续传复用与新写入分开。
    segment_dates = set()
    prefix = f"price-segment:{sid}:{trusted_basis}:"
    with store.db.read() as conn:
        existing_dates = {row["date"] for row in data.get("rows", ())} if same_source else set()
        for (key,) in conn.execute("SELECT key FROM state WHERE domain_id=? AND key GLOB ? ORDER BY key",
                                   (DOMAIN, prefix + "*")):
            start, end = key[len(prefix):].split(":")
            if same_source and start >= min(existing_dates, default=start) and end <= max(existing_dates, default=end) and existing_dates:
                continue
            segment_dates.update(row["date"] for row in store.read(conn, key)["rows"])
    try:
        material = market.read("prices")
    except PriceGap as gap:
        def save_gap(conn, job, part):
            current = store.read(conn, "api-prices:" + sid) or {}
            if current.get("version") != previous:
                raise invalid("本股行情已更新，请重新检查缺日")
            store.write(conn, "price-gap:" + sid, dict(gap.preview, base=previous))
        market.inputs.change("prices", save_gap)
        raise
    stored = {row["date"]: row for row in data["rows"]} if same_source else {}
    _, values = verify_material(material.raw, sid, "prices", material.spec, day(plan["as_of"]), verified_prices=stored)
    new = decode(material.raw)
    covered = set(stored) | segment_dates
    added = tuple(row["date"] for row in new["rows"] if row["date"] not in stored)
    added_days = tuple(on for on in added if on not in covered)
    reused = len(new["rows"]) - len(added_days)
    if (same_source and old.get("calendar_checked") and old["through"] == target and not added
            and previous == material.spec["sha256"]):
        return PriceUpdate(old, previous, (), None, reused=reused)
    changed = not old or data.get("rows") != new["rows"]
    acquired = datetime.now(SHANGHAI).isoformat() if changed else old.get("acquired", "")
    quote = {"data": new, "version": material.spec["sha256"], "values": values, "through": target,
             "calendar_checked": True, "source": material.spec["source"], "acquired": acquired}
    return PriceUpdate(quote, previous, added, material, added_days, reused)


def publish_prices(store: StockRepository, conn: sqlite3.Connection, sid: str, update: PriceUpdate) -> None:
    current = store.read(conn, "api-prices:" + sid) or {}
    if current.get("version") != update.previous:
        raise invalid("这只股票的本地行情刚刚更新过，请重新检查缺日")
    conn.execute("DELETE FROM state WHERE domain_id=? AND key=?", (DOMAIN, "price-gap:" + sid))
    if update.material is None:
        return
    originals = Originals(store.db)
    material = update.material
    obj = originals.put(material.raw, "application/json")
    refs = {obj, *material.save_evidence(originals, obj)}
    if update.previous:
        refs.add(update.previous)
    revision = store.write(conn, "api-prices:" + sid, update.quote)
    conn.executemany("INSERT OR IGNORE INTO document_original VALUES (?,?)", ((revision, ref) for ref in refs))


def update_stock_daily(lookup, now: datetime) -> UpdateResult:
    """更新已有本地日 K 的股票。首次选一只股票，仍由个股页原入口下载。"""
    lookup.check_writes()
    store = lookup.store
    key = uuid4().hex
    with task_writer(store.db.root):
        with store.db.read() as conn:
            stocks = sorted({r[0].split(":")[1] for r in conn.execute(
                "SELECT key FROM state WHERE domain_id=? AND (key GLOB 'api-prices:*' OR key GLOB 'price-segment:*')", (DOMAIN,))})
        prepared = []
        sid = ""
        try:
            failures = []
            for sid in stocks:
                try:
                    candidate = lookup.prepare_daily_price(sid, now)
                except CommitUncertain:
                    raise
                except (StockError, ValueError, OSError, KeyError, TypeError) as error:
                    note = error.message if isinstance(error, StockError) else "交易所日行情未能核实"
                    failures.append(sid + " " + note)
                    continue
                prepared.append((sid, candidate))
            reason = failures[0] if failures else None
            if len(failures) > 1:
                reason += f"，另有 {len(failures) - 1} 只个股未能补齐"
            result = update_result((on for _, candidate in prepared for on in candidate.days), reason)
            with store.transaction() as conn:
                for sid, candidate in prepared:
                    publish_prices(store, conn, sid, candidate)
                record_update(conn, key, "stock_daily", stocks, result)
        except CommitUncertain:
            raise
        except Exception as error:
            note = error.message if isinstance(error, StockError) else "交易所日行情未能核实或保存"
            result = update_result(reason=(sid + " " if sid else "") + note)
            lookup.check_writes()
            with store.transaction() as conn:
                record_update(conn, key, "stock_daily", stocks, result)
        return result
