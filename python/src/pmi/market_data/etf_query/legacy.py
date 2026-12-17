"""只读复用已发布 ETF 观察池的交易所输入和可定位报告，排除第三方净值。"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from threading import RLock
from urllib.parse import parse_qs, urlsplit

from pmi.market_data.stock_lookup.sources import SHANGHAI
from pmi.market_data.storage.documents import Documents
from pmi.market_data.storage.etf_store import pool_reference
from .fact_selection import daily_date, visible_listing

_lock = RLock()
_cache: dict = {}


def _context(c):
    ref, _ = pool_reference(c)
    if not ref:
        return None
    with _lock:
        if ref not in _cache:
            docs = Documents(c)
            manifest = docs.get(ref)
            config = docs.get(manifest["configuration_ref"])
            evidence = docs.get(manifest["evidence_ref"])
            members = {
                m["code"] + ".SH": m
                for p in config["pool_versions"]
                for m in p["members"]
                if m["exchange"] == "上海证券交易所"
            }
            if len(_cache) >= 8:
                _cache.clear()
            selected = datetime.fromisoformat(manifest["selection_at"]).astimezone(SHANGHAI).date().isoformat()
            _cache[ref] = (members, evidence, selected)
        return _cache[ref]


def known(c, sid: str) -> bool:
    context = _context(c)
    if not context or sid not in context[0]:
        return False
    member = context[0][sid]["id"]
    return bool(reports(c, sid) or c.execute(
        """SELECT 1 FROM current_row WHERE domain_id='etf' AND subject='etf-flow' AND instrument_id=?
            AND row_kind='metric' AND metric IN ('close','turnover','volume','shares') LIMIT 1""",(member,)
    ).fetchone())


def reports(c, sid: str) -> list[dict]:
    ctx = _context(c)
    if not ctx or sid not in ctx[0]:
        return []
    fund, evi = ctx[0][sid], ctx[1]
    sources = {s["object_id"]: s for s in evi["sources"]}
    result = []
    for report in evi.get("holder_reports", []):
        if report["member_id"] != fund["id"] or not report["published_date"]:
            continue
        source = sources.get(report["source_id"], {})
        url = source.get("url", "")
        if not url.startswith("https://www.sse.com.cn/disclosure/fund/announcement/"):
            continue
        result.append(
            dict(
                period=report["report_date"],
                public=report["published_date"],
                url=url,
                title=report["label"],
                doc=report["source_id"],
                holder=report,
            )
        )
    return result


def adjustment_facts(sid: str, member_id: str, evidence: dict, trade_days: set[str], *,
                     include_normal: bool = False) -> list[dict]:
    """按沪市已确认凭据取折算倍率和尾差，日期由调用方的当前日值决定。"""
    if not sid.endswith(".SH") or not trade_days:
        return []
    result = []
    sources = {s["object_id"]: s for s in evidence["sources"]}
    for adjustment in evidence["adjustments"]:
        if adjustment["member_id"] != member_id or adjustment["kind"] not in ("normal", "adjustment"):
            continue
        if adjustment["kind"] == "normal" and not include_normal:
            continue
        if adjustment["kind"] == "adjustment" and adjustment["start"] != adjustment["end"]:
            continue
        proofs = [sources.get(key, {}) for key in adjustment["source_ids"]]
        if not proofs or not all(
            s.get("url", "").startswith(
                ("https://www.sse.com.cn/", "https://query.sse.com.cn/", "https://static.sse.com.cn/")
            )
            for s in proofs
        ):
            continue
        known = max(
            datetime.fromisoformat(stamp).astimezone(SHANGHAI).date().isoformat()
            for stamp in [
                adjustment["confirmed_at"],
                *(s.get("published_at") or s["retrieved_at"] for s in proofs),
            ]
        )
        # 普通区间与单日折算可以重叠。单独标记普通依据，不能按读取顺序覆盖具体倍率和尾差。
        specific = adjustment["kind"] == "adjustment"
        days = trade_days & {adjustment["start"]} if specific else trade_days
        for on in sorted(days):
            if adjustment["start"] <= on <= adjustment["end"]:
                result.append(
                    dict(
                        kind="daily",
                        date=on,
                        public=known,
                        source=proofs[0]["url"],
                        data=(dict(share_factor=adjustment["factor"], share_tail=adjustment["tail"])
                              if specific else dict(pool_ordinary=True)),
                    )
                )
    return result


def confirmed_adjustments(c, sid: str, days: set[str]) -> list[dict]:
    """详情和下载回执只为实际有份额的日期读取倍率、尾差及普通日依据。"""
    if not days or not sid.endswith(".SH"):
        return []
    ctx = _context(c)
    if not ctx or sid not in ctx[0]:
        return []
    return adjustment_facts(sid, ctx[0][sid]["id"], ctx[1], days, include_normal=True)


def _published_daily(c, sid: str, member: dict) -> list[dict]:
    """尚未切换时按原发布选行，逐项核对官方主机、交易代码、单位与归属日。"""
    rows = c.execute(
        """SELECT cr.trade_date,cr.metric,m.value,m.unit,u.atom,stamp.atom,pub.atom
        FROM current_row cr JOIN metric_projection p ON p.id=cr.projection_id
        JOIN daily_metric m ON m.id=p.row_id
        JOIN node_edge se ON se.parent=p.metadata AND se.name='source'
        JOIN node_edge ue ON ue.parent=se.child AND ue.name='url' JOIN node u ON u.id=ue.child
        JOIN node_edge st ON st.parent=se.child AND st.name='retrieved_at' JOIN node stamp ON stamp.id=st.child
        JOIN node_edge pe ON pe.parent=se.child AND pe.name='published_at' JOIN node pub ON pub.id=pe.child
        WHERE cr.domain_id='etf' AND cr.subject='etf-flow' AND cr.row_kind='metric'
        AND cr.instrument_id=? AND m.value IS NOT NULL AND cr.metric IN ('close','turnover','volume','shares')
        ORDER BY cr.trade_date""",
        (member["id"],),
    )
    result = []
    units = {"close": "元/份", "volume": "份", "shares": "份", "turnover": "元"}
    for on, key, value, unit, url, retrieved, published in rows:
        parts = urlsplit(url)
        args = parse_qs(parts.query)
        if (
            parts.hostname != "query.sse.com.cn"
            or parts.scheme != "https"
            or args.get("SEC_CODE") != [sid[:6]]
            or (args.get("TX_DATE") or args.get("STAT_DATE")) != [on]
            or unit != units[key]
        ):
            continue
        public = datetime.fromisoformat(published or retrieved).astimezone(SHANGHAI).date().isoformat()
        data = {"amount" if key=="turnover" else key: value}
        if key in ("close","turnover"):
            data["trade_currency"] = "CNY"
        result.append(
            dict(
                kind="daily",
                date=on,
                public=public,
                source=url,
                data=data,
            )
        )
    return result


def facts(c, sid: str, *, fund: dict | None = None, catalog_day: str | None = None,
          cutoff: str | None = None) -> list[dict]:
    """旧池只供详情展示。切换后按单只份额日期取折算依据，报告仍可单独回看。"""
    ctx = _context(c)
    if not ctx or sid not in ctx[0]:
        return []
    member, evi = ctx[0][sid], ctx[1]
    switched = False
    if cutoff and c.execute("SELECT 1 FROM sqlite_master WHERE name='etf_query_fact'").fetchone():
        snapshot, cleared = pool_reference(c)
        start = None if cleared else c.execute(
            "SELECT coverage_start FROM publication WHERE id=?", (snapshot,)).fetchone()[0]
        listed = visible_listing(c, sid, fund, catalog_day, cutoff)
        if not listed and ctx[2] <= cutoff and (not fund or not catalog_day or catalog_day > cutoff):
            listed = next((row["listed_on"] for row in evi.get("listings", ())
                           if row["member_id"] == member["id"]), None)
        switched = daily_date(c, sid, start, cutoff, listed=listed) is not None
    if switched:
        result = []
        days = {row[0] for row in c.execute("""SELECT as_of FROM etf_query_fact
            WHERE fund=? AND kind='daily' AND as_of<=? AND public_day<=?
            AND json_extract(payload,'$.shares') IS NOT NULL""", (sid, cutoff, cutoff))}
    else:
        result = _published_daily(c, sid, member)
        days = {r["date"] for r in result}
    result.extend(confirmed_adjustments(c, sid, days))
    for record in reports(c, sid):
        term = record["holder"]
        value = term.get("institution") or {}
        denom = term.get("total_shares")
        if value.get("status") != "disclosed" or denom is None or Decimal(denom) <= 0:
            continue
        data = dict(
            institution_shares=value["shares"],
            total_shares=denom,
            institution=str(Decimal(value["shares"]) * 100 / Decimal(denom)),
        )
        result.append(
            dict(
                kind="holders",
                date=record["period"],
                public=record["public"],
                source=record["url"],
                data=data,
            )
        )
    return result


def members(c):
    context = _context(c)
    return context[0] if context else {}
