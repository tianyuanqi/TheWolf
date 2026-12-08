"""为 ETF 查询按观察日选择已公开版本，提供可独立缺项的五个页签。"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal
from urllib.parse import parse_qs, urlsplit

from .history import trading_dates
from pmi.market_data.etf_flow.model import FlowError
from pmi.market_data.stock_lookup.sources import SHANGHAI, StockError, day
from .identity import public_identity
from .performance import apply_currencies, calculate, currency_code, daily_rows, missing_currency, number, percent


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


def _portfolio(fact: dict | None, market: str) -> dict | None:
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


def _holders(reports: dict[str, dict], market: str) -> dict | None:
    if not reports:
        return None
    period = max(reports)
    fact, data = reports[period], reports[period]["data"]
    previous = (
        str(int(period[:4]) - 1) + "-12-31"
        if period.endswith("-06-30")
        else period[:4] + "-06-30" if period.endswith("-12-31") else ""
    )
    old = reports.get(previous, {}).get("data", {})
    comparable = old and (
        (data.get("scope") and data.get("scope") == old.get("scope"))
        or data.get("previous_period") == previous
        and data.get("comparable") is True
    )
    inst, personal = number(data.get("institution")), number(data.get("personal"))
    shares = number(data.get("institution_shares"))
    old_inst = number(old.get("institution")) if comparable else None
    old_shares = number(old.get("institution_shares")) if comparable else None
    return dict(
        period=period,
        public=fact["public"],
        source=_source_url(fact["source"], market),
        institution=inst,
        personal=personal,
        shares=shares,
        points=inst - old_inst if inst is not None and old_inst is not None else None,
        change=percent(shares, old_shares),
    )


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


def _nav_history(page, daily, sources, fund, chart_rows, events, reviews):
    """按净值归属日翻页，保留休市日披露；历史指标只取同日计算。"""
    from .manager import BY_COMPANY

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
        for row in daily_rows(sessions, daily, events, sessions, reviews):
            if row["date"] in older:
                metrics[row["date"]] = row

    manager = BY_COMPANY.get(fund.get("manager"))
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
    return dict(total=len(days), page=page, pages=pages, latest=records[days[0]] if days else None,
                rows=[records[on] for on in selected])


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
    dates, daily, portfolios, holders, notices = set(), defaultdict(dict), {}, {}, {}
    events = defaultdict(dict)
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
    for fact in facts:
        on, public, kind = fact["date"], fact["public"], fact["kind"]
        if not public or public > today.isoformat():
            continue
        dates.add(public)
        if on <= today.isoformat() and kind == "daily":
            dates.add(on)
        if public > cutoff or on > cutoff and kind != "notice":
            continue
        data = fact["data"]
        if kind == "daily":
            daily[on].update(data)
            if nav_page is not None and "nav" in data:
                nav_sources[on] = fact["source"]
            if data.get("shares") is not None:
                daily[on].update(_share_units(fact, fund))
        elif kind == "share_review":
            reviews.append(fact)
        elif kind == "event":
            events[on][data.get("id") or data.get("type") or fact["source"]] = data
        elif kind == "profile":
            update_profile(data, on, public)
        elif kind == "portfolio":
            portfolios[on] = fact
        elif kind == "holders":
            holders[on] = fact
        elif kind == "notice":
            url = _source_url(fact["source"], market)
            notices[(public, url, data.get("title"))] = dict(
                date=on, public=public, source=url, title=data["title"]
            )
    market_dates = [
        on
        for on, item in daily.items()
        if any(item.get(k) is not None for k in ("close", "nav", "shares", "volume", "amount"))
    ]
    end = max(market_dates, default=None)
    notes, sessions, flow_calendar = [], [], []
    if end:
        start = max(min(market_dates), (date.fromisoformat(end) - timedelta(days=480)).isoformat())
        try:
            sessions = list(trading_dates(start, end))
            # 独立于图表和已有数据，定位60日的61个应有份额点。
            baseline = max("2016-01-01", (date.fromisoformat(end) - timedelta(days=120)).isoformat())
            flow_calendar = list(trading_dates(baseline, end))[-61:]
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
    from .share_review import review_ranges
    event_rows = {k: list(v.values()) for k, v in events.items()}
    ranges = review_ranges(reviews)
    rows, totals, performance = calculate(sessions, daily, event_rows, window, flow_calendar=flow_calendar, reviews=ranges)
    if len(rows) < window and rows:
        notes.append(f"所选 {window} 个交易日中，本地行情覆盖 {len(rows)} 个交易日的区间。")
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
        if performance["fund"] is None and len(rows) > 1:
            gaps = []
            for row in rows[1:]:
                on = row["date"]
                evidence = daily[on].get("verified_events", list(events[on].values()))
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
            notes.append("基金与基准缺同币种依据，收益差待补。")
    chosen = report or max(portfolios, default=None)
    portfolio = _portfolio(portfolios.get(chosen), market)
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
            trade_date=rows[-1]["date"] if rows else None,
            job=job,
            issues=notes,
            profile=profile,
            rows=rows,
            totals=totals,
            performance=performance,
            benchmark_name=identity.get("benchmark_name"),
            currency=fund_unit,
            periods=sorted(portfolios, reverse=True),
            portfolio=portfolio,
            holders=_holders(holders, market),
            notices=sorted(notices.values(), key=lambda n: (n["public"], n["title"]), reverse=True),
            **({"nav_history": _nav_history(nav_page, daily, nav_sources, fund, rows, event_rows, ranges)}
               if nav_page is not None else {}),
        )
    )


def read_view(service, sid: str, *, manager_coverage=False, **selection) -> dict:
    """普通读不创建任务或表，目录和日度、披露事实从同一个本地读事务取得。"""
    from .download import display_facts, read_facts
    from .history import checkpoints, window as history_window
    from .manager import BY_COMPANY
    from .nav_coverage import coverage

    cutoff = selection.get("as_of")
    coverage_result, calendar_missing = None, False
    with service.store.db.read() as c:
        batch, by_id = service.store.etf_catalog(c)
        fund = by_id.get(sid)
        if fund is None:
            saved = service.store.identity(c, sid)
            if saved.get("kind") != "etf":
                raise StockError("etf_not_found", "所选标的不是本地目录中的 ETF", 404)
            fund = saved
        # 最新页可从原索引复核旧回执。回看过去时沿用当时已保存的核验结论。
        latest = not cutoff or cutoff == datetime.now(SHANGHAI).date().isoformat()
        facts = read_facts(service.store, c, sid, review_saved_indexes=latest)
        if manager_coverage and not cutoff:
            job = service.store.read(c, "etf-job:" + sid) or {}
            try:
                start, end = history_window(service.etf_downloads.clock(), fund.get("established"), job.get("start"))
            except FlowError:
                calendar_missing = True
            else:
                if job.get("history_version") == 2 and job.get("start"):
                    start = job["start"]
                established = [r["data"]["established"] for r in facts
                               if r["kind"] == "profile" and r["data"].get("established")]
                start = max([start, fund.get("established") or start, *established])
                items = coverage(fund, checkpoints(c, sid), facts, start, end)
                company = fund.get("manager")
                source = BY_COMPANY.get(company)
                coverage_result = dict(company=company, source=source.key if source else None,
                                       start=start, end=end, fields=[item.as_dict() for item in items])
    projected = list(display_facts(facts, sid, cutoff))
    result = project(fund, batch.get("as_of"), projected, service.etf_downloads.status(sid), **selection)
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
