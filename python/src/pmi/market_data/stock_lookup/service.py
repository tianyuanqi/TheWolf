"""股票搜索、自选与单股下载用例。浏览只读，分项验证和发布由本地服务完成。"""

from __future__ import annotations

import base64
from pmi.market_data.history_config import history_years
from datetime import date, datetime, timedelta
import logging
import sqlite3
from threading import Event, Thread, RLock
from time import time
from urllib.parse import urlsplit

from pmi.market_data import run_log, work
from pmi.market_data.storage import Database, StorageError
from pmi.market_data.storage.database import digest, now
from pmi.market_data.storage.documents import Documents
from pmi.market_data.storage.originals import Originals
from .repository import StockRepository
from .sources import SHANGHAI, SourceRequests, StockError, StockSource, day, decode, exchange_sessions, invalid, price_start, verify_material
from .market_sources import MarketDownload, Material, market_scope
from .exchange_inputs import UNLIMITED, ExchangeInputs, count_request
from .sse_reports import SseReports
from .bse_reports import BseReports
from .szse import SzseReports
from .bse_financial import needs_refresh as needs_bse_refresh
from .filing_tables import check_business_refresh, needs_bank_refresh
from .filing_coverage import REPORT_KINDS, FinanceFailure, pending_fields, rule_version
from .share_capital import verify_share_capital

_LOG = logging.getLogger(__name__)
ACTIVE = {"downloading", "checking"}


def periods(as_of: date) -> dict[str, str]:
    """用同一个上海观察日计算首次下载窗口，实际报告期以已公开的来源清单为准。"""
    return {
        "prices": f"{price_start(as_of)} 至 {as_of}（含成交量、成交额）",
        "finance": f"{as_of.year - history_years()}—{as_of.year-1} 完整年度及 {as_of.year} 年已披露各期",
        "annual": "截至 " + str(as_of) + " 最新已披露年报",
        "interim": "截至 " + str(as_of) + " 最新已披露中报",
    }


def parts_for(as_of: date, plan: dict | None) -> list[dict]:
    parts = []
    ranges = periods(as_of)
    capital = (plan or {}).get("parts", {}).get("capital")
    if capital:
        subject = "交易所总股数" if plan.get("structured") else "同权在外普通股数"
        ranges["capital"] = f"{capital['close_day']} 收盘的{subject}"
    for kind, period in ranges.items():
        spec = (plan or {}).get("parts", {}).get(kind, {})
        if kind == "prices" and spec.get("price_as_of"):
            end = day(spec["price_as_of"])
            period = f"{price_start(end)} 至 {end}（含成交量、成交额）"
        if kind in ("annual", "interim") and "period_end" in spec:
            period = spec["period_end"] + " 期末，" + spec["published_at"] + " 披露"
        parts.append(
            {
                "kind": kind,
                "state": "missing",
                "period": period,
                "source": spec.get("source"),
                "note": (plan or {}).get("issues", {}).get(kind),
                "object_id": None,
                "count": 0,
                "values": [],
            }
        )
    return parts


def plan_version(plan: dict) -> str:
    """本地范围沿用既有标识；涉及外部请求时一并固定来源、上限与授权期限。"""
    if "market" in plan:
        scope = ["local-stock-market", plan["stock_id"], plan["market"], plan["as_of"], history_years()]
        if plan.get("archived_reports"):
            return digest(["saved-report-extract", *scope, plan["parts"]])
        if plan.get("max_requests"):
            scope.extend([plan["parts"], plan["max_requests"], plan["valid_until"]])
        return digest(scope)
    return digest(plan)


def archived_reports(sid: str, record: dict | None) -> dict | None:
    """按既有回执来源构造零网络额度的补提范围，沿用原来的公开时点。"""
    if not record or record.get("source_mode") != "market":
        return None
    market = sid[-2:]
    label, provider = {"SH": ("上交所", "sse-periodic"), "SZ": ("深交所", "szse-periodic"),
                       "BJ": ("北交所", "bse-periodic")}[market]
    parts = {}
    for part in record["materials"]:
        kind, source = part["kind"], part.get("source")
        if kind in REPORT_KINDS and source:
            parts[kind] = dict(source=source)
            if record.get("report_providers", {}).get(kind) == provider or source == label + "公司公告及定期报告全文":
                parts[kind]["provider"] = provider
    if parts:
        return dict(stock_id=sid, market=market, as_of=record["as_of"], parts=parts, issues={},
                    max_requests=0, archived_reports=True, manual=bool(record.get("first_click_at")),
                    listing_catalog_date=record.get("listing_catalog_date"))


