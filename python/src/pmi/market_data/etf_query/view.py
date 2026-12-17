"""为 ETF 查询按观察日选择已公开版本，提供可独立缺项的五个页签。"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from urllib.parse import parse_qs, urlsplit

from ..close_results import price_download_summary
from .history import PRICE_FIELDS, trading_dates
from pmi.market_data.etf_flow.model import FlowError
from pmi.market_data.stock_lookup.sources import SHANGHAI, StockError, day
from .identity import public_identity, money_market
from .performance import MISSING_RETURN_SERIES, date_issues, apply_currencies, calculate, currency_code, daily_rows, missing_currency, number, percent


def _share_units(fact, fund):
    """旧库按实际挂牌代码和已知报表恢复单位；来源范围未确定时保留总数。"""
    from ..etf_flow.sources import SHARES_QUERY
    from .official import SIZE
    data = fact["data"]
    link = urlsplit(fact["source"])
    q = parse_qs(link.query)
    known = link.scheme == "https" and (
        (fund["market"] == "SH" and link.netloc == "query.sse.com.cn" and link.path == "/commonQuery.do"
         and q.get("sqlId") in ([SHARES_QUERY], [SIZE]) and q.get("SEC_CODE") == [fund["code"]])
        or (fund["market"] == "SZ" and link.netloc == "www.szse.cn" and link.path == "/api/report/ShowReport/data"
            and q.get("CATALOGID") == ["scsj_fund_jjgm"] and q.get("txtDm") == [fund["code"]]))
    return dict(share_unit=data.get("share_unit", "份" if known else None),
                share_scope=data.get("share_scope", "挂牌份额" if known else None))


def _source_url(url: str, market: str) -> str:
    """只向浏览器返回该所官方来源链接。"""
    parts = urlsplit(url)
    suffix = {"SH": "sse.com.cn", "SZ": "szse.cn"}.get(market, "")
    host = parts.hostname or ""
    return url if parts.scheme == "https" and (host == suffix or host.endswith("." + suffix)) else ""


def _portfolio(fact: dict | None, market: str, annotate=False) -> dict | None:
    if not fact:
        return None
    data = fact["data"]
    positions = [
        dict(
            code=p["code"],
            name=p["name"],
            group=p.get("group") or "报告披露持仓",
            weight=number(p.get("weight")),
            sector=p.get("sector"),
            **({"rank": p["rank"]} if annotate and type(p.get("rank")) is int and p["rank"] > 0 else {}),
        )
        for p in data.get("positions", [])
    ]

    assets = [
        dict(name=(r["group"] + " · " if r.get("group") else "") + r["name"], weight=number(r.get("weight")))
        for r in data.get("assets", [])
    ]
    industries = [dict(name=r["name"], weight=number(r.get("weight"))) for r in data.get("industries", [])]
    industries.sort(key=lambda row: (row["weight"] is not None, row["weight"]), reverse=True)

    total = None
    if (
        data.get("rank_verified") is True
        and 0 < len(positions) <= 10
        and all(p["weight"] is not None for p in positions)
    ):
        total = sum(p["weight"] for p in positions)
    if data.get("no_stocks") is True:
        note = "本期报告明确无股票持仓"
    elif not positions:
        note = "本期重仓股资料待补"
    elif total is None:
        note = "按报告原分组展示，暂无可核实的全基金前十合计"
    else:
        note = "按报告披露的全基金持仓排名"
    return dict(
        period=fact["date"],
        public=fact["public"],
        source=_source_url(fact["source"], market),
        note=note,
        positions=positions,
        top_weight=total,
        assets=assets,
        industries=industries,
    )


def _reference(row, field, market):
    source = row["source"]
    rows = row["data"].get(field)
    if isinstance(rows, list) and rows and type(rows[0].get("page")) is int:
        source = source.partition("#")[0] + f"#page={rows[0]['page']}"
    return dict(field=field, period=row["date"], public=row["public"], source=_source_url(source, market))


def _portfolio_at(reports, chosen, market, *, latest, annotate):
    history = sorted((r for r in reports if r["date"] == chosen or latest and r["date"] < chosen),
                     key=lambda r: (r["date"], r["public"]), reverse=True)
    if not history or history[0]["date"] != chosen:
        return None, False
    head = history[0]
    result = _portfolio(head, market, annotate)
    none_held = bool(head["data"].get("no_stocks"))
    if not annotate:
        return result, none_held
    references = []
    for key in ("positions", "assets", "industries"):
        for row in history:
            data = row["data"]
            no_stocks = key != "assets" and data.get("no_stocks") is True
            values = data.get(key) or []
            usable = bool(values) if key == "positions" else any(item.get("weight") is not None for item in values)
            if not usable and not no_stocks:
                continue
            if row is not head:
                prior = _portfolio(row, market, annotate)
                result[key] = prior[key]
                if key == "positions":
                    result.update(note=prior["note"], top_weight=prior["top_weight"])
                references.append(_reference(row, key, market))
            if key == "positions" and no_stocks:
                none_held = True
            break
    if references:
        result["field_sources"] = references
    return result, none_held


def _holders(reports: list, market: str, annotate=False) -> dict | None:
    if not reports:
        return None
    reports = sorted(reversed(reports), key=lambda r: (r["date"], r["public"]), reverse=True)
    fact = reports[0]
    period, data = fact["date"], fact["data"]
    previous = (
        str(int(period[:4]) - 1) + "-12-31"
        if period.endswith("-06-30")
        else period[:4] + "-06-30" if period.endswith("-12-31") else ""
    )
    old = next((r["data"] for r in reports if r["date"] == previous), {})
    comparable = old and (
        (data.get("scope") and data.get("scope") == old.get("scope"))
        or data.get("previous_period") == previous
        and data.get("comparable") is True
    )
    inst, personal = number(data.get("institution")), number(data.get("personal"))
    shares = number(data.get("institution_shares"))
    old_inst = number(old.get("institution")) if comparable else None
    old_shares = number(old.get("institution_shares")) if comparable else None
    result = dict(
        period=period,
        public=fact["public"],
        source=_source_url(fact["source"], market),
        institution=inst,
        personal=personal,
        shares=shares,
        points=inst - old_inst if inst is not None and old_inst is not None else None,
        change=percent(shares, old_shares),
    )
    references = []
    if annotate and data.get("scope"):
        for field, source_field in (("personal", "personal"), ("institution", "institution"), ("shares", "institution_shares")):
            if result[field] is not None:
                continue
            for row in reports[1:]:
                if row["data"].get("scope") != data["scope"]:
                    break
                value = number(row["data"].get(source_field))
                if value is not None:
                    result[field] = value
                    references.append(_reference(row, field, market))
                    break
    if references:
        result["field_sources"] = references
    return result


_PROFILE = (
    ("full_name", "基金全称"),
    ("code", "交易代码"),
    ("exchange", "上市市场"),
    ("manager", "基金管理人"),
    ("fund_type", "基金类型"),
    ("tracking_index", "跟踪指数"),
    ("index_code", "指数代码"),
    ("index_scope", "指数覆盖"),
    ("benchmark_name", "业绩比较基准"),
    ("currency", "计价货币"),
    ("established", "成立日"),
    ("listed", "上市日"),
    ("management_fee", "管理费率 / 年"),
    ("custody_fee", "托管费率 / 年"),
)


def _native(value):
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, dict):
        return {k: _native(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_native(v) for v in value]
    return value


def _nav_history(page, daily, sources, fund, chart_rows, events, reviews, estimates):
    """按净值归属日翻页，保留休市日披露；历史指标只取同日计算。"""
    from .manager import for_company

    days = sorted((on for on in sources if number(daily[on].get("nav"), positive=True) is not None), reverse=True)
    page_size = 10
    pages = (len(days) + page_size - 1) // page_size
    page = min(page, max(pages, 1))
    selected = days[(page - 1) * page_size:page * page_size]
    needed = set(selected + days[:1])
    metrics = {r["date"]: r for r in chart_rows if r["date"] in needed}
    older = needed - metrics.keys()
    if older:
        start = max("2016-01-01", (day(min(older)) - timedelta(days=31)).isoformat())
        try:
            sessions = trading_dates(start, max(older))
        except FlowError:
            sessions = ()
        for row in daily_rows(sessions, daily, events, sessions, reviews, estimates=estimates):
            if row["date"] in older:
                metrics[row["date"]] = row

    manager = for_company(fund.get("manager"))
    records = {}
    for on in needed:
        data, row, url = daily[on], metrics.get(on, {}), sources[on]
        if manager and manager.matches(url, fund["id"]):
            source = manager.label + "官网"
        elif _source_url(url, fund["market"]):
            source = "基金定期报告" if urlsplit(url).path.lower().endswith(".pdf") else "交易所披露"
        else:
            source = "本地净值记录"
        records[on] = dict(date=on, nav=number(data["nav"], positive=True), nav_currency=data.get("nav_currency"),
                           cumulative_nav=number(data.get("cumulative_nav"), positive=True), source=source,
                           premium=row.get("premium"), size=row.get("size"), shares=row.get("shares"),
                           raw_change=row.get("raw_change"), change=row.get("change"), flow=row.get("flow"),
                           flow_issue=row.get("flow_issue") if row else "缺同一交易日的行情与份额")
        if estimates and row:
            records[on]["conversion_status"] = row["conversion_status"]
    return dict(total=len(days), page=page, pages=pages, latest=records[days[0]] if days else None,
                rows=[records[on] for on in selected])


@dataclass
class DailyContext:
    """共用的日度事实、实际日历和事件核验范围。保留原精度到各页面计算完毕。"""
    dates: set[str]
    daily: dict
    portfolios: list
    holders: list
    notices: dict
    nav_sources: dict
    identity: dict
    market_dates: list
    notes: list
    sessions: list
    flow_calendar: list
    listing_in_window: str | None
    fund_unit: str | None
    currency_label: str
    event_rows: dict
    ranges: list
    price_reviews: list


def prepare_daily(fund: dict, catalog_day: str | None, facts: list[dict], *, today: date,
                  cutoff: str, estimates: bool, dated_metrics: bool, nav_page: int | None = None,
                  notice_segments=(), payout_limits=None) -> DailyContext:
    """按同一披露顺序、交易日期和份额范围组装查询页与观察池的计算输入。"""
    market = fund["market"]
    dates, daily, portfolios, holders, notices = set(), defaultdict(dict), [], [], {}
    events = defaultdict(dict)
    dated_sources = {}
    ordinary_notices = set()
    reviews = []
    nav_sources = {}
    identity = dict(code=fund["code"], exchange={"SH": "上海证券交易所", "SZ": "深圳证券交易所"}[market])
    profile_dates = {}
    unit_history = []

    def update_profile(values, effective, published):
        if values.get("currency") or values.get("trade_currency"):
            unit_history.append((effective, published, values))
        for field, value in values.items():
            if (
                value is not None
                and value != ""
                and (effective, published) >= profile_dates.get(field, ("", ""))
            ):
                identity[field] = value
                profile_dates[field] = effective, published

    if catalog_day and catalog_day <= cutoff:
        update_profile(
            {**fund, "listed": fund.get("listed_on") or fund.get("listed")}, catalog_day, catalog_day
        )
    for fact in sorted(facts, key=lambda r: r["public"]):
        on, public, kind = fact["date"], fact["public"], fact["kind"]
        if not public or public > today.isoformat():
            continue
        dates.add(public)
        if on <= today.isoformat() and kind == "daily":
            dates.add(on)
        if public > cutoff:
            continue
        data = fact["data"]
        if kind == "event":
            dated_sources[fact["source"]] = on
        if on > cutoff and kind not in ("event", "notice"):
            continue
        if kind == "daily":
            # 深市前收只证明对应版本的收盘。份额、净值等独立补值不影响它。
            if market == "SZ" and "close" in data:
                daily[on].pop("price_reference", None)
            daily[on].update(data)
            if data.get("events_verified") or data.get("income_verified"):
                daily[on]["income_checked_on"] = public
            if nav_page is not None and "nav" in data:
                nav_sources[on] = fact["source"]
            if data.get("shares") is not None:
                daily[on].update(_share_units(fact, fund))
        elif kind == "share_review":
            reviews.append(fact)
        elif kind == "event":
            # 已明确生效日的取消或更正只处理同日、同基金的份额事项，分红独立保留。
            if data.get("type") == "split_cancel" or data.get("correction"):
                superseded = {"dividend"} if data.get("type") == "dividend" else {"split", "split_plan"}
                for replaced in {on, data.get("replaces_date", on)}:
                    events[replaced] = {key: value for key, value in events[replaced].items() if value.get("type") not in superseded}
                    if "split" in superseded:
                        daily[replaced].pop("share_factor", None)
                    if "verified_events" in daily[replaced]:
                        daily[replaced]["verified_events"] = [e for e in daily[replaced]["verified_events"] if e.get("type") not in superseded]
                if data.get("correction") and "verified_events" in daily[on]:
                    daily[on]["verified_events"].append(data)
                if data["type"] == "split_cancel":
                    continue
            event_key = fact["source"] if estimates and data.get("type") == "dividend" else data.get("type")
            events[on][data.get("id") or event_key or fact["source"]] = data
        elif kind == "profile":
            update_profile(data, on, public)
        elif kind == "portfolio":
            portfolios.append(fact)
        elif kind == "holders":
            holders.append(fact)
        elif kind == "notice":
            url = _source_url(fact["source"], market)
            if fact.get("ordinary_notice") and url:
                ordinary_notices.add((public, url, data["title"]))
            notices[(public, url, data.get("title"))] = dict(
                date=on, public=public, source=url, title=data["title"]
            )
    market_fields = ("close", "nav", "shares", "volume", "amount")
    if estimates:
        market_fields += ("total_return_index",)
    market_dates = [
        on
        for on, item in daily.items()
        if any(item.get(k) is not None for k in market_fields)
    ]
    if dated_metrics or estimates and not market_dates:
        market_dates.extend(on for on,item in daily.items() if number(item.get("benchmark"), positive=True) is not None)
    listed = identity.get("listed") if estimates else None
    listing_in_window = None
    end = max(market_dates, default=None)
    notes, sessions, flow_calendar = [], [], []
    if end:
        start = max(listed or min(market_dates), (date.fromisoformat(end) - timedelta(days=480)).isoformat())
        if dated_metrics:
            start = max("2016-01-01", listed or min(market_dates), min(market_dates))
        try:
            sessions = list(trading_dates(max(start, listed or start), end))
            # 独立于图表和已有数据，定位60日的61个应有份额点。
            baseline = max("2016-01-01", (date.fromisoformat(end) - timedelta(days=120)).isoformat())
            listing_in_window = listed if listed and baseline <= listed <= end else None
            flow_calendar = list(trading_dates(max(baseline, listed or baseline), end))[-61:]
            if dated_metrics:
                flow_calendar = sessions
        except FlowError:
            notes.append("交易日历尚未核实，区间计算待补。")
    fund_unit = identity.get("currency")
    currency_label = fund_unit
    if missing_currency(fund_unit):
        nav_day = max((on for on, item in daily.items() if item.get("nav") is not None), default=None)
        latest_nav = daily.get(nav_day, {})
        if latest_nav.get("nav_currency_conflict"):
            fund_unit, currency_label = None, "同日净值币种披露不一致"
        elif not missing_currency(latest_nav.get("nav_currency")):
            fund_unit = currency_code(latest_nav["nav_currency"])
            currency_label = f"{latest_nav['nav_currency']}（{nav_day} 净值）"
        else:
            fund_unit, currency_label = "CNY", "人民币（默认）"
    apply_currencies(daily, unit_history)
    from .benchmark import assignments
    declared = assignments(facts, sessions, cutoff)
    for on, (name, index) in declared.items():
        item = daily[on]
        expected_id = index.index_id if index else name
        if not index or item.get("benchmark_id") != expected_id:
            item.pop("benchmark", None)
        item["expected_benchmark_id"] = expected_id
    from .share_review import event_ranges, ordinary_period, review_ranges
    event_rows = {k: list(v.values()) for k, v in events.items()}
    from .payouts import payout_bounds
    if payout_limits is None:
        payout_limits = payout_bounds([r for r in facts if r["public"] <= cutoff])
    price_reviews = event_ranges(reviews, notices, dated_sources, cutoff, payout_limits)
    if estimates:
        ranges = list(price_reviews)
        split_days = [on for on, entries in event_rows.items() if any(e.get("type") == "split" for e in entries)]
        for r in ranges:
            if r.get("split_change"):
                r["located"] = any(r["start"] <= on <= r["end"] for on in split_days)
        saved_notices = {url for _, url, _ in notices}
        for start, end_date, checked, urls in notice_segments:
            if checked <= cutoff and set(urls) <= saved_notices:
                ranges.append(dict(basis="notices", start=start, end=end_date, status="indexed"))
                # 事后重读原件只用于最新资料。历史查询仍沿用当时已保存的核验结论。
                if cutoff == today.isoformat() and ordinary_period(start, end_date, urls, notices, ordinary_notices):
                    ranges.append(dict(basis="notice_index", start=start, end=end_date, status="ordinary"))
    else:
        ranges = review_ranges(reviews)
    return DailyContext(dates, daily, portfolios, holders, notices, nav_sources, identity, market_dates,
                        notes, sessions, flow_calendar, listing_in_window, fund_unit, currency_label,
                        event_rows, ranges, price_reviews)


def project(
    fund: dict,
    catalog_day: str | None,
    facts: list[dict],
    job: dict,
    *,
    as_of: str | None = None,
    report: str | None = None,
    window: int = 60,
    nav_page: int | None = None,
    report_sources: bool = False,
    estimates: bool = False,
    dated_metrics: bool = False,
    notice_segments=(),
    payout_limits=None,
    today: date | None = None,
) -> dict:
    """每类事实用自己的披露时间。周末公告与上一收盘日可同时展示。"""
    today = today or datetime.now(SHANGHAI).date()
    observe = day(as_of) if as_of else today
    if observe > today or window not in (20, 60, 120, 250):
        raise StockError("etf_invalid_observation", "观察日或图窗超出可用范围", 422)
    if nav_page is not None and not 1 <= nav_page <= 9999:
        raise StockError("etf_invalid_observation", "历史净值页码超出可用范围", 422)
    if report:
        day(report)
    cutoff, market = observe.isoformat(), fund["market"]
    ctx = prepare_daily(fund, catalog_day, facts, today=today, cutoff=cutoff, estimates=estimates,
                        dated_metrics=dated_metrics, nav_page=nav_page, notice_segments=notice_segments,
                        payout_limits=payout_limits)
    listed = ctx.identity.get("listed")
    dates, daily, identity, notes = ctx.dates, ctx.daily, ctx.identity, ctx.notes
    portfolios, holders, notices, nav_sources = ctx.portfolios, ctx.holders, ctx.notices, ctx.nav_sources
    market_dates, sessions, flow_calendar = ctx.market_dates, ctx.sessions, ctx.flow_calendar
    listing_in_window, fund_unit, currency_label = ctx.listing_in_window, ctx.fund_unit, ctx.currency_label
    event_rows, ranges, price_reviews = ctx.event_rows, ctx.ranges, ctx.price_reviews
    latest_rows = {} if dated_metrics else None
    rows, totals, performance = calculate(sessions, daily, event_rows, window, flow_calendar=flow_calendar, reviews=ranges,
                                          price_reviews=price_reviews,
                                          estimates=estimates, listed=listing_in_window, fixed_nav=money_market(identity),
                                          latest_rows=latest_rows)
    if len(rows) < window and rows:
        notes.append(f"所选 {window} 个交易日中，本地行情覆盖 {len(rows)} 个交易日的区间。")
    if estimates and job.get("attempted") and not market_dates and (not listed or listed <= cutoff):
        notes.append(f"截至 {cutoff}，{MISSING_RETURN_SERIES}，基金收益和最大回撤待补。")
    if rows:
        last = rows[-1]
        labels = {
            "close": "场内收盘价",
            "nav": "同日单位净值",
            "shares": "日终份额",
            "amount": "成交额",
            "volume": "成交量",
        }
        missing = [label for key, label in labels.items() if last[key] is None]
        if missing:
            notes.append(last["date"] + " 资料待补：" + "、".join(missing))
        if last["close"] is not None and last["nav"] is not None and last["premium"] is None:
            notes.append(last["date"] + " 收盘价与单位净值缺同币种依据，折溢价率待补。")
        if estimates and len(rows) > 1 and (performance["fund"] is None or performance["drawdown"] is None):
            gaps = date_issues([(r["date"], r["return_issue"]) for r in rows])
            if gaps:
                notes.append("基金收益序列待补：" + "；".join(gaps))
        elif performance["fund"] is None and len(rows) > 1:
            gaps = []
            for row in rows[1:]:
                on = row["date"]
                evidence = daily[on].get("verified_events", event_rows.get(on, []))
                if any(
                    e.get("type") == "dividend"
                    and not e.get("reinvest_nav")
                    and not e.get("reinvest_at_ex_nav")
                    for e in evidence
                ):
                    gaps.append(on + " 分红再投资依据")
            missing = "、".join(gaps) or "连续单位净值或完整分红、折算依据"
            notes.append(f"{rows[0]['date']} 至 {rows[-1]['date']} 缺{missing}，基金收益暂缺。")
        if performance["benchmark"] is None:
            notes.append("缺同期同币种的基金业绩比较基准序列。")
        elif performance["fund"] is not None and performance["difference"] is None:
            notes.append("基金与基准缺少同期、同币种的可比窗口，收益差待补。")
    periods = sorted({r["date"] for r in portfolios}, reverse=True)
    chosen = report or next(iter(periods), None)
    portfolio, none_held = _portfolio_at(reversed(portfolios), chosen, market, latest=report is None,
                                         annotate=report_sources) if chosen else (None, False)
    stock_status = "none_held" if none_held else None
    if money_market(identity) and not (portfolio and portfolio["positions"]):
        stock_status = "inapplicable"
        notes.append("货币市场基金的股票重仓及股票行业分布不适用。")
        if portfolio:
            portfolio["note"] = "货币市场基金的股票持仓不适用"
    if report and not portfolio:
        notes.append("该报告期在观察日前没有可用的公开投资组合。")
    profile = []
    for key, label in _PROFILE:
        val = currency_label if key == "currency" else identity.get(key)
        if key in ("management_fee", "custody_fee") and val is not None:
            val = str(val).rstrip("%") + "%"
        profile.append(dict(name=label, value=str(val) if val is not None and val != "" else "资料待补"))
    return _native(
        dict(
            stock=public_identity(fund),
            as_of=cutoff,
            latest=today.isoformat(),
            dates=sorted(dates | {cutoff, today.isoformat()}, reverse=True),
            trade_date=latest_rows.get("quote", {}).get("date") if dated_metrics else rows[-1]["date"] if rows else None,
            **({"latest_rows": latest_rows} if dated_metrics else {}),
            job=job,
            issues=notes,
            profile=profile,
            rows=rows,
            totals=totals,
            performance=performance,
            benchmark_name=identity.get("benchmark_name"),
            currency=fund_unit,
            periods=periods,
            portfolio=portfolio,
            **({"stock_holdings_status": stock_status} if report_sources and stock_status else {}),
            holders=_holders(holders, market, report_sources),
            notices=sorted(notices.values(), key=lambda n: (n["public"], n["title"]), reverse=True),
            **({"nav_history": _nav_history(nav_page, daily, nav_sources, fund, rows, event_rows, ranges, estimates)}
               if nav_page is not None else {}),
        )
    )


def notice_coverage(segments):
    """只认完整公告查询，持仓报告、缺页及失败区间不能证明已排除折算。"""
    complete = []
    for (feed, first), (last, checked, disclosed, pending) in segments.items():
        if feed != "notices" or pending or not last:
            continue
        urls = disclosed.get("notice") if isinstance(disclosed, dict) else None
        if not isinstance(urls, list) or not all(isinstance(link, str) and link for link in urls):
            continue
        try:
            if not all(date.fromisoformat(d).isoformat() == d for d in (first, last, checked[:10])):
                continue
        except (TypeError, ValueError):
            continue
        if first <= last <= checked[:10]:
            complete.append((first, last, checked[:10], urls))
    return complete


def payout_documents(c, sid, cutoff):
    from ..stock_lookup.repository import StockRepository
    if not c.execute("SELECT 1 FROM sqlite_master WHERE name='etf_query_fact'").fetchone():
        return {}
    documents = {source.partition("#")[0]: original for source, original in c.execute(
        """SELECT source,original_id FROM etf_query_fact WHERE fund=? AND kind IN ('portfolio','holders')
           AND original_id IS NOT NULL AND public_day<=? ORDER BY public_day,ordinal""", (sid, cutoff))}
    for url, receipt in (StockRepository.read(c, "etf-documents:" + sid) or {}).items():
        if url in documents and receipt.get("doc") == documents[url] and "payout_evidence" in receipt:
            documents[url] = receipt["payout_evidence"]
    return documents


def etf_price_summary(job, projected, materials):
    target = job.get("end")
    fields = {}
    for row in projected:
        if row["kind"] == "daily" and row["date"] == target:
            fields.update(row["data"])
    stored = all(fields.get(key) is not None for key in PRICE_FIELDS)
    price = materials.get("price")
    start = job.get("start")
    missing = [on for on in price["gaps"] if on >= start] if price and start else None
    summary = price_download_summary(target, "已入库" if stored else "尚无完整行情", missing)
    other = []
    for kind, label, unit in (("shares", "日终份额", "日"), ("nav", "单位净值", "日"), ("holdings", "持仓", "期")):
        gaps = [on for on in materials.get(kind, {}).get("gaps", ()) if start and target and start <= on < target]
        if gaps:
            other.append(f"{label} {len(gaps)} {unit}")
    if other:
        summary += "\n其他历史缺项 · " + "、".join(other)
    for issue in (job.get("result") or {}).get("issues", ()):
        if issue.get("code") == "save_failed":
            first, last = issue.get("first"), issue.get("last")
            period = f"{first} 至 {last}" if first and last and first != last else first or last or ""
            # 旧回执把数据库忙的原始错误码保存在原因中，完整记录仍留在下方。
            if "storage_writer_busy" in issue.get("reason", ""):
                summary += f"\n上次更新时本地数据库正忙，{period} 这批资料未保存，可稍后更新补缺。"
            else:
                summary += f"\n上次更新中断，{period} 这批资料的保存结果待核对。"
            break
    return summary


def read_view(service, sid: str, *, manager_coverage=False, availability=False, quick=False, **selection) -> dict:
    """普通读不创建任务或表，目录和日度、披露事实从同一个本地读事务取得。"""
    from .download import load_fact_rows
    from .history import checkpoints

    cutoff = selection.get("as_of")
    with service.store.db.read(purpose="etf_detail") as c:
        batch, by_id = service.store.etf_catalog(c)
        fund = by_id.get(sid)
        if fund is None:
            saved = service.store.identity(c, sid)
            if saved.get("kind") != "etf":
                raise StockError("etf_not_found", "所选标的不是本地目录中的 ETF", 404)
            fund = saved
        # 最新页可从原索引复核旧回执。回看过去时沿用当时已保存的核验结论。
        latest = not cutoff or cutoff == datetime.now(SHANGHAI).date().isoformat()
        load_rows = load_fact_rows(service.store, c, sid, review_saved_indexes=latest, restore_prices=True)
        job = service.store.read(c, "etf-job:" + sid) or {}
        segments = checkpoints(c, sid) if (selection.get("estimates") or manager_coverage or availability) else {}
        if selection.get("estimates"):
            selection["notice_segments"] = notice_coverage(segments)
        documents = payout_documents(c, sid, cutoff or datetime.now(SHANGHAI).date().isoformat())
    moment = service.etf_downloads.clock().astimezone(SHANGHAI)
    job_status = service.etf_downloads._status(job)
    def calculate():
        return _materialize(service, sid, selection.copy(), batch, fund, documents, segments, load_rows,
                            job, job_status.copy(), moment, manager_coverage, availability, quick=quick)

    # 短资料直接计算。历史查询、分页、口径、订单进度、目录及交易日边界分别固定。
    if len(load_rows.rows) < 500 or job_status["active"]:
        return calculate()
    from ..storage.database import digest
    key = (sid, load_rows.version(), moment.date(), moment.hour >= 15, datetime.now(SHANGHAI).date(),
           manager_coverage, availability, digest([selection, fund, batch.get("as_of"), job, job_status,
                                                    documents, sorted(segments.items())]))
    return service.store.etf_views.get(key, calculate,
                                       preview_if=(lambda value: value.get("reports_pending", False)) if quick else None)


def _materialize(service, sid, selection, batch, fund, documents, segments, load_rows, job, job_status,
                 moment, manager_coverage, availability, *, quick=False):
    from .fact_selection import display_facts
    from .history import window as history_window
    from .manager import for_company
    from .nav_coverage import coverage
    cutoff = selection.get("as_of")
    coverage_result, calendar_missing = None, False
    materials = {}
    facts = load_rows()
    projected = list(display_facts(facts, sid, cutoff))
    nav_coverage = None
    if manager_coverage and not cutoff:
        try:
            start, end = history_window(moment, fund.get("established"))
        except FlowError:
            calendar_missing = True
        else:
            established = [r["data"]["established"] for r in facts
                           if r["kind"] == "profile" and r["data"].get("established")]
            start = max([start, fund.get("established") or start, *established])
            items = coverage(fund, segments, facts, start, end)
            nav_coverage = (start, end, next(r for r in items if r.kind == "nav"))
            company = fund.get("manager")
            source = for_company(company)
            coverage_result = dict(company=company, source=source.key if source else None,
                                   start=start, end=end, fields=[item.as_dict() for item in items])
    if availability and not cutoff and not calendar_missing and (facts or job):
        from ..data_console_inventory import etf_coverage_materials
        materials = etf_coverage_materials(fund, moment, facts, projected, job, segments, nav_coverage=nav_coverage)
    deferred = set() if quick else None
    if documents:
        from .payouts import payout_bounds
        selection["payout_limits"] = payout_bounds(projected, documents=documents, database=service.store.db,
                                                   deferred=deferred)
    # 用同次读取的订单和行情生成回执，避免跨单拼接目标日与数据。
    result = project(fund, batch.get("as_of"), projected, job_status, **selection)
    if deferred:
        # 保留同一版本已核实的日值。比较基数和再投资路径都要等完整读取，禁止先画猜测的收益。
        result["reports_pending"] = True
        for row in (*result["rows"], *result.get("latest_rows", {}).values()):
            row.update(price_change=None, fund_return=None, benchmark_return=None)
            row.pop("price_change_note", None)
            row.pop("return_estimated", None)
            row.pop("return_issue", None)
        result["performance"] = dict(fund=None, benchmark=None, difference=None, drawdown=None)
    if not availability:
        result["job"].pop("result", None)
    else:
        if job and not cutoff and not job_status["active"]:
            summary = etf_price_summary(job, projected, materials)
            result["job"]["note"] = summary + "\n\n" + job_status["note"]
        first_daily = min((r["date"] for r in projected if r["kind"] == "daily"), default="9999")
        for total in result["totals"]:
            if "status" in total:
                continue
            total["status"] = ("covered" if total["value"] is not None else
                               "history_incomplete" if not total["base_date"] or first_daily > total["base_date"]
                               else "missing_input")
        labels = {"price":"日行情", "shares":"日终份额", "nav":"单位净值", "holdings":"持仓"}
        for kind, part in materials.items():
            gaps = part["gaps"]
            if gaps:
                result["issues"].append(f"{labels[kind]}待补 {len(gaps)} {'期' if kind == 'holdings' else '日'}（{gaps[0]} 至 {gaps[-1]}）")
    if coverage_result is not None:
        result["manager_coverage"] = coverage_result
    if calendar_missing:
        result["issues"].append("交易日历待核，暂无法确定管理人净值的目标区间。")
    if cutoff:
        # 切去过去时仍保留其它可选的观察日，只让已公开的版本进入数字。
        dates = {r["public"] for r in facts} | {r["date"] for r in facts if r["kind"] in
                                               ("daily","kline","manager_nav","exchange_nav")}
        result["dates"] = sorted(set(result["dates"]) | {on for on in dates if on <= result["latest"]},reverse=True)
    if sid.endswith(".SH") and facts and not any(r["kind"]=="kline" and (not cutoff or r["public"]<=cutoff) for r in facts):
        result["issues"].append("该观察时点尚无已保存的上交所日 K，行情可在最新视图点击更新。")
    return result
