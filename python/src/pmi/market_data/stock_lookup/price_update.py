"""个股页与盘后任务共用的日 K 校验和发布。"""
from __future__ import annotations

from bisect import bisect_left
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
import sqlite3
from uuid import uuid4

from pmi.market_data.history_config import history_years
from pmi.market_data.close_results import UpdateResult, record_update, update_result
from pmi.market_data.storage.database import CommitUncertain, digest
from pmi.market_data.storage.documents import Documents
from pmi.market_data.storage.originals import Originals
from pmi.market_data.storage.tasks import task_writer
from .market_sources import MarketDownload, Material
from .peer_quotes import latest_closed
from .price_segments import PriceGap
from .repository import DOMAIN, StockRepository
from .sources import (SHANGHAI, SourceRequests, StockError, day, decode, exchange_sessions, invalid,
                      price_start, validate_price_row, verify_material)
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


def price_segment_prefix(sid: str) -> str:
    """按证券与现行交易所口径定位已提交的行情分段。"""
    return f"price-segment:{sid}:{PRICE_BASES[sid[-2:]]}:"


def saved_price_segments(conn, sid, *, through="", missing=()):
    """已有汇总时只解码可能补缺或新增的分段，避免每次打开都重读逐日回执。"""
    prefix = price_segment_prefix(sid)
    refs = []
    after = "" if missing else through
    for key, revision in conn.execute("""SELECT key,revision FROM state
            WHERE domain_id=? AND key GLOB ? AND substr(key,-10)>?""", (DOMAIN, prefix + "*", after)):
        first, last = key[len(prefix):].split(":")
        if last <= through:
            pos = bisect_left(missing, first)
            if pos == len(missing) or missing[pos] > last:
                continue
        refs.append(revision)
    return Documents(conn).get_many(refs).values()


def current_price_data(data, sid):
    return (data.get("stock_id") == sid and data.get("kind") == "prices" and data.get("price_type") == "不复权"
            and data.get("currency") == "CNY" and data.get("volume_unit") == "股" and data.get("amount_unit") == "元"
            and data.get("turnover_basis") == PRICE_BASES[sid[-2:]])


def checked_target(conn: sqlite3.Connection, progress: dict | None, ids, *, after="") -> str | None:
    """展示日取已核实的目标日成交。新订单的计划日期只用于交代下载进度。"""
    if not progress:
        return None
    data, target = progress["data"], progress.get("target")
    rows, sid = data.get("rows"), data.get("stock_id")
    if not isinstance(target, str) or not target or not rows or sid not in ids or not current_price_data(data, sid):
        return None
    blocked = set(progress["missing"])
    blocked.update(r["date"] for r in data.get("suspensions", ()) if r.get("evidence"))
    bars = {}
    for row in rows:
        on = row.get("date")
        if not isinstance(on, str) or on > target:
            return None
        if on in bars:
            blocked.add(on)
        if on > after:
            bars[on] = row

    def traded(on):
        if on not in bars or on in blocked:
            return False
        try:
            validate_price_row(bars[on])
            stamp = day(on)
            return Decimal(bars[on]["volume"]) > 0 and exchange_sessions(sid[-2:], stamp, stamp) == [on]
        except (KeyError, StockError):
            return False

    if rows[-1]["date"] == target and traded(target):
        return target
    if not bars:
        return None
    # 后来的普通历史行可能比上次目标日更新。只查同股同口径且末日就是原目标日的分段，
    # 从新到旧逐个比对末行，不为每个历史交易日查询或解码整段行情。
    docs = Documents(conn)
    candidates = conn.execute("""SELECT t.atom, records.child FROM state s JOIN document d ON d.id=s.revision
        JOIN node_edge goal ON goal.parent=d.root AND goal.name='target'
        JOIN node t ON t.id=goal.child AND t.kind='str' AND t.atom=substr(s.key,-10)
        JOIN node_edge records ON records.parent=d.root AND records.name='rows'
        WHERE s.domain_id=? AND s.key GLOB ? AND substr(s.key,-10)>? AND substr(s.key,-10)<?
        ORDER BY t.atom DESC""", (DOMAIN, price_segment_prefix(sid) + "*:*", after, target))
    for on, records in candidates:
        if traded(on) and docs.list_tail(records, 1) == [bars[on]]:
            return on
    return None