class StockLookup:
    """共用生命周期和目录。下方 PDF 分报告下载仅供旧资料入口。"""
    order_prefix = "download:"

    def __init__(self, database: Database, source: StockSource | None = None, check_writes=None, *, catalog_root=None):
        self.store = StockRepository(database)
        self.check_writes = check_writes or database.check
        self.source = source
        self.catalog_root = catalog_root
        self.pool = work.WorkerPool(max_workers=3, thread_name_prefix="stock-material")
        from .peer_download import PeerDownload
        self.peers = PeerDownload(self)
        from pmi.market_data.data_console import DataConsole
        from pmi.market_data.etf_query.download import EtfDownloads
        self.work_lock = RLock()
        self.running = set()
        self.console = DataConsole(self)
        self.etf_downloads = EtfDownloads(self.store, self.check_writes, enabled=source is not None,
                                          console_busy=self.console.updating)
        self.stop_event = Event()
        self.timer: Thread | None = None

    def start_schedule(self) -> None:
        """后台生命周期拥有唯一目录线程；未配置日更的服务不会联网。"""
        if self.timer is None and (self.catalog_root is not None or self.source is not None):
            self.timer = Thread(target=self._schedule, name="stock-catalog", daemon=True)
            self.timer.start()

    def _schedule(self) -> None:
        attempted = None
        while not self.stop_event.is_set():
            current = datetime.now(SHANGHAI)
            today = current.date().isoformat()
            if self.source:
                try:
                    self.etf_downloads.run_due(current)
                except (StockError, StorageError, ValueError, OSError) as exc:
                    _LOG.warning("ETF 盘后检查未完成（%s）", type(exc).__name__)
            due = self.catalog_root is not None or (self.source and self.source.daily_at
                                                     and current.strftime("%H:%M") >= self.source.daily_at)
            if due and attempted != today:
                attempted = today
                try:
                    self.refresh_if_due(current)
                except (StockError, StorageError, OSError, KeyError, ValueError, TypeError) as exc:
                    _LOG.warning("股票目录更新未完成，保留已有目录（%s）", type(exc).__name__)
            self.stop_event.wait(20)

    @work.active()
    def refresh_if_due(self, current: datetime) -> None:
        """正式模式当天首次运行即检查。旧离线资料目录仍可按配置时刻导入。"""
        if self.catalog_root is not None:
            from .daily import update_stock_catalog
            update_stock_catalog(self.catalog_root, self.store, stopping=self.stop_event.is_set,
                                 check_writes=self.check_writes)
            return
        if not self.source or not self.source.daily_at:
            return
        local = current.astimezone(SHANGHAI)
        if local.strftime("%H:%M") < self.source.daily_at:
            return
        with self.store.db.read() as c:
            if local.date().isoformat() in (
                self.store.read(c, "catalog-day"),
                self.store.read(c, "catalog-attempt"),
            ):
                return
        self.check_writes()
        try:
            batch = self.source.catalog(local.date())
            self.store.refresh(batch, local.date().isoformat())
        except StockError as exc:
            self.store.catalog_failed(local.date().isoformat(), exc.message)
            raise

    def close(self) -> None:
        self.stop_event.set()
        if self.timer:
            self.timer.join()
        self.console.close()
        self.etf_downloads.close()
        self.pool.shutdown(wait=True)

    def catalog(self, query, offset, *, include_etf):
        return self.store.search(query, offset, include_etf=include_etf)

    def quotes(self, ids, *, quick=False):
        from .watch_quotes import read_quotes
        return read_quotes(self, ids, quick=quick)

    def recent(self):
        with self.store.db.read() as c:
            return {"items": self.store.recent(c)}

    def record_visit(self, sid, request_id):
        return self.store.record_visit(sid, request_id)

    def set_favorite(self, sid, selected, request_id):
        return self.store.set_favorite(sid, selected, request_id)

    def read_etf(self, sid, **options):
        from ..etf_query.view import read_view
        # 在固定日值前读取任务状态，恰好在查询中完成时，页面还能再读一次最终版本。
        updating = self.console.updating(sid)
        view = read_view(self, sid, **options)
        if updating or self.console.updating(sid):
            view["job"] = dict(view["job"], active=True)
        return view

    def download_etf(self, sid, request_id, *, after_close=None):
        with self.store.db.read() as c:
            if sid not in self.store.etf_catalog(c)[1]:
                raise StockError("etf_not_found", "所选基金不在本地挂牌目录", 404)
        return self.etf_downloads.start(sid, request_id, after_close=after_close)

    def favorites(self) -> dict:
        with self.store.db.read() as c:
            return self.store.favorites(c)

    def research(self, sid, *, quarter_series=False):
        from .research import read_research
        return read_research(self, sid, quarter_series=quarter_series)

    def default_stock(self, *, include_etf: bool = False) -> dict | None:
        """只读同一套本地库，先按收藏再按浏览顺序寻找首个可展示详情。"""
        from .research import has_displayable_detail

        with self.store.db.read() as c:
            candidates = [*self.store.favorites(c)["items"], *self.store.recent(c)]
            checked = set()
            for stock in candidates:
                sid = stock["id"]
                if sid in checked:
                    continue
                checked.add(sid)
                if stock.get("kind") == "etf":
                    from pmi.market_data.etf_query.download import has_facts
                    if include_etf and has_facts(self.store, c, sid):
                        return stock
                    continue
                try:
                    if has_displayable_detail(self.research(sid)):
                        return stock
                except StockError as exc:
                    if exc.code != "stock_not_found":
                        raise
        return None

    def _plan(self, sid: str, record: dict | None) -> tuple[dict | None, str | None]:
        if not self.source:
            return None, "这套本地系统尚未配置获准的股票资料来源"
        pinned = record["as_of"] if record else None
        observed = datetime.now(SHANGHAI)
        today = observed.date()
        try:
            with self.store.db.read() as c:
                catalog = self.store.catalog_data(c)
                listed = bool(catalog.get("as_of")) and any(item["id"] == sid for item in catalog["stocks"])
            if record and (record.get("source_mode") == "market" or self._complete(record)):
                plan = market_scope(self.source.root, sid, today, pinned, hosts=self.source.hosts, catalog_member=listed)
                if self._complete(record) and not plan["parts"]:
                    return None, "已保存原件尚缺可展示字段，该期间暂无获准的补充来源"
            else:
                plan = self.source.plan(sid, today, pinned, catalog_member=listed)
            if plan.get("manual"):
                catalog_date = (record or {}).get("listing_catalog_date") or catalog.get("as_of")
                if catalog_date and catalog_date <= plan["as_of"]:
                    plan["listing_catalog_date"] = catalog_date
            if plan.get("manual"):
                closed = (record or {}).get("price_as_of")
                if closed is None:
                    until = day(plan["as_of"])
                    if until == today and observed.hour < 15:
                        until -= timedelta(days=1)
                    days = exchange_sessions(plan["market"], until - timedelta(days=21), until)
                    closed = days[-1] if days else None
                if closed:
                    if "prices" in plan["parts"]:
                        plan["parts"]["prices"]["price_as_of"] = closed
                    if "capital" in plan["parts"]:
                        plan["parts"]["capital"]["close_day"] = closed
                else:
                    for kind in ("prices", "capital"):
                        if plan["parts"].pop(kind, None):
                            plan["issues"][kind] = "交易日历尚未覆盖本次最近收盘日"
                    plan["registered"] = bool(plan["parts"])
            if "market" in plan and not plan["registered"]:
                return plan, plan.get("reason") or "该市场尚未配置获准的行情、财务和报告来源"
            return plan, None
        except StockError as exc:
            return None, exc.message
        except (OSError, ValueError, TypeError, KeyError):
            return None, "下载来源清单无法核对"

    @staticmethod
    def _complete(record: dict) -> bool:
        return bool(record["materials"]) and all(p["state"] == "ready" and p.get("coverage") != "partial"
                                                 for p in record["materials"])

    def _complete_detail(self, sid: str, record: dict) -> bool:
        if not self._complete(record):
            return False
        from .research import has_displayable_detail, read_research
        return has_displayable_detail(read_research(self, sid))

    @staticmethod
    def _offer_capital(record, plan):
        """旧手动下载记录在预览中增加待核项，只有再次点击才写入。"""
        if (record and plan and "capital" in plan["parts"]
                and not any(p["kind"] == "capital" for p in record["materials"])):
            capital = next(p for p in parts_for(day(plan["as_of"]), plan) if p["kind"] == "capital")
            capital.update(state="failed", note="该股尚未核实收盘日股本")
            return dict(record, materials=[*record["materials"], capital])
        return record

    def _download_record(self, c, key: str) -> dict | None:
        """已有正式原件可用新版提取器补提时，给出手动重试入口。"""
        record = self.store.read(c, key)
        if not record or record.get("source_mode") != "market":
            return record
        for part in record["materials"]:
            if (part["kind"] in REPORT_KINDS and part["state"] == "ready"
                    and record.get("extract_versions", {}).get(part["kind"]) != rule_version(part["kind"])):
                part.update(coverage="partial", note="已存原件可按当前规则补提，字段与期间覆盖待核")
            elif part["kind"] in REPORT_KINDS and part["state"] == "failed":
                part["coverage"] = "partial"
        if not key.endswith((".SH", ".BJ")):
            return record
        finance = next((p for p in record["materials"] if p["kind"] == "finance"), None)
        ref = record.get("receipts", {}).get("finance")
        if finance and finance["state"] in ("ready", "failed") and ref:
            try:
                proof = Documents(c).get(ref)
            except StorageError:
                return record
            extracts = proof.get("report_extracts", {}).values()
            if (proof.get("market") == "SH" and any(needs_bank_refresh(x) for x in extracts)
                    or proof.get("market") == "BJ" and proof.get("evidence", {}).get("source") == "北交所公司公告及定期报告全文"
                    and proof["evidence"].get("finance_versions")
                    and any(needs_bse_refresh(x) for x in extracts)):
                note = "已保存的财报可补提字段，点击重试后重新核对原件"
                finance.update(state="failed", note="；".join(filter(None, (finance.get("note"), note))))
        return record

    def _view(self, record: dict, enabled: bool, reason: str | None, plan_id: str | None = None) -> dict:
        """中断只影响尚未发布的项。查询过期任务只解释状态，不修库或发起重试。"""
        materials = [dict(p) for p in record["materials"]]
        with self.work_lock:
            alive = record["request_id"] in self.running
        if not alive and record.get("lease", 0) < time():
            for part in materials:
                if part["state"] in ACTIVE:
                    part.update(state="failed", note="上次下载中断，可重试此项")
        return {k: record[k] for k in ("stock", "as_of", "request_id")} | {
            "materials": materials,
            "enabled": enabled,
            "reason": reason,
            "plan_id": plan_id,
            "history_years": history_years(),
        }

    def details(self, sid: str) -> dict:
        with self.store.db.read() as c:
            stock = self.store.identity(c, sid)
            current_id, saved_id = self.store.stock_keys(c, sid)
            record = self._download_record(c, "download:" + saved_id)
        if record and not record.get("first_click_at") and self._complete_detail(sid, record):
            return self._view(dict(record, stock=stock), False, None)
        plan, reason = self._plan(current_id, record)
        record = self._offer_capital(record, plan)
        if record and self._complete_detail(sid, record):
            return self._view(dict(record, stock=stock), False, None)
        if record:
            if plan and plan["as_of"] != record["as_of"]:
                plan, reason = None, "重试需要与已保存资料同一截至日的来源清单"
            preview = dict(record, stock=stock)
        else:
            as_of = day(plan["as_of"]) if plan else datetime.now(SHANGHAI).date()
            preview = dict(stock=stock, as_of=str(as_of), request_id=None,
                           materials=parts_for(as_of, plan if reason is None else None))
        plan_id = plan_version(plan) if plan and reason is None else None
        view = self._view(preview, plan_id is not None, reason, plan_id)
        local = archived_reports(current_id, record) if self.source else None
        if local:
            view["local_plan_id"] = plan_version(local)
        return view

    def start(self, sid: str, request_id: str, expected_plan: str | None = None, report_kind: str | None = None) -> dict:
        """串行认领，正在执行的同股任务在同实例内始终去重。"""
        with self.work_lock:
            return self._claim(sid, request_id, expected_plan, report_kind)

    def _claim(self, sid: str, request_id: str, expected_plan: str | None, report_kind: str | None) -> dict:
        if not self.source:
            raise StockError("stock_source_unavailable", "单股资料来源尚未启用", 403)
        if report_kind is not None and report_kind not in (*REPORT_KINDS, "finance_index"):
            raise invalid("财报补查类别无效")
        index_only = report_kind == "finance_index"
        target = "finance" if index_only else report_kind
        operation = ["download", sid] + ([report_kind] if report_kind else [])
        with self.store.db.read() as c:
            stock = self.store.identity(c, sid)
            current_id, saved_id = self.store.stock_keys(c, sid)
            key = "download:" + saved_id
            receipt = self.store.read(c, "request:" + request_id)
            existing = self._download_record(c, key)
        if receipt == operation and existing:
            return self._view(dict(existing, stock=stock), True, None)
        if receipt is not None:
            raise StockError("stock_request_conflict", "请求标识已用于其他操作")
        if not report_kind and existing and not existing.get("first_click_at") and self._complete_detail(sid, existing):
            return self._view(dict(existing, stock=stock), False, None)
        plan, reason = self._plan(current_id, existing)
        existing = self._offer_capital(existing, plan)
        if not report_kind and existing and self._complete_detail(sid, existing):
            return self._view(dict(existing, stock=stock), False, None)
        if index_only:
            if not existing or not existing.get("period_checks") or not plan or "finance" not in plan["parts"]:
                raise invalid("该股没有可按当前来源补查的报告期间")
        elif report_kind:
            local = archived_reports(current_id, existing)
            if not local or report_kind not in local["parts"]:
                raise invalid("该股没有可按所选类别补提的已存市场资料")
            if expected_plan and plan and not reason and expected_plan == plan_version(plan):
                expected_plan = plan_version(local)
            plan, reason = local, None
        if not plan or reason:
            raise StockError("stock_source_unavailable", reason or "单股资料来源尚未启用")
        plan_id = plan_version(plan)
        if expected_plan and expected_plan != plan_id:
            raise StockError("stock_plan_changed", "下载范围或来源清单已变化，请重新读取并核对")
        if index_only:
            plan["review_periods"] = existing["period_checks"]
        elif report_kind:
            plan["local_report_kind"] = report_kind
        begin = False
        with self.store.transaction() as c:
            self.store.ensure_domain(c)
            receipt = self.store.read(c, "request:" + request_id)
            if receipt is not None and receipt != operation:
                raise StockError("stock_request_conflict", "请求标识已用于其他操作")
            record = self._offer_capital(self._download_record(c, key), plan)
            if not record:
                record = {
                    "stock": self.store.identity(c, sid),
                    "as_of": plan["as_of"],
                    "max_requests": plan.get("max_requests", 0),
                    "request_id": None,
                    "materials": parts_for(day(plan["as_of"]), plan),
                    "lease": 0,
                    "requests": 0,
                }
            if record["as_of"] != plan["as_of"]:
                raise StockError("stock_plan_changed", "重试需要与已保存资料同一截至日的来源清单")
            if not report_kind and existing and self._complete(existing) and record == existing and "market" in plan:
                # 旧原件已校验但五栏均无内容。在同一截至日补对应资料，旧引用仍然可读。
                for part in record["materials"]:
                    if part["kind"] in plan["parts"]:
                        old = record.setdefault("prior_objects", {}).setdefault(part["kind"], [])
                        if part["object_id"] not in old:
                            old.append(part["object_id"])
                        part.update(state="missing", object_id=None, values=[], count=0)
            hard = [p for p in record["materials"] if p["state"] != "ready"]
            partial = [p for p in record["materials"] if p.get("coverage") == "partial" and p["state"] == "ready"]
            unresolved = ([p for p in hard + partial if p["kind"] == target] if target else hard or partial)
            if not report_kind and not hard and any(p["kind"] == "finance" for p in partial):
                plan["review_periods"] = record.get("period_checks", [])
                plan["field_retry"] = not plan["review_periods"]
            if not receipt:
                busy = ((record["request_id"] in self.running or record["lease"] > time())
                        and any(p["state"] in ACTIVE for p in record["materials"]))
                if busy and record.get("report_action") != report_kind:
                    raise StockError("stock_download_busy", "该股正在处理其他资料，请在完成后补查")
                self.store.write(c, "request:" + request_id, operation)
                if unresolved and not busy:
                    if len(self.running) >= 3:
                        raise StockError("stock_download_busy", "已有三只股票正在下载，请稍后重试", 503)
                    record.update(request_id=request_id, lease=int(time()) + 120, report_action=report_kind)
                    if "market" in plan:
                        record["source_mode"] = "market"
                        if plan.get("manual"):
                            plan["retry_click"] = "first_click_at" in record
                            plan["first_click_at"] = record.setdefault("first_click_at", datetime.now(SHANGHAI).isoformat())
                            plan["observed_disclosures"] = record.get("observed_disclosures", [])
                            if plan["market"] == "BJ":
                                plan["listing_dates"] = record.get("listing_dates", {})
                        if plan.get("manual") and plan["parts"].get("prices", {}).get("price_as_of"):
                            record["price_as_of"] = plan["parts"]["prices"]["price_as_of"]
                        if plan.get("listing_catalog_date"):
                            record["listing_catalog_date"] = plan["listing_catalog_date"]
                        if plan["max_requests"] == UNLIMITED:
                            record["max_requests"] = UNLIMITED
                    planned = {p["kind"]: p for p in parts_for(day(plan["as_of"]), plan)}
                    for part in unresolved:
                        part.update(
                            state="downloading",
                            note=None,
                            source=planned.get(part["kind"], part)["source"],
                            period=planned.get(part["kind"], part)["period"],
                        )
                    self.store.write(c, key, record)
                    begin = True
            result = self._view(dict(record, stock=stock), True, None, plan_id)
        if begin:
            self.running.add(request_id)
            future = self.pool.submit(
                self._run, saved_id, request_id, [p["kind"] for p in unresolved],
                dict(plan, issuer=stock.get("name")) if "market" in plan else plan,
            )
            future.add_done_callback(lambda done: self._finished(request_id, done))
        return result

    def _finished(self, request_id, future):
        with self.work_lock:
            self.running.discard(request_id)
        if future.exception():
            _LOG.warning("股票资料后台任务中断（%s）", type(future.exception()).__name__)

    def _change(self, sid: str, request_id: str, kind: str, update, *, finish: bool = False) -> bool:
        with self.store.transaction() as c:
            key = "download:" + sid
            record = self.store.read(c, key)
            if not record or record["request_id"] != request_id:
                return False
            part = next(part for part in record["materials"] if part["kind"] == kind)
            if part["state"] == "ready":
                return False
            update(c, record, part)
            record["lease"] = (
                0
                if finish and not any(p["state"] in ACTIVE for p in record["materials"])
                else int(time()) + 120
            )
            revision = self.store.write(c, key, record)
            if part.get("object_id"):
                c.execute(
                    "INSERT OR IGNORE INTO document_original VALUES (?,?)", (revision, part["object_id"])
                )
            return True

    @SourceRequests.order()
    def _run(self, sid: str, request_id: str, kinds: list[str], plan: dict) -> None:
        """请求在写事务之外，各分项独立核对和保存。"""
        listing_folder = self.catalog_root / plan["listing_catalog_date"] if self.catalog_root and plan.get("listing_catalog_date") else None
        market = MarketDownload(self.source, plan, listing_folder=listing_folder) if "market" in plan else None
        local_kind = plan.get("local_report_kind")
        requests = SourceRequests(self.stop_event, store=self.store, check_writes=self.check_writes)
        if market and not plan.get("local_report_kind") and not {"finance", "annual", "interim"}.issubset(kinds):
            def index_checked(channel, index):
                added = self._reconcile_reports(sid, request_id, market, channel, index)
                kinds.extend(k for k in added if k not in kinds)
            market.index_checked = index_checked
        if market and any(p.get("provider") for p in plan["parts"].values()):
            market.inputs = ExchangeInputs(self.store, self.source, plan,
                                    lambda kind, update: self._change(sid, request_id, kind, update), self.check_writes, self.stop_event)
            reader = {"BJ": BseReports, "SH": SseReports, "SZ": SzseReports}[plan["market"]]
            market.remote = reader(plan["stock_id"], day(plan["as_of"]), market.inputs)
            market.remote.review_periods = plan.get("review_periods", ())
        if plan.get("manual"):
            # 先定位点击时可见的公告。深市长历史行情可能包含较多单日归档查询。
            kinds.sort(key=("annual", "interim", "finance", "prices", "capital").index)
            if "capital" in kinds and "prices" not in kinds:
                kinds.remove("capital")
                kinds.insert(0, "capital")
        for kind in kinds:
            try:
                self.check_writes()
                spec = plan["parts"].get(kind)
                if not spec:
                    raise StockError("stock_part_missing", plan["issues"].get(kind, "来源尚未提供此项资料"))

                def reserve(c, record, part):
                    part["state"] = "downloading"

                if not self._change(sid, request_id, kind, reserve):
                    return
                if kind == "capital":
                    self._verify_capital(sid, request_id, market, spec)
                    continue
                if market:
                    if local_kind and not spec.get("provider"):
                        self._restore_local_inputs(sid, market, kind)
                    if kind == "finance":
                        self._restore_finance(sid, market)
                    material = market.read(kind)
                else:
                    if "file" in spec:
                        raw = self.source.fetch(sid, spec)
                    else:
                        self.source.check_url(spec["url"])
                        host = urlsplit(spec["url"]).hostname
                        def count():
                            if not self._change(sid, request_id, kind, lambda c, job, part: count_request(job, plan)):
                                raise invalid("当前下载任务已变更")
                            run_log.event("source.send", host=host)
                        with run_log.fields(asset=sid, request=request_id, kind=kind):
                            raw = requests.run(host, lambda: self.source.fetch(sid, spec), reserve=count)
                    material = Material(raw, spec)
                raw, spec = material.raw, material.spec

                def checking(c, record, part):
                    part["state"] = "checking"
                    if kind in ("annual", "interim"):
                        part["period"] = f"{spec['period_end']} 期末，{spec['published_at']} 披露"

                if not self._change(sid, request_id, kind, checking):
                    return
                count, values = verify_material(raw, plan["stock_id"], kind, spec, day(plan["as_of"]))

                extracts = material.extracts
                if not market and kind in ("annual", "interim", "finance"):
                    from .research import extract_for
                    from .sources import decode
                    reports = (decode(raw)["rows"] if kind == "finance" else
                               [{"sha256":spec["sha256"], "date":spec["period_end"], "published_at":spec["published_at"]}])
                    for report in reports:
                        try:
                            extract = extract_for(self.source.root,plan["stock_id"],report.get("sha256"),
                                                  report["date"],report["published_at"])
                        except (StockError, StorageError, KeyError, ValueError, OSError, TypeError):
                            continue
                        if extract:
                            extracts[report["sha256"]] = extract

                def publish(c, record, part):
                    media = "application/pdf" if kind in ("annual", "interim") else "application/json"
                    originals = Originals(self.store.db)
                    object_id = originals.put(raw, media)
                    attachments = material.save_evidence(originals, object_id)
                    evidence = {
                        key: spec[key]
                        for key in (
                            "source",
                            "source_url",
                            "sha256",
                            "disclosure",
                            "disclosed",
                            "finance_gaps",
                            "pending_reports",
                            "period_checks",
                            "refresh_issues",
                            "index_issue",
                            "finance_versions",
                            "index_version",
                            "provider",
                            "dates",
                            "suspensions",
                            "listed_on",
                            "coverage_start",
                            "coverage_end",
                            "listing_evidence",
                        )
                        if key in spec
                    }
                    if market and kind in ("annual", "interim") and part["object_id"] == object_id:
                        old_ref = record.get("receipts", {}).get(kind)
                        if old_ref:
                            old = Documents(c).get(old_ref)["report_extracts"].get(object_id, {}).get("business", {})
                            check_business_refresh(old, extracts[object_id]["business"])
                    proof = Documents(c).put(
                        {
                            "stock_id": plan["stock_id"],
                            "kind": kind,
                            "as_of": plan["as_of"],
                            "retrieved_at": now(),
                            "report_extracts": extracts,
                            "evidence": evidence,
                            **({"market": plan["market"], "source_objects": attachments,
                                "shares": material.shares, "share_issue": material.share_issue,
                                "share_object": material.share_object}
                               if market else {}),
                        }
                    )
                    c.execute("INSERT OR IGNORE INTO document_original VALUES (?,?)", (proof, object_id))
                    c.executemany("INSERT OR IGNORE INTO document_original VALUES (?,?)",
                                  ((proof, ref) for ref in attachments))
                    record.setdefault("receipts", {})[kind] = proof
                    record.get("retained_business", {}).pop(kind, None)
                    if kind == "prices" and "capital" in plan["parts"] and spec.get("dates"):
                        target = spec["dates"][-1]
                        capital = next(p for p in record["materials"] if p["kind"] == "capital")
                        if capital["state"] == "ready" and target not in capital["period"]:
                            capital.update(state="checking", note=None, period=f"{target} 收盘的同权在外普通股数")
                            if "capital" not in kinds:
                                kinds.append("capital")
                    if plan.get("manual") and isinstance(market.remote, BseReports) and market.remote.listing_dates:
                        record["listing_dates"] = dict(market.remote.listing_dates)
                    if kind == "finance":
                        record.pop("withdrawn_finance_periods", None)
                        record.pop("financial_failures", None)
                        record["period_checks"] = sorted(spec.get("period_checks", {}))
                        if not local_kind:
                            self._publish_business_refresh(c, record, material)
                    if part["object_id"] and part["object_id"] != object_id:
                        prior = record.setdefault("prior_objects", {}).setdefault(kind, [])
                        if part["object_id"] not in prior:
                            prior.append(part["object_id"])
                    pending = {**spec.get("pending_reports", {}), **spec.get("refresh_issues", {})} if market and kind == "finance" else {}
                    notes = [f"{period} · {pending[period]}" for period in sorted(pending)]
                    if kind == "finance" and spec.get("index_issue"):
                        notes.append(spec["index_issue"])
                    material_state = "failed" if notes else "ready"
                    if market and kind in REPORT_KINDS:
                        if kind == "finance":
                            checks = spec.get("period_checks", {})
                            part["periods_to_check"] = sorted(checks)
                            if checks:
                                notes.append("公告索引待核 " + "、".join(sorted(checks)))
                            missing = {x["period"]: pending_fields(x.get("fields", {})) for x in extracts.values()}
                            periods_missing = [p for p, fields in missing.items() if fields]
                            if periods_missing:
                                last = max(periods_missing)
                                notes.append(f"{len(periods_missing)} 期有待补指标，{last} 待补" + "、".join(missing[last]))
                        else:
                            fields = pending_fields(extracts[object_id]["business"]["fields"])
                            if fields:
                                notes.append("待补字段 · " + "、".join(fields))
                        part["coverage"] = "partial" if notes else "complete"
                        record.setdefault("extract_versions", {})[kind] = rule_version(kind)
                        if spec.get("provider"):
                            record.setdefault("report_providers", {})[kind] = spec["provider"]
                    part.update(state=material_state, object_id=object_id, count=count, values=values,
                                note="；".join(notes) or None)

                self.check_writes()
                self._change(sid, request_id, kind, publish, finish=True)
            except (
                StockError,
                StorageError,
                sqlite3.Error,
                OSError,
                TypeError,
                ValueError,
                KeyError,
                AttributeError,
                IndexError,
                ArithmeticError,
            ) as exc:
                if isinstance(exc, StockError):
                    message = exc.message
                elif isinstance(exc, FileNotFoundError):
                    message = "此期间的来源文件暂时无法取得"
                else:
                    message = "资料未通过核对或保存失败"
                def failed(c, record, part):
                    part.update(state="failed", note=message)
                    if market and kind in REPORT_KINDS:
                        part["coverage"] = "partial"
                    if isinstance(exc, FinanceFailure):
                        record["financial_failures"] = exc.periods
                    if market and kind in ("annual", "interim"):
                        retained = record.setdefault("retained_business", {})
                        if part["object_id"] and market.report_versions.get(kind) == part["object_id"]:
                            retained[kind] = part["object_id"]
                        else:
                            retained.pop(kind, None)
                    if market and kind in market.report_periods:
                        part["period"] = market.report_periods[kind]

                self._change(sid, request_id, kind, failed, finish=True)

    def _verify_capital(self, sid, request_id, market, spec):
        target = spec["close_day"]
        with self.store.db.read() as c:
            record = self.store.read(c, "download:" + sid)
            prices = next((p for p in record["materials"] if p["kind"] == "prices" and p["state"] == "ready"), None)
            if prices:
                ref = record.get("receipts", {}).get("prices")
                proof = Documents(c).get(ref) if ref else {}
                if proof and (proof.get("stock_id") not in (sid, market.sid) or proof.get("kind") != "prices"):
                    raise invalid("已存行情回执与本股身份不符")
                dates = proof.get("evidence", {}).get("dates")
                if dates:
                    target = dates[-1]
                else:
                    raw = decode(Originals(self.store.db).get(prices["object_id"]))
                    if raw.get("stock_id") not in (sid, market.sid) or raw.get("kind") != "prices" or not raw.get("rows"):
                        raise invalid("旧行情原件缺少本股可核对的收盘日期")
                    target = raw["rows"][-1]["date"]
        if not self._change(sid, request_id, "capital", lambda c, record, part: part.update(
                period=f"{target} 收盘的同权在外普通股数", state="checking")):
            return
        check = verify_share_capital(market.sid, target, market.inputs)
        def finish(c, record, part):
            if part["object_id"] and part["object_id"] != check["object_id"]:
                prior = record.setdefault("prior_objects", {}).setdefault("capital", [])
                if part["object_id"] not in prior:
                    prior.append(part["object_id"])
            part.update(state="ready", note=None, count=1, object_id=check["object_id"])
        self._change(sid, request_id, "capital", finish, finish=True)

    @staticmethod
    def _publish_business_refresh(c, record: dict, material: Material) -> None:
        """财务补提已核验同一份年报或中报时，原子更新其经营摘录并沿用原件引用。"""
        if not material.refreshed_business:
            return
        docs = Documents(c)
        for part in record["materials"]:
            kind, version = part["kind"], part["object_id"]
            if kind not in ("annual", "interim") or part["state"] != "ready" or version not in material.refreshed_business:
                continue
            old = record["receipts"].get(kind)
            if not old:
                continue
            proof = docs.get(old)
            extract = proof.get("report_extracts", {}).get(version, {})
            previous = extract.get("business", {})
            fresh = material.refreshed_business[version]
            if (proof.get("stock_id") != record["stock"]["id"] or proof.get("as_of") != record["as_of"]
                    or proof.get("kind") != kind or proof.get("evidence", {}).get("sha256") != version
                    or not previous.get("net_income_breakdown") or previous.get("total") != fresh.get("total")
                    or not previous.get("income_original") or not fresh.get("income_original")):
                continue
            regions = [r for r in fresh["lines"] if r["dimension"] == "region"]
            known = [r for r in previous["lines"] if r["dimension"] == "region"]
            if not regions or any(r not in regions for r in known):
                continue
            added = [r for r in regions if r not in known]
            if not added:
                continue
            previous["lines"].extend(added)
            previous["notes"]["region"] = fresh["notes"].get("region", "")
            locations = {(r["name"], r["page"]) for r in added}
            previous["income_original"]["rows"].extend(r for r in fresh["income_original"]["rows"]
                                                       if (r["name"], r["page"]) in locations)
            if previous.get("fields") and fresh.get("fields"):
                previous["fields"]["region"] = fresh["fields"]["region"]
                missing = pending_fields(previous["fields"])
                part.update(coverage="partial" if missing else "complete",
                            note="待补字段 · " + "、".join(missing) if missing else None)
            new = docs.put(proof)
            c.execute("INSERT OR IGNORE INTO document_original SELECT ?, original_id FROM document_original WHERE document_id=?",
                      (new, old))
            record["receipts"][kind] = new

    def _reconcile_reports(self, sid, request_id, market, channel, index) -> list[str]:
        """补缺时已读到同股的新版本或更正，同时撤下受影响的旧展示，旧原件仍可按版本读取。"""
        reports, issues = index
        latest = {r["period_end"]: r for r in reports}
        added = []
        with self.store.transaction() as c:
            key = "download:" + sid
            record = self.store.read(c, key)
            if not record or record["request_id"] != request_id:
                return []
            for part in record["materials"]:
                kind = part["kind"]
                spec = market.plan["parts"].get(kind, {})
                if (kind == "prices" or part["state"] != "ready" or not spec or kind in issues
                        or channel != spec.get("provider")):
                    continue
                ref = record.get("receipts", {}).get(kind)
                if not ref:
                    continue
                proof = Documents(c).get(ref)["evidence"]
                if kind == "finance":
                    versions = proof.get("finance_versions", {})
                    changed = []
                    for end, filing in latest.items():
                        if day(end).year < market.cutoff.year - history_years():
                            continue
                        candidate = filing
                        if channel and not filing.get("issue"):
                            candidate = dict(filing, sha256=market.remote.saved_version(filing))
                        if filing.get("issue") or digest(candidate) != versions.get(end):
                            changed.append(end)
                    if not changed:
                        continue
                    record["withdrawn_finance_periods"] = changed
                    part.update(values=[], count=len(versions.keys() - set(changed)))
                else:
                    filing = next((r for r in reversed(reports) if r["kind"] == kind), None)
                    old = proof.get("disclosure", {})
                    if (not filing or filing["period_end"] < old.get("period_end", "")
                            or not filing.get("issue") and all(filing[k] == old.get(k) for k in
                                ("period_end", "published_at", "evidence", "sha256", "tables_sha256") if k in filing)):
                        continue
                    prior = record.setdefault("prior_objects", {}).setdefault(kind, [])
                    if part["object_id"] not in prior:
                        prior.append(part["object_id"])
                    part.update(object_id=None, values=[], count=0)
                part.update(state="downloading", note="披露目录有变更，正在核对报告版本")
                added.append(kind)
            if added:
                record["lease"] = int(time()) + 120
                self.store.write(c, key, record)
        return added

    def _restore_local_inputs(self, sid: str, market: MarketDownload, kind: str) -> None:
        """只按同股、同日、同类的已存收据恢复原件；已撤下的目录不得重新发布。"""
        with self.store.db.read() as c:
            record = self.store.read(c, "download:" + sid)
            ref = record.get("receipts", {}).get(kind)
            if not ref:
                return
            proof = Documents(c).get(ref)
            if (proof.get("stock_id") not in (sid, market.sid) or proof.get("as_of") != str(market.cutoff)
                    or proof.get("kind") != kind):
                raise invalid("已保存的补提收据与股票、截至日或资料类型不符")
            market.archive = Originals(self.store.db)
            market.archive_refs = set(proof["source_objects"]) | {proof["evidence"]["sha256"]}
            version = proof["evidence"].get("index_version")
            active_version = next(p["object_id"] for p in record["materials"] if p["kind"] == kind)
            if (version in market.archive_refs and active_version == proof["evidence"]["sha256"]
                    and not (kind == "finance" and record.get("withdrawn_finance_periods"))):
                market.archived_index = version

    def _restore_finance(self, saved_id: str, market: MarketDownload) -> None:
        """只重用同股已校验的财报版本。新披露索引逐期比对，旧版仍可回看。"""
        from .sources import decode

        with self.store.db.read() as c:
            record = self.store.read(c, "download:" + saved_id) or {}
            ref = record.get("receipts", {}).get("finance")
            if not ref:
                return
            proof = Documents(c).get(ref)
            evidence = proof["evidence"]
            if (not evidence.get("finance_versions") or proof["stock_id"] not in {market.sid, saved_id}
                    or proof.get("as_of") != str(market.cutoff)):
                return
            data = decode(Originals(self.store.db).get(evidence["sha256"]))
            if data.get("stock_id") != proof["stock_id"] or data.get("kind") != "finance":
                raise StockError("stock_cache_unreadable", "本地财报版本不能与已核验的证券身份核对")
            market.previous_finance = {
                r["date"]: (evidence["finance_versions"][r["date"]], r, proof["report_extracts"][r["sha256"]])
                for r in data["rows"]
            }
            market.previous_refresh = set(evidence.get("refresh_issues", {}))
            if market.remote and market.plan["parts"].get("finance", {}).get("provider") == "sse-periodic":
                market.remote.refresh_saved = any(needs_bank_refresh(v[2]) for v in market.previous_finance.values())
            if isinstance(market.remote, BseReports):
                market.remote.refresh_saved = any(needs_bse_refresh(v[2]) for v in market.previous_finance.values())
            if proof.get("shares") and proof.get("share_object") in proof.get("source_objects", []):
                market.previous_shares = (proof["shares"], proof["share_object"])

    def file(self, sid: str, kind: str, object_id: str) -> dict:
        """按证券和资料类别核对已校验原件，再读取内容寻址原件池。"""
        with self.store.db.read() as c:
            _, saved_id = self.store.stock_keys(c, sid)
            record = self.store.read(c, "download:" + saved_id)
            prior = (record or {}).get("prior_objects", {}).get(kind, [])
            if not record or (object_id not in prior and not any(
                p["kind"] == kind and p["object_id"] == object_id and
                (p["state"] == "ready" or (kind == "finance" and record.get("receipts", {}).get(kind))
                 or record.get("retained_business", {}).get(kind) == object_id)
                for p in record["materials"]
            )):
                raise StockError("stock_file_missing", "此股票没有对应的已校验资料", 404)
        raw = Originals(self.store.db).get(object_id)
        return {
            "stock_id": sid,
            "kind": kind,
            "object_id": object_id,
            "media_type": "application/pdf" if kind in ("annual", "interim") else "application/json",
            "content": base64.b64encode(raw).decode("ascii"),
        }
