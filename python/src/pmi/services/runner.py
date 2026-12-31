"""一条本地任务队列。父单冻结标的和窗口，子项仍由 R2 逐请求提交。"""

import json
from collections import defaultdict, deque
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, replace
from datetime import date, datetime
from pathlib import Path
from sqlite3 import Connection
from threading import Event
from time import monotonic
from urllib.parse import urlsplit

from pmi.sources import Request, Result, disclosures, exchange, mairui, managers, run
from pmi.sources.core import HttpsSender, https_session, request_scope
from pmi.store import jobs, quota, read, write
from pmi.store.database import beijing

from . import catalog, planning
from .common import DAY, days
from .planning import Work

DONE = ("succeeded", "no_change")
Send = Callable[[Request, str | None], bytes] | HttpsSender
Wait = Callable[[Event, float], bool]


class Shutdown(Event):
    """停机时唤醒正在等待的任务，与单笔取消共用该笔的唤醒信号。"""

    def __init__(self):
        super().__init__()
        self.running: dict[int, Event] = {}

    def set(self):
        super().set()
        for wake in self.running.copy().values():
            wake.set()


def _key(request: Request):
    return request.source, request.target, request_scope(request.params)


def _szse(request: Request) -> bool:
    return urlsplit(request.url).hostname == "www.szse.cn"


class _SzsePace:
    """按本单同一主机的实际发送起点计时，已知待发超过 45 条后启用。"""

    def __init__(self):
        self.planned = set()
        self.sent = 0
        self.last_start = None

    @property
    def large(self):
        return len(self.planned) > 45

    def observe(self, requests, completed):
        # 只需记到第 46 条。新增分页和拆段也计入，不重复计算重排的同一请求。
        if self.large:
            return
        for request in requests:
            if _szse(request) and (key := _key(request)) not in completed:
                self.planned.add(key)
                if self.large:
                    break

    def delay(self) -> float:
        if not self.large or self.last_start is None:
            return 0
        interval = 1.2 + (8 if self.sent % 40 == 0 else 0)
        return max(0, self.last_start + interval - monotonic())

    def mark_sent(self):
        self.last_start = monotonic()
        self.sent += 1


@dataclass(frozen=True)
class Receipt:
    job_id: int
    status: str
    completed: int
    total: int
    estimated_requests: int
    sent_requests: int
    reason: str | None
    retryable: bool
    target: str
    created_at: str
    updated_at: str


def receipt(db: Connection, job_id: int) -> Receipt:
    row = db.execute("""SELECT job_id,status,completed,total,estimated_requests,
        coalesce((SELECT sum(sent_requests) FROM jobs WHERE parent_id=j.job_id),sent_requests),
        reason, status='incomplete' OR EXISTS(SELECT 1 FROM jobs WHERE parent_id=j.job_id AND retryable=1),
        target,created_at,updated_at FROM jobs j WHERE job_id=? AND kind='update'""", (job_id,)).fetchone()
    if row is None:
        raise ValueError("未找到更新记录")
    ticket = Receipt(*row[:7], bool(row[7]), *row[8:])
    if ticket.status in ("queued", "running"):
        done, count = db.execute("""SELECT count(*) FILTER (WHERE status IN ('succeeded','no_change')),count(*)
            FROM jobs child WHERE parent_id=? AND NOT EXISTS
            (SELECT 1 FROM jobs retry WHERE retry.retry_of=child.job_id)""", (job_id,)).fetchone()
        ticket = replace(ticket, completed=done, total=max(ticket.total, count), retryable=False)
    if ticket.reason == jobs.USER_CANCELLED:
        if ticket.status == "running":
            return replace(ticket, status="cancelling", reason="当前请求保存后停止")
        if ticket.status == "incomplete":
            return replace(ticket, status="cancelled")
    return ticket


def _leaves(db: Connection, parent: int):
    return db.execute("""SELECT * FROM jobs j WHERE parent_id=?
          AND NOT EXISTS (SELECT 1 FROM jobs next WHERE next.retry_of=j.job_id) ORDER BY job_id""",
                      (parent,)).fetchall()


def _finish(db: Connection, parent: int, now: datetime, paused: set[str]) -> Receipt:
    """取各分项最后一次结果。局部失败保留原原因和已成功项，不把未发布当成失败。"""
    rows = _leaves(db, parent)
    pending = [r for r in rows if r["status"] not in DONE]
    done = len(rows) - len(pending)
    reason = None
    if pending:
        first = next((r for r in pending if r["status"] == "failed"), pending[0])
        reason = first["reason"]
        status = "partial" if done or len({r["status"] for r in pending}) > 1 else first["status"]
    else:
        status = "succeeded" if any(r["status"] == "succeeded" for r in rows) else "no_change"
    total = len(rows)
    if paused:
        reason = f"{'、'.join(sorted(paused))} 连续 3 次断连或限流，已暂停该来源剩余请求，请稍后重试"
        total = max(total, receipt(db, parent).total)
    db.execute("""UPDATE jobs SET status=?,reason=?,completed=?,total=?,updated_at=?
                  WHERE job_id=?""", (status, reason, done, total, beijing(now).isoformat(), parent))
    return receipt(db, parent)