def read_price_progress(store, conn, ids, price_id, quote, job, *, historical=False):
    sid = ids[0]
    quote = quote or {}
    if quote:
        progress = store.read(conn, "price-gap:" + price_id)
    else:
        _, progress = store.stock_material(conn, ids, "price-gap:")
    if progress and progress.get("base") != quote.get("version"):
        progress = None
    target = max(job.get("price_day") or "", (progress or {}).get("target") or "")
    if historical or quote and (price_id != sid or quote_basis(quote) != PRICE_BASES[sid[-2:]]):
        return progress
    # 整段发布之前只在读事务内合并。旧版仍可独立回看，且不会写回行情版本。
    prior = (progress or quote).get("data", {})
    through = (progress or quote).get("target") or quote.get("through", "")
    missing = sorted((progress or {}).get("missing", ()))
    segments = [segment for candidate in reversed(ids)
                for segment in saved_price_segments(conn, candidate, through=through, missing=missing)]
    if not segments:
        return progress
    # 控制台、盘后任务不改个股订单。旧格式没有 target，最多承认该段实际保存的末日。
    target = max(target, max(s.get("target") or s["rows"][-1]["date"] for s in segments))
    if quote and target <= quote.get("through", ""):
        return progress
    basis = PRICE_BASES[sid[-2:]]
    if prior and not current_price_data(dict(prior, turnover_basis=prior.get("turnover_basis") or quote_basis(quote)), sid):
        return progress
    rows = {r["date"]: r for r in prior.get("rows", ())}
    original = rows.copy()
    history = {k: prior[k] for k in ("listed_on", "listing_evidence") if k in prior}
    suspended = {r["date"]: r for r in prior.get("suspensions", ()) if r.get("evidence")}
    for segment in sorted(segments, key=lambda item: item.get("saved_at") or ""):
        facts = segment.get("history", {})
        if facts.get("listed_on") and facts.get("listing_evidence"):
            history.update(listed_on=facts["listed_on"], listing_evidence=facts["listing_evidence"])
        suspended.update((r["date"], r) for r in facts.get("suspensions", ()) if r.get("evidence"))
        for row in segment["rows"]:
            on = row["date"]
            if not target or on <= target:
                if on in rows and rows[on] != row:
                    return progress
                rows[on] = row
    if not rows or progress and rows == original and target == progress.get("target"):
        return progress
    if quote and target not in rows and max(rows) <= quote.get("through", ""):
        return progress
    first = min([prior.get("coverage_start") or min(rows), *missing, *(s["first"] for s in segments)])
    start = max(first, history.get("listed_on") or first, price_start(day(target)).isoformat())
    sessions = exchange_sessions(sid[-2:], day(start), day(target))
    ordered = [rows[d] for d in sorted(rows) if start <= d <= target and d not in suspended]
    if not ordered or sessions is None:
        return progress
    missing = sorted(set(sessions) - rows.keys() - suspended.keys())
    source = next((p["source"] for p in job.get("materials", ()) if p["kind"] == "prices" and p.get("source")), "")
    note = f"已核实 {len(ordered)} 天，待补 {len(missing)} 天" if missing else "各日分段已保存，整段行情待发布"
    data = dict(stock_id=sid, kind="prices", price_type="不复权", currency="CNY", turnover_basis=basis,
                volume_unit="股", amount_unit="元", rows=ordered, coverage_start=ordered[0]["date"], coverage_end=ordered[-1]["date"],
                suspensions=list(suspended.values()), **history)
    return dict(data=data, base=quote.get("version"), source=source or (progress or quote).get("source", ""),
                note=note, missing=missing, target=target)


def segment_history(conn: sqlite3.Connection, revision: str) -> dict | None:
    """只读分段的日历资料。旧版缺少 history，与新版仍未取得上市凭据的空字典分开。"""
    docs = Documents(conn)
    fields = docs.fields(docs.reference(revision).node_id)
    return docs.decode(fields["history"]) if "history" in fields else None


def price_calendar_evidence(sid: str, quote: dict, progress: dict, origin: dict | None) -> tuple[str | None, set[str]]:
    """盘点和预览共用正式发布、同版缺口及当前口径分段中有依据的上市日和停牌日。"""
    data = quote.get("data", {})
    sources = [data, origin or {}]
    pending = progress.get("data", {})
    if progress.get("base") == quote.get("version") and current_price_data(pending, sid):
        sources.append(pending)
    listed = next((item["listed_on"] for item in sources
                   if item.get("listed_on") and item.get("listing_evidence")), None)
    suspended = {row["date"] for item in sources for row in item.get("suspensions", ()) if row.get("evidence")}
    return listed, suspended


