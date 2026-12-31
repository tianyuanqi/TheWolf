"""方案 1 本地业务入口。显式启动一次，只在用户提交更新、加载报告或重试时调用发送端。"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from sqlite3 import Connection
from threading import Event, Lock

from pmi.store import initialize, jobs, quota, read, write
from pmi.store.database import BEIJING, beijing

from . import catalog, console, etf, events, finance, flows, overview, pools, stock
from .common import closed_day, history_start, years
from .planning import Work, requests_for
from .runner import Receipt, Runner, Send, Shutdown, Wait, receipt


@dataclass(frozen=True)
class Preview:
    targets: tuple[str, ...]
    estimated_requests: int
    balances: tuple[console.Balance, ...]
    work: tuple[Work, ...]
    total: int

    @property
    def count(self) -> int:
        return len(self.targets)


class Services:
    """单机单队列。路径、发送端与证书元数据由本地调用方提供，不读取私有配置。"""

    def __init__(self, root: Path, send: Send, certificates: Sequence[quota.Certificate] = (), *,
                 accounts: Mapping[str, str] | None = None, clock: Callable[[], datetime] | None = None,
                 wait: Wait = Event.wait):
        self.root = root
        self.clock = clock or (lambda: datetime.now(BEIJING))
        self.certificates = tuple(certificates)
        self.accounts = accounts or {}
        self.db_id = initialize(root)
        with write(root) as db:
            self.recovered = jobs.recover_interrupted(db)
        self.recovered += self.cancel_queued()
        self._queue = Lock()
        self.stopping = Shutdown()
        self._runner = Runner(root, send, self.certificates, self.clock, self.stopping, wait)

    def cancel_queued(self) -> int:
        """正常退出或中断恢复时，保留未执行任务的原范围供人工续办。"""
        with write(self.root) as db:
            return db.execute("""UPDATE jobs SET status='incomplete',retryable=1,reason='服务停止，尚未执行'
                WHERE kind='update' AND status='queued'""").rowcount

    def window(self, db: Connection) -> tuple[date, date]:
        last = closed_day(self.clock())
        return history_start(last, years(db)), last

    def history_years(self) -> int:
        with read(self.root) as db:
            return years(db)

    def set_years(self, value: int) -> None:
        """四页共用周年窗口，改设置不触发下载。"""
        history_start(closed_day(self.clock()), value)
        with write(self.root) as db:
            db.execute("UPDATE user_prefs SET value_json=? WHERE name='history_years'", (str(value),))

    def search(self, query: str = "", kind: str | None = None) -> list[catalog.Security]:
        with read(self.root) as db:
            return catalog.search(db, query, kind)

    def favorite(self, sid: str, enabled: bool = True) -> None:
        with write(self.root) as db:
            catalog.remember(db, sid, "favorites", enabled)

    def visit(self, sid: str) -> None:
        with write(self.root) as db:
            catalog.remember(db, sid, "recent")

    def watchlist(self, name: str = "favorites") -> list[catalog.Security]:
        with read(self.root) as db:
            return catalog.watchlist(db, name)

    def balances(self) -> tuple[console.Balance, ...]:
        with read(self.root) as db:
            return console.balances(db, self.certificates, self.accounts, self.clock())

    def calibrate(self, alias: str, used: int) -> None:
        """可选校准，只记账外偏移，不覆盖本机实发次数。"""
        cert = next((item for item in self.certificates if item.alias == alias), None)
        if cert is None or type(used) is not int:
            raise ValueError("请指定有效证书别名和整数用量")
        with write(self.root) as db:
            quota.calibrate(db, cert, used, at=self.clock())

    def _preview(self, db: Connection, work: tuple[Work, ...]) -> Preview:
        estimated = total = 0
        for item in work:
            requests = requests_for(db, item)
            estimated += sum(req.paid for req in requests)
            total += len(requests)
        return Preview(tuple(w.target for w in work), estimated,
                       console.balances(db, self.certificates, self.accounts, self.clock()), work, total)

    def preview(self, sid: str, *, finance: bool = False, business: bool = False,
                peers: bool = False, daily: bool = False) -> Preview:
        """单标的手动预览。只有股票可选财务、经营和行业资料。"""
        with read(self.root) as db:
            item = catalog.find(db, sid) if pools.in_any_pool(db, sid) else catalog.lookup(db, sid)
            kind = item.kind if item else "etf"
            first, last = self.window(db)
            start = catalog.available_from(db, item) if item else catalog.coverage_start(db, sid)
            first = max(first, start or first)
            if kind == "etf" and (finance or business or peers):
                raise ValueError("财务、经营和行业对比仅适用于个股")
            work = Work(kind, sid, first, last, finance, business, peers, daily=daily)
            return self._preview(db, (work,))

    def preview_batch(self, *, history: bool = False, finance: bool = False, nav: bool = True) -> Preview:
        """批量默认接续已缓存标的行情、ETF 份额和净值，历史补缺另选。"""
        with read(self.root) as db:
            first, last = self.window(db)
            saved = console.inventory(db, self.root, last)
            work = tuple(Work(item.kind, item.sid, first, last, finance=finance and item.kind == "stock",
                              batch=True, daily=not history, nav=nav and item.kind == "etf")
                         for item in saved.items if item.coverage and item.can_update)
            return self._preview(db, work)

    def preview_overview(self) -> Preview:
        """先补指数和三市，再逐只补首页观察池的日值，不进入公告和报告流程。"""
        with read(self.root) as db:
            first, last = self.window(db)
            funds = tuple(Work("etf", sid, first, last) for sid in overview.home_members(db))
            return self._preview(db, (Work("overview", "overview", first, last), *funds))

    def preview_flows(self, pool_id: int | None = None) -> Preview:
        """只规划当前观察池成员的日值，机构报告另取。"""
        with read(self.root) as db:
            first, last = self.window(db)
            return self._preview(db, tuple(Work("etf", sid, first, last) for sid in pools.targets(db, pool_id)))

    def enqueue(self, preview: Preview) -> Receipt:
        return self._runner.enqueue(preview.work, preview.estimated_requests, preview.total)

    def enqueue_retry(self, job_id: int) -> Receipt:
        return self._runner.retry(job_id)

    def cancel(self, job_id: int) -> Receipt:
        return self._runner.cancel(job_id)

    def run_queued(self, job_id: int, queued_at: str | None = None) -> Receipt | None:
        with self._queue:
            return self._runner.process(job_id, queued_at)

    def execute(self, preview: Preview) -> Receipt:
        """在原窗口内重查缺口，复用已入库结果，未发送不扣额。"""
        return self.run_queued(self.enqueue(preview).job_id)

    def update_catalog(self, kind: str | None = None) -> Receipt:
        """手动取全目录。两类目录各自提交，任一失败不影响另一类。"""
        return self.execute(self.preview_catalog(kind))

    def preview_catalog(self, kind: str | None = None) -> Preview:
        with read(self.root) as db:
            first, last = self.window(db)
            kinds = (kind,) if kind is not None else ("stock", "etf")
            return self._preview(db, tuple(Work("catalog", k, first, last) for k in kinds))

    def update(self, sid: str, *, finance: bool = False, business: bool = False, peers: bool = False) -> Receipt:
        """一键下载或续补。ETF 默认操作没有公告或 PDF 分项。"""
        return self.execute(self.preview(sid, finance=finance, business=business, peers=peers))

    def update_overview(self) -> Receipt:
        return self.execute(self.preview_overview())

    def load_reports(self, sid: str | None = None, pool_id: int | None = None) -> Receipt:
        """单独请求指定 ETF 或当前池的公告和报告。"""
        return self.execute(self.preview_reports(sid, pool_id))

    def preview_reports(self, sid: str | None = None, pool_id: int | None = None) -> Preview:
        with read(self.root) as db:
            targets = (sid,) if sid is not None else pools.targets(db, pool_id)
            last = beijing(self.clock()).date()
            first = history_start(last, years(db))
            return self._preview(db, tuple(Work("reports", t, first, last) for t in targets))

    def retry(self, job_id: int) -> Receipt:
        return self.run_queued(self.enqueue_retry(job_id).job_id)

    def inventory(self, *, query: str = "", kind: str | None = None, pending_only: bool = False) -> console.Inventory:
        with read(self.root) as db:
            return console.inventory(db, self.root, closed_day(self.clock()), query=query,
                                     kind=kind, pending_only=pending_only)

    def records(self, *, query: str = "", status: str | None = None) -> list[console.UpdateRecord]:
        with read(self.root) as db:
            return console.records(db, query=query, status=status)

    def delete_records(self, job_ids: Sequence[int]) -> console.DeleteResult:
        with write(self.root) as db:
            return console.delete_records(db, job_ids)

    def record(self, job_id: int) -> Receipt:
        with read(self.root) as db:
            return receipt(db, job_id)

    def details(self, job_id: int) -> list[dict]:
        with read(self.root) as db:
            return console.details(db, job_id)

    def market(self, period: str = "day", *, pct_mode: overview.PercentileMode = "1y",
               pct_anchor_sid: str | None = None, pct_start: date | None = None, pct_end: date | None = None) -> dict:
        """总览横卡、主图、分位与观察池共用一份快照。"""
        with read(self.root) as db:
            return overview.market(db, *self.window(db), period, pct_mode, pct_anchor_sid, pct_start, pct_end)

    def save_overview_anchors(self, *, sync: bool, sid: str | None = None,
                              slot: overview.Slot | None = None, date: date | None = None) -> overview.Anchors:
        """在同一事务写入偏好并按实际收盘日返回四指数的锚点读数。"""
        with write(self.root) as db:
            overview.save_anchors(db, sync=sync, sid=sid, slot=slot, date=date)
            return overview.anchors(db, overview.index_dates(db, *self.window(db)))

    def save_stock_anchors(self, sid: str, *, slot: overview.Slot, date: date | None = None) -> stock.StockAnchors:
        """单只个股独立写入锚点，并按最新有效成交日返回涨跌幅。"""
        with write(self.root) as db:
            a, b = self.window(db)
            stock.save_anchors(db, sid, slot, date)
            item = catalog.lookup(db, sid)
            start = catalog.available_from(db, item)
            a = max(a, start or a)
            return stock.anchors(db, sid, stock.latest_traded_date(db, sid, a, b))

    def stock_detail(self, sid: str, *, period: str = "day", focus: date | None = None,
                     quarter: bool = False, annual: bool = False) -> dict:
        """图上选日只影响停牌标记，财报按报告期翻看。单次共享查询避免 10 年窗口重复扫表。"""
        with read(self.root) as db:
            a, b = self.window(db)
            item = catalog.lookup(db, sid)
            if item.kind != "stock":
                raise ValueError("请选择股票")
            start = catalog.available_from(db, item)
            a = max(a, start or a)
            code, market = sid[:6], sid[-2:]
            # 只有停牌记录或只拿到股本时也已有缓存，按钮不能随图上选日改变。
            cached = db.execute("""SELECT EXISTS(SELECT 1 FROM stock_daily_price WHERE market=? AND code=?)
                OR EXISTS(SELECT 1 FROM stock_capital WHERE market=? AND code=?)""",
                                (market, code) * 2).fetchone()[0]
            prior = overview.days(overview.FIRST, a - overview.DAY)
            begin = max(prior[-250] if len(prior) >= 250 else overview.FIRST, start or overview.FIRST)
            if len(prior) > 250:
                key = overview._period_key(period)
                begin = max(next((d for d in prior[-250:] if key(d) != key(prior[-251])), a), start or overview.FIRST)
            # 一次性按全范围读取日线、股本与财务事实，供所有子模块共享，消除 5 次重复全表扫描
            price_start = max(overview._begin(begin, period), start or overview.FIRST, overview.FIRST)
            prices = stock.latest(db.execute("""SELECT * FROM stock_daily_price WHERE market=? AND code=?
                                  AND source='mairui.hsstock.history' AND as_of_date BETWEEN ? AND ?""",
                                  (market, code, price_start.isoformat(), b.isoformat())), "as_of_date")
            by_day = stock.defaultdict(list)
            for row in db.execute("""SELECT * FROM stock_capital WHERE market=? AND code=?
                                   AND source='mairui.hsstock.financial.capital'""", (market, code)):
                by_day[date.fromisoformat(row["as_of_date"])].append(row)
            finance_rows = db.execute("SELECT * FROM stock_finance_fact WHERE market=? AND code=?", (market, code)).fetchall()
            bonuses = stock._bonus_days(finance_rows)

            chart = overview.chart(db, sid, begin, b, period=period, stock=True, focus=focus, listed=start, show_from=a, prices=prices)
            vals = stock.valuations(db, sid, a, b, prices=prices, by_day=by_day, finance_rows=finance_rows, bonuses=bonuses)
            plans = finance.dividend_plans(db, sid, rows=finance_rows)
            div_sum = finance.dividend_summary(db, sid, a, b, plans=plans, prices=prices)
            supps = stock.supplements(db, sid)
            return {"cached": bool(cached),
                    "security": item,
                    "chart": chart,
                    "valuations": vals,
                    "metrics": stock.metrics(db, sid, a, b, vals, plans, listed=start,
                                             prices=prices, price_floor=price_start, by_day=by_day, bonuses=bonuses),
                    "anchors": stock.anchors(db, sid, vals[-1].date if vals else None),
                    "turnover_bars": stock.turnover_series(db, sid, begin, b, period=period, listed=start, show_from=a,
                                                           prices=prices, by_day=by_day, bonuses=bonuses),
                    "dividends": finance.dividends(db, sid, rows=finance_rows),
                    "dividend_summary": div_sum,
                    "trends": finance.trends(db, sid, quarter=quarter, annual=annual, industry=supps["industry"] or "", rows=finance_rows),
                    "supplements": supps}

    def etf_detail(self, sid: str) -> dict:
        with read(self.root) as db:
            a, b = self.window(db)
            item = catalog.find(db, sid) if pools.in_any_pool(db, sid) else catalog.lookup(db, sid)
            if item and item.kind != "etf":
                raise ValueError("请选择 ETF")
            rows = etf.series(db, sid, a, b)
            materials = etf.materials(db, sid)
            pool_refs = [etf.EtfPoolRef(p.pool_id, p.name, p.is_home) for p in pools.pools_for_security(db, sid)]
            pos_codes = [r["item"].split("/")[-1] for batch in materials["portfolio"].values()
                         for r in batch if r["kind"] == "positions"]
            holding_sids = catalog.sids_by_code(db, pos_codes, kind="stock")
            flow_end = next((i for i in range(len(rows) - 1, -1, -1) if rows[i].flow_yuan is not None), None)
            totals_rows = rows[:flow_end + 1] if flow_end is not None else rows
            return {"rows": rows, "totals": etf.totals(totals_rows), "performance": etf.performance(rows),
                    "perf_ranges": etf.performance_ranges(rows),
                    "institution": etf.institution(materials["holders"]),
                    "summary": etf.summary(db, sid, rows, materials, pool_refs, holding_sids),
                    **materials}

    def flows(self, pool_id: int | None = None) -> dict:
        with read(self.root) as db:
            return flows.workbench(db, *self.window(db), pool_id)

    def create_pool(self, name: str, members: list[str] | None = None) -> pools.FlowPool:
        with write(self.root) as db:
            return pools.create(db, beijing(self.clock()).isoformat(), name, members or [])

    def update_pool(self, pool_id: int, *, name: str | None = None,
                    members: list[str] | None = None) -> pools.FlowPool:
        with write(self.root) as db:
            return pools.update(db, beijing(self.clock()).isoformat(), pool_id, name=name, members=members)

    def set_home_pool(self, pool_id: int) -> list[pools.FlowPool]:
        with write(self.root) as db:
            return pools.set_home(db, beijing(self.clock()).isoformat(), pool_id)

    def delete_pool(self, pool_id: int) -> list[pools.FlowPool]:
        with write(self.root) as db:
            return pools.delete(db, beijing(self.clock()).isoformat(), pool_id)

    def market_events(self, year: int | None = None, tag: events.Tag | None = None,
                      starred_only: bool = False) -> events.EventList:
        with read(self.root) as db:
            return events.query(db, year, tag, starred_only)

    def save_event(self, event_id: int | None = None, **changes) -> events.MarketEvent:
        with write(self.root) as db:
            return events.save(db, beijing(self.clock()).isoformat(), event_id, **changes)

    def delete_event(self, event_id: int) -> events.MarketEvent:
        with write(self.root) as db:
            return events.delete(db, event_id)
