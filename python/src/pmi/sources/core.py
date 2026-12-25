"""一个请求对应一个分项。只在发送前和落库时持有写事务。"""

import gzip
import json
import sqlite3
import zlib
from collections.abc import Callable, Iterable, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import date, datetime, timezone
from email.utils import format_datetime, parsedate_to_datetime
from functools import partial
from http.client import HTTPException, HTTPSConnection, IncompleteRead
from io import BytesIO
from pathlib import Path
from urllib.parse import quote, urljoin, urlsplit

from pmi.store import facts, jobs, quota, write
from pmi.store.database import BEIJING, beijing
from pmi.store.originals import save_original

from .fields import Incomplete, Invalid, ShortPage, check, day

MAX_RESPONSE_BYTES = 16 * 1024 * 1024
_connections = ContextVar[dict[tuple[str, int], HTTPSConnection] | None]("https_connections", default=None)


@contextmanager
def https_session():
    """一笔任务只在自己的执行上下文中复用连接，独立调用 https 仍然用完即关。"""
    connections = {}
    token = _connections.set(connections)
    try:
        yield
    finally:
        _connections.reset(token)
        for conn in connections.values():
            conn.close()


class SourceUnavailable(Invalid):
    """服务端限流、暂不可用或连接中断，供任务按来源统计连续次数。"""


@dataclass(frozen=True)
class Point:
    key: facts.FactKey
    value: facts.Fact
    published: date | datetime | None = None


@dataclass(frozen=True)
class Listing:
    market: str
    code: str
    name: str
    pinyin: str | None = None
    listed_on: date | None = None


@dataclass(frozen=True)
class Request:
    source: str
    target: str
    url: str  # 仅公开地址，麦蕊鉴权段在发送时加入
    params: dict
    parse: Callable[[bytes, datetime], Iterable[Point | Listing]]
    body: bytes | None = None
    content_type: str = "application/x-www-form-urlencoded"
    referer: str | None = None
    last_session: date | None = None
    pagination: Callable[[bytes], tuple[int, int | None]] | None = None  # 页数、公告总条数
    empty_is_complete: bool = False
    expected_dates: tuple[date, ...] = ()
    archive_date: Callable[[bytes], date | None] | None = None
    infer_start: bool = False

    @property
    def paid(self):
        return self.source.startswith("mairui.")


@dataclass(frozen=True)
class Result:
    job_id: int
    status: str
    count: int = 0
    reason: str | None = None
    pages: int = 1
    archive_date: date | None = None
    available_from: date | None = None
    source_unavailable: bool = False


def request_scope(params: dict | str) -> str:
    """重试只比较请求条件。页码是请求条件，页数和覆盖边界来自回包。"""
    data = json.loads(params) if isinstance(params, str) else params
    return json.dumps({k: v for k, v in data.items()
                       if k not in ("pages", "archive_date", "available_from", "notice_total", "split_total")},
                      sort_keys=True, ensure_ascii=False)


def _available_from(request: Request, rows: list, at: datetime) -> date | None:
    """目录缺上市日时，只从首次完整请求取覆盖下限，绝不把分段或日常增量当成上市日。"""
    if not request.infer_start or not rows:
        return None
    if request.source == "mairui.jj.jjgk":
        pub = next((row.value.text_value for row in rows if row.key.item == "pub"), None)
        try:
            start = day(pub, optional=True)
        except Invalid:
            return None
        return start if start and start <= at.date() else None
    if request.source == "mairui.hsstock.financial.capital":
        return min(row.key.as_of_date for row in rows)
    first = min(row.key.as_of_date for row in rows)
    return first if request.expected_dates and first > request.expected_dates[0] else None


def _retry_after(value: str | None) -> str:
    """仅展示合法秒数或 HTTP 日期，避免将任意响应头写入任务原因。"""
    if not value:
        return ""
    value = value.strip()
    if value.isascii() and value.isdigit() and len(value) <= 10:
        return f"（Retry-After: {value} 秒）"
    try:
        stamp = parsedate_to_datetime(value)
        if stamp.tzinfo is not None:
            return f"（Retry-After: {format_datetime(stamp.astimezone(timezone.utc), usegmt=True)}）"
    except (TypeError, ValueError, OverflowError):
        pass
    return ""


