"""一条本地任务队列。父单冻结标的和窗口，子项仍由 R2 逐请求提交。"""

import json
from collections import deque
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, replace
from datetime import date, datetime
from pathlib import Path
from sqlite3 import Connection

from pmi.sources import Request, Result, disclosures, exchange, mairui, managers, run
from pmi.sources.core import request_scope
from pmi.store import jobs, quota, read, write
from pmi.store.database import beijing

from . import catalog, planning
from .common import days
from .planning import Work

DONE = ("succeeded", "no_change")
Send = Callable[[Request, str | None], bytes]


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


def receipt(db: Connection, job_id: int) -> Receipt:
    row = db.execute("""SELECT job_id,status,completed,total,estimated_requests,
        coalesce((SELECT sum(sent_requests) FROM jobs WHERE parent_id=j.job_id),sent_requests),
        reason, status='incomplete' OR EXISTS(SELECT 1 FROM jobs WHERE parent_id=j.job_id AND retryable=1)
        FROM jobs j WHERE job_id=?""", (job_id,)).fetchone()
    if row is None:
        raise ValueError("未找到更新记录")
    return Receipt(*row[:-1], bool(row[-1]))


def _leaves(db: Connection, parent: int):
    return db.execute("""SELECT * FROM jobs j WHERE parent_id=?
          AND NOT EXISTS (SELECT 1 FROM jobs next WHERE next.retry_of=j.job_id) ORDER BY job_id""",
                      (parent,)).fetchall()


def _finish(db: Connection, parent: int, now: datetime) -> Receipt:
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
    db.execute("""UPDATE jobs SET status=?,reason=?,completed=?,total=?,updated_at=?
                  WHERE job_id=?""", (status, reason, done, len(rows), beijing(now).isoformat(), parent))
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
                 clock: Callable[[], datetime]):
        self.root, self.send, self.certificates, self.clock = root, send, certificates, clock

    def execute(self, work: tuple[Work, ...], estimate: int, total: int) -> Receipt:
        scope = json.dumps([asdict(w) for w in work], default=date.isoformat)
        target = work[0].target if len(work) == 1 else "batch"
        with write(self.root) as db:
            parent = jobs.enqueue(db, kind="update", target=target, scope=scope,
                                  estimated_requests=estimate, total=total)
            jobs.start(db, parent)
        return self._process(parent, work)

    def retry(self, parent: int) -> Receipt:
        """支持从记录或分项定位原单，保留已完成分项，只续原范围的未完成项。"""
        with write(self.root) as db:
            row = db.execute("SELECT coalesce(parent_id,job_id) FROM jobs WHERE job_id=?", (parent,)).fetchone()
            if not row:
                raise ValueError("未找到更新记录")
            parent = row[0]
            ticket = receipt(db, parent)
            if ticket.status == "running" or not ticket.retryable:
                raise ValueError("这笔更新没有可重试的未完成项")
            row = db.execute("SELECT scope FROM jobs WHERE job_id=? AND kind='update'", (parent,)).fetchone()
            if not row:
                raise ValueError("不是业务更新记录")
            work = []
            for item in json.loads(row[0]):
                item["first"], item["last"] = date.fromisoformat(item["first"]), date.fromisoformat(item["last"])
                work.append(Work(**item))
            db.execute("UPDATE jobs SET status='running',reason=NULL WHERE job_id=?", (parent,))
        return self._process(parent, tuple(work))

    def _process(self, parent: int, work: tuple[Work, ...]) -> Receipt:
        with read(self.root) as db:
            prior = _leaves(db, parent)
        retries = {(r["kind"], r["target"], request_scope(r["scope"])): r["job_id"]
                   for r in prior if r["retryable"]}
        completed = {(r["kind"], r["target"], request_scope(r["scope"]))
                     for r in prior if r["status"] in DONE}

        def fetch(request: Request) -> Result | None:
            key = (request.source, request.target, request_scope(request.params))
            if key in completed:
                return None
            result = run(self.root, request, self.send, certificates=self.certificates,
                         parent_id=parent, retry_of=retries.pop(key, None), clock=self.clock)
            if result.status in DONE:
                completed.add(key)
            if result.pages > 1 and request.params.get("page") == 1:
                for page in range(2, result.pages + 1):
                    fetch(_page(request, page))
            return result

        for item in work:
            retry_nav = set()
            for source, target, scope in retries:
                if source == mairui.NAV_SOURCE and target == item.target:
                    p = json.loads(scope)
                    retry_nav.update(days(date.fromisoformat(p["start"]), date.fromisoformat(p["end"])))
            with read(self.root) as db:
                requests = deque(planning.requests_for(db, item, retry_nav=retry_nav))
            processed = set()
            boundary = None
            while requests:
                request = requests.popleft()
                processed.add(request.source)
                result = fetch(request)
                if not result:
                    continue
                if result.available_from and result.available_from > item.first:
                    # 首次整段回包给出覆盖起点，后续请求立即裁掉上市前空窗。
                    with read(self.root) as db:
                        start = catalog.available_from(db, catalog.lookup(db, item.target))
                        item = replace(item, first=max(item.first, start))
                        requests = deque(r for r in planning.requests_for(db, item) if r.source not in processed)
                if result.archive_date and result.archive_date != boundary:
                    boundary = result.archive_date
                    requests = self._reroute(request, result, requests)
            if item.kind == "etf" and item.nav:
                with read(self.root) as db:
                    name, missing, product = planning.manager_gaps(db, item)
                if product:
                    result = fetch(managers.harvest_product(item.target))
                    if result and result.status not in DONE:
                        missing = []
                for on in missing:
                    request = managers.gap(self.root, item.target, on, name)
                    if request:
                        fetch(request)
            if item.kind in ("stock", "reports"):
                with read(self.root) as db:
                    extra = planning.supplements(db, item)
                for request in extra:
                    fetch(request)

        with write(self.root) as db:
            # 跨单补齐或部分入库后，原整段不再请求。新缺段有各自的请求记录。
            for old in retries.values():
                job_id = jobs.retry(db, old)
                jobs.start(db, job_id)
                jobs.finish(db, job_id, "no_change", reason="已重查本地，原请求无需整段重发")
            return _finish(db, parent, self.clock())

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