def price_fill_dates(store, conn, sid, now, scope):
    """以当前来源计算缺日。旧行情可以提供最近交易日的起点。"""
    market = sid[-2:]
    target = day(latest_closed(market, now))
    quote = store.read(conn, "api-prices:" + sid) or {}
    data = quote.get("data", {})
    known_rows = {row["date"] for row in data.get("rows", ())}
    basis = PRICE_BASES[market]
    prefix = price_segment_prefix(sid)
    # 与 ExchangeInputs.saved_price_origin 一样取同股、同来源的首段。中断时可能还没有整单摘要。
    first_segment = conn.execute("SELECT revision FROM state WHERE domain_id=? AND key GLOB ? ORDER BY key LIMIT 1",
                                 (DOMAIN, prefix + "*")).fetchone()
    origin = segment_history(conn, first_segment[0]) if first_segment else None
    progress = store.read(conn, "price-gap:" + sid) or {}
    listed, suspended = price_calendar_evidence(sid, quote, progress, origin)
    history_first = price_start(target)
    if listed:
        history_first = max(history_first, day(listed))
    first = history_first
    if scope == "daily":
        # 单股切换口径后从旧缓存的下一日起积累。已到目标日时也可核对目标日。
        latest = max(known_rows, default=None)
        for (key,) in conn.execute("SELECT key FROM state WHERE domain_id=? AND key GLOB ? ORDER BY key DESC",
                                   (DOMAIN, prefix + "*")):
            if latest is None or key.rsplit(":", 1)[-1] > latest:
                for row in store.read(conn, key)["rows"]:
                    if row["date"] <= str(target) and (latest is None or row["date"] > latest):
                        latest = row["date"]
        previous = day(latest) if latest else None
        first = min(previous + timedelta(days=1), target) if previous else target
        first = max(first, history_first)
    observed = known_rows if quote_basis(quote) == basis else set()
    history_dates = set(exchange_sessions(market, history_first, target) or ()) - suspended
    unresolved = history_dates - observed
    if unresolved:
        for (key,) in conn.execute("SELECT key FROM state WHERE domain_id=? AND key GLOB ? ORDER BY key",
                                   (DOMAIN, prefix + "*")):
            start, end = key[len(prefix):].split(":")
            if any(start <= on <= end for on in unresolved):
                segment = store.read(conn, key)
                unresolved.difference_update(row["date"] for row in segment["rows"])
                if not unresolved:
                    break
    return str(first), str(target), tuple(sorted(on for on in unresolved if on >= str(first))), len(unresolved)



def history_gaps(sid: str, data: dict, target: str, extra=()) -> list[str] | None:
    """只用现行同口径事实及有依据的上市、停牌记录核对窗口内缺日。"""
    first = price_start(day(target))
    if data.get("listed_on") and data.get("listing_evidence"):
        first = max(first, day(data["listed_on"]))
    sessions = exchange_sessions(sid[-2:], first, day(target))
    if sessions is None:
        return None
    saved = {r["date"] for r in data.get("rows", ())} | set(extra)
    suspended = {r["date"] for r in data.get("suspensions", ()) if r.get("evidence")}
    return sorted(set(sessions) - suspended - saved)


def publication_note(quote: dict, progress: dict | None) -> str:
    """区分交易日核实与整段发布，不对独立校验的股本及估值作推断。"""
    bars = quote.get("data", {}).get("rows", ())
    published = bars[-1]["date"] if bars else None
    saved = (progress or {}).get("data", {}).get("rows", ())
    if saved and (not published or saved[-1]["date"] > published):
        state = f"，原版截至 {published}" if published else ""
        return f"最新保存 {saved[-1]['date']}，整段待发布{state}"
    return f"图表及估值使用 {published} 已发布行情" if published else ""


def price_status(quote, progress, target, *, job=None):
    """页面用行情自己的最近核验结果，首单和盘后补数共用。"""
    if progress and progress.get("base") == quote.get("version"):
        rows = progress["data"]["rows"]
        period = f"{rows[0]['date']} 至 {rows[-1]['date']}" if rows else "尚无已核实行情"
        note = "；".join(filter(None, (progress["note"], publication_note(quote, progress))))
        failure = (job or {}).get("failures", {}).get("prices", {})
        if failure.get("stage") == "save" and progress.get("target") == target:
            note += "；上次行情本地保存未完成"
            if failure.get("ranges"):
                interval = failure["ranges"][-1]
                note += f"（{interval['first']} 至 {interval['last']}）"
        return dict(state="failed", coverage="partial", period=period, count=len(rows), note=note)
    if quote.get("calendar_checked") and quote["through"] >= target:
        rows = quote["data"]["rows"]
        data = quote["data"]
        gaps = history_gaps(data["stock_id"], data, quote["through"]) if data.get("stock_id") else None
        note = ("历史覆盖待核" if gaps is None else f"近 {history_years()} 年待补 {len(gaps)} 个交易日" if gaps else None)
        return dict(state="ready", coverage="partial" if note else "complete", count=len(rows), object_id=quote["version"],
                    values=quote["values"], note=note, period=f"{rows[0]['date']} 至 {rows[-1]['date']}（含成交量、成交额）")
    if quote.get("data", {}).get("turnover_basis") == DAY_K_BASIS:
        rows = quote["data"]["rows"]
        if rows:
            return dict(state="failed", coverage="partial", count=len(rows), period=f"{rows[0]['date']} 至 {rows[-1]['date']}",
                        note="本地保留深交所旧日 K，股票报表待补")
    return {}