def _page(request: Request, page: int) -> Request:
    p = request.params
    a, b = date.fromisoformat(p["start"]), date.fromisoformat(p["end"])
    if request.source.endswith(".notices"):
        return disclosures.notices(request.target, a, b, etf=p["kind"] == "etf", page=page)
    return exchange.next_page(request, page)


class Runner:
    """执行一单。重启后重算原范围内的缺口，不自动重发。"""

    def __init__(self, root: Path, send: Send, certificates: Sequence[quota.Certificate],
                 clock: Callable[[], datetime], stopping: Shutdown, wait: Wait = Event.wait):
        self.root, self.send, self.certificates, self.clock = root, send, certificates, clock
        self.stopping = stopping
        self.wait = wait

    def enqueue(self, work: tuple[Work, ...], estimate: int, total: int) -> Receipt:
        """先保存服务端确定的范围，长任务可立即返回记录号。"""
        scope = json.dumps([asdict(w) for w in work], default=date.isoformat)
        target = work[0].target if len(work) == 1 else "batch"
        if work and work[0].kind in ("catalog", "reports"):
            target = work[0].kind if len(work) > 1 else target
        with write(self.root) as db:
            parent = jobs.enqueue(db, kind="update", target=target, scope=scope,
                                  estimated_requests=estimate, total=total)
            return receipt(db, parent)

    def retry(self, parent: int) -> Receipt:
        """支持从记录或分项定位原单，保留已完成分项，只续原范围的未完成项。"""
        with write(self.root) as db:
            row = db.execute("SELECT coalesce(parent_id,job_id) FROM jobs WHERE job_id=?", (parent,)).fetchone()
            if not row:
                raise ValueError("未找到更新记录")
            parent = row[0]
            ticket = receipt(db, parent)
            if not ticket.retryable:
                raise ValueError("这笔更新没有可重试的未完成项")
            jobs.requeue(db, parent)
            return receipt(db, parent)

    def cancel(self, parent: int) -> Receipt:
        """与领取和最终结算用同一写事务串行化，不等待队列或网络。"""
        with write(self.root) as db:
            ticket = receipt(db, parent)
            if ticket.status in ("cancelling", "cancelled"):
                return ticket
            pending = ticket.status == "running"
            jobs.cancel(db, parent, ticket.completed, ticket.total, pending=pending)
            if pending:
                self.stopping.running[parent].set()
            return receipt(db, parent)

    def process(self, parent: int, queued_at: str | None = None) -> Receipt | None:
        """仅执行用户刚提交的任务，重试和首次执行读取同一份范围。"""
        with write(self.root) as db:
            row = db.execute("SELECT scope,status,updated_at FROM jobs WHERE job_id=? AND kind='update'",
                             (parent,)).fetchone()
            if not row:
                if queued_at is not None:
                    return None  # 排队取消后已被用户删除，工作线程静默跳过。
                raise ValueError("不是业务更新记录")
            if row["status"] != "queued" or (queued_at is not None and row["updated_at"] != queued_at):
                return receipt(db, parent)  # 已取消，或该单已重新排到队尾。
            work = []
            for item in json.loads(row[0]):
                item["first"], item["last"] = date.fromisoformat(item["first"]), date.fromisoformat(item["last"])
                work.append(Work(**item))
            jobs.start(db, parent)
            wake = self.stopping.running[parent] = Event()
        try:
            with https_session():
                return self._process(parent, tuple(work), wake)
        except Exception as error:
            # 目录可能在排队期间变化。任务级错误也要能从记录中恢复。
            reason = str(error) if isinstance(error, ValueError) else f"本地更新中断（{type(error).__name__}）"
            if self.stopping.is_set():
                reason = "服务停止，任务未完成"
            with write(self.root) as db:
                progress = receipt(db, parent)
                if progress.status == "cancelling":
                    jobs.cancel(db, parent, progress.completed, progress.total)
                    return receipt(db, parent)
                db.execute("""UPDATE jobs SET status='incomplete',reason=?,completed=?,total=?,retryable=1,
                              updated_at=? WHERE job_id=?""",
                           (reason, progress.completed, progress.total, beijing(self.clock()).isoformat(), parent))
                return receipt(db, parent)
        finally:
            del self.stopping.running[parent]

    def _process(self, parent: int, work: tuple[Work, ...], wake: Event) -> Receipt:
        def check_stop():
            if self.stopping.is_set() or wake.is_set():
                raise InterruptedError

        with read(self.root) as db:
            prior = _leaves(db, parent)
        retries = {(r["kind"], r["target"], request_scope(r["scope"])): r["job_id"]
                   for r in prior if r["retryable"]}
        completed = {(r["kind"], r["target"], request_scope(r["scope"]))
                     for r in prior if r["status"] in DONE}
        # 按标的保留失败净值请求的日期范围，是否仍需发送由规划时的本地覆盖决定。
        retry_nav = defaultdict(set)
        for source, target, scope in retries:
            if source == mairui.NAV_SOURCE:
                p = json.loads(scope)
                retry_nav[target].update(days(date.fromisoformat(p["start"]), date.fromisoformat(p["end"])))

        pace = _SzsePace()
        streaks = defaultdict(int)
        paused = set()

        def plan(db, item):
            return planning.requests_for(db, item, retry_nav=retry_nav.get(item.target))

        # 批量任务的阈值按全单判断。真正执行各标的时仍要重查覆盖和归档分界。
        if len(work) > 1:
            with read(self.root) as db:
                for item in work:
                    check_stop()
                    pace.observe(plan(db, item), completed)
                    if pace.large:
                        break

        def fetch(request: Request) -> Result | None:
            check_stop()
            source = request.source
            key = _key(request)
            if source in paused or key in completed:
                return None
            sz = _szse(request)
            if sz and (delay := pace.delay()):
                self.wait(wake, delay)
                check_stop()
            result = run(self.root, request, self.send, certificates=self.certificates,
                         parent_id=parent, retry_of=retries.pop(key, None), clock=self.clock, check_stop=check_stop,
                         on_send=pace.mark_sent if sz else None)
            # 已发出的请求先独立落库，再停止后续分页、补缺或报告下载。
            check_stop()
            streaks[source] = streaks[source] + 1 if result.source_unavailable else 0
            if streaks[source] == 3:
                paused.add(source)
            if result.status in DONE:
                completed.add(key)
            if request.source != "sz.notices" and result.pages > 1 and request.params.get("page") == 1:
                if sz:
                    pace.observe((_page(request, n) for n in range(2, result.pages + 1)), completed)
                for page in range(2, result.pages + 1):
                    if source in paused:
                        break
                    fetch(_page(request, page))
            return result

        for item in work:
            check_stop()
            with read(self.root) as db:
                requests = deque(plan(db, item))
            pace.observe(requests, completed)
            processed = set()
            boundary = None
            while requests:
                request = requests.popleft()
                processed.add(request.source)
                result = fetch(request)
                if not result:
                    continue
                if request.source == "sz.notices":
                    # 公告按日期从早到晚执行。截断后改走子段，失败段留给人工重试。
                    requests = deque(r for r in requests if r.source != request.source)
                    first = date.fromisoformat(request.params["start"])
                    if result.status not in DONE:
                        first = date.fromisoformat(request.params["end"]) + DAY
                    if first <= item.last:
                        with read(self.root) as db:
                            requests.extend(planning.notice_requests(db, replace(item, first=max(first, item.first))))
                        pace.observe(requests, completed)
                if result.available_from and result.available_from > item.first:
                    # 首次整段回包给出覆盖起点，后续请求立即裁掉上市前空窗。
                    with read(self.root) as db:
                        start = catalog.coverage_start(db, item.target)
                        item = replace(item, first=max(item.first, start or item.first))
                        requests = deque(r for r in planning.requests_for(db, item) if r.source not in processed)
                    pace.observe(requests, completed)
                if result.archive_date and result.archive_date != boundary:
                    boundary = result.archive_date
                    requests = self._reroute(request, result, requests)
                    pace.observe(requests, completed)
            if item.kind == "etf" and item.nav:
                with read(self.root) as db:
                    name, missing, product = planning.manager_gaps(db, item)
                if product:
                    result = fetch(managers.harvest_product(item.target))
                    if "harvest.product" in paused or (result and result.status not in DONE):
                        missing = []
                for on in missing:
                    check_stop()
                    request = managers.gap(self.root, item.target, on, name)
                    if request:
                        fetch(request)
            if item.kind in ("stock", "reports"):
                with read(self.root) as db:
                    extra = planning.supplements(db, item)
                pace.observe(extra, completed)
                for request in extra:
                    fetch(request)

        with write(self.root) as db:
            check_stop()
            # 跨单补齐或部分入库后，原整段不再请求。新缺段有各自的请求记录。
            for (source, _, _), old in retries.items():
                if source in paused:
                    continue
                job_id = jobs.retry(db, old)
                jobs.start(db, job_id)
                jobs.finish(db, job_id, "no_change", reason="已重查本地，原请求无需整段重发")
            return _finish(db, parent, self.clock(), paused)

    def _reroute(self, current: Request, result: Result, pending: deque[Request]) -> deque[Request]:
        """分界随官网移动。只重排本次跨界的缺日和还没发出的首屏，保留原分页。"""
        boundary = result.archive_date
        queued = deque()
        for req in (current, *pending):
            if not req.archive_date or req.params["page"] != 1:
                if req is not current:
                    queued.append(req)
                continue
            first, last = (date.fromisoformat(req.params[k]) for k in ("start", "end"))
            archive = req.source == exchange.SZ_ARCHIVE
            if (archive and last <= boundary) or (not archive and first > boundary):
                if req is not current:
                    queued.append(req)
                continue
            dates = days(first, last)
            if req is current and result.count:
                with read(self.root) as db:
                    saved = planning.fund_days(db, req.target)["price"]
                dates = tuple(d for d in dates if (d <= boundary) != archive and d not in saved)
            queued.extend(exchange.sz_price_requests(req.target, dates, boundary))
        return queued
