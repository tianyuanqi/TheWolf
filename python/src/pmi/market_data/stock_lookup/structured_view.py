"""在同一 SQLite 读事务投影个股页面，早期股本可按版本读取已存回执。"""

from collections import Counter

from pmi.market_data.history_config import history_years
from pmi.market_data.storage.originals import Originals

from .research import read_peers
from .business_f10 import read_business
from .download_status import capital_conflicts
from .mairui_finance import before_close, closing_capital, table_rows
from .finance_results import at_close, financial_gaps, published_finance, projection, report_set
from .dividends import dividend_yield
from .sources import StockError, day, exchange_sessions, validate_price_row
from .research_prices import price_history
from .price_update import checked_target, current_price_data, price_status, quote_basis, read_price_progress
from .research_valuation import valuation
from .exchange_capital import a_share_figure, issued_figure


def segment_chart(progress, ids, issue, latest_only, *, through=None):
    """整批身份、单位须相符。逐日剔除冲突或异常，缺日仍会打断前收和均线。"""
    data, target = progress["data"], through or progress.get("target")
    sid = data.get("stock_id")
    empty = price_history({}, None, "", issue)
    if not target or sid not in ids or not current_price_data(data, sid):
        return empty
    rows = data.get("rows", [])
    counts = Counter(r.get("date") for r in rows if isinstance(r, dict) and isinstance(r.get("date"), str))
    if not counts:
        return empty
    try:
        sessions = exchange_sessions(sid[-2:], day(min(counts)), day(target))
    except StockError:
        return empty
    if sessions is None:
        return empty
    suspended = {r["date"] for r in data.get("suspensions", ()) if r.get("evidence")}
    wanted = set(sessions) - suspended
    missing = set(progress["missing"])
    checked = {}
    for row in rows:
        on = row.get("date") if isinstance(row, dict) else None
        if not isinstance(on, str) or on not in wanted or on in missing or counts[on] != 1:
            continue
        try:
            validate_price_row(row)
        except (KeyError, StockError):
            continue
        checked[on] = row
    visible = dict(data, rows=[checked[on] for on in sessions if on in checked])
    return price_history(visible, None, progress.get("source", ""), issue,
                         missing=sorted(missing | (wanted - checked.keys())), latest_only=latest_only)