def prepare_prices(store: StockRepository, market: MarketDownload, plan: dict) -> PriceUpdate:
    sid, target = plan["stock_id"], plan["price_day"]
    if "prices" not in plan["parts"]:
        raise invalid(plan["issues"].get("prices") or "交易所日行情尚未配置")
    with store.db.read() as conn:
        old = store.read(conn, "api-prices:" + sid)
    previous = old.get("version") if old else None
    if old and old.get("through", "") > target:
        raise invalid("本地已保存了更新日期的行情")
    data = old.get("data", {}) if old else {}
    basis = quote_basis(old or {})
    trusted_basis = PRICE_BASES[sid[-2:]]
    same_source = current_price_data(dict(data, turnover_basis=basis), sid)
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
        earliest = min(existing_dates, default=None)
        latest = max(existing_dates, default=None)
        for (key,) in conn.execute("SELECT key FROM state WHERE domain_id=? AND key GLOB ? ORDER BY key",
                                   (DOMAIN, prefix + "*")):
            start, end = key[len(prefix):].split(":")
            if existing_dates and earliest <= start and end <= latest:
                continue
            segment_dates.update(row["date"] for row in store.read(conn, key)["rows"])
    try:
        material = market.read("prices")
    except PriceGap as gap:
        def save_gap(conn, job, part):
            if store.published_price_version(conn, sid) != previous:
                raise invalid("本股行情已更新，请重新检查缺日")
            store.write(conn, "price-gap:" + sid, dict(gap.preview, base=previous))
        market.inputs.change("prices", save_gap)
        first = plan["parts"]["prices"].get("price_from")
        saved = {r["date"] for r in gap.preview["data"]["rows"] if not first or r["date"] >= first}
        gap.saved_dates = sorted(saved - existing_dates - segment_dates)
        gap.reused = len(saved) - len(gap.saved_dates)
        if (first and same_source and old.get("through") == target and not any(on >= first for on in gap.preview["missing"])
                and not any(r["date"] not in existing_dates for r in gap.preview["data"]["rows"])):
            return PriceUpdate(old, previous, (), None, reused=sum(on >= first for on in existing_dates))
        raise
    stored = {row["date"]: row for row in data["rows"]} if same_source else {}
    _, values = verify_material(material.raw, sid, "prices", material.spec, day(plan["as_of"]), verified_prices=stored)
    new = decode(material.raw)
    covered = set(stored) | segment_dates
    added = tuple(row["date"] for row in new["rows"] if row["date"] not in stored)
    added_days = tuple(on for on in added if on not in covered)
    first = plan["parts"]["prices"].get("price_from", "")
    added_days = tuple(on for on in added_days if on >= first)
    reused = sum(row["date"] >= first for row in new["rows"]) - len(added_days)
    if (same_source and old.get("calendar_checked") and old["through"] == target and not added
            and previous == material.spec["sha256"]):
        return PriceUpdate(old, previous, (), None, reused=reused)
    changed = not old or data.get("rows") != new["rows"]
    acquired = datetime.now(SHANGHAI).isoformat() if changed else old.get("acquired", "")
    quote = {"data": new, "version": material.spec["sha256"], "values": values, "through": target,
             "calendar_checked": True, "source": material.spec["source"], "acquired": acquired}
    return PriceUpdate(quote, previous, added, material, added_days, reused)


def publish_prices(store: StockRepository, conn: sqlite3.Connection, sid: str, update: PriceUpdate) -> None:
    if store.published_price_version(conn, sid) != update.previous:
        raise invalid("这只股票的本地行情刚刚更新过，请重新检查缺日")
    if update.material is None:
        return
    conn.execute("DELETE FROM state WHERE domain_id=? AND key=?", (DOMAIN, "price-gap:" + sid))
    originals = Originals(store.db)
    material = update.material
    obj = originals.put(material.raw, "application/json")
    refs = {obj, *material.save_evidence(originals, obj)}
    if update.previous:
        refs.add(update.previous)
    revision = store.write(conn, "api-prices:" + sid, update.quote)
    conn.executemany("INSERT OR IGNORE INTO document_original VALUES (?,?)", ((revision, ref) for ref in refs))


@SourceRequests.order()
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
