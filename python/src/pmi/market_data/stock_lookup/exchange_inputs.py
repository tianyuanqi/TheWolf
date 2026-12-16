"""单股任务内的交易所请求与已核对原件。复用既有额度、下载租约及内容寻址存储。"""

from collections.abc import Callable
from datetime import datetime
from hashlib import sha256
import json
from urllib.parse import urlsplit

from pmi.market_data import run_log
from pmi.market_data.storage.database import digest, now
from pmi.market_data.storage.originals import Originals
from .. import szse_archive
from .repository import StockRepository
from .sources import SHANGHAI, SourceRequests, StockError, StockSource, day, invalid

UNLIMITED = "unlimited"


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
                 change: Callable, check_writes: Callable[[], None], stop=None):
        self.store, self.source, self.plan = store, source, plan
        self._apply, self.check_writes = change, check_writes
        self.originals = Originals(store.db)
        self.requests = SourceRequests(stop, store=store, check_writes=check_writes)

    def change(self, kind, action):
        def checked(conn, record, part):
            self.check_writes()
            return action(conn, record, part)
        return self._apply(kind, checked)

    def fetch(self, kind: str, url: str, limit: int, *, json_body: dict | None = None,
              closing_shares: bool = False, pending=None) -> bytes:
        if self.plan.get("local_report_kind"):
            raise StockError("stock_material_unavailable", "本地尚缺这一段已核验目录或报告原件")
        self.source.check_url(url)
        if json_body is not None and url != "https://www.szse.cn/api/disc/announcement/annList":
            raise invalid("该来源未登记公告查询请求")
        host = urlsplit(url).hostname
        sid = self.plan["stock_id"]

        def reserve():
            if closing_shares and self.requests.capital_sends.get(sid, 0) >= SourceRequests.CAPITAL_LIMIT:
                raise StockError("stock_budget", "本单该股的股本请求已达上限")
            def count(c, record, part):
                if self.requests.stop is not None and self.requests.stop.is_set():
                    raise InterruptedError("下载已取消")
                count_request(record, self.plan)
            if not self.change(kind, count):
                raise invalid("当前下载任务已变更")
            if closing_shares:
                self.requests.capital_sends[sid] = self.requests.capital_sends.get(sid, 0) + 1
            run_log.event("source.send", host=host)

        def send():
            if json_body is not None:
                return self.source.read_url(url, limit, json_body=json_body)
            return self.source.read_url(url, limit)
        channel = "capital" if closing_shares else "disclosures" if kind in ("finance", "annual", "interim") else "default"
        with run_log.fields(asset=sid, kind=kind):
            if json_body is None and self.plan["max_requests"] == UNLIMITED and host in ("www.bse.cn", "static.sse.com.cn"):
                return self.requests.run(host, lambda: self.source.read_exchange_browser(url, limit, before_send=reserve), key=url, channel=channel)
            # 最后一次实发失败时保留真实网络原因，避免为已超出本单股本额度的下一次请求空等。
            remaining = SourceRequests.CAPITAL_LIMIT - self.requests.capital_sends.get(sid, 0) if closing_shares else 5
            return self.requests.run(host, send, reserve=reserve, attempts=max(1, remaining),
                                     key=(url, json.dumps(json_body, sort_keys=True)), channel=channel, pending=pending)

    def key(self, locator: str, as_of=None) -> str:
        channel = {"BJ": "bse-periodic", "SH": "sse-periodic", "SZ": "szse-periodic"}[self.plan["market"]]
        return "report-input:" + digest([self.plan["stock_id"], as_of or self.plan["as_of"], channel, locator])

    def historical(self, locator, through, *, price=False):
        """复用早前订单按同一地址完整保存的公告或行情分页。"""
        if not self.plan.get("structured"):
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
                if (saved and saved.get("reusable") and saved.get("files") and saved["files"][0]["url"] == locator
                        and (not price or len(saved["files"]) == 1)):
                    return saved["files"]
        return None

    def stored(self, locator: str, *, include_unresolved=False, price=False) -> list[dict] | None:
        if self.plan.get("refresh_sources") and not (include_unresolved or price):
            return None
        with self.store.db.read() as c:
            saved = self.store.read(c, self.key(locator))
        return saved["files"] if saved and (saved["reusable"] or include_unresolved or self.plan.get("local_report_kind")) else None

    def recheck(self, kind: str, locator: str) -> None:
        """索引范围缺期时保存原响应作为证据，下次手动补缺重新请求这一段。"""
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
        if not self.change(kind, lambda c, record, part: self.store.write(c, "split:" + self.key(locator), total)):
            raise invalid("当前下载任务已变更")

    def price_segments(self, basis: str, missing: set[str]):
        """从本股已核实的分段进度中找缺日，和任务日期无关。"""
        if not missing:
            return []
        prefix = f"price-segment:{self.plan['stock_id']}:{basis}:"
        with self.store.db.read() as c:
            records = []
            for (key,) in c.execute("SELECT key FROM state WHERE domain_id=? AND key GLOB ? ORDER BY key",
                                    ("stock-lookup-v1", prefix + "*")):
                start, end = key[len(prefix):].split(":")
                if any(start <= on <= end for on in missing):
                    records.append(self.store.read(c, key))
            return records

    def archive_cutoff(self):
        return szse_archive.saved_boundary(self.store, "tab1")

    def saved_price_origin(self, basis: str):
        prefix = f"price-segment:{self.plan['stock_id']}:{basis}:"
        with self.store.db.read() as c:
            row = c.execute("SELECT key FROM state WHERE domain_id=? AND key GLOB ? ORDER BY key LIMIT 1",
                            ("stock-lookup-v1", prefix + "*")).fetchone()
            if not row:
                return {}
            segment = self.store.read(c, row[0])
            return dict(segment["history"], first=segment["first"])

    def prior_price_files(self, url_prefix: str):
        """旧订单的键没有起止日期。从同一官方查询的文件回执中找可重新核对的原件。"""
        prefix = "exchange-usage:" + self.plan["stock_id"] + ":"
        with self.store.db.read() as c:
            days = [k[len(prefix):] for (k,) in c.execute(
                "SELECT key FROM state WHERE domain_id=? AND key BETWEEN ? AND ?",
                ("stock-lookup-v1", prefix, prefix + self.plan["as_of"]))]
            earlier = self.store.read(c, "download:" + self.plan["stock_id"]) or {}
            if earlier.get("as_of") and earlier["as_of"] <= self.plan["as_of"]:
                days.append(earlier["as_of"])
            if not days:
                return []
            records = c.execute("""
                SELECT s.key, url.atom, source.atom FROM state AS s
                JOIN document AS d ON d.id=s.revision
                JOIN node_edge AS files ON files.parent=d.root AND files.name='files'
                JOIN node_edge AS chunk ON chunk.parent=files.child
                JOIN node_edge AS item ON item.parent=chunk.child
                JOIN node_edge AS link ON link.parent=item.child AND link.name='url'
                JOIN node AS url ON url.id=link.child
                JOIN node_edge AS ref ON ref.parent=item.child AND ref.name='object_id'
                JOIN node AS source ON source.id=ref.child
                JOIN document_original AS saved ON saved.document_id=d.id AND saved.original_id=source.atom
                WHERE s.domain_id=? AND s.key GLOB 'report-input:*' AND substr(url.atom,1,length(?))=?
                ORDER BY url.atom, source.atom""", ("stock-lookup-v1", url_prefix, url_prefix))
            return sorted({(url, source) for key, url, source in records
                           if any(key == self.key(url, on) for on in days)})

    def save(self, kind: str, locator: str, files: list[tuple[str, bytes]], media: str,
             *, reusable: bool = True, price_segment=None, cached=False, archive_evidence=None) -> list[dict]:
        refs = []

        def save(c, record, part):
            for url, raw in files:
                if self.plan.get("structured") and (media == "application/pdf" or raw.lstrip().startswith(b"%PDF-")):
                    raise invalid("结构化下载仅接受行情和披露索引")
                ref = dict(url=url, object_id=self.originals.put(raw, media))
                if kind == "capital":
                    ref["retrieved_at"] = now()
                refs.append(ref)
            if not cached:
                revision = self.store.write(c, self.key(locator), dict(files=refs, reusable=reusable))
                c.executemany("INSERT OR IGNORE INTO document_original VALUES (?,?)",
                              ((revision, ref["object_id"]) for ref in refs))
            if archive_evidence is not None:
                cutoff, observed = archive_evidence
                szse_archive.save_boundary(self.store, c, "tab1", cutoff, locator, refs[0]["object_id"], observed)
            if price_segment:
                basis, rows, first, history, material = price_segment
                if material.originals:
                    material.retained.update(material.save_evidence(self.originals, ""))
                    material.originals.clear()
                key = f"price-segment:{self.plan['stock_id']}:{basis}:{rows[0]['date']}:{rows[-1]['date']}"
                prior = self.store.read(c, key) or {}
                stamp = prior.get("saved_at") if prior.get("rows") == rows else now()
                segment = self.store.write(c, key, dict(rows=rows, files=refs, first=str(first), history=history,
                                                        target=self.plan.get("price_day"), saved_at=stamp))
                # 与目标日分段一起提交，触发现有页面刷新一次。后续逐日补缺不反复重绘。
                if part and part.get("state") == "downloading" and rows[-1]["date"] == self.plan.get("price_day"):
                    part["count"] = len(rows)
                c.executemany("INSERT OR IGNORE INTO document_original VALUES (?,?)",
                              ((segment, ref["object_id"]) for ref in refs))
                c.executemany("INSERT OR IGNORE INTO document_original VALUES (?,?)",
                              ((segment, history[key]) for key in ("listing_object", "mapping_object") if key in history))

        if not self.change(kind, save):
            raise invalid("当前下载任务已变更")
        return refs
