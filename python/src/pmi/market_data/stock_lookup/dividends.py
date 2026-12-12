"""按实际除息日和送转后的每股口径计算本地过去十二个月股息率。"""

import calendar
from datetime import date
from decimal import Decimal
import json

from pmi.market_data.storage.database import digest
from .financial_dates import before_close, iso_day, number

IMPLEMENTED = {"实施", "已实施", "实施方案", "实施完成", "实施分配"}
CANCELLED = {"取消", "已取消", "终止", "不实施"}


def eps_share_adjustments(windows, coverage):
    """供 EPS 股数核对使用的已实施送转或拆并股，逐笔保留公开日与生效日。"""
    dates = set()
    for raw in windows if isinstance(windows, list) else [windows]:
        for row in json.loads(raw):
            if row.get("line") in IMPLEMENTED and any((number(row.get(k)) or 0) > 0 for k in ("give", "change")):
                public = iso_day(row.get("sdate"))
                effective = iso_day(row.get("cdate")) or iso_day(row.get("hdate"))
                if public and effective:
                    dates.add((public, effective))
    for record in coverage:
        if record["kind"] == "adjustments":
            dates.update((record["published"], event["ex"]) for event in record["events"]
                         if Decimal(event["value"]) != 1)
    return sorted(dates)


def dividend_records(sid, windows, checked, as_of):
    events, coverage = {}, []
    for raw in windows:
        for r in json.loads(raw):
            public = iso_day(r.get("sdate"))
            if not public or public > as_of:
                continue
            progress = str(r.get("line") or "")
            ex, period = iso_day(r.get("cdate")), iso_day(r.get("rdate"))
            status = "implemented" if progress in IMPLEMENTED else "cancelled" if progress in CANCELLED else "proposal"
            cash, give, change = (number(r.get(k)) for k in ("send", "give", "change"))
            event = dict(stock_id=sid, ex=ex, period=period, published=public, progress=progress, status=status,
                         registered=iso_day(r.get("edate")), listed=iso_day(r.get("hdate")),
                         cash_per_ten=str(cash) if cash is not None else None,
                         factor=str(1 + (give + change) / 10) if give is not None and change is not None else None,
                         currency="CNY", market="A", source="麦蕊 hscp/jnfh")
            events[digest(event)] = event
    # 可核对的本地完整实施清单分别列出现金事件和股数变动。两种覆盖独立核实。
    for r in checked:
        if not isinstance(r, dict) or r.get("stock_id") != sid or r.get("market") != "A" or r.get("currency") != "CNY":
            continue
        if r.get("complete") is not True or r.get("coverage", "complete") != "complete":
            continue
        start, end, published = (iso_day(r.get(k)) for k in ("start", "end", "published"))
        if not start or not start <= end or not end <= published <= as_of or not r.get("reference"):
            continue
        kind, items = r.get("kind"), r.get("events")
        if kind not in ("cash", "adjustments") or not isinstance(items, list):
            continue
        parsed = []
        for e in items:
            if not isinstance(e, dict):
                break
            if (e.get("market", "A") != "A" or e.get("ordinary") is False or
                    any(w in str(e.get(k, "")) for k in ("distribution_type","share_class") for w in ("优先股","永续","H股","B股"))):
                continue
            status = e.get("status", "implemented")
            if status in ("proposal","cancelled","预案","董事会预案","股东大会通过",*CANCELLED):
                continue
            if (status not in ("implemented", *IMPLEMENTED) or e.get("currency","CNY") != "CNY"
                    or e.get("tax_basis","税前") not in ("税前","gross") or e.get("stock_id",sid) != sid):
                break
            ex = iso_day(e.get("ex"))
            field = "cash_per_ten" if kind == "cash" else "factor"
            n = number(e.get(field))
            if field not in e:
                matches = [v for v in events.values() if v["ex"] == ex and v["published"] <= published
                           and v["status"] in ("implemented","cancelled") and v["period"] == e.get("period")]
                last = max((v["published"] for v in matches), default=None)
                values = {number(v[field]) for v in matches if v["published"] == last and v["status"] == "implemented"}
                n = values.pop() if len(values) == 1 and all(v["status"] == "implemented" for v in matches if v["published"] == last) else None
            if (not e.get("id") or not e.get("reference") or not start <= ex <= end
                    or n is None or n < 0 or kind == "adjustments" and n == 0):
                break
            parsed.append(dict(id=e["id"], ex=ex, value=str(n), reference=e["reference"],
                               **{k:e[k] for k in ("pay_day", "eligible_shares", "actual_cash", "distribution_type")
                                  if isinstance(e.get(k), (str, int))}))
        else:
            if len({e["id"] for e in parsed}) == len(parsed):
                record = dict(stock_id=sid, kind=kind, start=start, end=end, published=published,
                              public_by_close=before_close({"published_at":published,"published_time":r.get("published_time")}),
                              reference=r["reference"], events=sorted(parsed, key=lambda e:(e["ex"],e["id"])))
                coverage.append(record)
    return {"events": list(events.values()), "coverage": coverage}


