"""统一SQLite中的股票目录、用户收藏和按证券分开保存的下载进度。"""

from __future__ import annotations

import sqlite3
from datetime import datetime
from contextlib import contextmanager, ExitStack
from threading import RLock
from time import monotonic, sleep

from pmi.market_data import run_log
from pmi.market_data.storage import Database, StorageError
from pmi.market_data.storage import state
from pmi.market_data.storage.result_cache import ResultCache
from pmi.market_data.storage.database import WRITE_WAIT_SECONDS, digest, now
from pmi.market_data.storage.documents import Documents
from pmi.market_data.storage.publications import Publications

from pmi.market_data.etf_query.identity import public_identity, aliases as etf_aliases, saved_names

from .sources import SHANGHAI, STOCK_ID, StockError

DOMAIN = "stock-lookup-v1"
# 仅给库里已登记且名称相符的旧身份补回已核对缩写。全市场目录完全取自目录批次。
LEGACY_NAMES = {
    "002245.SZ": ("蔚蓝锂芯", "wllx"),
    "600036.SH": ("招商银行", "zsyh"),
    "600019.SH": ("宝钢股份", "bggf"),
}


class StockRepository:
    def __init__(self, database: Database):
        self.db = database
        # 独立缓存避免全市场盘点阻塞单只查询。只按不可变版本或完整输入指纹命中。
        self.etf_views = ResultCache(independent=True)
        self.coverage = ResultCache(entries=128)
        self.documents = ResultCache(entries=192)
        self._catalog_lock = RLock()
        self._catalog_ref = None
        self._catalog_batch = None
        self._etf_ref = None
        self._etf_batch = {"funds": [], "complete": False}
        self._etf_by_id = {}

    @contextmanager
    def transaction(self, *, wait_seconds=WRITE_WAIT_SECONDS, commit_deadline=None, stop=None):
        """写入前等待其他写者，已开始的事务只执行一次。"""
        with ExitStack() as lease:
            deadline = monotonic() + wait_seconds
            while True:
                try:
                    lease.enter_context(self.db.writer(wait_seconds=max(0, deadline - monotonic())))
                    break
                except StorageError as exc:
                    if str(exc) != "storage_writer_busy" or monotonic() >= deadline:
                        raise
                    sleep(0.035)
            # 普通进度和发布事务也要先等本地读者退出，否则 SQLite 等待提交时
            # 会阻止仍持有读快照的控制台从另一连接复核版本。
            if commit_deadline is None:
                commit_deadline = monotonic() + WRITE_WAIT_SECONDS
            with self.db.transaction(commit_deadline=commit_deadline, stop=stop) as connection:
                yield connection

    def save_response(self, save, stop=None):
        """最多等待一分钟，限于未取得租约或已经回滚的本地保存。提交结果不明时禁止重放。"""
        attempts, seconds, writes = 24, 2, 0
        deadline = monotonic() + 60
        for attempt in range(attempts):
            if stop is not None and stop.is_set():
                raise InterruptedError("下载已取消")
            try:
                wait_seconds = min(seconds, max(0, deadline - monotonic()))
                with self.transaction(wait_seconds=wait_seconds, commit_deadline=deadline, stop=stop) as c:
                    if stop is not None and stop.is_set():
                        raise InterruptedError("下载已取消")
                    c.execute(f"PRAGMA busy_timeout={int(wait_seconds * 1000)}")
                    writes += 1
                    return save(c)
            except (StorageError, sqlite3.OperationalError) as exc:
                busy = (str(exc) == "storage_writer_busy" or
                        (getattr(exc, "sqlite_errorcode", 0) & 255) in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED))
                if not busy or attempt == attempts - 1 or writes >= 3 or monotonic() >= deadline:
                    raise
                run_log.event("save.busy", stage=vars(exc).get("stage", "sqlite").split(":")[0],
                              attempt=attempt+1, error=exc)
            delay = min(.5, max(0, deadline - monotonic()))
            if stop is None:
                sleep(delay)
            elif stop.wait(delay):
                raise InterruptedError("下载已取消")

    @staticmethod
    def ensure_domain(c: sqlite3.Connection) -> None:
        Publications(c).domain(DOMAIN, digest(DOMAIN))

    @staticmethod
    def read(c: sqlite3.Connection, key: str):
        return state.read(c, DOMAIN, key)

    @staticmethod
    def write(c: sqlite3.Connection, key: str, value):
        return state.write(c, DOMAIN, key, value)

    def catalog_data(self, c: sqlite3.Connection) -> dict:
        """同一次读取固定目录版本。仅有登记身份时明确返回局部覆盖。"""
        head = c.execute(
            "SELECT revision FROM state WHERE domain_id=? AND key='catalog'", (DOMAIN,)
        ).fetchone()
        if head:
            with self._catalog_lock:
                if self._catalog_ref != head[0]:
                    self._catalog_batch = Documents(c).get(head[0])
                    self._catalog_ref = head[0]
                return self._catalog_batch
        stocks = []
        for row in c.execute("SELECT id,name FROM instrument WHERE kind='stock' ORDER BY id"):
            sid, name = row
            if not STOCK_ID.fullmatch(sid):
                continue
            old_name, initials = LEGACY_NAMES.get(sid, (None, None))
            stocks.append(
                {
                    "id": sid,
                    "code": sid[:6],
                    "market": sid[7:],
                    "name": name or old_name,
                    "pinyin": initials if not name or name == old_name else None,
                }
            )
        return {"stocks": stocks, "complete": False, "updated_at": None}

    def etf_catalog(self, c: sqlite3.Connection) -> tuple[dict, dict]:
        """读取独立发布的沪深基金目录；股票目录刷新不会覆盖它。"""
        row = c.execute("SELECT revision FROM state WHERE domain_id=? AND key='etf-catalog'", (DOMAIN,)).fetchone()
        with self._catalog_lock:
            reference = row[0] if row else None
            if reference != self._etf_ref:
                batch = Documents(c).get(reference) if reference else {"funds": [], "complete": False}
                self._etf_batch = batch
                self._etf_by_id = {f["id"]: f for f in batch["funds"]}
                self._etf_ref = reference
            return self._etf_batch, self._etf_by_id

    def stock_ids(self, c, sid: str) -> list[str]:
        """只沿交易所目录确认的换码关系读取同一证券。"""
        aliases = self.catalog_data(c).get("aliases", {})
        current = aliases.get(sid, sid)
        return [current, *(old for old, new in aliases.items() if new == current and old != current)]

    def published_price_version(self, c: sqlite3.Connection, sid: str) -> str | None:
        """只读拟替换行情的版本。早期无独立版本字段的记录仍按原逻辑解码。"""
        key = "api-prices:" + sid
        version = c.execute(
            """SELECT v.atom FROM state s JOIN document d ON d.id=s.revision
               JOIN node root ON root.id=d.root AND root.kind='dict'
               JOIN node_edge e ON e.parent=d.root AND e.name='version'
               JOIN node v ON v.id=e.child AND v.kind='str'
               WHERE s.domain_id=? AND s.key=?""", (DOMAIN, key)).fetchone()
        if version is not None:
            return version[0]
        return (self.read(c, key) or {}).get("version")

    @staticmethod
    def published_price_tail(c: sqlite3.Connection, sid: str) -> list[dict]:
        """自选列表只需前收与末收。限本股已核日历、不复权且无续传记录的发布版本。"""
        head = c.execute(
            """SELECT records.child FROM state s JOIN document d ON d.id=s.revision
               JOIN node_edge checked ON checked.parent=d.root AND checked.name='calendar_checked'
               JOIN node flag ON flag.id=checked.child AND flag.kind='bool' AND flag.atom='1'
               JOIN node_edge data ON data.parent=d.root AND data.name='data'
               JOIN node_edge instrument ON instrument.parent=data.child AND instrument.name='stock_id'
               JOIN node identity ON identity.id=instrument.child AND identity.kind='str' AND identity.atom=?
               JOIN node_edge basis ON basis.parent=data.child AND basis.name='price_type'
               JOIN node mode ON mode.id=basis.child AND mode.kind='str' AND mode.atom='不复权'
               JOIN node_edge records ON records.parent=data.child AND records.name='rows'
               WHERE s.domain_id=? AND s.key=?
               AND NOT EXISTS (SELECT 1 FROM state WHERE domain_id=s.domain_id AND key=?)""",
            (sid, DOMAIN, "api-prices:" + sid, "price-gap:" + sid)).fetchone()
        if not head:
            return []
        tail = Documents(c).list_tail(head[0], 2)
        # 控制台和个股下载都先保存分段。即使尚未写入缺口摘要，列表也应跟随详情选日。
        if tail and c.execute("""
                SELECT 1 FROM state WHERE domain_id=? AND key GLOB ? AND substr(key,-10)>? LIMIT 1""",
                (DOMAIN, "price-segment:" + sid + ":*", tail[-1]["date"])).fetchone():
            return []
        return tail

    def stock_material(self, c, ids, prefix, suffix=""):
        for candidate in ids:
            record = self.read(c, prefix + candidate + suffix)
            if record:
                return candidate, record
        return ids[0], None

    def stock_keys(self, c, sid: str) -> tuple[str, str]:
        """交易所正式换码后的显示 ID 和该证券本地资料的固定键。"""
        candidates = self.stock_ids(c, sid)
        current = candidates[0]
        for candidate in candidates:
            if c.execute(
                "SELECT 1 FROM state WHERE domain_id=? AND key IN (?,?)", (DOMAIN, "api-job:" + candidate, "download:" + candidate)
            ).fetchone():
                return current, candidate
        return current, current

    def identity(self, c: sqlite3.Connection, sid: str) -> dict:
        fund = self.etf_catalog(c)[1].get(sid)
        if fund:
            return public_identity(fund)
        sid, saved_id = self.stock_keys(c, sid)
        for item in self.catalog_data(c)["stocks"]:
            if item["id"] == sid:
                return item
        # 更名或移出目录后仍能回看自选及已保存资料。
        for item in self.favorites(c)["items"]:
            if item["id"] == sid:
                return item
        saved = self.read(c, "api-job:" + saved_id) or self.read(c, "download:" + saved_id)
        if saved:
            return saved["stock"]
        raise StockError("stock_not_found", "当前本地目录中没有该股票", 404)

    def search(self, query: str, offset: int, *, include_etf: bool = False) -> dict:
        """名称匹配忽略排版空白，按最佳匹配等级稳定分页并返回目录原名。"""
        term = query.strip().casefold()
        with self.db.read() as c:
            batch = self.catalog_data(c)
            issue = self.read(c, "catalog-issue")
            funds = self.etf_catalog(c)[0] if include_etf else None
            local_names = saved_names(c, datetime.now(SHANGHAI).date().isoformat()) if include_etf and term else {}
        name_term = "".join(term.split())
        hits = []
        all_rows = [(row, ()) for row in batch["stocks"]]
        if funds:
            all_rows.extend((public_identity(f), [*etf_aliases(f), *local_names.get(f["id"], ())] if term else ())
                            for f in funds["funds"])
        for row, extra in all_rows:
            if not term:
                hits.append((0, row["id"], row))
                continue
            name = "".join((row["name"] or "").split()).casefold()
            fields = ((row["code"], term), (name, name_term), ((row["pinyin"] or "").casefold(), term))
            fields += tuple(("".join(label.split()).casefold(), name_term) for label in extra)
            if any(value == needle for value, needle in fields):
                rank = 0
            elif any(value.startswith(needle) for value, needle in fields):
                rank = 1
            elif any(needle in value for value, needle in fields):
                rank = 2
            else:
                continue
            hits.append((rank, row["id"], row))
        hits.sort(key=lambda hit: hit[:2])
        return {
            "items": [h[2] for h in hits[offset : offset + 80]],
            "total": len(hits),
            "offset": offset,
            "catalog_count": len(batch["stocks"]),
            "complete": batch["complete"],
            "updated_at": batch["updated_at"],
            "issue": issue,
            **({"etf_count": len(funds["funds"]), "etf_as_of": funds.get("as_of"),
                "etf_complete": funds["complete"]} if funds else {}),
        }

    def _favorite_entries(self, c: sqlite3.Connection) -> list[dict]:
        saved = self.read(c, "favorites") or []
        if not saved:
            return []
        catalog = self.catalog_data(c)
        identities = {item["id"]: item for item in catalog["stocks"]}
        funds = self.etf_catalog(c)[1]
        aliases = catalog.get("aliases", {})
        entries = {}
        for entry in saved:
            stock = entry.get("stock", entry)
            sid = aliases.get(stock["id"], stock["id"])
            current = public_identity(funds[sid]) if sid in funds else identities.get(sid, stock)
            entries.setdefault(
                sid, {"stock": current, "added_at": entry.get("added_at")}
            )
        return list(entries.values())

    def favorites(self, c: sqlite3.Connection) -> dict:
        return {"items": [entry["stock"] for entry in self._favorite_entries(c)]}

    def recent(self, c: sqlite3.Connection) -> list[dict]:
        """按主动打开顺序读取，交易所换码后旧记录仍属于同一证券。"""
        batch = self.catalog_data(c)
        current = {s["id"]: s for s in batch["stocks"]}
        funds = self.etf_catalog(c)[1]
        ordered = {}
        for stock in self.read(c, "recent") or []:
            sid = batch.get("aliases", {}).get(stock["id"], stock["id"])
            ordered.setdefault(sid, public_identity(funds[sid]) if sid in funds else current.get(sid, stock))
        return list(ordered.values())[:10]

    def record_visit(self, sid: str, request_id: str) -> dict:
        """只供主动打开调用。重放旧操作不会把公司移回第一位。"""
        with self.transaction() as c:
            self.ensure_domain(c)
            key, intent = "request:" + request_id, ["visit", sid]
            receipt = self.read(c, key)
            if receipt is not None:
                if receipt != intent:
                    raise StockError("stock_request_conflict", "请求标识已经用于其他操作")
                return {"items": self.recent(c)}
            stock = self.identity(c, sid)
            saved = [other for other in self.recent(c) if other["id"] != stock["id"]]
            items = [stock, *saved[:9]]
            self.write(c, "recent", items)
            self.write(c, key, intent)
            return {"items": items}

    def set_favorite(self, sid: str, selected: bool, request_id: str) -> dict:
        """按显式意图修改一条收藏，重放较早请求不能覆盖后来的取消或加入。"""
        with self.transaction() as c:
            self.ensure_domain(c)
            request_key = "request:" + request_id
            intent = ["favorite", sid, selected]
            old = self.read(c, request_key)
            if old is not None and old != intent:
                raise StockError("stock_request_conflict", "请求标识已经用于其他操作")
            if old is None:
                item = self.identity(c, sid)
                sid = item["id"]
                saved = self._favorite_entries(c)
                exists = any(entry["stock"]["id"] == sid for entry in saved)
                if selected != exists:
                    self.write(
                        c,
                        "favorites",
                        (
                            [{"stock": item, "added_at": now()}, *saved]
                            if selected
                            else [entry for entry in saved if entry["stock"]["id"] != sid]
                        ),
                    )
                self.write(c, request_key, intent)
            return self.favorites(c)

    def refresh(self, batch: dict, checked_day: str) -> None:
        """已完整核对的一批才在短事务中替换目录指针。保留原版元数据及旧收藏。"""
        with self.transaction() as c:
            self.ensure_domain(c)
            if self.read(c, "catalog-day") == checked_day:
                return
            previous = self.catalog_data(c)
            if previous.get("as_of", "") > batch["as_of"] or (
                previous["complete"] and not batch["complete"]
            ):
                raise StockError("stock_catalog_regression", "目录范围或日期退回，保留已有目录")
            aliases = dict(previous.get("aliases", {}))
            changes = batch.get("aliases", {})
            by_id = {item["id"]: item for item in previous["stocks"]}
            if batch.get("sources"):
                incoming = {item["id"] for item in batch["stocks"]}
                for sid in by_id.keys() - incoming:
                    if sid.endswith(".BJ") and sid not in changes:
                        raise StockError("stock_catalog_mapping", "北市代码移出，需核对退市或官方换码关系，保留原目录")
            # 交易所名录不提供拼音。只复用同一证券、同一简称此前已核对的缩写。
            stocks = []
            for item in batch["stocks"]:
                old = by_id.get(item["id"])
                if old and old["name"] == item["name"] and old.get("pinyin") and not item.get("pinyin"):
                    item = {**item, "pinyin": old["pinyin"]}
                stocks.append(item)
            for old, new in changes.items():
                if old in aliases and aliases[old] not in (new, old):
                    raise StockError("stock_catalog_mapping", "北市换码关系发生冲突")
                aliases[old] = new
            # 保存跨日换码关系，旧书签、收藏和固定原件均可继续使用。
            for old, current in list(aliases.items()):
                seen = {old}
                while current in aliases:
                    if current in seen:
                        raise StockError("stock_catalog_mapping", "北市换码对照含循环")
                    seen.add(current)
                    current = aliases[current]
                aliases[old] = current
            self.write(c, "catalog", dict(batch, stocks=stocks, aliases=aliases, updated_at=now()))
            self.write(c, "catalog-day", checked_day)
            self.write(c, "catalog-issue", None)

    def catalog_failed(self, checked_day: str, message: str) -> None:
        with self.transaction() as c:
            self.ensure_domain(c)
            if self.read(c, "catalog-day") != checked_day:
                self.write(c, "catalog-issue", checked_day + " · " + message)
                self.write(c, "catalog-attempt", checked_day)
