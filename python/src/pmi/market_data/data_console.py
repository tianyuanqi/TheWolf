"""数据控制台的只读预览、手动任务以及逐项重试。"""
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager
from datetime import date, datetime, timedelta
import hmac
import json
from secrets import token_bytes
import logging
from pathlib import Path
from threading import Event, RLock
from time import time

from .data_console_inventory import CALENDAR_PENDING, INTEGRITY_PENDING, ETF_FIELDS, ETF_KINDS, STOCK_KINDS, InventoryInputs, etf_materials, inventory, storage_bytes
from .etf_flow.model import FlowError
from .etf_query.history import trading_dates, window
from .etf_query.fact_selection import display_facts
from .etf_query.download import RETRY_CODES, daily_changes, issue_text, load_fact_rows, save_batch
from .stock_lookup.exchange_capital import issued_figure
from .storage.originals import Originals
from .storage.documents import Documents
from .storage.database import CommitUncertain, digest
from .stock_lookup.price_segments import PriceGap
from .stock_lookup.repository import DOMAIN
from .stock_lookup.mairui_finance import edition_key
from .stock_lookup.mairui_quota import legacy_used, read_certificates
from .stock_lookup.peer_quotes import latest_closed
from .stock_lookup.price_update import price_fill_dates, publish_prices
from .stock_lookup.sources import SHANGHAI, SourceRequests, StockError
from .storage import StorageError

LOG = logging.getLogger(__name__)
OPEN = {"queued", "running"}
UNFINISHED = {"failed", "paused"}
PREFIX = "console-run:"
ITEM = "console-item:"
PRICE_KINDS = {"price", "shares"}


def selection(assets, sid, kinds, now=None):
    selected = []
    calendar = {}
    for asset in assets:
        if not asset["cached"] or sid and sid != asset["id"]:
            continue
        stock = asset["kind"] == "stock"
        for kind in STOCK_KINDS if stock else ETF_KINDS:
            if kind not in kinds:
                continue
            market = asset["id"][-2:] if stock else "ETF"
            if kind != "finance" and now:
                if market not in calendar:
                    try:
                        latest_closed(market, now) if stock else window(now, None)
                        calendar[market] = True
                    except (StockError, FlowError):
                        calendar[market] = False
                part = asset["materials"].get(kind, {})
                if not calendar[market] or any(flag in part.get("issue", "") for flag in (CALENDAR_PENDING, INTEGRITY_PENDING)):
                    continue
            selected.append((asset, kind))
    return selected


def descriptor(certificate):
    return (dict(alias=certificate.alias, account=certificate.account) if certificate else None)