def _redirect_hint(request: Request, location: str | None) -> str:
    """只显示公开来源的已知主机和路径，不回显鉴权地址、查询串或未知路径段。"""
    if request.paid or not isinstance(location, str) or not location:
        return ""
    try:
        origin = urlsplit(request.url)
        target = urlsplit(urljoin(request.url, location))
        if target.scheme not in ("https", "http") or not target.hostname:
            return ""
        if target.hostname != origin.hostname:
            return "（跳转至其他主机）"
        path = target.path
        if path not in ("/", "/login", "/index.html", "/error", "/captcha") and not (
                request.source.endswith(".turnover") and path == origin.path):
            path = "/…"
        return f"（跳转至 {target.hostname}{path}）"
    except ValueError:
        return ""


def _response_body(response, request: Request) -> bytes:
    """对有无长度声明的响应都限制读取量，截断数据不得进入原件池。"""
    if response.status != 200:
        if response.status in (429, 503):
            hint = _retry_after(response.getheader("Retry-After"))
            raise SourceUnavailable(f"来源返回 HTTP {response.status}{hint}")
        hint = _redirect_hint(request, response.getheader("Location")) if response.status == 302 else ""
        raise Invalid(f"来源返回 HTTP {response.status}{hint}")
    length = response.getheader("Content-Length")
    if length is not None:
        length = length.strip()
        check(length.isascii() and length.isdigit() and len(length) <= 20, "来源 Content-Length 无效")
        length = int(length)
        check(length <= MAX_RESPONSE_BYTES, "响应声明长度超过 16 MiB 上限")
    try:
        raw = response.read(MAX_RESPONSE_BYTES + 1)
    except IncompleteRead:
        raise SourceUnavailable("来源响应截断，未收到完整正文") from None
    check(len(raw) <= MAX_RESPONSE_BYTES, "响应正文超过 16 MiB 上限")
    if length is not None and len(raw) != length:
        raise SourceUnavailable("来源响应截断或正文与 Content-Length 不符")
    if (response.getheader("Content-Encoding") or "").strip().lower() == "gzip":
        # Content-Length 对应压缩后的传输字节。解压时最多多读一个字节判断是否超限。
        try:
            with gzip.GzipFile(fileobj=BytesIO(raw), mode="rb") as stream:
                raw = stream.read(MAX_RESPONSE_BYTES + 1)
        except (gzip.BadGzipFile, EOFError, zlib.error):
            raise Invalid("来源 gzip 响应损坏或截断") from None
        check(len(raw) <= MAX_RESPONSE_BYTES, "gzip 解压后正文超过 16 MiB 上限")
    return raw


@dataclass(frozen=True)
class HttpsSender:
    """只保留读取函数。临发送时在记账事务内检查对应文件，读不到就不扣额。"""

    credential: Callable[[str], str]
    configuration_error: str | None = None

    def bind(self, request: Request, alias: str):
        url = urlsplit(request.url)
        check(url.scheme == "https" and url.netloc == "api.mairuiapi.com", "麦蕊地址无效")
        key = self.credential(alias)
        check(key, "未取得可用证书")
        return partial(https, credential=lambda _: key)


def https(request: Request, alias: str | None, *, credential: Callable[[str], str] | None = None) -> bytes:
    """一次直连，不跟随重定向，不重试。凭据仅由调用方按别名在内存中提供。"""
    url = urlsplit(request.url)
    check(url.scheme == "https" and url.hostname, "请求须为 HTTPS")
    path = url.path
    key = None
    if request.paid:
        check(url.netloc == "api.mairuiapi.com" and alias and credential, "麦蕊鉴权配置不可用")
        key = credential(alias)
        check(key, "未取得可用证书")
        path += "/" + quote(key, safe="")
    if url.query:
        path += "?" + url.query
    headers = {"User-Agent": "Mozilla/5.0", "Accept-Encoding": "identity"}
    if request.source == "bj.turnover":
        headers.update({"Accept": "application/json", "User-Agent": "TheWolf/0.1"})
    if request.referer:
        headers["Referer"] = request.referer
    if request.body is not None:
        headers["Content-Type"] = request.content_type
    connections = _connections.get()
    endpoint = url.hostname, url.port or 443
    conn = connections.pop(endpoint, None) if connections is not None else None
    if conn is None:
        conn = HTTPSConnection(*endpoint, timeout=30)
    try:
        conn.request("POST" if request.body is not None else "GET", path, request.body, headers)
        response = conn.getresponse()
        raw = _response_body(response, request)
        if key:
            folded = raw.lower()
            check(key.lower().encode() not in folded and quote(key, safe="").lower().encode() not in folded,
                  "响应回显凭据，已丢弃")
        # 只归还已读完且允许复用的连接。陈旧连接断开时本次失败，不重发。
        if connections is not None and not response.will_close:
            connections[endpoint] = conn
        return raw
    finally:
        if connections is None or endpoint not in connections:
            conn.close()


