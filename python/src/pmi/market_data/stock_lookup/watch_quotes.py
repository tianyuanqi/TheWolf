"""自选与搜索结果只读当前可见的少量标的，复用右侧详情的本地收盘口径。"""
from datetime import date, datetime, timedelta
from decimal import Decimal

from .. import run_log
from ..etf_query.download import load_fact_rows
from ..etf_query.fact_selection import display_facts
from ..etf_query.performance import number, percent
from ..etf_query.view import prepare_daily
from ..etf_flow.model import FlowError
from .sources import SHANGHAI, STOCK_ID, StockError
from .research_prices import price_history
from .structured_view import read_prices


def _stock(store, sid, tail):
    if tail and all(Decimal(row["volume"]) > 0 for row in tail):
        prices = price_history(dict(rows=tail, price_type="不复权"), None, "", "", latest_only=True)
    else:
        # 停牌、缺日、换码和首次分段未发布均复用详情的完整选择逻辑。
        with store.db.read() as c:
            ids = store.stock_ids(c, sid)
            _, job = store.stock_material(c, ids, "api-job:")
            prices, _, _ = read_prices(store, c, ids, job or {}, {"prices": ""}, latest_only=True)
    if prices["daily"]:
        latest = prices["daily"][-1]
        return dict(id=sid, date=latest["end"], close=latest["close"], change_pct=latest["change_pct"])


def _fund_close(store, sid, fund, catalog_day):
    """先交付已有的场内收盘。只有交易所明示参考价时才一并交付涨幅，其余走详情核验。"""
    today = datetime.now(SHANGHAI).date()
    cutoff = today.isoformat()
    with store.db.read(purpose="etf_detail") as c:
        kind = "kline" if sid.endswith(".SH") else "daily"
        last = c.execute("""SELECT max(as_of) FROM etf_query_fact
            WHERE fund=? AND kind=? AND public_day<=? AND as_of<=? AND instr(payload,'"close"')>0""",
            (sid, kind, cutoff, cutoff)).fetchone()[0]
        if last is None:
            return None
        # 同日更正及其完整前版一起取出，不把 SQL 排序当作来源核验。
        first = (date.fromisoformat(last) - timedelta(days=14)).isoformat()
        read = load_fact_rows(store, c, sid, cutoff, daily_from=first, legacy_rows=[], include_local_pcf=False,
                              restore_prices=True)
    facts = list(display_facts(read(), sid, cutoff))
    ctx = prepare_daily(fund, catalog_day, facts, today=today, cutoff=cutoff, estimates=True,
                        dated_metrics=True, payout_limits={})
    for on in reversed(ctx.sessions):
        row = ctx.daily.get(on, {})
        close = number(row.get("close"), positive=True)
        if close is not None:
            return _quote(sid, on, close, percent(close, number(row.get("price_reference"), positive=True)))


def _quote(sid, on, close, pct):
    return dict(id=sid, date=on, close=format(Decimal(str(close)), "f"),
                change_pct=None if pct is None else format(Decimal(str(pct)), "f"))


def _fund(service, sid):
    # 同详情页的最新场内价和经除权、公告区间核对的可比涨幅。复用同版本投影。
    view = service.read_etf(sid, manager_coverage=True, estimates=True, availability=True, dated_metrics=True,
                            report_sources=True, as_of=None, report=None, window=60, nav_page=1)
    latest = view["latest_rows"].get("quote")
    if latest and latest["close"] is not None:
        return _quote(sid, latest["date"], latest["close"], latest["price_change"])


def read_quotes(service, ids, *, quick=False):
    """单项未知或无可用收盘就略过。不同项各自标记日期，无需长时间占用同一个读事务。"""
    if not 1 <= len(ids) <= 20 or not all(STOCK_ID.fullmatch(sid) for sid in ids):
        raise StockError("stock_input_invalid", "标的范围无效", 422)
    store, items = service.store, []
    unique = dict.fromkeys(ids)
    with store.db.read() as c:
        catalog, funds = store.etf_catalog(c)
        has_facts = c.execute("SELECT 1 FROM sqlite_master WHERE name='etf_query_fact'").fetchone()
        # 一批至多二十只。一次短读取末两条和基金登记情况，完整回退与基金核验不占用这次读锁。
        tails = {sid: store.published_price_tail(c, store.stock_ids(c, sid)[0]) for sid in unique if sid not in funds}
        known = {sid for sid in unique if sid in funds and has_facts
                 and c.execute("SELECT 1 FROM etf_query_fact WHERE fund=? LIMIT 1", (sid,)).fetchone()}
    for sid in unique:
        try:
            if sid in funds:
                if sid not in known:
                    continue
                quote = _fund_close(store, sid, funds[sid], catalog.get("as_of")) if quick else _fund(service, sid)
            else:
                quote = _stock(store, sid, tails[sid])
            if quote:
                items.append(quote)
        except (StockError, FlowError, ArithmeticError, ValueError, KeyError, TypeError) as exc:
            run_log.event("quote.failed", asset=sid, error=exc)
    return {"items": items}