def combine_dividends(old, incoming):
    return {k: list({digest(r): r for r in (old or {}).get(k, []) + incoming[k]}.values())
            for k in ("events", "coverage")}


def dividend_yield(records, close_day, close, *, cutoff=None):
    result = dict(value=None, start=None, end=close_day, reason="缺少本地未复权收盘价", proof="")
    if not close_day or number(close) is None or number(close) <= 0:
        return result
    end = date.fromisoformat(close_day)
    start = end.replace(year=end.year-1, day=min(end.day, calendar.monthrange(end.year-1, end.month)[1])).isoformat()
    result["start"] = start
    evidence, lists = [], {}
    for kind, label in (("cash", "现金分红实施事件"), ("adjustments", "送转及拆并股")):
        versions = [r for r in records.get("coverage", []) if r["kind"] == kind and r["start"] <= start
                    and r["end"] >= close_day and (not cutoff or r["published"] < cutoff or r["published"] == cutoff and r.get("public_by_close"))]
        if not versions:
            result["reason"] = label + "覆盖待补"
            return result
        latest = max(r["published"] for r in versions)
        latest_records = [r for r in versions if r["published"] == latest]
        sets = [{e["id"]:(e["ex"], Decimal(e["value"])) for e in r["events"] if start < e["ex"] <= close_day}
                for r in latest_records]
        if any(s != sets[0] for s in sets):
            result["reason"] = label + "同版清单冲突"
            return result
        evidence.extend(r["reference"] for r in latest_records)
        lists[kind] = sets[0]
    # 来源另有未获完整清单支持的实施记录时，也不能把它漏算成零。
    by_ex = {}
    for r in records.get("events", []):
        if r["status"] not in ("implemented", "cancelled") or cutoff and r["published"] >= cutoff:
            continue
        if not r["ex"]:
            if r["status"] == "implemented" and start < r["published"] <= close_day:
                result["reason"] = "分红实施记录缺除息日"
                return result
            continue
        if start < r["ex"] <= close_day:
            by_ex.setdefault((r["period"], r["ex"]), []).append(r)
    for (_, ex), rows in by_ex.items():
        latest = max(r["published"] for r in rows)
        for r in (r for r in rows if r["published"] == latest):
            if r["status"] == "cancelled":
                if any(ex == d for d,_ in lists["cash"].values()):
                    result["reason"] = "取消公告与实施清单不一致"
                    return result
                continue
            for kind, field, neutral in (("cash","cash_per_ten",0), ("adjustments","factor",1)):
                n = number(r[field])
                vals = [v for d, v in lists[kind].values() if d == ex]
                if n is not None and n != neutral and n not in vals:
                    result["reason"] = "实施事件与完整清单不一致"
                    return result
    total = Decimal(0)
    for ex, cash in lists["cash"].values():
        per_share = cash / 10
        for split, factor in lists["adjustments"].values():
            if split >= ex:
                per_share /= factor
        total += per_share
    result.update(value=str(total * 100 / number(close)), reason="", proof="、".join(dict.fromkeys(evidence)))
    return result