def _save(db, request, rows, raw, at, job_id):
    params = dict(request.params)
    if request.target.endswith((".SH", ".SZ")):
        params.update(code=request.target[:6], market=request.target[-2:])
    elif request.target in ("SH", "SZ", "BJ"):
        params["market"] = request.target
    ref = save_original(db, source=request.source, body=raw, params=params, fetched_at=at)
    before = db.total_changes
    for row in rows:
        if isinstance(row, Listing):
            table = "stock_catalog" if request.source == "mairui.hslt.list" else "etf_catalog"
            db.execute(f"""INSERT INTO {table}
                (market, code, name, pinyin, listed_on, source, batch_id, updated_at, original_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(market, code) DO UPDATE SET
                name=excluded.name, pinyin=coalesce(excluded.pinyin, pinyin),
                listed_on=coalesce(excluded.listed_on, listed_on),
                source=excluded.source, batch_id=excluded.batch_id,
                updated_at=excluded.updated_at, original_id=excluded.original_id""",
                       (row.market, row.code, row.name, row.pinyin,
                        row.listed_on.isoformat() if row.listed_on else None, ref.source, str(job_id), at.isoformat(),
                        ref.original_id))
        else:
            facts.append(db, row.key, row.value, original=ref, published_at=row.published)
            if request.source == "mairui.jj.jjgk" and row.key.item in ("glr", "gzbd"):
                column = "manager" if row.key.item == "glr" else "tracking_index"
                db.execute(f"UPDATE etf_catalog SET {column}=? WHERE market=? AND code=?",
                           (row.value.text_value, row.key.market, row.key.code))
    return db.total_changes > before