def read_prices(store, c, ids, job, issues, *, as_of=None, latest_only=False):
    """目录与详情共用不复权行情、停牌、缺日和进度选择。"""
    price_id, quote = store.stock_material(c, ids, "api-prices:")
    quote = quote or {}
    progress = read_price_progress(store, c, ids, price_id, quote, job, historical=bool(as_of)) if quote or not as_of else None
    if not as_of and not latest_only:
        status = price_status(quote, progress, job.get("price_day", ""), job=job)
        if status:
            issues["prices"] = status["note"] or ""
    raw_prices = quote.get("data", {})
    if progress and not as_of:
        latest = checked_target(c, progress, ids, after=quote.get("through", ""))
        newer = latest and quote_basis(quote) == progress["data"].get("turnover_basis")
        if not quote or newer:
            prices = segment_chart(progress, ids, issues["prices"], latest_only, through=latest)
            if not quote or prices["daily"] and prices["daily"][-1]["end"] == latest:
                return prices, quote, progress
    if as_of and raw_prices:
        raw_prices = dict(raw_prices, as_of=as_of, rows=[r for r in raw_prices["rows"] if r["date"] <= as_of])
    gaps_in_quote = []
    if progress and raw_prices.get("rows") and quote_basis(quote) == progress["data"]["turnover_basis"]:
        first, last = raw_prices["rows"][0]["date"], raw_prices["rows"][-1]["date"]
        # 保留旧图自己的覆盖。新口径的缺口或最后收盘以后的缺日不会截断旧图。
        observed = {r["date"] for r in raw_prices["rows"]}
        expected = set(progress["missing"]).union(r["date"] for r in progress["data"]["rows"])
        gaps_in_quote = sorted(on for on in expected - observed if first < on < last)
    prices = price_history(raw_prices, quote.get("version"), quote.get("source", ""), issues["prices"], missing=gaps_in_quote, latest_only=latest_only)
    return prices, quote, progress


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
    prices, quote, progress = read_prices(store, c, ids, job, issues, as_of=as_of, latest_only=for_job)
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
    trend, result, cutoff = published_finance(
        store, c, finance_id, editions, links, close=cutoff if as_of else None, fallback=cutoff)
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
    # 控制台也能独立推进最新收盘日，旧单的同行批次不能充当新日的参考。
    order_day = job.get("price_day") or ""
    target = close if as_of else max(order_day, close or "")
    peer_day = next((item["date"] for item in peers["metrics"] if item["key"] == "market_value"), "") if peers else ""
    if not peers or len(peers["metrics"]) != 6 or target and peer_day < target:
        note = job.get("peer_note") if not as_of and order_day == target else None
        issues["peers"] = note or "同花顺三级行业名单和六项来源数据尚未核齐" + (f"（行情目标日 {target}）" if target else "")
    aligned_peers = read_peers(store, c, current, close) if close and close == target and peers else None
    share_id, share_record = material("api-total-shares:", ":" + close) if close else (current, None)
    share_issue = next((p["note"] for p in job.get("materials", [])
                        if p["kind"] == "capital" and p.get("source") == "所属交易所总股数"
                        and job.get("price_day") == close and p.get("note")), "")
    if not quote and progress and close != checked_target(c, progress, ids):
        share_record = None
        share_issue = "目标收盘日的成交行情尚未核实"
    issued = issued_figure(share_record, share_id, close, share_issue, read_original=Originals(store.db).get)
    a_shares = a_share_figure(share_record, share_id, close, share_issue)
    valuations = valuation(prices, trend, [], aligned_peers, issued=issued, a_shares=a_shares, current=True,
                           bases=result["bases"].get(max(trend)) if trend else None)
    valuations["dividend"] = dividend_yield(material("api-dividends:")[1] or {}, close, valuations["close"], cutoff=cutoff if as_of else None)
    f10_business = material("api-f10-business:")[1] or {}
    business = read_business(f10_business, material("api-business:")[1] or [], links, reports)
    if as_of:
        business = []  # 当前经营资料及行业名单未建立收盘历史版本。
    income_periods = {}
    for report in business:
        kind = report["kind"]
        saved = f10_business.get(kind, {}).get("report", {})
        # 银行净收入分类可独立展示，不能代替接口实际返回的收入分项。
        if (kind in issues and saved.get("lines") and report["version"] == saved["version"]
                and ("business_updated" not in job or kind in job["business_updated"])):
            issues[kind] = ""
            income_periods[kind] = report["period"]
    first = f"{day(cutoff).year - history_years()}-01-01" if cutoff else ""
    gaps = {}
    if cutoff and (trend or job.get("finance_gaps")):
        listed = quote.get("data", {}).get("listed_on") or (progress or {}).get("data", {}).get("listed_on")
        gaps = financial_gaps(trend, cutoff, listed)
    history = [r for r in result["history"] if r["period"] >= first]
    if not quarter_series:
        history = [{k:v for k,v in r.items() if k != "quarter_series"} for r in history]
    return {"requested_id": sid, "prices": prices, "finance": history,
            **({"inapplicable": {end: tuple(report.data.get("inapplicable", {})) for end, report in trend.items()},
                "income_periods": income_periods,
                "capital_conflicts": capital_conflicts(history, trend, cutoff,
                    lambda: store.read(c, "api-mairui:" + finance_id + ":capital")),
                "peers_current": bool(peers and len(peers["metrics"]) == 6 and (not target or peer_day >= target))}
               if for_job else {}),
            "business": business, "peers": peers, "valuation": valuations, "issues": issues,
            "finance_gaps": [{"period": p, "reason": reason} for p, reason in gaps.items()],
            "filings": [{"period": r["period_end"], "published": r["published_at"], "title": r["title"], "url": r["evidence"]}
                        for r in reversed(links)]}
