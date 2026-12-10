"""在同一 SQLite 读事务投影个股页面，早期股本可按版本读取已存回执。"""

from pmi.market_data.storage.originals import Originals

from .research import read_peers
from .business_f10 import read_business
from .filing_coverage import period_checks
from .mairui_finance import before_close, closing_capital, table_rows
from .finance_results import RULE, at_close, close_reports, current_reports, projection, report_set
from .dividends import dividend_yield
from .sources import day
from .research_prices import price_history
from .price_update import price_status, quote_basis, read_price_progress
from .research_valuation import valuation
from .exchange_capital import a_share_figure, issued_figure


def read_page(store, c, sid, *, quarter_series=False, as_of=None, for_job=False):
    if as_of:
        day(as_of)
    ids = store.stock_ids(c, sid)
    current = ids[0]
    def material(prefix, suffix=""):
        return store.stock_material(c, ids, prefix, suffix)
    _, job = material("api-job:")
    job = job or {}
    issues = {k: "" for k in ("prices", "finance", "annual", "interim", "peers")}
    issues.update({p["kind"]: p["note"] for p in job.get("materials", [])
                   if p["kind"] in issues and p.get("note") and (p["state"] == "failed" or p.get("coverage") == "partial")})
    price_id, quote = material("api-prices:")
    quote = quote or {}
    progress = read_price_progress(store, c, ids, price_id, quote, job) if quote or not as_of else None
    if not as_of:
        status = price_status(quote, progress, job.get("price_day", ""), job=job)
        if status:
            issues["prices"] = status["note"] or ""
    raw_prices = quote.get("data", {})
    if as_of and raw_prices:
        raw_prices = dict(raw_prices, as_of=as_of, rows=[r for r in raw_prices["rows"] if r["date"] <= as_of])
    gaps_in_quote = []
    if progress and raw_prices.get("rows") and quote_basis(quote) == progress["data"]["turnover_basis"]:
        first, last = raw_prices["rows"][0]["date"], raw_prices["rows"][-1]["date"]
        # 保留旧图自己的覆盖。新口径的缺口或最后收盘以后的缺日不会截断旧图。
        observed = {r["date"] for r in raw_prices["rows"]}
        expected = set(progress["missing"]).union(r["date"] for r in progress["data"]["rows"])
        gaps_in_quote = sorted(on for on in expected - observed if first < on < last)
    prices = price_history(raw_prices, quote.get("version"), quote.get("source", ""), issues["prices"], missing=gaps_in_quote)
    if progress and not quote and not as_of:
        prices = price_history(progress["data"], None, progress["source"], issues["prices"], missing=progress["missing"])
    links = material("api-links:")[1] or []
    finance_id, editions = material("api-finance:")
    editions = editions or []
    close = prices["daily"][-1]["end"] if prices["daily"] else None
    cutoff = (close or as_of) if as_of else job.get("as_of")
    if as_of:
        links = [r for r in links if r["published_at"] < cutoff or r["published_at"] == cutoff and before_close(r)]
        log = store.read(c,"api-finance-observations:"+finance_id)
        if log:
            editions = at_close(log, cutoff)
    reports = report_set(editions, links)
    trend = (close_reports(editions, links, cutoff) if as_of else
             current_reports(editions, links, cutoff or "9999-12-31"))
    manifest = store.read(c,"api-finance-results:"+finance_id) or {}
    slot = None
    if manifest.get("rule") == RULE:
        if as_of:
            boundary = max((d for d in manifest["closes"] if d <= cutoff), default=None)
            slot = manifest["closes"].get(boundary)
        else:
            slot = manifest["current"]
    result = store.read(c, slot) if slot else None
    if result is None:
        # 旧版本可能已保存有效的股本回执，却因 A 股明细不全丢弃了归一化股数。
        # 当前页复用本地回执。过去观察日只使用其已发布的财务版本。
        if not as_of and any(r.field("shares").value is None for r in trend.values()):
            record = material("api-mairui:", ":capital")[1] or {}
            history = table_rows(record.get("windows", []), "capital", cutoff or "9999-12-31", keep_all_windows=True)
            for report in trend.values():
                if report.field("shares").value is None and not any(k.removeprefix("facts.") == "shares"
                        for k in report.data.get("conflicts", {})):
                    cell = closing_capital(history, report.period, report.published)
                    if cell:
                        report.facts.update(report.parse_fields({"shares": cell}))
        result = projection(trend)  # 旧库尚未同步，只读本地旧披露值；下次手动同步发布测算。
    peers = read_peers(store, c, current) if not as_of else None
    target = close if as_of else job.get("price_day") or close
    peer_day = next((item["date"] for item in peers["metrics"] if item["key"] == "market_value"), "") if peers else ""
    if not peers or len(peers["metrics"]) != 6 or target and peer_day < target:
        issues["peers"] = job.get("peer_note") or "同花顺三级行业名单和六项来源数据尚未核齐" + (f"（行情目标日 {target}）" if target else "")
    aligned_peers = read_peers(store, c, current, close) if close and close == target and peers else None
    share_id, share_record = material("api-total-shares:", ":" + close) if close else (current, None)
    share_issue = next((p["note"] for p in job.get("materials", [])
                        if p["kind"] == "capital" and p.get("source") == "所属交易所总股数"
                        and job.get("price_day") == close and p.get("note")), "")
    issued = issued_figure(share_record, share_id, close, share_issue, read_original=Originals(store.db).get)
    a_shares = a_share_figure(share_record, share_id, close, share_issue)
    valuations = valuation(prices, trend, [], aligned_peers, issued=issued, a_shares=a_shares, current=True,
                           bases=result["bases"].get(max(trend)) if trend else None)
    valuations["dividend"] = dividend_yield(material("api-dividends:")[1] or {}, close, valuations["close"], cutoff=cutoff if as_of else None)
    f10_business = material("api-f10-business:")[1] or {}
    business = read_business(f10_business, material("api-business:")[1] or [], links, reports)
    if as_of:
        business = []  # 当前经营资料及行业名单未建立收盘历史版本。
    for report in business:
        if (report["kind"] in issues and report["lines"]
                and ("business_updated" not in job or report["kind"] in job["business_updated"])
                and report["version"] == f10_business.get(report["kind"], {}).get("report", {}).get("version")):
            issues[report["kind"]] = ""
    first = f"{day(cutoff).year-5}-01-01" if cutoff else ""
    gaps = {}
    if cutoff and (trend or job.get("finance_gaps")):
        listed = quote.get("data", {}).get("listed_on")
        known = {period: {"published_at": report.published} for period, report in trend.items()}
        gaps = period_checks(known, {}, day(cutoff), day(listed) if listed else None,
                             missing_reason="本地暂无该报告期的麦蕊财务数据")
    history = [r for r in result["history"] if r["period"] >= first]
    if not quarter_series:
        history = [{k:v for k,v in r.items() if k != "quarter_series"} for r in history]
    return {"requested_id": sid, "prices": prices, "finance": history,
            **({"inapplicable": {end: tuple(report.data.get("inapplicable", {})) for end, report in trend.items()},
                "peers_current": bool(peers and len(peers["metrics"]) == 6 and (not target or peer_day >= target))}
               if for_job else {}),
            "business": business, "peers": peers, "valuation": valuations, "issues": issues,
            "finance_gaps": [{"period": p, "reason": reason} for p, reason in gaps.items()],
            "filings": [{"period": r["period_end"], "published": r["published_at"], "title": r["title"], "url": r["evidence"]}
                        for r in reversed(links)]}