def run(root: Path, request: Request, send: Callable[[Request, str | None], bytes] | HttpsSender, *,
        certificates: Sequence[quota.Certificate] = (), retry_of: int | None = None,
        parent_id: int | None = None, clock: Callable[[], datetime] | None = None,
        check_stop: Callable[[], None] | None = None, on_send: Callable[[], None] | None = None) -> Result:
    """执行一个已确定要取的分项。调用方可传合成回包或绑定凭据的 https。"""
    scope = request_scope(request.params)
    alias = None
    with write(root) as db:
        # 取消和领取分项共用写锁。等待写锁期间若已取消，不建新分项、不预扣。
        if check_stop:
            check_stop()
        if retry_of is None:
            job_id = jobs.enqueue(db, kind=request.source, target=request.target, scope=scope,
                                  estimated_requests=int(request.paid), parent_id=parent_id)
        else:
            old = db.execute("SELECT kind,target,scope FROM jobs WHERE job_id=?", (retry_of,)).fetchone()
            check(old and (old["kind"], old["target"], request_scope(old["scope"])) ==
                  (request.source, request.target, scope), "重试范围与原任务不符")
            job_id = jobs.retry(db, retry_of)
            db.execute("UPDATE jobs SET scope=? WHERE job_id=?", (scope, job_id))
        jobs.start(db, job_id)
        if not request.paid and isinstance(send, HttpsSender):
            send = https
        if request.paid:
            at = clock() if clock else datetime.now(BEIJING)
            if isinstance(send, HttpsSender):
                if send.configuration_error:
                    jobs.finish(db, job_id, "failed", reason=send.configuration_error)
                    return Result(job_id, "failed", reason=send.configuration_error)
                alias = quota.reserve(db, job_id, certificates, at=at)
                if alias:
                    try:
                        send = send.bind(request, alias)
                    except Invalid as error:
                        jobs.finish(db, job_id, "failed", reason=str(error))
                        return Result(job_id, "failed", reason=str(error))
            alias = quota.record_send(db, job_id, certificates, at=at)
            if alias is None:
                reason = "无有效证书或当日可用额度不足，未发送"
                jobs.finish(db, job_id, "quota_paused", reason=reason)
                return Result(job_id, "quota_paused", reason=reason)

    status = "failed"
    unavailable = False
    try:
        if on_send:
            on_send()
        raw = send(request, alias)
        at = beijing(clock()) if clock else datetime.now(BEIJING)
        check(isinstance(raw, bytes) and raw.strip(), "来源返回空响应")
        try:
            rows = list(request.parse(raw, at))
        except ShortPage as short:
            if parent_id is None:
                raise
            # 截断页不入原件池，不视为覆盖。只保存拆段线索，重启后仍按子区间续办。
            reason = f"深交所公告分页不完整，按日期拆分核对 {short.total} 条"
            with write(root) as db:
                db.execute("UPDATE jobs SET scope=json_set(scope,'$.split_total',?) WHERE job_id=?",
                           (short.total, job_id))
                jobs.finish(db, job_id, "no_change", reason=reason)
            return Result(job_id, "no_change", reason=reason)
        boundary = request.archive_date(raw) if request.archive_date else None
        start = _available_from(request, rows, at)
        if rows or request.empty_is_complete or boundary:
            pages, total = request.pagination(raw) if request.pagination else (1, None)
            outcome, reason = "succeeded", None
            if not rows and boundary:
                # 表内无行但分界已移动时，由本单改查另一张表。
                archived = request.params["start"] <= boundary.isoformat()
                if archived == (request.source == "szse.1815_stock"):
                    outcome, reason = "not_published", "来源暂无所请求区间的数据"
            if request.last_session == at.date() and all(row.key.as_of_date != at.date() for row in rows):
                outcome = "not_published"
                reason = "今日尚未收盘，历史日线已保存" if at.hour < 15 else "今日日线尚未发布，历史日线已保存"
            if request.expected_dates:
                missing = {d for d in request.expected_dates if not start or d >= start}
                missing.difference_update(row.key.as_of_date for row in rows)
                if missing:
                    outcome = "not_published" if missing == {at.date()} else "incomplete"
                    reason = f"已保存有效行，仍缺 {len(missing)} 日，首个缺日 {min(missing)}"
            with write(root) as db:
                changed = _save(db, request, rows, raw, at, job_id)
                if start and request.source == "mairui.hsstock.financial.capital" and db.execute(
                        "SELECT 1 FROM stock_daily_price WHERE market=? AND code=? LIMIT 1",
                        (request.target[-2:], request.target[:6])).fetchone():
                    start = None  # 股本只在没有成交历史时作后备依据。
                if not changed and outcome == "succeeded" and (parent_id is not None or not rows):
                    outcome = "no_change"
                metadata = {}
                if pages > 1 and request.params.get("page") == 1:
                    metadata["pages"] = pages
                if total is not None:
                    metadata["notice_total"] = total
                if boundary:
                    metadata["archive_date"] = boundary.isoformat()
                if start:
                    metadata["available_from"] = start.isoformat()
                if metadata:
                    recorded = json.dumps({**request.params, **metadata}, sort_keys=True, ensure_ascii=False)
                    db.execute("UPDATE jobs SET scope=? WHERE job_id=?", (recorded, job_id))
                jobs.finish(db, job_id, outcome, reason=reason)
            return Result(job_id, outcome, len(rows), reason, pages, boundary, start)
        status, reason = "not_published", "来源暂无所请求区间的数据"
    except Incomplete as error:
        status, reason = "incomplete", str(error)
    except Invalid as error:
        reason = str(error)
        unavailable = isinstance(error, SourceUnavailable)
    except TimeoutError:
        reason = "来源连接或读取超时"
    except (HTTPException, OSError) as error:
        reason = f"网络请求失败（{type(error).__name__}）"
        unavailable = isinstance(error, (ConnectionError, IncompleteRead))
    except sqlite3.Error as error:
        reason = f"本地写入失败（{getattr(error, 'sqlite_errorname', type(error).__name__)}）"
    except KeyError:
        reason = "来源缺少必要字段或请求配置不完整"
    except (TypeError, AttributeError, IndexError):
        reason = "来源字段类型或表格结构与接口约定不符"
    except Exception as error:
        # 第三方异常可能带有完整请求地址和凭据。
        reason = f"处理响应失败（{type(error).__name__}）"
    try:
        with write(root) as db:
            jobs.finish(db, job_id, status, reason=reason)
    except (sqlite3.Error, OSError):
        # 保留首次失败原因。仍为 running 的分项由重启恢复流程处理。
        reason += "（本地任务状态未能写入）"
    return Result(job_id, status, reason=reason, source_unavailable=unavailable)
