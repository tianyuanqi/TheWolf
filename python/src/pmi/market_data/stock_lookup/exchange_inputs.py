"""单股任务内的交易所请求与已核对原件。复用既有额度、下载租约及内容寻址存储。"""

from collections.abc import Callable
from datetime import datetime
from hashlib import sha256
from time import sleep
from urllib.parse import urlsplit

from pmi.market_data.storage.database import digest, now
from pmi.market_data.storage.originals import Originals
from .repository import StockRepository
from .sources import SHANGHAI, StockError, StockSource, day, invalid

UNLIMITED = "unlimited"


def retryable(error):
    if error.code != "stock_material_unavailable":
        return False
    return "HTTP" not in error.message or error.message.endswith(("502", "503", "504", "408"))


def count_request(record: dict, plan: dict) -> None:
    """首单与补缺共用计数。仅明确登记不限次的市场首单可以没有数值上限和到期日。"""
    if plan.get("valid_until") is not None and day(plan["valid_until"]) < datetime.now(SHANGHAI).date():
        raise StockError("stock_budget", "该股本次网络请求授权已到期")
    limits = [cap for cap in (record["max_requests"], plan["max_requests"]) if cap != UNLIMITED]
    if limits and record["requests"] >= min(limits):
        raise StockError("stock_budget", "该股本次获准的网络请求额度已用完")
    record["requests"] += 1


class ExchangeInputs:
    """对固定股票、截至日和渠道保存完整分页或通过身份核对的 PDF，查询页面不调用此类。"""

    def __init__(self, store: StockRepository, source: StockSource, plan: dict,
                 change: Callable, check_writes: Callable[[], None]):
        self.store, self.source, self.plan = store, source, plan
        self.change, self.check_writes = change, check_writes
        self.originals = Originals(store.db)

    def fetch(self, kind: str, url: str, limit: int, *, json_body: dict | None = None) -> bytes:
        if self.plan.get("local_report_kind"):
            raise StockError("stock_material_unavailable", "本地尚缺这一段已核验目录或报告原件")
        self.source.check_url(url)
        attempts = 3 if self.plan.get("structured") and self.plan.get("manual") else 1
        for attempt in range(attempts):
            self.check_writes()
            if not self.change(kind, lambda c, record, part: count_request(record, self.plan)):
                raise invalid("当前下载任务已变更")
            try:
                if json_body is not None:
                    return self.source.read_url(url, limit, json_body=json_body)
                if self.plan["max_requests"] == UNLIMITED and urlsplit(url).hostname in ("www.bse.cn", "static.sse.com.cn"):
                    return self.source.read_exchange_browser(url, limit)
                return self.source.read_url(url, limit)
            except StockError as exc:
                if attempt + 1 == attempts or not retryable(exc):
                    raise
                sleep(0.5 * (attempt + 1))

    def key(self, locator: str, as_of=None) -> str:
        channel = {"BJ": "bse-periodic", "SH": "sse-periodic", "SZ": "szse-periodic"}[self.plan["market"]]
        return "report-input:" + digest([self.plan["stock_id"], as_of or self.plan["as_of"], channel, locator])

    def historical(self, locator, through):
        """仅复用较早订单已完整核过、查询参数完全相同的历史行情窗口。"""
        if not self.plan.get("structured") or self.plan.get("refresh_sources"):
            return None
        with self.store.db.read() as c:
            if not hasattr(self, "_previous_days"):
                prefix = "exchange-usage:" + self.plan["stock_id"] + ":"
                self._previous_days = [k[0][len(prefix):] for k in c.execute(
                    "SELECT key FROM state WHERE domain_id=? AND key>=? AND key<? ORDER BY key DESC",
                    ("stock-lookup-v1", prefix, prefix + self.plan["as_of"]))]
            for previous in self._previous_days:
                if previous <= through:
                    break
                saved = self.store.read(c, self.key(locator, previous))
                if saved and saved.get("reusable") and len(saved.get("files", [])) == 1 and saved["files"][0]["url"] == locator:
                    return saved["files"]
        return None

    def stored(self, locator: str, *, include_unresolved=False) -> list[dict] | None:
        if self.plan.get("refresh_sources") and not include_unresolved:
            return None
        with self.store.db.read() as c:
            saved = self.store.read(c, self.key(locator))
        return saved["files"] if saved and (saved["reusable"] or include_unresolved or self.plan.get("local_report_kind")) else None

    def recheck(self, kind: str, locator: str) -> None:
        """索引范围缺期时保存原响应作为证据，下次手动补缺重新请求这一段。"""
        self.check_writes()

        def mark(c, record, part):
            key = self.key(locator)
            saved = self.store.read(c, key)
            if saved and saved["reusable"]:
                revision = self.store.write(c, key, dict(saved, reusable=False))
                c.executemany("INSERT OR IGNORE INTO document_original VALUES (?,?)",
                              ((revision, ref["object_id"]) for ref in saved["files"]))

        if not self.change(kind, mark):
            raise invalid("当前下载任务已变更")

    def failed_page(self, kind: str, locator: str, raw: bytes, details: dict) -> None:
        """将失败响应单独关联到本股订单。正式目录读取只查已通过整段校验的键。"""
        self.check_writes()
        def retain(c, record, part):
            key = "report-page-failure:" + digest([self.plan["stock_id"], self.plan["as_of"], locator])
            if self.plan.get("structured"):
                evidence = dict(details, locator=locator, sha256=sha256(raw).hexdigest(), byte_length=len(raw), retrieved_at=now())
                record.setdefault("report_page_failures", {})[key] = self.store.write(c, key, evidence)
                return
            object_id = self.originals.put(raw, "application/octet-stream")
            evidence = dict(details, object_id=object_id, locator=locator, retrieved_at=now())
            revision = self.store.write(c, key, evidence)
            c.execute("INSERT OR IGNORE INTO document_original VALUES (?,?)", (revision, object_id))
            record.setdefault("report_page_failures", {})[key] = revision
        if not self.change(kind, retain):
            raise invalid("当前下载任务已变更")

    def split_total(self, locator: str) -> int | None:
        with self.store.db.read() as c:
            return self.store.read(c, "split:" + self.key(locator))

    def remember_split(self, kind: str, locator: str, total: int | None) -> None:
        """固定截至日的拆段线索只用于重试，子段仍逐页核验。"""
        self.check_writes()
        if not self.change(kind, lambda c, record, part: self.store.write(c, "split:" + self.key(locator), total)):
            raise invalid("当前下载任务已变更")

    def save(self, kind: str, locator: str, files: list[tuple[str, bytes]], media: str,
             *, reusable: bool = True) -> list[dict]:
        self.check_writes()
        refs = []

        def save(c, record, part):
            for url, raw in files:
                if self.plan.get("structured") and (media == "application/pdf" or raw.lstrip().startswith(b"%PDF-")):
                    raise invalid("结构化下载仅接受行情和披露索引")
                ref = dict(url=url, object_id=self.originals.put(raw, media))
                if kind == "capital":
                    ref["retrieved_at"] = now()
                refs.append(ref)
            revision = self.store.write(c, self.key(locator), dict(files=refs, reusable=reusable))
            c.executemany("INSERT OR IGNORE INTO document_original VALUES (?,?)",
                          ((revision, ref["object_id"]) for ref in refs))

        if not self.change(kind, save):
            raise invalid("当前下载任务已变更")
        return refs
