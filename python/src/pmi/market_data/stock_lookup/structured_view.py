"""只从一个 SQLite 读事务投影个股页面。财报来源保存为披露链接。"""

from .research import read_peers
from .mairui_finance import before_close, unambiguous_filings
from .sse_reports import latest_editions
from .research_finance import Report, financial_history
from .sources import day
from .research_prices import price_history
from .research_valuation import valuation
from .exchange_capital import a_share_figure, issued_figure
from decimal import Decimal


def report_set(editions, links, cutoff=None, *, keep_missing=False):
    """按观察时间选择每期最后一次可知的披露，包括没有对应接口字段的更正。"""
    eligible = [link for link in links if not cutoff or link["published_at"] < cutoff
                or link["published_at"] == cutoff and before_close(link)]
    supported = {(r["period_end"], r["published_at"], r["evidence"]) for r in unambiguous_filings(links)}
    by_link = {(e["row"]["date"], e["row"]["published_at"], e["supplement"]["source_url"]): e for e in editions}
    result = {}
    for link in latest_editions(eligible):
        period = link["period_end"]
        edition = by_link.get((period, link["published_at"], link["evidence"]))
        if edition and not link.get("issue") and (period, link["published_at"], link["evidence"]) in supported:
            result[period] = Report(edition["row"], edition["supplement"])
        elif keep_missing:
            reason = link.get("issue") or "该报告期已披露，尚缺对应版本的结构化字段"
            result[period] = Report(dict(date=period, published_at=link["published_at"], values=[]),
                                    dict(public_by_close=before_close(link), stock_id=link["stock_id"],
                                         reasons={k: reason for k in ("parent", "sales", "equity", "parent_equity", "other_equity")}))
    return result


def read_page(store, c, sid, *, quarter_series=False):
    current, saved = store.stock_keys(c, sid)
    if current != saved and not store.read(c, "api-job:" + current) and store.read(c, "api-job:" + saved):
        current = saved
    job = store.read(c, "api-job:" + current) or {}
    issues = {k: "" for k in ("prices", "finance", "annual", "interim", "peers")}
    issues.update({p["kind"]: p["note"] for p in job.get("materials", [])
                   if p["kind"] in issues and p.get("note") and (p["state"] == "failed" or p.get("coverage") == "partial")})
    quote = store.read(c, "api-prices:" + current) or {}
    prices = price_history(quote.get("data", {}), quote.get("version"), quote.get("source", ""), issues["prices"])
    links = store.read(c, "api-links:" + current) or []
    editions = store.read(c, "api-finance:" + current) or []
    reports = report_set(editions, links)
    peers = read_peers(store, c, current)
    close = prices["daily"][-1]["end"] if prices["daily"] else None
    target = job.get("price_day") or close
    peer_day = next((item["date"] for item in peers["metrics"] if item["key"] == "market_value"), "") if peers else ""
    if not peers or len(peers["metrics"]) != 6 or target and peer_day < target:
        issues["peers"] = job.get("peer_note") or "同花顺三级行业名单和六项来源数据尚未核齐" + (f"（行情目标日 {target}）" if target else "")
    aligned_peers = read_peers(store, c, current, close) if close and close == target and peers else None
    share_record = store.read(c, f"api-total-shares:{current}:{close}") if close else None
    share_issue = next((p["note"] for p in job.get("materials", []) if p["kind"] == "capital" and p.get("note")), "")
    valuations = valuation(prices, report_set(editions, links, close, keep_missing=True) if close else {},
                           [], aligned_peers if close == target else None,
                           issued=issued_figure(share_record, current, close, share_issue))
    a_shares = a_share_figure(share_record, current, close, share_issue)
    price = valuations["close"]
    cap = Decimal(price) * a_shares.value if price is not None and a_shares.value is not None else None
    valuations["a_share_cap"] = str(cap) if cap is not None else None
    valuations["a_share_note"] = (f"{close} · 收盘价 × {a_shares.value:,} 股 A 股" if cap is not None else
                                  a_shares.reason if price is not None else "缺少交易所未复权 A 股收盘价")
    latest = {k: max((r["period_end"] for r in links if r["kind"] == k), default=None) for k in ("annual", "interim")}
    business = [r for r in (store.read(c, "api-business:" + current) or [])
                if latest.get(r["kind"]) == r["period"] and r["period"] in reports and reports[r["period"]].version == r["version"]]
    first = f"{day(job['as_of']).year-5}-01-01" if job.get("as_of") else ""
    return {"requested_id": sid, "prices": prices, "finance": [r for r in financial_history(reports, quarter_series=quarter_series) if r["period"] >= first],
            "business": business, "peers": peers, "valuation": valuations, "issues": issues,
            "finance_gaps": job.get("finance_gaps", []),
            "filings": [{"period": r["period_end"], "published": r["published_at"], "title": r["title"], "url": r["evidence"]}
                        for r in reversed(links)]}
