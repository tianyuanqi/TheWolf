"""数据控制台的只读预览、手动任务以及逐项重试。"""
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
import hmac
import json
from secrets import token_bytes
import logging
from pathlib import Path
from threading import Event, RLock
from time import time

from .data_console_inventory import ETF_FIELDS, ETF_KINDS, STOCK_KINDS, etf_materials, inventory, keys, storage_bytes
from .etf_query.history import trading_dates, window
from .etf_query.download import RETRY_CODES, daily_changes, display_facts, issue_text, load_fact_rows, save_batch
from .stock_lookup.mairui_finance import edition_key
from .stock_lookup.mairui_quota import legacy_used, read_certificates
from .stock_lookup.price_update import price_fill_dates, publish_prices
from .stock_lookup.sources import SHANGHAI, SourceRequests, StockError
from .storage import StorageError

LOG = logging.getLogger(__name__)
OPEN = {"queued", "running"}
UNFINISHED = {"failed", "paused"}
PREFIX = "console-run:"
ITEM = "console-item:"
PRICE_KINDS = {"price", "shares"}


def selection(assets, sid, kinds):
    selected = []
    for asset in assets:
        if asset["cached"] and (not sid or sid == asset["id"]):
            applicable = STOCK_KINDS if asset["kind"] == "stock" else ETF_KINDS
            selected.extend((asset, kind) for kind in applicable if kind in kinds)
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
        runs = [self.store.read(c, key) for key in keys(c, PREFIX)]
        runs.sort(key=lambda run: (run["started"], run["id"]), reverse=True)
        for run in runs:
            items = [self.store.read(c, key) for key in keys(c, ITEM + run["id"] + ":")]
            interrupted = run["id"] != self.active and any(item["status"] in OPEN for item in items)
            if interrupted:
                for item in items:
                    if item["status"] in OPEN:
                        item.update(status="failed", note="任务已中断，已入库资料保留")
            yield run, items

    @staticmethod
    def _latest(runs):
        result = {}
        for _, items in runs:
            for item in items:
                result.setdefault((item["asset"], item["kind"]), item)
        return result

    def _assets(self, c, now, latest, selected_sid=None):
        assets = inventory(self.store, c, now, selected_sid=selected_sid)
        for asset in assets:
            for kind, part in asset["materials"].items():
                item = latest.get((asset["id"], kind))
                if item and item["status"] in UNFINISHED and (part["gaps"] or not part["count"] or item["status"] == "paused"):
                    part["issue"] = "；".join(dict.fromkeys(filter(None, (part["issue"], item["note"]))))
                part["paused"] = bool(item and item["status"] == "paused")
        return assets

    def _retry_items(self, run, items, latest, assets, certificate, c, billing_day):
        result = []
        for item in items:
            pair = item["asset"], item["kind"]
            asset = assets.get(item["asset"])
            if (item["status"] not in UNFINISHED or not asset or not asset["cached"]
                    or latest[pair]["run"] != run["id"]):
                continue
            coverage = asset["materials"].get(item["kind"], {})
            if (coverage.get("count") and not coverage.get("gaps") and asset["saved_at"] and item.get("finished")
                    and asset["saved_at"] > item["finished"] and item["gaps"]):
                continue
            if item["kind"] == "finance" and (not certificate or
                    certificate.balance(self.store, c, billing_day)["remaining"] <= legacy_used(self.store, c, billing_day)):
                continue
            result.append((asset, item["kind"], item))
        return result

    def _public_run(self, run, items, latest, assets, certs, c, day):
        public = {k: run[k] for k in ("id", "title", "started", "certificate")}
        certificate = certs.get(run["certificate_key"])
        public["items"] = [{k: item[k] for k in ("asset", "name", "kind", "status", "note", "dates", "used", "reused") if k in item}
                           for item in items]
        public["used"] = sum(item["used"] for item in items)
        public["active"] = any(item["status"] in OPEN for item in items)
        public["retry"] = bool(self._retry_items(run, items, latest, assets, certificate, c, day))
        public["waiting"] = bool(not public["retry"] and any(
            item["kind"] == "finance" and item["status"] == "paused"
            and latest[(item["asset"], item["kind"])]["run"] == run["id"] for item in items))
        return public

    def snapshot(self):
        now = self.clock().astimezone(SHANGHAI)
        billing_day = now.date().isoformat()
        certificates, current, notice = self._certificates()
        certs = {cert.key: cert for cert in certificates}
        with self.store.db.read() as c:
            runs = list(self._runs(c))
            latest = self._latest(runs)
        rows = self._assets(None, now, latest)
        assets = {row["id"]: row for row in rows}
        with self.store.db.read() as c:
            return dict(day=billing_day, disk_bytes=self.disk, disk_at=self.disk_at,
                        certificates=[dict(cert.balance(self.store, c, billing_day), current=cert == current)
                                      for cert in certificates], certificate_notice=notice,
                        legacy_used=legacy_used(self.store, c, billing_day), assets=rows,
                        runs=[self._public_run(run, items, latest, assets, certs, c, billing_day)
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

    def _preview_id(self, sid, kinds, certificate, scope, windows):
        message = json.dumps([sid, sorted(set(kinds)), certificate.key if certificate else None,
                              scope, list(windows.values())]).encode()
        return hmac.digest(self.preview_key, message, "sha256").hex()

    def _estimate(self, c, pairs, now, current, latest):
        today = now.date().isoformat()
        costs = 0
        for asset, kind in pairs:
            if kind == "finance":
                prior = self._finance_progress(c, asset["id"], today, latest)
                plan = dict(as_of=today, first_click_at=now.isoformat(), refresh_sources=True,
                            completed_tables=prior.get("completed_tables", ()))
                _, _, pending = self.lookup.financial_plan(c, asset["id"], plan)
                costs += len(pending)
        return dict(assets=len({asset["id"] for asset, _ in pairs}), items=len(pairs), estimated=costs,
                    certificate=current.balance(self.store, c, today) if current and costs else None,
                    legacy_used=legacy_used(self.store, c, today) if costs else 0)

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

    def preview(self, sid, kinds, scope="daily"):
        now = self.clock().astimezone(SHANGHAI)
        _, current, _ = self._certificates()
        pairs = selection(inventory(self.store, None, now, selected_sid=sid), sid, kinds)
        with self.store.db.read() as c:
            windows = self._price_windows(c, pairs, now, scope)
            value = self._estimate(c, pairs, now, current, self._latest(self._runs(c)))
            value["price_windows"] = list(windows.values())
            value["preview_id"] = self._preview_id(sid, kinds, current if "finance" in kinds else None, scope, windows)
            return value

    def start(self, request_id, intent):
        self.lookup.check_writes()
        with self.lock:
            now = self.clock().astimezone(SHANGHAI)
            today = now.date().isoformat()
            certificates, current, _ = self._certificates()
            certs = {cert.key: cert for cert in certificates}
            with self.store.transaction() as c:
                previous = self.store.read(c, PREFIX + request_id)
                if previous:
                    if previous["intent"] != intent:
                        raise StockError("console_conflict", "此请求标识已用于其他更新")
                    return {"id": request_id}
                if self.active or self.stop.is_set():
                    raise StockError("console_busy", "已有更新任务正在执行")
                runs = list(self._runs(c))
                latest = self._latest(runs)
                rows = self._assets(c, now, latest, intent.get("asset"))
                assets = {asset["id"]: asset for asset in rows}
                windows = {}
                if "retry" in intent:
                    found = next(((run, items) for run, items in runs if run["id"] == intent["retry"]), None)
                    if not found:
                        raise StockError("console_run_missing", "没有找到这次更新记录", 404)
                    original, items = found
                    current = certs.get(original["certificate_key"])
                    selected = self._retry_items(original, items, latest, assets, current, c, today)
                    title = "只重试未完成项"
                else:
                    sid = intent.get("asset")
                    planned_cert = current if "finance" in intent["kinds"] else None
                    scope = intent.get("price_scope", "daily")
                    pairs = selection(rows, sid, intent["kinds"])
                    windows = self._price_windows(c, pairs, now, scope)
                    expected = self._preview_id(sid, intent["kinds"], planned_cert, scope, windows)
                    if not hmac.compare_digest(expected, intent["preview_id"]):
                        raise StockError("console_plan_changed", "预览或当前证书已变化，请重新打开更新预览")
                    selected = [(asset, kind, self._finance_progress(c, asset["id"], today, latest)
                                 if kind == "finance" else {})
                                for asset, kind in pairs]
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
                    planned = windows.get((sid, kind)) or prior.get("price_window")
                    if planned:
                        item.update(price_window=planned, gaps=planned["missing"], reused=0)
                    self._write_item(c, item)
                    pending.append(item)
            self.active = request_id
            self.pool.submit(self._execute, pending, current, now)
        return {"id": request_id}

    @staticmethod
    def _item_key(item):
        return f"{ITEM}{item['run']}:{item['asset']}:{item['kind']}"

    def _write_item(self, c, item):
        self.store.write(c, self._item_key(item), item)

    def _save_item(self, item):
        with self.store.transaction() as c:
            self._write_item(c, item)

    @SourceRequests.order()
    def _execute(self, pending, certificate, now):
        try:
            for item in pending:
                if self.stop.is_set():
                    return
                item["status"] = "running"
                self._save_item(item)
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
                except StockError as error:
                    item.update(status="paused" if error.code == "stock_budget" else "failed", note=error.message)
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
        finally:
            with self.lock:
                self.active = None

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
        update = self.lookup.prepare_daily_price(sid, now, window=bounds)
        status = "updated" if update.days else "current"
        note = ""
        if update.days and not update.added_days:
            note = "复用已核实的行情并发布"
        elif not update.days:
            note = "本地行情已齐，检查无新增"
        saved = dict(dates=list(update.added_days), reused=update.reused, note=note)
        def save_prices(c):
            self.lookup.check_writes()
            publish_prices(self.store, c, sid, update)
            self._write_item(c, dict(item, **saved))
        self.store.save_response(save_prices, self.stop)
        item.update(saved)
        if planned and planned["last"] != update.quote["through"]:
            raise StockError("console_price_date", "尚无本次目标日的已核实收盘价")
        bar = update.quote["data"]["rows"][-1]
        try:
            capital = self.lookup.prepare_daily_capital(sid, now, bar)
        except StockError as error:
            item.update(status="failed", note=f"行情已保存。{bar['date']} 总股本待补 · {error.message}")
            return
        if capital:
            def save_capital(c):
                self.lookup.check_writes()
                current = self.store.read(c, "api-prices:" + sid)
                if current["version"] != update.quote["version"]:
                    raise StockError("console_price_changed", "行情已更新，请重新核对最新收盘日的股本")
                revision = self.store.write(c, f"api-total-shares:{sid}:{bar['date']}", capital)
                c.executemany("INSERT OR IGNORE INTO document_original VALUES (?,?)",
                              ((revision, ref["object_id"]) for ref in capital["sources"]))
                self._write_item(c, dict(item, note="已补入同日交易所总股本"))
            self.store.save_response(save_capital, self.stop)
            item["note"] = "已补入同日交易所总股本"
        item["status"] = "updated" if capital else status

    def _update_finance(self, item, certificate, now):
        sid = item["asset"]
        plan, reason = self.lookup._plan(sid, now=now)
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

        plan.update(certificate=certificate, first_click_at=now.isoformat(), refresh_sources=True, stop=self.stop,
                    completed_tables=item["completed_tables"], count_mairui=count, finish_table=complete,
                    quota_pause=quota_pause, billing_clock=self.clock)
        market = self.lookup._market(sid, None, plan, change=change)
        try:
            self.lookup.update_finance(sid, None, plan, market, change=change)
        finally:
            with self.store.db.read() as c:
                committed = self.store.read(c, key)
            item.update((field, committed[field]) for field in ("dates", "used", "completed_tables"))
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
        day = now.date().isoformat()
        with downloads.lock:
            if downloads.status(sid)["active"]:
                raise StockError("console_etf_busy", "标的查询正在更新这只基金，可稍后重试")
            downloads.console_updates.add(sid)
        try:
            with self.store.db.read() as c:
                load_rows = load_fact_rows(self.store, c, sid, day, include_local_pcf=False)
                prior = self.store.read(c, "etf-job:" + sid) or {}
            old = load_rows()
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
            if planned and not planned["missing"]:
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
