"""按观察池的基金身份读取单只 ETF 的日值，不另建行情表或触发下载。"""
from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date
import json
from sqlite3 import Connection
from urllib.parse import urlsplit

from ..etf_query.download import load_fact_rows
from ..etf_query.fact_selection import display_facts
from ..etf_query.performance import daily_rows, number
from ..etf_query.history import checkpoints, trading_dates
from ..etf_query.identity import visible_profile
from ..etf_query.legacy import adjustment_facts
from ..etf_query.view import notice_coverage, prepare_daily
from ..stock_lookup.repository import StockRepository
from ..storage.documents import Documents
from ..storage.etf_store import pool_reference
from .calculation import Calculator
from .model import Configuration, FlowError, SHANGHAI, digest, instant
from .repository import Loaded, Repository


@dataclass(frozen=True)
class Selection:
    revision: str
    members: dict[str, tuple[dict, str | None]]
    notices: dict[str, list]
    complete_pool: bool
    daily_bounds: tuple[str, str] | None


def _daily_date(c: Connection, sid: str, first: str | None, today: str, *, listed=None, latest=False) -> str | None:
    """已有覆盖期只需一条有效日值。清空后从两端找边界，不逐条解码多年的行情。"""
    lower = max(first or "", listed or "")
    query = """SELECT kind,CASE WHEN kind='pcf' THEN json_extract(payload,'$.nav_date')
                                ELSE as_of END AS value_day,payload FROM etf_query_fact
        WHERE fund=? AND kind IN ('daily','manager_nav','exchange_nav','pcf','kline')
        AND as_of BETWEEN ? AND ? AND public_day<=?"""
    if first is None:
        query += " ORDER BY value_day DESC" if latest else " ORDER BY value_day"
    for kind, on, payload in c.execute(query, (sid, lower, today, today)):
        # 申赎清单可能在上市后发布，净值归属日仍在上市前。
        if not isinstance(on, str) or not lower <= on <= today:
            continue
        data = json.loads(payload)
        # 与 display_facts 和 daily_rows 一致。沪市只认日 K 收盘，零份额也是有效读数。
        shares = number(data.get("shares")) if kind == "daily" else None
        price_source = kind == "kline" or (kind == "daily" and sid.endswith(".SZ"))
        if ((shares is None or shares < 0) and number(data.get("nav"), positive=True) is None
                and (not price_source or number(data.get("close"), positive=True) is None)):
            continue
        try:
            if trading_dates(on, on):
                return on
        except FlowError as exc:
            if exc.code != "etf_calendar_uncovered":
                raise
    return None


def version(c: Connection, published: dict | None, today: str) -> dict | None:
    """清空日值后，至少一名成员重新有行情才公开页面版本。"""
    snapshot, _ = pool_reference(c)
    if snapshot is None:
        return None
    if published and snapshot != published['publication_id']:
        raise FlowError("etf_snapshot_changed")
    fixed = selection(c, snapshot, today)
    if not fixed:
        return published
    if fixed.daily_bounds:
        first, last = fixed.daily_bounds
        published = dict(publication_id=snapshot, binding='', observation_id=None, first_observation_id=None,
                         source_coverage=dict(start=first, end=last))
    if not published:
        raise FlowError("etf_snapshot_changed")
    return dict(published, daily_revision=fixed.revision)


def _published_listings(docs: Documents, manifest: dict) -> dict[str, str]:
    """只读已发布的上市日凭据。成员启用日不能代替上市日。"""
    fields = docs.fields(docs.reference(manifest["evidence_ref"]).node_id)
    if "listings" not in fields:
        return {}
    return {row["member_id"]: row["listed_on"] for row in docs.decode(fields["listings"])}


def selection(c: Connection, snapshot: str, today: str) -> Selection | None:
    """冻结已发布的成员与各自追加序号。旧日期更正也能使页面缓存失效。"""
    if not c.execute("SELECT 1 FROM sqlite_master WHERE name='etf_query_fact'").fetchone():
        return None
    current, metadata_only = pool_reference(c)
    if current != snapshot:
        raise FlowError("etf_snapshot_changed")
    docs = Documents(c)
    manifest = docs.get(snapshot)
    config = Configuration.parse(docs.get(manifest["configuration_ref"]))
    pool, _ = config.selected(manifest["selection_at"])
    exchanges = {"上海证券交易所": "SH", "深圳证券交易所": "SZ"}
    listings = None
    members, heads, notices = {}, {}, {}
    starts, ends = [], []
    start = None if metadata_only else c.execute(
        "SELECT coverage_start FROM publication WHERE id=?", (snapshot,)).fetchone()[0]
    catalog = c.execute("SELECT revision FROM state WHERE domain_id='stock-lookup-v1' AND key='etf-catalog'").fetchone()
    catalog_day, funds = None, {}
    if catalog:
        fields = docs.fields(docs.reference(catalog[0]).node_id)
        if "as_of" in fields:
            catalog_day = docs.decode(fields["as_of"])
        if catalog_day and catalog_day <= today:
            wanted = {m.code + "." + exchanges[m.exchange] for m in pool.members if m.exchange in exchanges}
            funds = {f["id"]: f for f in docs.matching_items(fields["funds"], "id", wanted)}
    for member in pool.members:
        if member.exchange not in exchanges:
            continue
        market = exchanges[member.exchange]
        sid = member.code + "." + market
        fund = funds.get(sid)
        if fund and (fund["code"] != member.code or fund["market"] != market):
            raise FlowError("etf_unknown_member")
        rows = c.execute("""SELECT as_of,public_day,payload FROM etf_query_fact
            WHERE fund=? AND kind='profile' AND as_of<=? AND public_day<=?
            AND json_extract(payload,'$.listed') IS NOT NULL ORDER BY ordinal""", (sid, today, today))
        profiles = ((on, public, json.loads(payload)) for on, public, payload in rows)
        identity, _ = visible_profile(fund or {}, catalog_day, profiles, today)
        listed = identity.get("listed")
        identity_day = catalog_day
        if fund is None:
            # 目录只含当前挂牌基金。固定池的身份不依赖收藏、浏览记录或股票换码。
            fund = dict(id=sid, code=member.code, market=market, name=member.name)
            identity_day = instant(manifest["selection_at"]).astimezone(SHANGHAI).date().isoformat()
            if not listed and identity_day <= today:
                if listings is None:
                    listings = _published_listings(docs, manifest)
                listed = listings.get(member.id)
                fund["listed_on"] = listed
        first = _daily_date(c, sid, start, today, listed=listed)
        if not first:
            continue
        if metadata_only:
            starts.append(first)
            ends.append(_daily_date(c, sid, None, today, listed=listed, latest=True))
        head = c.execute("SELECT ordinal,fingerprint FROM etf_query_fact WHERE fund=? "
                         "AND public_day<=? ORDER BY ordinal DESC LIMIT 1", (sid, today)).fetchone()
        if head:
            members[member.id] = (fund, identity_day)
            notices[sid] = sorted(notice_coverage(checkpoints(c, sid)))
            heads[sid] = tuple(head)
    if not heads:
        return None
    bounds = (min(starts), max(ends)) if metadata_only else None
    return Selection(digest([snapshot, today, catalog[0] if catalog else None, heads, notices, bounds]),
                     members, notices, len(members) == len(pool.members), bounds)


