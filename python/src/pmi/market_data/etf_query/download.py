"""用户主动选择的单只 ETF 下载，按本次配置窗口补缺并追加已公开的版本。"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from .fact_selection import _equal_value, display_facts
from functools import lru_cache
from hashlib import sha256
from dataclasses import dataclass
from collections.abc import Callable
from pmi.market_data import run_log, work
import json
import logging
import os
from time import monotonic
from threading import Event, RLock
from uuid import uuid4

from .history import PRICE_FIELDS, save_checkpoint, window
from .fact_integrity import fact_rows, fingerprint, precise_acquisition, validate, verified_rows
from pmi.market_data.stock_lookup.sources import SHANGHAI, STOCK_ID, StockError
from pmi.market_data.storage.database import StorageBusy
from pmi.market_data.storage.originals import Originals
from .official import OfficialSources, benchmark_index, pcf_locator, pcf_rows
from . import legacy
from ..szse_archive import save_boundary
from .receipts import Batch
from .szse_daily import restore_sz_price_references

LOG = logging.getLogger(__name__)
RETRY_CODES = {"request_failed", "save_failed", "interrupted"}


def _busy_detail(error: Exception) -> str:
    """只用已知的本地冲突阶段说明原因，不把路径或 SQL 写入任务回执。"""
    if not isinstance(error, StorageBusy):
        return ""
    if error.stage.startswith("local_read:"):
        readers = {"数据控制台" if tag.startswith("console_") else
                   {"etf_detail": "ETF 详情页", "etf_download": "ETF 下载前检查"}.get(tag, "本地查询")
                   for tag in error.stage.partition(":")[2].split(",")}
        return "、".join(sorted(readers)) + "仍在读取。"
    return {"local_writer": "同一服务有其他写入尚未结束。",
            "file_lease": "其他任务占用工作库写入权。",
            "sqlite_commit": "提交时遇到 SQLite 锁冲突，当前批次已回滚。"}.get(error.stage, "")


FACTS = """CREATE TABLE IF NOT EXISTS etf_query_fact(
 ordinal INTEGER PRIMARY KEY, fund TEXT NOT NULL, kind TEXT NOT NULL, as_of TEXT NOT NULL,
 public_day TEXT NOT NULL, source TEXT NOT NULL, payload TEXT NOT NULL, fingerprint TEXT NOT NULL, original_id TEXT REFERENCES original_object(id),
 UNIQUE(fund,fingerprint))"""


def issue_text(issue):
    stage = {"request":"请求", "parse":"解析", "save":"入库", "read":"读取", "mapping":"来源登记",
             "coverage":"覆盖检查", "calculation":"计算"}.get(issue["stage"], issue["stage"])
    span = issue["first"] if issue["first"] == issue["last"] else f"{issue['first']} 至 {issue['last']}"
    return f"{issue['source']} · {span} · {stage} · {issue['reason']}"


def has_facts(store, c, sid: str) -> bool:
    """浏览和恢复默认标的只读已有表。"""
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='etf_query_fact'").fetchone():
        return legacy.known(c, sid)
    return bool(
        c.execute("""SELECT 1 FROM etf_query_fact WHERE fund=?
                AND (kind!='share_review' OR json_extract(payload,'$.status')!='failed') LIMIT 1""", (sid,)).fetchone()
    ) or legacy.known(c, sid)


def read_facts(store, c, sid: str, as_of: str | None = None, *, include_local_pcf: bool = True,
               review_saved_indexes: bool = False) -> list[dict]:
    """按实际可知日期交给视图合并；同一日后续更正按追加顺序可回放。"""
    return load_fact_rows(store, c, sid, as_of, include_local_pcf=include_local_pcf,
                          review_saved_indexes=review_saved_indexes)()


@dataclass(frozen=True)
class FactRead:
    """固定 SQL 原始行和旧发布，锁外校验。更正、原件登记或取得时刻变动都使结果失效。"""
    load: Callable[[], list[dict]]
    rows: list
    existing: list
    cleared_pcf_through: int = 0

    def __call__(self) -> list[dict]:
        return self.load()

    def version(self) -> str:
        # 不只依赖最大序号，旧行被意外改动时也必须走完整校验。
        return sha256(json.dumps([self.existing, [tuple(r) for r in self.rows], self.cleared_pcf_through],
                                 ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def load_fact_rows(store, c, sid, as_of=None, *, include_local_pcf=True, review_saved_indexes=False,
                   legacy_rows=None, through=None, daily_from: str | None = None, restore_prices=False,
                   rejected_refs: set[int] | None = None):
    """固定输入后在锁外校验。更新时用 rejected_refs 把错配前收的序号交给入库去重。"""
    if legacy_rows is None:
        legacy_rows = legacy.facts(c, sid)
    existing = [r for r in legacy_rows if as_of is None or r["public"] <= as_of]
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='etf_query_fact'").fetchone():
        return FactRead(lambda: sorted(existing, key=lambda r: r["public"]), [], existing)
    where, args = "fund=?", [sid]
    if daily_from:
        # 每条日值链限定在同一类别、同一归属日。保留完整公告、档案和折算依据。
        where += " AND (kind NOT IN ('daily','kline','manager_nav','exchange_nav','pcf') OR as_of>=?)"
        args.append(daily_from)
    if through is not None:
        where += " AND f.ordinal<=?"
        args.append(through)
    if as_of is not None:
        date.fromisoformat(as_of)
        where += " AND public_day<=?"
        args.append(as_of)
    rows = fact_rows(c, where, args).fetchall()
    # 一份申赎清单可同时证明基金档案和净值。清理行情后只读页面不能由旧档案重新生成已清空的日值。
    cleared = 0
    if include_local_pcf and sid.endswith(".SH"):
        cleared = store.read(c, "etf-pcf-cleared-through:" + sid) or 0
        if type(cleared) is not int or cleared < 0:
            raise ValueError("invalid_pcf_boundary")
    return FactRead(lambda: _verified_facts(store, sid, existing, rows, include_local_pcf, review_saved_indexes,
                                            cleared, restore_prices, rejected_refs),
                    rows, existing, cleared)


def _verified_facts(store, sid, existing, rows, include_local_pcf, review_saved_indexes, cleared,
                    restore_prices, rejected_refs):
    ranked = [(-1,row) for row in existing]
    originals = {}
    checked = set()
    reviews, notices, dividends = [], [], []
    prices = []
    check_prices = sid.endswith(".SZ") and (restore_prices or rejected_refs is not None)
    locator = pcf_locator(sid) if include_local_pcf and sid.endswith(".SH") else None
    for ordinal, k, d, p, u, data, doc in verified_rows(rows):
        row = dict(kind=k, date=d, public=p, source=u, data=data)
        ranked.append((ordinal, row))
        if check_prices and k == "daily" and ("close" in data or "price_reference" in data
                                              or restore_prices and data.keys() & PRICE_FIELDS):
            prices.append((ordinal, row, doc))
        if review_saved_indexes and k == "share_review" and data.get("basis") == "notices":
            reviews.append((data, doc))
        if review_saved_indexes and k == "notice" and doc:
            notices.append((row, doc))
        if review_saved_indexes and k == "event" and data.get("type") == "dividend" and doc:
            dividends.append((row, doc))
        if doc and u == locator:
            if k == "profile" and ordinal > cleared:
                originals.setdefault(doc,(ordinal,p))
            elif k == "daily" and "nav_currency" in data:
                checked.add(doc)
    if prices:
        rejected = restore_sz_price_references(store, sid, prices, restore_missing=restore_prices)
        if rejected_refs is not None:
            rejected_refs.update(rejected)
    if notices:
        from .share_review import verify_notice_rows
        # 只核对现有日值所涉及月份。完整标题仍保留，用于查找跨期折算和更正。
        first = min((r["date"] for _, r in ranked if r["kind"] == "daily" and "shares" in r["data"]), default="")
        verify_notice_rows(store.db, sid, [(r, doc) for r, doc in notices if r["public"][:7] >= first[:7]], dividends)
    return _restore_rows(store, sid, ranked, originals, checked, locator, reviews)


@lru_cache(maxsize=128)
def _saved_pcf(database, doc):
    return json.loads(Originals(database).get(doc))


def _restore_rows(store, sid, ranked, originals, checked, locator, reviews):
    from .share_review import review_saved_indexes as replay_reviews
    replay_reviews(store.db, sid, reviews)
    # 已绑定的旧清单可以重读。按原证据的披露日及版本顺序合并，更新时仍要实际入库。
    evidence = [row for _,row in ranked]
    known_nav = {}
    if originals.keys() - checked:
        for seq,row in ranked:
            if row["kind"]=="daily" and ("nav" in row["data"] or "nav_currency" in row["data"]):
                known_nav.setdefault(row["date"],[]).append((row["public"],seq,row["data"]))
    for doc,(ordinal,public) in originals.items():
        if doc in checked:
            continue
        try:
            restored = pcf_rows(_saved_pcf(store.db, doc),sid[:6],"1990-01-01",public,public,locator,evidence,bound_public=public)
        except (ValueError,TypeError,KeyError,OSError):
            continue
        for row in restored:
            if row["kind"]!="daily" or row["public"]!=public:
                continue
            visible = {}
            for published,seq,values in sorted(known_nav.get(row["date"],()),key=lambda item:item[:2]):
                if (published,seq) <= (public,ordinal):
                    visible.update(values)
            if visible.get("nav") is not None:
                if visible.get("nav_currency") or not _equal_value(visible["nav"],row["data"]["nav"]):
                    continue
                extra = {k:v for k,v in row["data"].items() if k!="nav"}
                if not extra:
                    continue
                row = dict(row,data=extra)
            ranked.append((ordinal,row))
    return [row for _,row in sorted(ranked,key=lambda item:(item[1]["public"],item[0]))]


def material_fields(kind, fields):
    if kind == "kline":
        return {"price"}
    if kind in ("manager_nav", "exchange_nav"):
        return {"nav"}
    if kind == "portfolio":
        return {"holdings"}
    if kind != "daily":
        return set()
    return {material for material, columns in (
        ("price", {*PRICE_FIELDS, "price_reference"}), ("shares", {"shares"}), ("nav", {"nav", "nav_currency"}),
        ("scale", {"reported_size_cny"})
    ) if fields.keys() & columns}


def append_facts(c, sid: str, records: list[dict], cutoff: str, original_id: str | None = None, *,
                 changes=None, fetched_at=None, rejected_refs: set[int] | None = None) -> int:
    """每个来源版本独立去重；已发布的原值不覆盖，证据变更可追溯。"""
    precise_acquisition(fetched_at)
    c.execute(FACTS)
    c.execute("CREATE INDEX IF NOT EXISTS etf_query_day ON etf_query_fact(fund,public_day,ordinal)")
    c.execute(
        "CREATE INDEX IF NOT EXISTS etf_query_period ON etf_query_fact(fund,kind,as_of,public_day,ordinal)"
    )
    if fetched_at:
        c.execute("""CREATE TABLE IF NOT EXISTS etf_query_acquisition(
          ordinal INTEGER PRIMARY KEY REFERENCES etf_query_fact(ordinal), fetched_at TEXT NOT NULL)""")
    added = 0
    for record in records:
        kind, as_of, public, source = (record[k] for k in ("kind", "date", "public", "source"))
        validate(record, sid, cutoff, original_id)
        fields = dict(record["data"])
        if kind in ("daily", "manager_nav", "exchange_nav"):
            fields = {k: v for k, v in fields.items() if v is not None}
            if not fields:
                continue
        previous = c.execute(
            """SELECT ordinal,public_day,source,payload,fingerprint FROM etf_query_fact
            WHERE fund=? AND kind=? AND as_of=? AND public_day<=? ORDER BY public_day DESC,ordinal DESC""",
            (sid, kind, as_of, public),
        )
        ancestor = None
        versions_decided = set()
        for ordinal, old_public, old_url, old_data, old_fingerprint in previous:
            old_data = json.loads(old_data)
            if kind in ("daily", "manager_nav", "exchange_nav"):
                if not ancestor:
                    ancestor = old_fingerprint
                # 仍按原记录接续指纹链，只排除在读锁外已核对为错配的前收。其他字段照常去重。
                if rejected_refs and ordinal in rejected_refs:
                    old_data.pop("price_reference", None)
                for key in list(fields):
                    if key in old_data and key not in versions_decided:
                        if _equal_value(fields[key], old_data[key]):
                            del fields[key]
                        else:
                            # 有可见前版的值已确定；更早旧版不得再抹去本次正式恢复值。
                            versions_decided.add(key)
                if kind == "daily" and "close" in old_data:
                    # 往前比较到当前收盘版本为止，不能用更早的前收去重。
                    versions_decided.add("price_reference")
            elif kind == "kline":
                ancestor = old_fingerprint
                if set(old_data) == set(fields) and all(_equal_value(v,old_data[k]) for k,v in fields.items()):
                    fields = {}
                break
            elif kind == "share_review":
                if old_data["basis"] != fields["basis"] or old_data.get("page", 1) != fields.get("page", 1):
                    continue
                ancestor = old_fingerprint
                if old_data == fields and old_url == source:
                    fields = {}
                break
            elif kind == "notice":
                if old_url == source and old_data == fields and old_public == public:
                    fields = {}
                    break
            elif kind == "event" and (old_data.get("id") or old_data.get("type")) != (
                fields.get("id") or fields.get("type")
            ):
                continue
            else:
                ancestor = old_fingerprint
                same_file = old_url.split("#")[0] == source.split("#")[0]
                if old_data == fields and same_file:
                    fields = {}
                break
            if not fields or kind == "daily" and all(k in versions_decided for k in fields):
                break
        if kind == "daily" and "close" in fields and record["data"].get("price_reference") is not None:
            # 收盘更正后，即使新版明确给出的参考价数值不变，也须成对保存。
            fields["price_reference"] = record["data"]["price_reference"]
        if not fields:
            continue
        payload = json.dumps(
            fields, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")
        )
        fp = fingerprint(kind, as_of, public, source, payload, ancestor, binding=[sid, original_id, fetched_at])
        cursor = c.execute(
            "INSERT OR IGNORE INTO etf_query_fact(fund,kind,as_of,public_day,source,payload,fingerprint,original_id) VALUES(?,?,?,?,?,?,?,?)",
            (sid, kind, as_of, public, source, payload, fp, original_id),
        )
        written = cursor.rowcount
        if written and fetched_at:
            c.execute("INSERT INTO etf_query_acquisition VALUES(?,?)", (cursor.lastrowid,fetched_at))
        added += written
        if written and changes is not None:
            for material in material_fields(kind, fields):
                changes.setdefault(material, set()).add(as_of)
    return added


def daily_changes(current: dict, rows: list[dict], observed: str | None = None) -> list[dict]:
    """历史补值选所属日期已知的最近版本；同值跨点击、跨页不重复保存。"""
    result = []
    for row in rows:
        if observed and row.get("first_seen"):
            row = dict(row, public=observed)
        elif observed and row.get("check_revision"):
            # 重发的报表可能沿用首版的披露日。只有第一次真正读到改值后才允许回看。
            effective = row["public"]
            for field, value in row["data"].items():
                versions = current.get((row["kind"], row["date"], field))
                if versions:
                    day, _, prior = max(versions, key=lambda item: (item[0], item[1]))
                    if day >= row["public"]:
                        effective = max(effective, day if _equal_value(prior, value) else observed)
            row = dict(row, public=effective)
        if row["kind"] not in ("daily","kline","manager_nav","exchange_nav"):
            result.append(row)
            continue
        updates = {}
        for name, value in row["data"].items():
            if value is None:
                continue
            versions = current.setdefault((row["kind"],row["date"], name), [])
            available = [old for old in versions if old[0] <= row["public"]]
            previous = max(available, key=lambda old: (old[0], old[1]))[2] if available else None
            if _equal_value(previous, value):
                continue
            versions.append((row["public"], len(versions), value))
            updates[name] = value
        if row["kind"] == "daily" and "close" in updates and "price_reference" not in updates:
            # 与入库去重相同。缺前收只在内存中标记版本边界，不写入空值。
            references = current.get(("daily", row["date"], "price_reference"))
            if references:
                reference = row["data"].get("price_reference")
                references.append((row["public"], len(references), reference))
                if reference is not None:
                    updates["price_reference"] = reference
        if updates:
            # 独立指数通道须连同身份、币种核验。入库后仍由字段版本去重防止重复保存。
            if row["kind"] == "kline" or benchmark_index(row["source"]):
                updates = row["data"]
            result.append(dict(row, data=updates))
    return result


def media_type(raw):
    if raw.startswith(b"%PDF-"):
        return "application/pdf"
    if raw.lstrip().startswith(b"<"):
        return "text/html"
    return "application/json" if raw.lstrip().startswith((b"{", b"[")) else "text/plain"


def save_batch(store, c, sid: str, batch, records: list[dict], stamp: str, *,
               document=None, rejected_refs: set[int] | None = None) -> tuple[int, dict]:
    """在调用者的同一事务内保存原件、已去重的事实和月回执，并返回实际变化。"""
    raw = getattr(batch, "raw", None)
    mapping = getattr(batch, "mapping", None)
    evidence = getattr(batch, "archive_evidence", None)
    original = Originals(store.db).put(raw, media_type(raw)) if raw and (records or document or mapping or evidence) else None
    if evidence and original:
        boundary, url, observed = evidence
        save_boundary(store, c, "tab2", boundary, url, original, observed)
    changes = {}
    added = append_facts(c, sid, records, stamp[:10], original, changes=changes, fetched_at=stamp,
                         rejected_refs=rejected_refs) if records else 0
    if checkpoint := getattr(batch, "checkpoint", None):
        save_checkpoint(c, sid, checkpoint, stamp)
    if changes:
        store.write(c, "etf-saved:" + sid, stamp)
    if mapping and original:
        ref = store.write(c, "etf-product:" + sid, dict(mapping, doc=original))
        c.execute("INSERT OR IGNORE INTO document_original VALUES (?,?)", (ref, original))
    if document and original:
        key = "etf-documents:" + sid
        receipts = store.read(c, key) or {}
        receipts[document["url"]] = dict(document, doc=original)
        store.write(c, key, receipts)
    return added, changes


class EtfDownloads:
    """单一正式服务持有任务；重开只读中断状态，下一次点击补未完成部分。"""

    def __init__(self, store, check_writes, enabled: bool = True, *, provider=None, clock=None,
                 console_busy: Callable[[str], bool] = lambda sid: False):
        self.store, self.check_writes, self.enabled = store, check_writes, enabled
        self.provider = provider or OfficialSources()
        self.clock = clock or (lambda: datetime.now(SHANGHAI))
        self.pool = work.WorkerPool(max_workers=2, thread_name_prefix="etf-query")
        self.lock, self.stop = RLock(), Event()
        self.owner = uuid4().hex
        self.console_busy = console_busy
        self.running = set()

    def request_meter(self, sid, request, stop):
        def reserve(host):
            def count(c):
                if stop is not None and stop.is_set():
                    raise InterruptedError("下载已取消")
                self.check_writes()
                c.execute("""CREATE TABLE IF NOT EXISTS etf_query_usage(
                    fund TEXT, request TEXT, host TEXT, sends INTEGER NOT NULL,
                    PRIMARY KEY(fund,request,host))""")
                c.execute("""INSERT INTO etf_query_usage VALUES(?,?,?,1)
                    ON CONFLICT(fund,request,host) DO UPDATE SET sends=sends+1""", (sid, request, host))
            self.store.save_response(count, stop)
        return reserve

    def status(self, sid: str) -> dict:
        with self.store.db.read() as c:
            job = self.store.read(c, "etf-job:" + sid) or {}
        return self._status(job)

    def _status(self, job: dict) -> dict:
        running = bool(job.get("active") and job.get("owner") == self.owner and job.get("request") in self.running)
        if job.get("active") and job.get("pid") not in (None, os.getpid()):
            try:
                os.kill(job["pid"], 0)
                running = True
            except ProcessLookupError:
                pass
        interrupted = job.get("active") and not running
        note = "上次下载中断，已存资料保留，可点击更新补缺" if interrupted else job.get("note", "尚未下载")
        status = dict(active=running, attempted=bool(job), note=note, after_close=bool(job.get("after_close")))
        if interrupted:
            status["result"] = {"state": "interrupted"}
        elif job.get("result"):
            status["result"] = job["result"]
        return status

    def start(self, sid: str, request_id: str, *, after_close: bool | None = None, slot: str | None = None) -> dict:
        """先在同一事务核对身份、记录请求及其归属，再启动后台读取。"""
        if not self.enabled or self.stop.is_set():
            raise StockError("etf_download_disabled", "本地服务尚未启用手动 ETF 下载", 403)
        if not STOCK_ID.fullmatch(sid) or not sid.endswith((".SH", ".SZ")):
            raise StockError("etf_not_found", "不支持的场内基金身份", 404)
        with self.lock:
            if self.console_busy(sid):
                raise StockError("etf_console_busy", "数据控制台正在更新这只基金")
            with self.store.transaction() as c:
                self.check_writes()
                self.store.ensure_domain(c)
                item = self.store.identity(c, sid)
                if (
                    item.get("kind") != "etf"
                    and item.get("instrument_type") != "etf"
                    and item.get("type") != "etf"
                ):
                    catalog = self.store.read(c, "etf-catalog") or {}
                    if not any(f["id"] == sid for f in catalog.get("funds", [])):
                        raise StockError("etf_not_found", "本地挂牌目录中没有该 ETF", 404)
                key, receipt = "etf-job:" + sid, "request:" + request_id
                prior = self.store.read(c, receipt)
                intent = ["etf-download", sid] if after_close is None else ["etf-download", sid, after_close]
                if prior is not None and prior != intent:
                    raise StockError("stock_request_conflict", "请求标识已经用于其他操作")
                job = self.store.read(c, key) or {}
                if prior is not None:
                    return self._status(job)
                enrolled = set(self.store.read(c, "etf-scheduled") or ())
                if slot and (sid not in enrolled or not job.get("after_close") or job.get("completed_slot","") >= slot
                             and not job.get("retry_at") and not job.get("active")):
                    return self._status(job)
                self.store.write(c, receipt, intent)
                scheduled = bool(job.get("after_close"))
                if after_close is not None:
                    if after_close:
                        enrolled.add(sid)
                    else:
                        enrolled.discard(sid)
                    self.store.write(c,"etf-scheduled",sorted(enrolled))
                    scheduled = after_close
                    job["after_close"] = scheduled
                    if not scheduled:
                        job.pop("retry_at", None)
                if self._status(job)["active"]:
                    self.store.write(c, key, job)
                    return dict(self._status(job), note="沿用正在进行的下载，盘后自动更新" + ("已开启" if scheduled else "已关闭"))
                clicked = self.clock().astimezone(SHANGHAI)
                start, end = window(clicked, item.get("established"))
                job = dict(
                    owner=self.owner,
                    pid=os.getpid(), after_close=scheduled,
                    request=request_id, slot=slot, completed_slot=job.get("completed_slot",""),
                    active=True,
                    start=start,
                    end=end,
                    clicked=clicked.isoformat(),
                    note=f"正在下载 {sid}，行情 {start} 至 {end}",
                )
                self.store.write(c, key, job)
            self.running.add(request_id)
            future = self.pool.submit(self._run, sid, job)
            future.add_done_callback(lambda _: self.running.discard(request_id))
        return self._status(job)

    @work.active()
    def run_due(self, moment):
        """同一时段只完成一次。休眠跨过多个时段时，最近一次同步会补齐整个尾部。"""
        if not self.enabled or self.stop.is_set():
            return
        with self.store.db.read() as c:
            funds = self.store.read(c,"etf-scheduled") or []
        if not funds:
            return
        local = moment.astimezone(SHANGHAI)
        day = local.date()
        at = local.strftime("%H:%M")
        slots = ["09:30", "23:30"]
        from .history import trading_dates
        if trading_dates(day.isoformat(), day.isoformat()):
            slots.append("18:00")
        due = [s for s in slots if s <= at]
        slot = f"{day} {max(due)}" if due else f"{day-timedelta(days=1)} 23:30"
        for sid in funds:
            if self.stop.is_set():
                return
            with self.lock, self.store.db.read() as c:
                job = self.store.read(c, "etf-job:" + sid)
                if (not job or not job.get("after_close") or self.console_busy(sid) or self._status(job)["active"]
                        or job.get("completed_slot","") >= slot and not job.get("retry_at") and not job.get("active")):
                    continue
                retry_at = job.get("retry_at")
                if retry_at and local < datetime.fromisoformat(retry_at):
                    continue
            try:
                self.start(sid, str(uuid4()), slot=slot)
            except StockError as error:
                LOG.info("ETF 盘后任务暂缓 %s (%s)",sid,error.code)

    def _run(self, sid: str, job: dict) -> None:
        with run_log.operation("etf", request=job.get("request"), asset=sid,
                               first=job.get("start"), last=job.get("end")) as outcome:
            self._collect(sid, job, outcome)

    def _collect(self, sid: str, job: dict, outcome: dict) -> None:
        inserted, notes, issues = 0, [], []
        available = False
        result = "failed"
        stage = "read"
        kind, source, first, last = "fund", "本地资料", job["start"], job["end"]
        last_status = monotonic()
        try:
            rejected_refs: set[int] = set()
            with self.store.db.read(purpose="etf_download") as c:
                load_rows = load_fact_rows(self.store, c, sid, include_local_pcf=False, review_saved_indexes=True,
                                           rejected_refs=rejected_refs)
                available = has_facts(self.store, c, sid)
                cat = self.store.read(c, "etf-catalog") or {}
                fund = next(
                    (f for f in cat.get("funds", []) if f["id"] == sid),
                    dict(id=sid, code=sid[:6], market=sid[-2:]),
                )
            rows = load_rows()
            for row in rows:
                if row["kind"] == "profile" and row["data"].get("established"):
                    job["start"] = max(job["start"], row["data"]["established"])
            if fund.get("established"):
                job["start"] = max(job["start"],fund["established"])
            current_daily = {}
            daily_changes(current_daily, rows)
            stage, source = "request", "基金已配置来源"
            request = dict(job, manual_benchmark=not job.get("slot"), check_writes=self.check_writes,
                           reserve=self.request_meter(sid, job["request"], self.stop))
            for batch, message in self.provider.collect(self.store, fund, request, rows, self.stop):
                if self.stop.is_set():
                    raise InterruptedError
                problems = getattr(batch, "issues", ())
                if message and not any(message == p["reason"] for p in problems):
                    notes.append(message)
                for problem in problems:
                    issues.append(dict(problem, asset=sid))
                document = getattr(batch, "document", None)
                for row in batch:
                    if row["kind"]=="profile" and row["data"].get("established"):
                        job["start"] = max(job["start"], row["data"]["established"])
                stamp = self.clock().astimezone(SHANGHAI).isoformat()
                records = daily_changes(current_daily, batch, stamp[:10])
                if (records or document or getattr(batch, "checkpoint", None) or getattr(batch, "mapping", None)
                        or getattr(batch, "archive_evidence", None)):
                    stage = "save"
                    if batch:
                        kind, source = batch[0]["kind"], batch[0]["source"]
                        first, last = min(r["date"] for r in batch), max(r["date"] for r in batch)
                    elif checkpoint := getattr(batch, "checkpoint", None):
                        source, first, last = checkpoint[:3]
                        kind = source
                    publish_status = monotonic() - last_status >= 2
                    def save(c):
                        self.check_writes()
                        added, _ = save_batch(self.store, c, sid, batch, records, stamp, document=document,
                                              rejected_refs=rejected_refs)
                        if publish_status:
                            current = self.store.read(c, "etf-job:" + sid) or {}
                            if current.get("request") == job["request"]:
                                current.update(start=job["start"], note=f"正在下载 {sid}，已保存 {inserted + added} 条新增字段或资料版本")
                                self.store.write(c, "etf-job:" + sid, current)
                        return added
                    inserted += self.store.save_response(save, self.stop)
                    if publish_status:
                        last_status = monotonic()
                    stage, kind, source, first, last = "request", "fund", "基金已配置来源", job["start"], job["end"]
            note = f"已新增 {inserted} 条字段或资料版本。目标 {job['start']} 至 {job['end']}。"
            if not available and not inserted and not issues:
                issue, _ = Batch([], None).problem(kind, source, first, last, "目标区间未取得可保存的资料",
                                                    code="not_published", stage="coverage")
                issues.append(dict(issue.issues[0], asset=sid))
            if any(issue["code"] != "inapplicable" for issue in issues):
                result = "partial" if available or inserted else "failed"
            else:
                result = "updated" if inserted else "current"
        except InterruptedError:
            result = "interrupted"
            issue, _ = Batch([], None).problem(kind, source, first, last, "更新中断", code="interrupted", stage=stage)
            issues.append(dict(issue.issues[0], asset=sid))
            note = "下载已中断，已存资料保留，下次点击后补取"
        except Exception as error:
            run_log.event("batch.exception", kind=kind, stage=stage, error=error, first=first, last=last)
            LOG.warning("ETF 查询下载未完成 %s (%s, %s)", sid, type(error).__name__,
                        error.stage if isinstance(error, StorageBusy) else stage)
            code = "save_failed" if stage == "save" else "request_failed"
            reason = "本地保存失败" if stage == "save" else "本次读取失败"
            if stage == "save" and str(error) == "storage_writer_busy":
                reason = f"本地数据库正忙，保存中断。{_busy_detail(error)}已保存的资料保留，可稍后点击更新补缺"
            failure, _ = Batch([], None).problem(kind, source, first, last, reason, error=error, code=code, stage=stage)
            issues.append(dict(failure.issues[0], asset=sid))
            result = "partial" if available or inserted else "failed"
            note = f"下载未完成，已新增 {inserted} 条。"
        notes.extend(issue_text(issue) for issue in issues)
        if notes:
            note += "\n" + "\n".join(dict.fromkeys(notes))
        retry = result == "interrupted" or any(issue["code"] in RETRY_CODES for issue in issues)
        def finish(c):
            current = self.store.read(c, "etf-job:" + sid) or {}
            if current.get("request") == job["request"]:
                current.update(start=job["start"], active=False, note=note,
                               result=dict(state=result, saved=inserted, issues=issues))
                if retry and current.get("after_close") and not self.stop.is_set():
                    current["retry_at"] = (self.clock() + timedelta(minutes=30)).isoformat()
                elif not retry and job.get("slot"):
                    current["completed_slot"] = job["slot"]
                self.store.write(c, "etf-job:" + sid, current)
        self.store.save_response(finish)
        for issue in issues:
            run_log.event("validation.issue", kind=issue.get("kind"), stage=issue.get("stage"),
                          code=issue.get("code"), first=issue.get("first"), last=issue.get("last"))
        if result in ("updated", "current"):
            run_log.event("validation.passed", kind="fund", saved=inserted)
        outcome.update(state=result, saved=inserted, failed=len(issues))

    def close(self) -> None:
        self.stop.set()
        self.pool.shutdown(wait=True)
