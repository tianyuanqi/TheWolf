"""用户主动选择的单只 ETF 下载，按首次窗口补缺并追加已公开的版本。"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from hashlib import sha256
import json
import logging
import os
from time import monotonic
from threading import Event, RLock
from uuid import uuid4

from .history import PRICE_FIELDS, save_checkpoint, window
from .daily import kline_matches
from .manager import locator_ok
from .pcf import file_matches
from pmi.market_data.stock_lookup.sources import SHANGHAI, STOCK_ID, StockError
from pmi.market_data.storage.originals import Originals
from .official import OfficialSources, benchmark_index, official_url, pcf_locator, pcf_rows
from . import legacy
from ..szse_archive import save_boundary
from .official import Batch

LOG = logging.getLogger(__name__)
RETRY_CODES = {"request_failed", "save_failed", "interrupted"}
FACTS = """CREATE TABLE IF NOT EXISTS etf_query_fact(
 ordinal INTEGER PRIMARY KEY, fund TEXT NOT NULL, kind TEXT NOT NULL, as_of TEXT NOT NULL,
 public_day TEXT NOT NULL, source TEXT NOT NULL, payload TEXT NOT NULL, fingerprint TEXT NOT NULL, original_id TEXT REFERENCES original_object(id),
 UNIQUE(fund,fingerprint))"""
KINDS = {"pcf", "daily", "manager_nav", "exchange_nav", "kline", "portfolio", "holders", "notice", "profile", "event", "share_review"}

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


def load_fact_rows(store, c, sid, as_of=None, *, include_local_pcf=True, review_saved_indexes=False):
    """先取得同一版本的行与原件标识，旧原件补读可在释放读锁后执行。"""
    existing = [r for r in legacy.facts(c, sid) if as_of is None or r["public"] <= as_of]
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='etf_query_fact'").fetchone():
        return lambda: sorted(existing, key=lambda r: r["public"])
    where, args = "fund=?", [sid]
    if as_of is not None:
        date.fromisoformat(as_of)
        where += " AND public_day<=?"
        args.append(as_of)
    ranked = [(-1,row) for row in existing]
    originals = {}
    checked = set()
    reviews = []
    locator = pcf_locator(sid) if include_local_pcf and sid.endswith(".SH") else None
    for ordinal,k,d,p,u,v,doc in c.execute(
        f"SELECT ordinal,kind,as_of,public_day,source,payload,original_id FROM etf_query_fact WHERE {where} ORDER BY public_day,ordinal",
        args,
    ):
        data = json.loads(v)
        ranked.append((ordinal,dict(kind=k,date=d,public=p,source=u,data=data)))
        if review_saved_indexes and k == "share_review" and data.get("basis") == "notices":
            reviews.append((data, doc))
        if doc and u == locator:
            if k == "profile":
                originals.setdefault(doc,(ordinal,p))
            elif k == "daily" and "nav_currency" in data:
                checked.add(doc)
    return lambda: _restore_rows(store, sid, ranked, originals, checked, locator, reviews)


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


def append_facts(c, sid: str, records: list[dict], cutoff: str, original_id: str | None = None, *, changes=None, fetched_at=None) -> int:
    """每个来源版本独立去重；已发布的原值不覆盖，证据变更可追溯。"""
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
        index = benchmark_index(source)
        valid_source = official_url(source,sid)
        if kind == "share_review":
            from .share_review import valid_receipt
            valid_source = valid_source and valid_receipt(record["data"], sid, as_of, public, source, original_id)
        elif kind == "kline":
            valid_source = (sid.endswith(".SH") and kline_matches(source, sid, as_of)
                            and set(record["data"]) == set(PRICE_FIELDS) | {"trade_currency"})
        elif kind == "pcf":
            valid_source = file_matches(source,sid) and source.lower().endswith(as_of.replace("-","")+".txt")
        elif kind == "manager_nav":
            valid_source = locator_ok(source,sid) and set(record["data"]) <= {"nav","cumulative_nav","nav_currency"}
        elif kind == "exchange_nav":
            from urllib.parse import parse_qs, urlsplit
            q = parse_qs(urlsplit(source).query)
            valid_source = (valid_source and sid.endswith(".SZ") and q.get("CATALOGID") == ["1833"]
                            and q.get("txtDmorjc") == [sid[:6]] and set(record["data"]) <= {"nav","nav_currency"})
        if index and isinstance(record["data"],dict):
            fields = record["data"]
            valid_source = (kind=="daily" and fields.keys()=={"benchmark","benchmark_id","benchmark_currency"}
                            and fields.get("benchmark_id")==index and fields.get("benchmark_currency")=="CNY")
        if (
            kind not in KINDS
            or not valid_source
            or date.fromisoformat(public) > date.fromisoformat(cutoff)
            or date.fromisoformat(as_of).isoformat() != as_of
            or not isinstance(record["data"], dict)
            or not record["data"]
        ):
            raise ValueError("所选基金的来源、日期或字段无法核对")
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
                for key in list(fields):
                    if key in old_data and key not in versions_decided:
                        if _equal_value(fields[key], old_data[key]):
                            del fields[key]
                        else:
                            # 有可见前版的值已确定；更早旧版不得再抹去本次正式恢复值。
                            versions_decided.add(key)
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
        if not fields:
            continue
        payload = json.dumps(
            fields, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")
        )
        fp = sha256(
            json.dumps([kind, as_of, public, source, payload, ancestor], ensure_ascii=False).encode()
        ).hexdigest()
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


def _equal_value(lhs, rhs):
    if isinstance(lhs, bool) or isinstance(rhs, bool) or lhs is None or rhs is None:
        return type(lhs) is type(rhs) and lhs == rhs
    try:
        return Decimal(str(lhs)) == Decimal(str(rhs))
    except (InvalidOperation, ValueError):
        return lhs == rhs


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
        if updates:
            # 独立指数通道须连同身份、币种核验。入库后仍由字段版本去重防止重复保存。
            if row["kind"] == "kline" or benchmark_index(row["source"]):
                updates = row["data"]
            result.append(dict(row, data=updates))
    return result


def _nav_currency_supplements(rows, preferred):
    """补回同一份额、同日同值的已披露币种。原件的更正和可知日仍然有效。"""
    from .performance import currency_code

    if not preferred:
        return
    evidence = {}
    for row in rows:
        kind, on, data = row["kind"], row["date"], row["data"]
        if on not in preferred or kind not in ("daily", "exchange_nav", "manager_nav"):
            continue
        if "nav" not in data and "nav_currency" not in data:
            continue
        # 交易所报表和管理人净值各有一条日序列；分页参数会随请求变化。
        key = (on, kind, row["source"] if kind == "daily" else kind)
        entry = evidence.setdefault(key, {})
        if "nav" in data:
            entry["nav"] = data["nav"]
        if "nav_currency" in data:
            entry["unit"] = currency_code(data["nav_currency"])
            entry["source"] = data.get("nav_currency_source") or row["source"]
        entry["public"] = row["public"]

    candidates, has_own_unit = {}, set()
    for (on, kind, _), proof in evidence.items():
        chosen = preferred[on]
        if not proof.get("unit") or not _equal_value(proof.get("nav"), chosen["data"]["nav"]):
            continue
        if kind == chosen["kind"]:
            has_own_unit.add(on)
        else:
            candidates.setdefault(on, []).append(proof)
    for on, matches in candidates.items():
        if on in has_own_unit:
            continue
        proof = max(matches, key=lambda r: r["public"])
        payload = ({"nav_currency": proof["unit"], "nav_currency_source": proof["source"]}
                   if all(r["unit"] == proof["unit"] for r in matches) else {"nav_currency_conflict": True})
        yield dict(kind="daily", date=on, public=max(preferred[on]["public"], proof["public"]),
                   source=proof["source"], data=payload)


def display_facts(facts, sid, cutoff=None):
    """按观察时点选取管理人净值；沪市成交只认该基金一条完整的日 K。"""
    visible = sorted((r for r in facts if cutoff is None or r["public"] <= cutoff), key=lambda r: r["public"])
    preferred = {}
    for row in visible:
        kind, on = row["kind"], row["date"]
        if kind not in ("exchange_nav", "manager_nav") or "nav" not in row["data"]:
            continue
        if kind == "manager_nav" or on not in preferred or preferred[on]["kind"] == "exchange_nav":
            preferred[on] = row
    prices = set(PRICE_FIELDS) | {"trade_currency"}
    for row in visible:
        kind = row["kind"]
        if kind == "pcf":
            nav_date = row["data"].get("nav_date")
            if nav_date and nav_date not in preferred:
                yield dict(row, kind="daily", date=nav_date, data={"nav":row["data"]["nav"]})
            continue
        if kind not in ("kline", "exchange_nav", "manager_nav", "daily"):
            yield row
            continue
        data = row["data"].copy()
        if sid.endswith(".SH") and kind != "kline":
            for key in prices:
                data.pop(key, None)
        if row["date"] in preferred and kind != preferred[row["date"]]["kind"]:
            for key in ("nav", "nav_currency", "nav_currency_source"):
                data.pop(key, None)
        if data:
            yield dict(row, kind="daily", data=data)
    yield from _nav_currency_supplements(visible, preferred)


def media_type(raw):
    if raw.startswith(b"%PDF-"):
        return "application/pdf"
    if raw.lstrip().startswith(b"<"):
        return "text/html"
    return "application/json" if raw.lstrip().startswith((b"{", b"[")) else "text/plain"


def save_batch(store, c, sid: str, batch, records: list[dict], stamp: str, *, document=None) -> tuple[int, dict]:
    """在调用者的同一事务内保存原件、已去重的事实和月回执，并返回实际变化。"""
    raw = getattr(batch, "raw", None)
    mapping = getattr(batch, "mapping", None)
    evidence = getattr(batch, "archive_evidence", None)
    original = Originals(store.db).put(raw, media_type(raw)) if raw and (records or document or mapping or evidence) else None
    if evidence and original:
        boundary, url, observed = evidence
        save_boundary(store, c, "tab2", boundary, url, original, observed)
    changes = {}
    added = append_facts(c, sid, records, stamp[:10], original, changes=changes, fetched_at=stamp) if records else 0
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

    def __init__(self, store, check_writes, enabled: bool = True, *, provider=None, clock=None):
        self.store, self.check_writes, self.enabled = store, check_writes, enabled
        self.provider = provider or OfficialSources()
        self.clock = clock or (lambda: datetime.now(SHANGHAI))
        self.pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="etf-query")
        self.lock, self.stop = RLock(), Event()
        self.owner = uuid4().hex
        self.console_updates = set()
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
            if sid in self.console_updates:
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
                if slot and (not job.get("after_close") or job.get("completed_slot","") >= slot
                             and not job.get("retry_at") and not job.get("active")):
                    return self._status(job)
                self.store.write(c, receipt, intent)
                if self._status(job)["active"]:
                    return self._status(job)
                scheduled = bool(job.get("after_close"))
                if after_close is not None and after_close != scheduled:
                    enrolled = set(self.store.read(c,"etf-scheduled") or ())
                    if after_close:
                        enrolled.add(sid)
                    else:
                        enrolled.discard(sid)
                    self.store.write(c,"etf-scheduled",sorted(enrolled))
                    scheduled = after_close
                clicked = self.clock().astimezone(SHANGHAI)
                start, end = window(clicked, item.get("established"), job.get("start"))
                if job.get("history_version") == 2:
                    start = job["start"]
                job = dict(
                    owner=self.owner,
                    pid=os.getpid(), history_version=2, after_close=scheduled,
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
                if (not job or sid in self.console_updates or self._status(job)["active"]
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
        inserted, notes, issues = 0, [], []
        available = False
        result = "failed"
        stage = "read"
        kind, source, first, last = "fund", "本地资料", job["start"], job["end"]
        last_status = monotonic()
        try:
            with self.store.db.read() as c:
                load_rows = load_fact_rows(self.store, c, sid, include_local_pcf=False, review_saved_indexes=True)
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
                        added, _ = save_batch(self.store, c, sid, batch, records, stamp, document=document)
                        if publish_status:
                            self.store.write(
                                c,
                                "etf-job:" + sid,
                                dict(job, note=f"正在下载 {sid}，已保存 {inserted + added} 条新增字段或资料版本"),
                            )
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
            LOG.warning("ETF 查询下载未完成 %s (%s)", sid, type(error).__name__)
            code = "save_failed" if stage == "save" else "request_failed"
            failure, _ = Batch([], None).problem(kind, source, first, last,
                "本地保存失败" if stage == "save" else "本次读取失败", error=error, code=code, stage=stage)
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
                if retry and job.get("after_close") and not self.stop.is_set():
                    current["retry_at"] = (self.clock() + timedelta(minutes=30)).isoformat()
                elif not retry and job.get("slot"):
                    current["completed_slot"] = job["slot"]
                self.store.write(c, "etf-job:" + sid, current)
        self.store.save_response(finish)

    def close(self) -> None:
        self.stop.set()
        self.pool.shutdown(wait=True)