def _sources(facts: list[dict], on: str) -> list[dict]:
    """只列实际选中的字段出处和可知日，避免把旧快照的净值依据挂到新值上。"""
    chosen = {}
    for fact in facts:
        if fact["kind"] != "daily" or fact["date"] != on:
            continue
        for field in ("shares", "nav", "close", "amount", "volume"):
            if field in fact["data"]:
                chosen[field] = dict(field=field, public_day=fact["public"],
                                     host=urlsplit(fact["source"]).hostname or "本地资料",
                                     reference=digest([fact["date"], fact["public"], fact["source"], fact["data"]]))
    return list(chosen.values())


def load(repository: Repository, store: StockRepository, snapshot: str, revision: str, now: str,
         end: str | None) -> tuple[Loaded, dict[str, list[dict]]]:
    """同一读事务取得版本、目录和各成员原始记录，释放读锁后校验并计算。"""
    today = instant(now).astimezone(SHANGHAI).date().isoformat()
    pending = {}
    with store.db.read(purpose="etf_detail") as c:
        fixed = selection(c, snapshot, today)
        if fixed is None or fixed.revision != revision:
            raise FlowError("etf_snapshot_changed")
        bounds = fixed.daily_bounds or c.execute("SELECT coverage_start FROM publication WHERE id=?", (snapshot,)).fetchone()
        for member_id, (fund, identity_day) in fixed.members.items():
            # 单只查询可复用原池行情。观察池切换后只读单只事实，折算依据另从固定发布核对。
            read = load_fact_rows(store, c, fund["id"], today, legacy_rows=[],
                                  review_saved_indexes=True, daily_from=bounds[0])
            pending[member_id] = (fund, identity_day, read)
    # 全池共用时只需名单、规则及准入凭据，不再解码整份旧行情。
    base = repository.load(snapshot, verify=False, metadata_only=fixed.complete_pool or fixed.daily_bounds is not None)
    shared, projected = {}, {}
    latest = "" if fixed.daily_bounds else base.manifest["end"]
    for member_id, (fund, identity_day, read) in pending.items():
        facts = list(display_facts(read(), fund["id"], today))
        share_days = {r["date"] for r in facts if r["kind"] == "daily" and r["data"].get("shares") is not None}
        splits = adjustment_facts(fund["id"], member_id, base.evidence.raw, share_days)
        ctx = prepare_daily(fund, identity_day, [*splits, *facts], today=date.fromisoformat(today),
                            cutoff=today, estimates=True, dated_metrics=True,
                            # 只取份额变化与原值，不计算现金分红再投资收益。
                            notice_segments=fixed.notices[fund["id"]])
        projected[member_id] = facts
        # R11 的普通区间只补核验缺口。实际折算仍由计算器逐日核对倍率和尾差。
        ordinary = [dict(basis="pool", start=a.start, end=a.end, status="ordinary")
                    for a in base.evidence.adjustments
                    if a.member_id == member_id and a.kind == "normal" and instant(a.confirmed_at) <= instant(now)]
        for row in daily_rows(ctx.sessions, ctx.daily, ctx.event_rows, ctx.sessions,
                              [*ctx.ranges, *ordinary], estimates=True):
            on = row["date"]
            if on < bounds[0]:
                continue
            if any(row[key] is not None for key in ("shares", "close", "nav")):
                latest = max(latest, on)
            shared[member_id, on] = row
    # 即使某一只落后，也按同一个交易日显示空缺，不能回填旧版日值。
    if not latest:
        raise FlowError("etf_snapshot_changed")
    inputs = tuple(row for row in base.inputs if row.member_id not in pending)
    calc = Calculator(base.config, inputs, base.evidence.adjustments, base.admissions, selection_at=now,
                      end=latest, shared=shared)
    if calc.pool.hash != base.calculator.pool.hash or calc.rule.hash != base.calculator.rule.hash:
        raise FlowError("etf_snapshot_config_mismatch")
    calc.input_version = revision
    sources = {mid: _sources(rows, end or latest) for mid, rows in projected.items()}
    return replace(base, calculator=calc, inputs=inputs), sources