class DataConsole:
    def __init__(self, lookup, *, clock=None):
        self.lookup = lookup
        self.store = lookup.store
        self.clock = clock or (lambda: datetime.now(SHANGHAI))
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="data-console")
        self.lock = RLock()
        self.stop = Event()
        self.active = None
        self.preview_key = token_bytes(32)
        self.disk = None
        self.disk_at = None

    def measure_storage(self):
        local = Path(__file__).resolve().parents[4] / ".local-data"
        source = self.lookup.source
        roots = [self.store.db.root, self.lookup.catalog_root]
        if source:
            roots.append(source.root)
            if source.root.is_relative_to(local):
                roots.append(local)
        try:
            self.disk = storage_bytes(roots)
            self.disk_at = self.clock().isoformat()
        except OSError:
            LOG.info("数据控制台的本地占用暂未盘点成功")

    def start_inventory(self):
        self.pool.submit(self.measure_storage)

    def close(self):
        self.stop.set()
        self.pool.shutdown(wait=True, cancel_futures=True)

    def _certificates(self):
        try:
            result = read_certificates(self.lookup.source)
        except StockError as error:
            return (), None, error.message
        return *result, ""

    def _runs(self, c):
        # 同一读事务固定全部订单指针，批量解码共用的文档节点，保留原排序。
        heads = c.execute("""SELECT key,revision FROM state
            WHERE domain_id=? AND (key GLOB ? OR key GLOB ?) ORDER BY key""",
            (DOMAIN, PREFIX + "*", ITEM + "*")).fetchall()
        values = Documents(c).get_many([row[1] for row in heads])
        runs, grouped = [], {}
        for key, revision in heads:
            record = values[revision]
            if key.startswith(PREFIX):
                runs.append(record)
            else:
                grouped.setdefault(record["run"], []).append(record)
        runs.sort(key=lambda run: (run["started"], run["id"]), reverse=True)
        for run in runs:
            items = grouped.get(run["id"], [])
            interrupted = run["id"] != self.active and any(item["status"] in OPEN for item in items)
            if interrupted:
                for item in items:
                    if item["status"] == "queued":
                        item.update(status="failed", unstarted=True, note="任务中断，本项未发送")
                    elif item["status"] == "running":
                        item.update(status="failed", uncertain=True, note="任务中断，发送或入库结果待核，请先核对原记录")
            for item in items:
                field = ("allowed_tables" if item["kind"] == "finance" else
                         "price_window" if item["kind"] in PRICE_KINDS else "fund_window")
                if field not in item and item["status"] in UNFINISHED:
                    # 旧单仍可查看或查回执，但无法从今日目录倒推当时允许的范围。
                    item.update(requires_preview=True, note=item["note"] + " · 旧任务缺少范围明细，请重新预览")
            yield run, items

    @staticmethod
    def _latest(runs):
        result = {}
        for _, items in runs:
            for item in items:
                result.setdefault((item["asset"], item["kind"]), item)
        return result

    def _missing_capital(self, inputs, item):
        target = item.get("capital_date")
        if not target:
            return False
        sid = item["asset"]
        saved = inputs.read(None, f"api-total-shares:{sid}:{target}")
        return issued_figure(saved, sid, target, read_original=Originals(self.store.db).get).value is None

    def _assets(self, inputs, now, latest):
        assets = inventory(inputs, now)
        for asset in assets:
            for kind, part in asset["materials"].items():
                item = latest.get((asset["id"], kind))
                if item and item["status"] in UNFINISHED and (
                        part["gaps"] or not part["count"] or item["status"] == "paused" or self._missing_capital(inputs, item)):
                    part["issue"] = "；".join(dict.fromkeys(filter(None, (part["issue"], item["note"]))))
                part["paused"] = bool(item and item["status"] == "paused")
        return assets

    def _retry_items(self, run, items, latest, assets, certificate, inputs, billing_day):
        result = []
        for item in items:
            pair = item["asset"], item["kind"]
            asset = assets.get(item["asset"])
            if (item.get("uncertain") or item.get("requires_preview") or item["status"] not in UNFINISHED
                    or not asset or not asset["cached"]
                    or latest[pair]["run"] != run["id"]):
                continue
            coverage = asset["materials"].get(item["kind"], {})
            if item.get("capital_date") and not self._missing_capital(inputs, item) and not coverage.get("gaps"):
                continue
            if any(flag in coverage.get("issue", "") for flag in (CALENDAR_PENDING, INTEGRITY_PENDING)):
                continue
            if (not item.get("unstarted") and not item.get("capital_date") and item.get("gaps") and coverage.get("count")
                    and not coverage.get("issue") and not set(item["gaps"]).intersection(coverage["gaps"])):
                continue
            if item["kind"] == "finance" and (not certificate or
                    certificate.balance(inputs, None, billing_day)["remaining"] <= legacy_used(inputs, None, billing_day)):
                continue
            result.append((asset, item["kind"], item))
        return result

    def _public_run(self, run, items, latest, assets, certs, inputs, day):
        public = {k: run[k] for k in ("id", "title", "started", "certificate")}
        certificate = certs.get(run["certificate_key"])
        public["items"] = [{k: item[k] for k in ("asset", "name", "kind", "status", "note", "dates", "used", "reused") if k in item}
                           for item in items]
        public["used"] = sum(item["used"] for item in items)
        public["active"] = any(item["status"] in OPEN for item in items)
        public["retry"] = bool(self._retry_items(run, items, latest, assets, certificate, inputs, day))
        public["waiting"] = bool(not public["retry"] and any(
            item["kind"] == "finance" and item["status"] == "paused"
            and latest[(item["asset"], item["kind"])]["run"] == run["id"] for item in items))
        return public

    def snapshot(self):
        now = self.clock().astimezone(SHANGHAI)
        billing_day = now.date().isoformat()
        certificates, current, notice = self._certificates()
        certs = {cert.key: cert for cert in certificates}
        with self.store.db.read(purpose="console_snapshot") as c:
            runs = list(self._runs(c))
            latest = self._latest(runs)
            inputs = InventoryInputs(self.store, c)
        rows = self._assets(inputs, now, latest)
        assets = {row["id"]: row for row in rows}
        return dict(day=billing_day, disk_bytes=self.disk, disk_at=self.disk_at,
                    certificates=[dict(cert.balance(inputs, None, billing_day), current=cert == current)
                                  for cert in certificates], certificate_notice=notice,
                    legacy_used=legacy_used(inputs, None, billing_day), assets=rows,
                    runs=[self._public_run(run, items, latest, assets, certs, inputs, billing_day)
                          for run, items in runs])

    def _finance_progress(self, c, sid, today, latest):
        item = latest.get((sid, "finance"), {})
        if item.get("status") in UNFINISHED and item.get("finance_cutoff") == today:
            return item
        job = self.store.read(c, "api-job:" + sid) or {}
        clicked = job.get("first_click_at")
        partial = any(part["kind"] == "finance" and (
            part["state"] == "failed" or part.get("coverage") == "partial") for part in job.get("materials", []))
        if partial and clicked and job.get("as_of") == today:
            from .stock_lookup.mairui_finance import TABLES
            completed = []
            for table in TABLES:
                record = self.store.read(c, f"api-mairui:{sid}:{table}") or {}
                if record.get("click") == clicked and record.get("checked") and record.get("windows"):
                    completed.append(table)
            return {"completed_tables": completed}
        return {}

    def _plan_items(self, c, rows, sid, kinds, now, current, latest, scope):
        """预览与受理共用同一读时点的明细，签名包含无行情窗口的资料。"""
        today = now.date().isoformat()
        pairs = sorted(selection(rows, sid, kinds, now), key=lambda pair: (pair[0]["id"], pair[1]))
        windows = self._price_windows(c, pairs, now, scope)
        selected, costs = [], 0
        funds = self.store.etf_catalog(c)[1]
        for asset, kind in pairs:
            key = asset["id"]
            detail = {}
            if kind == "finance":
                prior = self._finance_progress(c, key, today, latest)
                completed = sorted(prior.get("completed_tables", ()))
                plan = dict(as_of=today, first_click_at=now.isoformat(), refresh_sources=True,
                            completed_tables=completed)
                existing, _, pending = self.lookup.financial_plan(c, key, plan)
                allowed = {k: self.lookup.table_start(existing[k], first, plan["revisions"].get(k, {}).values()) for k, first in pending}
                costs += len(allowed)
                detail.update(finance_cutoff=today, completed_tables=completed, allowed_tables=allowed,
                              allowed_versions={k: digest(existing[k] or {}) for k in allowed}, revisions=plan["revisions"])
            elif (key, kind) in windows:
                detail["price_window"] = windows[key, kind]
            else:
                job = self.store.read(c, "etf-job:" + key) or {}
                fund = funds[key]
                start, end = window(now, fund.get("established"), job.get("start"))
                part = asset["materials"].get(kind, {})
                detail["fund_window"] = dict(first=start, last=end, public=today, manager=fund.get("manager"),
                                             gaps=sorted(part.get("gaps", ())), latest=part.get("last"))
            selected.append((asset, kind, detail))
        cert = current if "finance" in kinds else None
        message = [sid, sorted(set(kinds)), scope, cert.key if cert else None, costs,
                   [(asset["id"], kind, detail) for asset, kind, detail in selected]]
        signature = hmac.digest(self.preview_key, json.dumps(message, sort_keys=True).encode(), "sha256").hex()
        notes = []
        names = dict(income="利润表", capital="股本", balance="资产负债表", cashflow="现金流量表",
                     pershareindex="每股指标", dividends="分红")
        for asset, kind, detail in selected:
            if kind == "finance":
                tables = "、".join(f"{names[k]}自 {first}" for k, first in detail["allowed_tables"].items())
                notes.append(f'{asset["name"]} {asset["id"]} · 财报截至 {today} · {tables or "已核对分表"}')
            elif "fund_window" in detail:
                span = detail["fund_window"]
                label = "ETF 净值" if kind == "nav" else "ETF 持仓"
                notes.append(f'{asset["name"]} {asset["id"]} · {label} · {span["first"]} 至 {span["last"]} · 披露截至 {today}')
        value = dict(scope_notes=notes, assets=len({asset["id"] for asset, _ in pairs}), items=len(pairs), estimated=costs,
                     certificate=cert.balance(self.store, c, today) if cert and costs else None,
                     legacy_used=legacy_used(self.store, c, today) if costs else 0,
                     price_windows=list(windows.values()), preview_id=signature)
        return value, selected

    def _price_windows(self, c, pairs, now, scope):
        windows = {}
        funds = self.store.etf_catalog(c)[1]
        fund_windows = {}
        for asset, kind in pairs:
            sid = asset["id"]
            if kind not in PRICE_KINDS:
                continue
            if asset["kind"] == "stock":
                first, target, gaps, total = price_fill_dates(self.store, c, sid, now, scope)
            else:
                coverage = asset["materials"].get(kind, {})
                if sid not in fund_windows:
                    job = self.store.read(c, "etf-job:" + sid) or {}
                    fund_windows[sid] = window(now, funds.get(sid, {}).get("listed_on"), job.get("start"))
                first, target = fund_windows[sid]
                if ETF_FIELDS.keys() <= asset["materials"].keys():
                    gaps = {on for on in coverage["gaps"] if first <= on <= target}
                else:
                    gaps = set(trading_dates(first, target)) if first <= target else set()
                first = min(first, target)
                total = len(gaps)
                if scope == "daily":
                    previous = coverage.get("last")
                    start = date.fromisoformat(previous) if previous else date.fromisoformat(target)
                    if previous not in gaps:
                        start += timedelta(days=1)
                    first = max(first, min(start.isoformat(), target))
                    gaps = {on for on in gaps if on >= first}
            windows[(sid, kind)] = dict(asset=sid, name=asset["name"], kind=kind, first=first,
                                        last=target, missing=sorted(gaps), earlier=total-len(gaps))
        return windows

    @contextmanager
    def _planning(self, now, sid, request_id=None):
        """盘点在事务外运行。进入最终事务后核对版本，期间有人提交就丢弃旧盘点。"""
        db = self.store.db
        for _ in range(2):
            with db.watch_changes() as unchanged:
                with db.read(purpose="console_plan_inputs") as c:
                    # 已受理的原单只核对意图，不要求今天的资料仍可重新计算。
                    replay = request_id and self.store.read(c, PREFIX + request_id)
                    prepare = not replay and not (request_id and (self.active or self.stop.is_set()))
                    if prepare:
                        runs = list(self._runs(c))
                        latest = self._latest(runs)
                        inputs = InventoryInputs(self.store, c, sid)
                if prepare:
                    rows = self._assets(inputs, now, latest)
                transaction = self.store.transaction() if request_id else db.read(purpose="console_preview")
                with transaction as c:
                    if request_id:
                        # 写事务已经开始，先复核原单，避免重复提交被版本变化拦住。
                        if self.store.read(c, PREFIX + request_id) or self.active or self.stop.is_set():
                            yield c, None, None, None, None
                            return
                    else:
                        c.execute("SELECT 1 FROM state LIMIT 1").fetchone()
                    if prepare and unchanged():
                        yield c, runs, latest, inputs, rows
                        return
        raise StockError("console_busy", "盘点期间本地资料持续更新，未创建任务，请稍后重新预览")

    def preview(self, sid, kinds, scope="daily"):
        now = self.clock().astimezone(SHANGHAI)
        _, current, _ = self._certificates()
        with self._planning(now, sid) as (c, _, latest, _, rows):
            return self._plan_items(c, rows, sid, kinds, now, current, latest, scope)[0]

    def start(self, request_id, intent):
        self.lookup.check_writes()
        with self.lock:
            now = self.clock().astimezone(SHANGHAI)
            today = now.date().isoformat()
            certificates, current, _ = self._certificates()
            certs = {cert.key: cert for cert in certificates}
            with self._planning(now, intent.get("asset"), request_id) as (c, runs, latest, inputs, rows):
                previous = self.store.read(c, PREFIX + request_id)
                if previous:
                    if previous["intent"] != intent:
                        raise StockError("console_conflict", "此请求标识已用于其他更新")
                    return {"id": request_id}
                if self.active or self.stop.is_set():
                    raise StockError("console_busy", "已有更新任务正在执行")
                assets = {asset["id"]: asset for asset in rows}
                if "retry" in intent:
                    found = next(((run, items) for run, items in runs if run["id"] == intent["retry"]), None)
                    if not found:
                        raise StockError("console_run_missing", "没有找到这次更新记录", 404)
                    original, items = found
                    current = certs.get(original["certificate_key"])
                    selected = self._retry_items(original, items, latest, assets, current, inputs, today)
                    if not selected and any(item.get("requires_preview") for item in items):
                        raise StockError("console_plan_changed", "原任务的范围无法沿用，请重新预览")
                    title = "只重试未完成项"
                else:
                    sid = intent.get("asset")
                    scope = intent.get("price_scope", "daily")
                    preview, selected = self._plan_items(c, rows, sid, intent["kinds"], now, current, latest, scope)
                    if not hmac.compare_digest(preview["preview_id"], intent["preview_id"]):
                        raise StockError("console_plan_changed", "预览或当前证书已变化，请核对新范围后再开始")
                    label = "补齐历史" if scope == "history" else "日常补缺"
                    title = label + (" · " + selected[0][0]["name"] if sid and selected else " · 全部已缓存标的")
                if not selected:
                    raise StockError("console_empty", "目前没有可执行的更新项")
                # 同一任务固定证书。只含其他来源时，仍保留原来的重试归属给历史任务。
                uses_finance = any(kind == "finance" for _, kind, _ in selected)
                label = descriptor(current) if uses_finance else None
                run = dict(id=request_id, started=now.isoformat(), title=title, intent=intent,
                           certificate=label, certificate_key=current.key if label else None)
                self.store.ensure_domain(c)
                self.store.write(c, PREFIX + request_id, run)
                pending = []
                for asset, kind, prior in selected:
                    sid = asset["id"]
                    item = dict(run=request_id, asset=sid, name=asset["name"], kind=kind, status="queued",
                                note="", used=0, dates=[], gaps=asset["materials"].get(kind, {}).get("gaps", []),
                                completed_tables=prior.get("completed_tables", []),
                                finance_cutoff=prior.get("finance_cutoff", today))
                    item.update({key: prior[key] for key in ("allowed_tables", "allowed_versions", "fund_window", "revisions") if key in prior})
                    item["first_click_at"] = prior.get("first_click_at", now.isoformat())
                    planned = prior.get("price_window")
                    if planned:
                        item.update(price_window=planned, gaps=planned["missing"], reused=0)
                    self._write_item(c, item)
                    pending.append(item)
            self.active = request_id
            try:
                future = self.pool.submit(self._execute, pending, current, now)
            except RuntimeError:
                self._settle_batch(pending, "调度失败")
            else:
                future.add_done_callback(lambda done: self._observe(done, pending))
        return {"id": request_id}

    @staticmethod
    def _item_key(item):
        return f"{ITEM}{item['run']}:{item['asset']}:{item['kind']}"

    def _write_item(self, c, item):
        self.store.write(c, self._item_key(item), item)

    def _save_item(self, item):
        with self.store.transaction() as c:
            self._write_item(c, item)

    def _observe(self, done: Future, pending: list[dict]) -> None:
        """接收线程池结果，只有持久化完成或已明确中断后才释放批次。"""
        error = None if done.cancelled() else done.exception()
        if error:
            LOG.warning("控制台批次未完成 (%s)", type(error).__name__)
        if error or done.cancelled() or any(item["status"] in OPEN for item in pending):
            self._settle_batch(pending, "任务中断" if not error else "任务状态保存失败")
        else:
            with self.lock:
                self.active = None

    def _settle_batch(self, pending: list[dict], reason: str) -> None:
        """只补已知的本地状态，不重放网络。持续不可写时由读端明确区分未发与待核。"""
        def settle(c):
            for item in pending:
                saved = self.store.read(c, self._item_key(item))
                if not saved or saved["status"] not in OPEN:
                    continue
                if item.get("finished"):
                    self._write_item(c, item)
                elif saved["status"] == "queued" or not item.get("started"):
                    self._write_item(c, dict(saved, status="failed", unstarted=True, note=reason + "，本项未发送"))
                else:
                    self._write_item(c, dict(saved, status="failed", uncertain=True, note=reason + "，发送或入库结果待核"))
        try:
            self.store.save_response(settle)
        except Exception as error:
            LOG.warning("批次状态暂不可确认 (%s)", type(error).__name__)
        finally:
            with self.lock:
                self.active = None

    @SourceRequests.order()
    def _execute(self, pending, certificate, now):
        for item in pending:
            if self.stop.is_set():
                return
            item["status"] = "running"
            self._save_item(item)
            item["started"] = self.clock().isoformat()
            try:
                self.lookup.check_writes()
                sid = item["asset"]
                with self.store.db.read() as c:
                    fund = self.store.etf_catalog(c)[1].get(sid)
                if fund is not None:
                    self._update_etf(item, fund, now)
                elif item["kind"] in STOCK_KINDS:
                    self._update_stock(item, certificate, now)
                else:
                    raise StockError("console_etf_unavailable", "这只基金已不在当前挂牌目录，保留本地资料")
            except CommitUncertain:
                # 已发出请求但事务结果未知。由整批收尾读取持久状态，不能直接再发。
                raise
            except StockError as error:
                if error.code == "console_plan_changed":
                    item["requires_preview"] = True
                item.update(status="paused" if error.code == "stock_budget" else "failed", note="；".join(filter(None, (error.message, item.get("capital_issue")))))
            except Exception as error:
                LOG.warning("数据控制台项目未完成 %s %s (%s)", item["asset"], item["kind"], type(error).__name__)
                local = isinstance(error, StorageError)
                note = "本地保存未完成，可重试" if local else "来源响应未通过核对，可重试"
                bounds = item.get("price_window") or {}
                dates = item.get("gaps") or [now.date().isoformat()]
                item.setdefault("issues", []).append(dict(asset=item["asset"], kind=item["kind"],
                    first=bounds.get("first", min(dates)), last=bounds.get("last", max(dates)),
                    source="本地资料库" if local else "标的已配置来源", stage="save" if local else "parse",
                    code="save_failed" if local else "request_failed", reason=note))
                item.update(status="failed", note=note)
            item["finished"] = self.clock().astimezone(SHANGHAI).isoformat()
            self._save_item(item)

    def _update_stock(self, item, certificate, now):
        sid = item["asset"]
        with self.lookup.work_lock:
            with self.store.db.read() as c:
                job = self.store.read(c, "api-job:" + sid) or {}
                if job.get("request_id") in self.lookup.running or job.get("lease", 0) > time():
                    raise StockError("console_stock_busy", "个股页正在更新这只股票，可稍后重试")
            self.lookup.console_updates.add(sid)
        try:
            if item["kind"] == "price":
                self._update_stock_price(item, now)
                return
            self._update_finance(item, certificate, now)
        finally:
            with self.lookup.work_lock:
                self.lookup.console_updates.discard(sid)

    def _update_stock_price(self, item, now):
        sid = item["asset"]
        planned = item.get("price_window")
        bounds = (planned["first"], planned["last"]) if planned else None
        checked = False
        def check_capital(bar):
            nonlocal checked
            checked = True
            target = bar["date"]
            try:
                capital = self.lookup.prepare_daily_capital(sid, now, bar)
            except StockError as error:
                item.update(capital_date=target, capital_issue=f"{target} 总股本待补 · {error.message}")
                return
            if not capital:
                return

            def save_capital(c):
                self.lookup.check_writes()
                revision = self.store.write(c, f"api-total-shares:{sid}:{target}", capital)
                c.executemany("INSERT OR IGNORE INTO document_original VALUES (?,?)",
                              ((revision, ref["object_id"]) for ref in capital["sources"]))
                self._write_item(c, dict(item, note=f"已补入 {target} 交易所总股本"))
            self.store.save_response(save_capital, self.stop)
            item["capital_saved"] = target

        try:
            update = self.lookup.prepare_daily_price(sid, now, window=bounds, on_target=check_capital,
                                                    allowed_dates=planned["missing"] if planned else None)
        except PriceGap as gap:
            if not planned:
                raise
            item.update(dates=gap.saved_dates, reused=gap.reused)
            if any(bounds[0] <= on <= bounds[1] for on in gap.preview["missing"]) or not checked:
                raise
            note = f"本次区间已核齐，整段行情待发布，历史仍缺 {len(gap.preview['missing'])} 日"
            item.update(status="failed" if item.get("capital_issue") else "updated" if item["dates"] else "current",
                        note="；".join(filter(None, (note, item.get("capital_issue")))))
            return
        status = "updated" if update.days else "current"
        note = ""
        if update.days and not update.added_days:
            note = "复用已核实的行情并发布"
        elif not update.days:
            note = "本次行情区间已核齐，检查无新增"
        saved = dict(dates=list(update.added_days), reused=update.reused, note=note)
        def save_prices(c):
            self.lookup.check_writes()
            publish_prices(self.store, c, sid, update)
            self._write_item(c, dict(item, **saved))
        self.store.save_response(save_prices, self.stop)
        item.update(saved)
        if planned and planned["last"] != update.quote["through"]:
            raise StockError("console_price_date", "尚无本次目标日的已核实收盘价")
        if not checked:
            check_capital(update.quote["data"]["rows"][-1])
        if item.get("capital_issue"):
            item.update(status="failed", note="行情已保存。" + item["capital_issue"])
        elif item.get("capital_saved"):
            item.update(status="updated", note=f"已补入 {item['capital_saved']} 交易所总股本")
        else:
            item["status"] = status

    def _update_finance(self, item, certificate, now):
        sid = item["asset"]
        plan, reason = self.lookup._plan(sid, now=now, finance_only=True)
        if plan is None or "finance" not in plan["parts"]:
            raise StockError("console_finance_unavailable", reason or (plan or {}).get("issues", {}).get("finance") or "尚未配置股票财报来源")
        if certificate is None:
            raise StockError("console_certificate_missing", "本次更新缺少已配置的麦蕊证书")
        cutoff = item["finance_cutoff"]
        plan["as_of"] = cutoff
        meter = f"exchange-usage:{sid}:{cutoff}"
        quota_pause = []
        issue = ""
        incomplete = False
        key = self._item_key(item)

        def count(c):
            current = self.store.read(c, key)
            self._write_item(c, dict(current, used=current["used"] + 1))

        def complete(c, table):
            current = self.store.read(c, key)
            self._write_item(c, dict(current, completed_tables=sorted(set(current["completed_tables"]) | {table})))

        def change(kind, action):
            nonlocal issue, incomplete
            self.lookup.check_writes()
            with self.store.transaction() as c:
                spent = self.store.read(c, meter) or 0
                context = dict(as_of=cutoff, requests=spent, max_requests=plan["max_requests"])
                part = {}
                before = {}
                if kind == "finance":
                    before = {edition_key(row): row for row in self.store.read(c, "api-finance:" + sid) or []}
                action(c, context, part)
                if context["requests"] != spent:
                    self.store.write(c, meter, context["requests"])
                if kind == "finance":
                    after = self.store.read(c, "api-finance:" + sid) or []
                    dates = sorted({row["row"]["date"] for row in after if before.get(edition_key(row)) != row})
                    issue = part.get("note") or ""
                    incomplete = part.get("coverage") == "partial" or part.get("state") == "failed"
                    self._write_item(c, dict(self.store.read(c, key), dates=dates))
            return True

        if "allowed_tables" in item:
            plan["allowed_tables"] = item["allowed_tables"]
            plan["allowed_versions"] = item.get("allowed_versions", {})
        plan.update(certificate=certificate, first_click_at=item.get("first_click_at", now.isoformat()), refresh_sources=True, stop=self.stop,
                    completed_tables=item["completed_tables"], count_mairui=count, finish_table=complete,
                    quota_pause=quota_pause, billing_clock=self.clock)
        market = self.lookup._market(sid, None, plan, change=change)
        try:
            self.lookup.update_finance(sid, None, plan, market, change=change)
        finally:
            with self.store.db.read() as c:
                committed = self.store.read(c, key)
            item.update((field, committed[field]) for field in ("dates", "used", "completed_tables"))
        if plan.get("requires_preview"):
            item["requires_preview"] = True
        if quota_pause:
            item.update(status="paused", note=quota_pause[0])
        elif incomplete:
            item.update(status="failed", note=issue)
        else:
            item.update(status="updated" if item["dates"] else "current",
                        note="" if item["dates"] else "财报已核对，现有资料无新增")

    def _update_etf(self, item, fund, now):
        downloads = self.lookup.etf_downloads
        sid, kind = item["asset"], item["kind"]
        if not downloads.enabled:
            raise StockError("console_etf_unavailable", "本地服务尚未启用手动 ETF 更新")
        approved = item.get("fund_window")
        day = approved["public"] if approved else now.date().isoformat()
        with downloads.lock:
            if downloads.status(sid)["active"]:
                raise StockError("console_etf_busy", "标的查询正在更新这只基金，可稍后重试")
            downloads.console_updates.add(sid)
        try:
            with self.store.db.read() as c:
                load_rows = load_fact_rows(self.store, c, sid, day, include_local_pcf=False)
                prior = self.store.read(c, "etf-job:" + sid) or {}
            old = load_rows()
            if approved:
                if approved["manager"] != fund.get("manager"):
                    raise StockError("console_plan_changed", "基金管理人已变化，请重新预览")
                start, end, day = approved["first"], approved["last"], approved["public"]
                now = datetime.fromisoformat(day + now.isoformat()[10:])
            else:
                start, end = window(now, None, prior.get("start"))
            planned = item.get("price_window")
            if planned:
                start, end = planned["first"], planned["last"]
            job = dict(start=start, end=end, clicked=now.isoformat(), console_kinds=(kind,),
                       check_writes=self.lookup.check_writes, reserve=downloads.request_meter(sid, self._item_key(item), self.stop))
            if planned:
                wanted = set(planned["missing"])
                job["wanted_dates"] = wanted
                observed = {}
                for row in display_facts(old, sid):
                    if row["kind"] == "daily" and start <= row["date"] <= end:
                        observed.setdefault(row["date"], {}).update(row["data"])
                item["reused"] = sum(all(values.get(field) is not None for field in ETF_FIELDS[kind])
                                     for values in observed.values())
            notes, problems = [], []
            if planned:
                wanted.difference_update(on for on, values in observed.items()
                                         if all(values.get(field) is not None for field in ETF_FIELDS[kind]))
            if planned and not wanted:
                item.update(status="current", note="所选范围已有资料，检查无新增")
                return
            versions = {}
            daily_changes(versions, old)
            for batch, note in downloads.provider.collect(self.store, fund, job, old, self.stop):
                batch_issues = getattr(batch, "issues", ())
                problems.extend(dict(problem, asset=sid) for problem in batch_issues)
                if note and not any(note == p["reason"] for p in batch_issues):
                    notes.append(note)
                records = selected_etf_records(kind, batch)
                document = getattr(batch, "document", None) if kind == "holdings" else None
                if approved:
                    records = [r for r in records if start <= r["date"] <= end and r["public"] <= day]
                    if document and not (start <= document["period"] <= end and document["public"] <= day):
                        document = None
                if document and (not planned or document.get("period") in wanted):
                    document = dict(document, selection="holdings")
                else:
                    document = None
                if planned:
                    records = [row for row in records if row["date"] in wanted]
                checkpoint = getattr(batch, "checkpoint", None)
                stamp = self.clock().astimezone(SHANGHAI).isoformat()
                records = daily_changes(versions, records, stamp[:10])
                if not (records or checkpoint or document or getattr(batch, "mapping", None)
                        or getattr(batch, "archive_evidence", None)):
                    continue
                def save(c):
                    self.lookup.check_writes()
                    _, changes = save_batch(self.store, c, sid, batch, records, stamp, document=document)
                    if changes.get(kind):
                        dates = sorted(set(item["dates"]) | changes[kind])
                        self._write_item(c, dict(item, dates=dates))
                    return changes.get(kind, set())
                changed = self.store.save_response(save, self.stop)
                if changed:
                    item["dates"] = sorted(set(item["dates"]) | changed)
            covered, _, _ = etf_materials(self.store, None, sid, fund, now)
            current = covered[kind]
            remaining = set(current["gaps"])
            if planned:
                remaining.intersection_update(planned["missing"])
            failed = any(problem["code"] in RETRY_CODES for problem in problems)
            item["issues"] = problems
            state = "failed" if remaining or failed or not current["count"] else ("updated" if item["dates"] else "current")
            messages = [*(issue_text(p) for p in problems), *notes]
            item.update(status=state, note="；".join(dict.fromkeys(messages))[:1400] or current.get("issue", "") or
                        ("仍有已知资料待补" if state == "failed" else "检查无新增" if state == "current" else ""))
        finally:
            with downloads.lock:
                downloads.console_updates.discard(sid)


def selected_etf_records(kind, batch):
    result = []
    for row in batch:
        if kind == "holdings" and row["kind"] in {"portfolio", "notice"}:
            result.append(row)
        elif ((kind == "price" and row["kind"] == "kline") or
              (kind == "nav" and row["kind"] in ("manager_nav","exchange_nav"))):
            result.append(row)
        elif kind in ETF_FIELDS and row["kind"] == "daily":
            fields = row["data"]
            names = set(ETF_FIELDS[kind])
            if kind in ("price", "nav") and fields.keys() & names:
                names.add("trade_currency" if kind == "price" else "nav_currency")
            chosen = {key: value for key, value in fields.items() if key in names}
            if chosen:
                result.append(dict(row, data=chosen))
    return result
