"""正式个股入口。一次任务发布接口事实和披露链接，读取不依赖原件池。"""

import base64
from pmi.market_data.history_config import history_years
from datetime import datetime, timedelta
from time import time
from urllib.parse import urlsplit

from pmi.market_data import run_log
from pmi.market_data.close_results import price_download_summary
from pmi.market_data.storage.database import StorageError, digest
from pmi.market_data.storage.originals import Originals
from .archived_ratios import with_archived_ratios
from .bse_reports import BseReports
from .business_f10 import EM, EM_HOST, THS, collect, response as business_response
from .dividends import combine_dividends, dividend_records
from .download_status import explain_materials, set_page_result
from .finance_results import missing_fields, observation_log, publish_results, released_inputs
from .exchange_inputs import UNLIMITED, ExchangeInputs, count_request
from .exchange_capital import PublicationPending, issued_figure, read_total_shares
from .f10_source import HOST as F10_HOST
from .mairui_quota import read_certificates, reserve as reserve_mairui
from .mairui_finance import MairuiClient, TABLES, already_public, combine_editions, edition_key, finance_editions, selected_receipt
from .market_sources import MarketDownload, Material, market_scope
from .peer_quotes import latest_closed
from .price_update import (PRICE_BASES, checked_target, history_gaps, prepare_prices, price_status,
                           publication_note, publish_prices, quote_basis, read_price_progress)
from .repository import DOMAIN
from .service import ACTIVE, StockLookup, parts_for
from .sources import SHANGHAI, SourceRequests, StockError, day, invalid, decode, local_bytes
from .sse_reports import SseReports, latest_editions
from .structured_view import read_page
from .szse import SzseReports


def merge_versions(old, incoming, key):
    index = {key(row): row for row in old}
    index.update({key(row): row for row in incoming})
    return [index[k] for k in sorted(index)]


def stock_price_summary(sid, target, quote, progress):
    basis = PRICE_BASES[sid[-2:]]
    data = quote.get("data", {}) if quote_basis(quote) == basis else {}
    snapshots = [data]
    missing = None
    first = data.get("coverage_start") or next((row["date"] for row in data.get("rows", ())), None)
    if first and target and quote.get("calendar_checked") and first <= target <= (quote.get("through") or ""):
        missing = history_gaps(sid, data, target)
    if progress and progress["data"].get("turnover_basis") == basis:
        snapshots.append(progress["data"])
        if target and (progress.get("target") or "") >= target:
            partial = progress["data"]
            if partial.get("stock_id") and partial.get("kind") == "prices":
                missing = history_gaps(sid, partial, target, [r["date"] for r in data.get("rows", ())])
            else:
                missing = progress.get("missing")
    recent = "尚无已核实行情"
    if any(row["date"] == target for snapshot in snapshots for row in snapshot.get("rows", ())):
        recent = "已入库"
    elif any(row["date"] == target and row.get("evidence") for snapshot in snapshots for row in snapshot.get("suspensions", ())):
        recent = "已核实停牌"
    return "\n".join(filter(None, (price_download_summary(target, recent, missing), publication_note(quote, progress))))


class StructuredStockLookup(StockLookup):
    order_prefix = "api-job:"

    def _plan(self, sid, record=None, *, now=None, finance_only=False):
        if self.source is None:
            return None, "尚未配置股票接口来源"
        if now is None:
            now = datetime.now(SHANGHAI)
        today = now.date()
        with self.store.db.read() as c:
            catalog = self.store.catalog_data(c)
            listed = any(r["id"] == sid for r in catalog["stocks"])
            finance_cache = c.execute("SELECT 1 FROM state WHERE domain_id=? AND key GLOB ? LIMIT 1",
                                      (DOMAIN, "api-mairui:" + sid + ":*")).fetchone()
        if not listed:
            return None, "股票不在当前上市目录内"
        try:
            cutoff = (record or {}).get("as_of") or today.isoformat()
            business_source = "、".join(label for host, label in ((F10_HOST, THS), (EM_HOST, EM))
                                       if host in self.source.hosts)
            has_finance = bool(finance_cache) or any((self.source.root / file).is_file()
                                                      for file in ("mairui.licence", "mairui-certificates.json"))
            plan = market_scope(self.source.root, sid, today, cutoff, hosts=self.source.hosts,
                                catalog_member=True, business_source=business_source, structured_finance=has_finance)
            if not plan["registered"]:
                return None, plan.get("reason") or "尚未配置本市场的公开数据接口"
            if finance_only:
                plan.update(structured=True, issuer=next(r["name"] for r in catalog["stocks"] if r["id"] == sid),
                            listing_catalog_date=catalog.get("as_of"))
                return plan, None
            through = latest_closed(plan["market"], now)
            plan.update(structured=True, issuer=next(r["name"] for r in catalog["stocks"] if r["id"] == sid),
                        listing_catalog_date=catalog.get("as_of"), price_day=through)
            if "prices" in plan["parts"]:
                prices = plan["parts"]["prices"]
                provider = {"SH": "sse-prices", "SZ": "szse-prices", "BJ": "bse-prices"}[plan["market"]]
                if prices.get("provider") == provider:
                    prices["price_as_of"] = through
                else:
                    del plan["parts"]["prices"]
                    plan["issues"]["prices"] = "尚未配置所属交易所的官方日 K 接口"
            if "capital" in plan["parts"]:
                plan["parts"]["capital"]["close_day"] = through
                plan["parts"]["capital"]["source"] = "所属交易所总股数"
            if plan.get("manual"):
                plan["peer_enabled"] = F10_HOST in self.source.hosts
            for kind in ("finance", "annual", "interim"):
                if kind in plan["parts"] and (kind == "finance" or not plan.get("business_enabled")):
                    plan["parts"][kind]["source"] = "麦蕊财务接口" if kind == "finance" else "交易所披露索引、麦蕊财务接口"
            return plan, None
        except (OSError, ValueError, KeyError, StopIteration, StockError):
            return None, "股票来源范围或交易日历暂不能核实"

    def research(self, sid, *, quarter_series=False, as_of=None):
        with self.store.db.read() as c:
            self.store.identity(c, sid)
            return read_page(self.store, c, sid, quarter_series=quarter_series, as_of=as_of)

    def details(self, sid):
        """同一事务读取单股资料和控制台已发布的行情、股本，不创建或改写订单。"""
        updating = self.console.updating(sid)
        now = datetime.now(SHANGHAI)
        with self.store.db.read() as c:
            stock = self.store.identity(c, sid)
            ids = self.store.stock_ids(c, sid)
            key, saved = self.store.stock_material(c, ids, "api-job:")
            plan, reason = self._plan(stock["id"], now=now)
            as_of = plan["as_of"] if plan else now.date().isoformat()
            if saved:
                preview = dict(saved, stock=stock, materials=[dict(p) for p in saved["materials"]])
            else:
                preview = dict(stock=stock, as_of=as_of, materials=parts_for(day(as_of), plan), request_id=None)
            current_close = None
            summary = ""
            idle = preview.get("lease", 0) <= time()
            if idle:
                price_id, quote = self.store.stock_material(c, ids, "api-prices:")
                progress = read_price_progress(self.store, c, ids, price_id, quote, saved or {})
                target = max((saved or {}).get("price_day") or "", (progress or {}).get("target") or "",
                             (quote or {}).get("through") or "")
                status = price_status(quote or {}, progress, target or "", job=saved)
                # 控制台也可推进收盘日。与当前页一样，分段只使用核实过的目标日成交。
                if not quote or progress and quote_basis(quote) == progress["data"].get("turnover_basis"):
                    current_close = checked_target(c, progress, ids, after=(quote or {}).get("through", ""))
                if not current_close and quote and quote.get("calendar_checked") and quote.get("data", {}).get("rows"):
                    current_close = quote["data"]["rows"][-1]["date"]
                if saved or target:
                    summary = stock_price_summary(stock["id"], target, quote or {}, progress)
                price = next((p for p in preview["materials"] if p["kind"] == "prices"), None)
                if price and status:
                    prior_note = price.get("note") if price["state"] == "failed" else None
                    price.update(status)
                    if (status["coverage"] == "partial" and prior_note
                            and prior_note.split("；最新保存 ", 1)[0] not in (price.get("note") or "")):
                        price["note"] = "\n".join(filter(None, (price.get("note"), "上次下载记录 · " + prior_note)))
            self._current_capital_status(c, key, preview, current_close)
            if saved and idle:
                page = read_page(self.store, c, stock["id"], for_job=True)
                explain_materials(preview, page)
                set_page_result(preview, page)
        plan_id = self._plan_id(plan)
        message = "\n".join(filter(None, (summary, reason, preview.get("summary"))))
        view = self._view(preview, bool(plan), message or None, plan_id)
        if plan and idle:
            # 页面范围描述的是下一次点击的计划。旧回执原有期间在库内保持不变。
            periods = {p["kind"]: p["period"] for p in parts_for(day(as_of), plan)}
            for part in view["materials"]:
                if part["kind"] in ("prices", "finance"):
                    part["period"] = periods[part["kind"]]
        view["page_complete"] = bool(preview.get("page_complete"))
        view["job_active"] = updating or self.console.updating(stock["id"]) or preview.get("lease", 0) > time()
        return view

    def _current_capital_status(self, c, sid: str, job: dict, current_close: str | None) -> None:
        """在详情副本中核对当前股本。独立补数不改原订单，也不回退仍在办理的目标日。"""
        part = next((p for p in job["materials"] if p["kind"] == "capital"), None)
        order_day = job.get("price_day") or ""
        target = max(order_day, current_close or "")
        if not target or not part or part.get("source") not in ("所属交易所 A 股总股本", "所属交易所总股数"):
            return
        legacy = part["source"] == "所属交易所 A 股总股本"
        advanced = target != order_day
        if legacy or advanced:
            part.update(period=f"{target} 收盘的交易所总股数", source="所属交易所总股数")
        if part["state"] not in ("ready", "failed", "missing"):
            return
        # 失败的旧更新可能没有自己的对象编号，同日此前发布的交易所回执仍可用。
        share_id, saved = self.store.stock_material(c, self.store.stock_ids(c, sid), "api-total-shares:", ":" + target)
        total = issued_figure(saved, share_id, target, f"缺少 {target} 收盘日的交易所总股数",
                              read_original=Originals(self.store.db).get)
        if total.value is not None:
            part["values"] = [dict(label="交易所总股数", value=total.text(), unit="股")]
        if job.get("lease", 0) > time():
            return
        if total.value is None:
            if part["state"] == "missing" or (part["state"] == "failed" and not legacy and not advanced):
                return
            part.update(state="failed", coverage="partial", count=0, note=total.reason, values=[], object_id=None)
        else:
            row = c.execute("SELECT revision FROM state WHERE domain_id=? AND key=?",
                            (DOMAIN, f"api-total-shares:{share_id}:{target}")).fetchone()
            revision = row[0] if row else None
            if not legacy and not advanced and part["state"] == "ready" and part.get("object_id") == revision:
                return
            part.update(state="ready", coverage="complete", count=1, note=None, object_id=revision)

    @staticmethod
    def _plan_id(plan):
        return digest(["structured-stock-v3", history_years(), plan["stock_id"], plan["as_of"], plan["price_day"],
                       plan["parts"], plan.get("peer_enabled"), plan["max_requests"], plan.get("valid_until")]) if plan else None

    def _close_advanced(self, sid, expected, plan, moment):
        # 仅接受同一自然日内，由常规收盘推进的计划。回算时复用同一来源配置及成本。
        if plan["price_day"] != moment.date().isoformat():
            return False
        earlier, _ = self._plan(sid, now=moment.replace(hour=0, minute=0, second=0, microsecond=0))
        return bool(earlier and earlier["price_day"] < plan["price_day"] and self._plan_id(earlier) == expected)

    def start(self, sid, request_id, expected_plan=None, report_kind=None):
        if report_kind is not None:
            raise invalid("请使用个股的「下载数据」更新结构化资料")
        with self.work_lock, self.store.transaction() as c:
            self.check_writes()
            stock = self.store.identity(c, sid)
            sid = stock["id"]
            key = "api-job:" + sid
            previous = self.store.read(c, key)
            intent = self.store.read(c, "request:" + request_id)
            requested = ["structured-download", sid, expected_plan]
            if intent is not None and (intent[:2] != requested[:2] or (expected_plan and len(intent) > 2 and intent != requested)):
                raise StockError("stock_request_conflict", "请求标识已用于其他操作")
            if intent is not None:
                return self.details(sid)
            if self.console.updating(sid):
                raise StockError("stock_console_busy", "数据控制台正在更新这只股票")
            if previous and (previous["request_id"] in self.running or previous.get("lease", 0) > time()):
                return self.details(sid)
            moment = datetime.now(SHANGHAI)
            plan, reason = self._plan(sid, now=moment)
            # 未完成旧单会从续补切到主动刷新，可能多查已完成分表，须重新确认。
            unfinished = previous and not previous.get("page_complete")
            if not plan or (expected_plan and expected_plan != self._plan_id(plan)
                            and (unfinished or not self._close_advanced(sid, expected_plan, plan, moment))):
                raise StockError("stock_plan_changed", reason or "股票下载范围已变化，请重新读取")
            self.store.ensure_domain(c)
            resume = (unfinished and previous.get("as_of") == plan["as_of"]
                      and previous.get("price_day") == plan["price_day"])
            plan["refresh_sources"] = bool(previous and not resume)
            plan["refresh_current_disclosures"] = bool(previous)
            plan["first_click_at"] = (resume and previous.get("first_click_at")) or moment.isoformat()
            meter = "exchange-usage:" + sid + ":" + plan["as_of"]
            materials = parts_for(day(plan["as_of"]), plan)
            for part in materials:
                part.update(state="downloading", note=None)
            job = dict(stock=stock, as_of=plan["as_of"], price_day=plan["price_day"], materials=materials, first_click_at=plan["first_click_at"],
                       request_id=request_id, lease=int(time()) + 180, requests=self.store.read(c, meter) or 0,
                       max_requests=plan["max_requests"], page_complete=False,
                       refresh_sources=plan["refresh_sources"])
            self.store.write(c, key, job)
            self.store.write(c, "request:" + request_id, requested)
            accepted = self.details(sid)
        with self.work_lock:
            self.running.add(request_id)
            future = self.pool.submit(self._download, sid, request_id, plan)
            future.add_done_callback(lambda done: self._finished(request_id, done))
        return accepted

    def _update(self, sid, token, kind, action):
        with self.store.transaction() as c:
            self.check_writes()
            key = "api-job:" + sid
            job = self.store.read(c, key)
            if not job or job["request_id"] != token:
                raise invalid("下载任务已变更")
            part = next((p for p in job["materials"] if p["kind"] == kind), None)
            meter = "exchange-usage:" + sid + ":" + job["as_of"]
            spent = max(job["requests"], self.store.read(c, meter) or 0)
            job["requests"] = spent
            job["lease"] = int(time()) + 180
            action(c, job, part)
            if job["requests"] != spent:
                self.store.write(c, meter, job["requests"])
            self.store.write(c, key, job)
        return True

    def _market(self, sid, token, plan, *, change=None):
        folder = self.catalog_root / plan["listing_catalog_date"] if self.catalog_root and plan.get("listing_catalog_date") else None
        if sid.endswith(".BJ") and plan.get("manual"):
            with self.store.db.read() as c:
                _, saved_id = self.store.stock_keys(c, sid)
                earlier = self.store.read(c, "download:" + saved_id) or {}
            plan["listing_dates"] = earlier.get("listing_dates", {})
        if folder and plan.get("manual") and plan.get("issuer"):
            from .listing import listing_for
            listing = listing_for(folder, sid, plan["issuer"])
            if listing:
                plan["listed_on"] = listing[0].isoformat()
        if len(plan.get("listing_dates", {})) == 1:
            plan["listed_on"] = next(iter(plan["listing_dates"]))
        market = MarketDownload(self.source, plan, listing_folder=folder)
        inputs = ExchangeInputs(self.store, self.source, plan, change or (lambda kind, fn: self._update(sid, token, kind, fn)),
                                self.check_writes, plan.get("stop", self.stop_event))
        market.inputs = inputs
        market.remote = {"SH": SseReports, "SZ": SzseReports, "BJ": BseReports}[plan["market"]](sid, day(plan["as_of"]), inputs)
        return market

    def prepare_daily_price(self, sid, now, *, window=None, allowed_dates=None, on_target=None):
        """盘后仅取本股价格，网络计数和回执沿用个股页的本地记录。"""
        with self.store.db.read() as conn:
            job = self.store.read(conn, "api-job:" + sid) or {}
            if job.get("lease", 0) > time() and any(
                    p["kind"] == "prices" and p["state"] in ACTIVE for p in job.get("materials", [])):
                raise invalid("这只股票正在下载日行情，可在下载完成后再更新")
        plan, reason = self._plan(sid, now=now)
        if plan is None:
            raise invalid(reason or "本股尚未配置行情来源")
        plan["refresh_sources"] = False
        plan["on_target_price"] = on_target
        if window is not None:
            if "prices" not in plan["parts"]:
                raise invalid(plan["issues"].get("prices") or "交易所日行情尚未配置")
            first, target = window
            if day(target) > day(plan["price_day"]) or day(first) > day(target):
                raise invalid("日行情预览的收盘日期尚未可用，请重新预览")
            plan["price_day"] = target
            plan["parts"]["prices"].update(price_from=first, price_as_of=target)
            if allowed_dates is not None:
                plan["parts"]["prices"]["allowed_dates"] = sorted(allowed_dates)
        return prepare_prices(self.store, self._daily_market(sid, plan), plan)

    def _daily_market(self, sid, plan):
        meter = "exchange-usage:" + sid + ":" + plan["as_of"]

        def change(kind, action):
            with self.store.transaction() as conn:
                self.check_writes()
                spent = self.store.read(conn, meter) or 0
                job = {"requests": spent, "max_requests": plan["max_requests"]}
                action(conn, job, {})
                if job["requests"] != spent:
                    self.store.write(conn, meter, job["requests"])
            return True

        return self._market(sid, None, plan, change=change)

    def prepare_daily_capital(self, sid, now, bar):
        """只核对最新已入库收盘价同日的股本，沿用交易所规则和本股请求账。"""
        target = bar["date"]
        with self.store.db.read() as c:
            record = self.store.read(c, f"api-total-shares:{sid}:{target}")
            if issued_figure(record, sid, target, read_original=Originals(self.store.db).get).value is not None:
                return None
        plan, reason = self._plan(sid, now=now)
        if not plan or "capital" not in plan["parts"]:
            raise invalid(reason or "尚未配置同日交易所总股本来源")
        if plan["price_day"] != target:
            raise invalid("日行情与本次股本查询的收盘日不一致")
        return read_total_shares(self._daily_market(sid, plan).inputs, target)

    @staticmethod
    def table_start(record, first, revised=()):
        """已核实窗口只复核近期披露，较早更正须由计划明确包含。"""
        if (record and record.get("checked") and record.get("requested") and record.get("windows")
                and record["requested"][0] <= first):
            recent = (day(record["requested"][1]) - timedelta(days=125)).isoformat()
            return max(first, min([recent, *revised]))
        return first

    def financial_plan(self, c, sid, plan):
        existing = {table: self.store.read(c, "api-mairui:" + sid + ":" + table) for table in TABLES}
        billing_day = plan.get("first_click_at", datetime.now(SHANGHAI).isoformat())[:10]
        end = plan["as_of"]
        start = max(f"{day(end).year - history_years()}-01-01", plan.get("listed_on") or "")
        tables, pending = {}, []
        links = plan.get("disclosures")
        if links is None:
            links = self.store.read(c, "api-links:" + sid) or []
        clicked = datetime.fromisoformat(plan["first_click_at"]) if plan.get("first_click_at") else None
        revisions = plan["revisions"] = {}
        labels = {"income": "利润表", "capital": "股本", "balance": "资产负债表",
                  "cashflow": "现金流量表", "pershareindex": "每股指标", "dividends": "分红"}
        for link in links:
            title = link.get("title", "")
            period = link["period_end"]
            if (not start <= period <= end or link["published_at"][:10] > end
                    or clicked and not already_public(link, clicked)
                    or not any(word in title for word in ("更正", "修订", "勘误"))):
                continue
            affected = [k for k, label in labels.items() if label in title]
            if not affected:
                plan["correction_issue"] = "已发现更正，受影响分表待核"
            for k in affected:
                token = digest([period, link["published_at"], link["evidence"], title])
                if token not in (existing[k] or {}).get("checked_revisions", []):
                    revisions.setdefault(k, {})[token] = period
        for k in TABLES:
            if k == "dividends" and sid.endswith(".BJ"):
                continue
            # 最早一年一月的股数须有上年末依据。只扩股本表，不增加财报期数。
            first = max(f"{day(start).year - 1}-12-31", plan.get("listed_on") or "") if k == "capital" else start
            record = existing[k] or {}
            if record.get("windows"):
                tables[k] = record["windows"]
            version = plan.get("allowed_versions", {}).get(k)
            newly_checked = (version is not None and version != digest(record) and record.get("windows")
                             and (record.get("checked") or "") >= billing_day)
            # 当天已核实的较长历史覆盖缩短后的窗口。不能为同一分表重复消耗额度。
            requested = record.get("requested")
            covers = bool(record.get("windows") and isinstance(requested, list) and len(requested) == 2
                          and requested[0] <= first and requested[1] == end)
            completed = (newly_checked or k in plan.get("completed_tables", ())) and covers
            if k in revisions or not completed and (record.get("checked") != billing_day or not covers
                                                    or plan.get("refresh_sources")):
                pending.append((k, first))
        return existing, tables, pending

    def _financial_tables(self, sid, plan):
        with self.store.db.read() as c:
            existing, tables, pending = self.financial_plan(c, sid, plan)
        if not pending:
            return tables, plan.get("correction_issue")
        certificate = plan.get("certificate")
        if "certificate" not in plan:
            _, certificate = read_certificates(self.source)
        if certificate is None:
            return tables, ("已使用本地麦蕊回执，缺少已配置的正式使用证书补查缺表或新版本" if tables else
                            "麦蕊财务接口尚未配置可用于正式本地保存的证书")
        end = plan["as_of"]
        clock = plan.get("billing_clock") or (lambda: datetime.now(SHANGHAI))

        def reserve():
            with self.store.transaction() as c:
                self.check_writes()
                if "allowed_tables" in plan:
                    certs, _ = read_certificates(self.source)
                    if certificate not in certs:
                        raise StockError("console_plan_changed", "原证书已变化，请重新预览")
                reserve_mairui(self.store, c, certificate, clock().astimezone(SHANGHAI).date().isoformat())
                if "count_mairui" in plan:
                    plan["count_mairui"](c)

        client = MairuiClient(certificate.secret, reserve, plan.get("stop", self.stop_event),
                              store=self.store, check_writes=self.check_writes)
        issues = [plan["correction_issue"]] if plan.get("correction_issue") else []
        for table, first in pending:
            try:
                signals = plan["revisions"].get(table, {})
                lower = self.table_start(existing[table], first, signals.values())
                allowed = plan.get("allowed_tables")
                if allowed is not None and (table not in allowed or lower < allowed[table]):
                    plan["requires_preview"] = True
                    issues.append(f"{table} · 新增核对范围，请重新预览")
                    continue
                raw = client.fetch(sid, table, lower, end)
                payload, invalid_rows = selected_receipt(raw, table, sid)
                def save(c):
                    current = self.store.read(c, "api-mairui:" + sid + ":" + table) or {}
                    windows = list(current.get("windows", []))
                    if payload not in windows:
                        windows.append(payload)
                    self.store.write(c, "api-mairui:" + sid + ":" + table,
                                     dict(current, windows=windows, requested=[first, end],
                                          checked=clock().astimezone(SHANGHAI).date().isoformat() if not invalid_rows else None,
                                          rejected=invalid_rows, click=plan.get("first_click_at"),
                                          checked_revisions=sorted(set(current.get("checked_revisions", []))
                                                                   | (set(signals) if not invalid_rows else set()))))
                    if not invalid_rows and "finish_table" in plan:
                        plan["finish_table"](c, table)
                    return windows
                tables[table] = self.store.save_response(save, client.requests.stop)
                if invalid_rows:
                    issues.append(f"{table} 有 {invalid_rows} 行身份或报告期待核")
            except StockError as exc:
                issues.append(f"{table} · {exc.message}")
                if exc.code == "stock_budget":
                    if "quota_pause" in plan:
                        plan["quota_pause"].append(exc.message)
                    break
                if exc.upstream_status in (401, 403, 429):
                    break
            except InterruptedError:
                raise
            except OSError:
                issues.append(f"{table} · 请求或本地读写失败")
        return tables, "；".join(issues) or None

    @SourceRequests.order()
    def _download(self, sid, token, plan):
        with run_log.operation("stock", asset=sid, request=token, last=plan.get("price_day")) as outcome:
            self._collect_stock(sid, token, plan, outcome)

    def _collect_stock(self, sid, token, plan, outcome):
        stop = plan.get("stop", self.stop_event)
        cancelled = False
        def update(kind, fn):
            return self._update(sid, token, kind, fn)

        def failed(kind, note, exc):
            event = "validation.pending" if isinstance(exc, PublicationPending) else "validation.failed"
            run_log.event(event, kind=kind, error=exc)
            if isinstance(exc, InterruptedError) or stop.is_set():
                raise InterruptedError("下载已取消")
            local = isinstance(exc, StorageError)
            if local:
                note = (f"截至 {plan['price_day']} · 本地资料库正忙，已提交资料保留"
                        if str(exc) == "storage_writer_busy" else f"本地读写未完成（{exc}）")
            def record(c, job, part):
                preview = getattr(exc, "preview", None)
                if preview and kind == "prices":
                    part.update(price_status({}, preview, plan["price_day"]))
                else:
                    part.update(state="failed", coverage="partial", note=note)
                stage = "save" if local else "request" if isinstance(exc, (StockError, OSError)) and getattr(exc, "code", None) != "stock_input_invalid" else "parse"
                dates = preview["missing"] if preview else []
                job.setdefault("failures", {})[kind] = dict(asset=sid, kind=kind, source=part.get("source"),
                    period=part["period"], dates=dates, as_of=plan["as_of"], stage=stage,
                    code="save_failed" if local else getattr(exc, "code", "request_failed"), reason=note)
                ranges = (preview or {}).get("failed_ranges") or ([exc.price_range] if hasattr(exc, "price_range") else [])
                if ranges:
                    job["failures"][kind].update(stage=ranges[-1]["stage"], ranges=ranges)
            update(kind, record)

        try:
            market = self._market(sid, token, plan)
            capital_checked = False
            finance_checked = False

            def check_capital(_bar):
                nonlocal capital_checked
                capital_checked = True
                try:
                    target = plan["price_day"]
                    key = f"api-total-shares:{sid}:{target}"
                    with self.store.db.read() as c:
                        previous = self.store.read(c, key)
                    capital = previous
                    if plan.get("refresh_sources") or issued_figure(previous, sid, target, read_original=Originals(self.store.db).get).value is None:
                        capital = read_total_shares(market.inputs, target, prior=previous)
                    def publish_capital(c, job, part):
                        revision = self.store.write(c, key, capital)
                        c.executemany("INSERT OR IGNORE INTO document_original VALUES (?,?)",
                                      ((revision, ref["object_id"]) for ref in capital["sources"]))
                        part.update(state="ready", count=1, coverage="complete", object_id=revision, note=None)
                    update("capital", publish_capital)
                    run_log.event("validation.passed", kind="capital", last=target)
                except (ValueError, OSError, KeyError, TypeError, StockError) as exc:
                    # 股本仍是旧日期时，本单保留缺项并继续其余资料，待用户下次手动更新。
                    failed("capital", exc.message if isinstance(exc, StockError) else "交易所总股数无法读取或保存", exc)

            def check_finance():
                nonlocal finance_checked
                finance_checked = True
                try:
                    self.update_finance(sid, token, plan, market)
                except (ValueError, OSError, KeyError, StockError) as exc:
                    message = exc.message if isinstance(exc, StockError) else "财务数据或披露链接未通过校验"
                    for kind in (("finance",) if plan.get("business_enabled") else ("finance", "annual", "interim")):
                        failed(kind, message, exc)

            def current_data(bar):
                check_capital(bar)
                # 手动整页单先发布估值依赖。有限次的旧计划仍按原顺序把额度留给行情。
                if plan["max_requests"] == UNLIMITED and "finance" in plan["parts"]:
                    check_finance()

            if "capital" in plan["parts"]:
                market.inputs.plan["on_target_price"] = current_data
            try:
                prices = prepare_prices(self.store, market, plan)
                def save_prices(c, job, part):
                    publish_prices(self.store, c, sid, prices)
                    quote = prices.quote
                    part.update(price_status(quote, None, plan["price_day"]))
                update("prices", save_prices)
            except (ValueError, OSError, KeyError, StockError) as exc:
                note = exc.message if isinstance(exc, StockError) else "交易所日行情未通过校验"
                note = f"目标收盘日 {plan['price_day']} · {note}"
                failed("prices", note, exc)

            if "capital" in plan["parts"] and not capital_checked:
                check_capital(None)

            if not finance_checked:
                check_finance()

            if plan.get("business_enabled"):
                try:
                    self._refresh_business(sid, token, plan)
                except (ValueError, OSError, KeyError, StockError) as exc:
                    message = exc.message if isinstance(exc, StockError) else "经营分项更新未完成"
                    for kind in ("annual", "interim"):
                        failed(kind, message, exc)

            if plan.get("peer_enabled"):
                try:
                    peer = self.peers.start(sid, token, inline=True)
                    update(None, lambda c, job, part: job.update(peer_note=peer["note"]))
                except StockError as exc:
                    update(None, lambda c, job, part: job.update(peer_note=exc.message))

        except InterruptedError:
            cancelled = True
        finally:
            def finish(c, job, _):
                view = read_page(self.store, c, sid, for_job=True)
                for part in job["materials"]:
                    if part["state"] in ACTIVE:
                        part.update(state="failed", note="下载已取消，已存资料保留" if cancelled else "此项接口未完成，可补取")
                set_page_result(job, view)
                job["lease"] = 0
                outcome.update(state="interrupted" if cancelled else ("completed" if job["page_complete"] else "partial"),
                               failed=sum(p["state"] == "failed" for p in job["materials"]))
            update(None, finish)

    def update_finance(self, sid, token, plan, market, *, change=None):
        if "finance" not in plan["parts"]:
            raise invalid(plan["issues"].get("finance") or "交易所披露目录尚未配置")
        index_issue, checked_through = None, None
        links = []
        with self.store.db.read() as c:
            previous_links = self.store.read(c, "api-links:" + sid) or []
            through = self.store.read(c, "api-index-through:" + sid)
        if plan["parts"]["finance"].get("provider") == "mairui":
            index_issue = "交易所公告索引尚未配置"
        else:
            try:
                spec = {}
                if through and through <= plan["as_of"] and not plan.get("review_periods"):
                    spec["index_since"] = through
                links, _ = market.remote.disclosures("finance", Material(b"", spec))
                links = market.remote.editions or links
                index_issue = market.remote.history_issue
                if not index_issue and not any(row.get("issue") for row in links):
                    checked_through = plan["as_of"]
            except InterruptedError:
                raise
            except (ValueError, OSError, KeyError, StockError) as exc:
                run_log.event("validation.failed", asset=sid, kind="finance", stage="disclosures",
                              last=plan["as_of"], error=exc)
                index_issue = exc.message if isinstance(exc, StockError) else "交易所公告未能读取"
        with self.store.db.read() as c:
            saved_editions = self.store.read(c, "api-finance:" + sid) or []
            bank_proofs = self.store.read(c, "bank-net-income-proof:" + sid) or {}
            share_checks = [*(self.store.read(c, "share-verification:" + sid) or []),
                            *(self.store.read(c, "valuation-shares:" + sid) or [])]
        links = merge_versions(previous_links, links, lambda r: (r["period_end"], r["published_at"], r["evidence"]))
        # 保留原索引用于辨认同日盘后版本，实际核表和发布均受首次确认的时点约束。
        clicked = plan.get("first_click_at")
        plan["disclosures"] = released_inputs([], links, clicked)[1] if clicked else links
        tables, source_issue = self._financial_tables(sid, plan)
        checked = {}
        local = self.source.root / "verified-finance" / (sid + ".json")
        try:
            bundle = decode(local_bytes(local, 1024 * 1024), parse_float=str)
            if bundle.get("stock_id") == sid and isinstance(bundle.get("baostock_profit", []), list) and isinstance(
                    bundle.get("bank_net_references", {}), dict):
                checked = bundle
        except (StockError, ValueError, OSError):
            pass  # 缺少或损坏的可选佐证只影响依赖它的字段。
        distributions = dividend_records(sid, tables.get("dividends", []), checked.get("distribution_coverage", []), plan["as_of"])
        editions = finance_editions(sid, links, tables, plan["as_of"], issuer=plan["issuer"],
            bank_proofs={**checked.get("bank_net_references", {}), **bank_proofs},
            profit_receipts=checked.get("baostock_profit", []), statement_columns=checked.get("statement_columns", []),
            share_checks=share_checks, distribution_coverage=distributions["coverage"])
        if clicked:
            editions, links = released_inputs(editions, links, clicked)
        editions = with_archived_ratios(self.source.root, sid, editions, saved_editions)
        self._publish_finance(sid, token, editions, links, source_issue, index_issue,
                              partial=bool(source_issue), distributions=distributions, change=change, checked_through=checked_through)

    def _refresh_business(self, sid, token, plan):
        key = "api-f10-business:" + sid
        with self.store.db.read() as c:
            cached = self.store.read(c, key) or {}
            links = self.store.read(c, "api-links:" + sid) or []

        requests = SourceRequests(self.stop_event, store=self.store, check_writes=self.check_writes)
        def fetch(url):
            self.source.check_url(url)
            host = urlsplit(url).hostname
            def reserve():
                self._update(sid, token, None, lambda c, job, part: count_request(job, plan))
                run_log.event("source.send", host=host)

            with run_log.fields(asset=sid, kind="business"):
                data, body, fingerprint = requests.run(host, lambda: business_response(self.source, url), reserve=reserve)
            raw_key = f"api-f10-response:{sid}:{digest(url)}:{fingerprint}"
            self._update(sid, token, None, lambda c, job, part: self.store.write(
                c, raw_key, dict(url=url, sha256=fingerprint, body=body)))
            return data, fingerprint

        issues = []
        records = dict(collect(self.source, sid, plan["issuer"], links, cached, plan["as_of"],
                               fetch=fetch, issues=issues))
        if not records and not issues:
            issues.append("本次接口未返回收入分项")

        def publish(c, job, _):
            job["business_updated"] = list(records)
            if records:
                self.store.write(c, key, {**cached, **records})
            if issues:
                job["business_partial"] = True
                job["business_issue"] = "经营分析更新 · " + "；".join(dict.fromkeys(issues))
            for part in job["materials"]:
                kind = part["kind"]
                if kind not in ("annual", "interim"):
                    continue
                record = records.get(kind)
                if record and record["report"]["lines"]:
                    part.update(state="ready", coverage="complete", count=1, period=record["report"]["period"],
                                note="已保存 F10 收入分项")
                elif record:
                    part.update(state="ready", coverage="partial", count=1, period=record["report"]["period"],
                                note="已保存 F10 分组合计，本期接口未返回收入分项")
                elif cached.get(kind, {}).get("report", {}).get("lines"):
                    part.update(state="ready", coverage="partial", count=1, period=cached[kind]["report"]["period"],
                                note="本次未取得新分项，显示上次下载的数据")
                else:
                    part.update(state="ready" if part["count"] else "failed", coverage="partial",
                                note="本次接口未返回该类报告的收入分项")
        self._update(sid, token, None, publish)

    def _publish_finance(self, sid, token, editions, links, source_issue, index_issue, *, partial, distributions=None, change=None, checked_through=None):
        def publish(c, job, part):
            previous = self.store.read(c, "api-finance:" + sid) or []
            moment = datetime.now(SHANGHAI)
            eligible, links_now = released_inputs(editions, links, moment)
            saved_links = self.store.read(c, "api-links:" + sid) or []
            links_now = merge_versions(saved_links, links_now, lambda r: (r["period_end"], r["published_at"], r["evidence"]))
            combined = combine_editions(previous, eligible, partial=partial)
            self.store.write(c, "api-finance:" + sid, combined)
            if links_now:
                self.store.write(c, "api-links:" + sid, links_now)
            if checked_through:
                self.store.write(c, "api-index-through:" + sid, max(checked_through, self.store.read(c, "api-index-through:" + sid) or ""))
            observed = moment.isoformat()
            log_key = "api-finance-observations:" + sid
            old_log = self.store.read(c, log_key) or {}
            if previous and not old_log:
                old_log = observation_log({}, previous, None)
            log = observation_log(old_log, combined, observed)
            self.store.write(c, log_key, log)
            publish_results(self.store, c, sid, combined, links_now, log, job["as_of"], observed)
            if distributions is not None:
                key = "api-dividends:" + sid
                self.store.write(c, key, combine_dividends(self.store.read(c, key), distributions))
            if change is not None:
                before = {edition_key(row): row for row in previous}
                part["dates"] = sorted({row["row"]["date"] for row in combined if before.get(edition_key(row)) != row})
                part["note"] = "；".join(filter(None, (source_issue, index_issue)))
                part["coverage"] = "partial" if partial or index_issue or not combined else "complete"
                return
            cutoff = day(job["as_of"])
            first = f"{cutoff.year - history_years()}-01-01"
            current = latest_editions([r for r in self.store.read(c, "api-links:" + sid) or []
                                       if r["period_end"] >= first and r["published_at"] <= job["as_of"]])
            live = {edition_key(r): r for r in combined}
            businesses = []
            business_key = "api-business:" + sid
            profiles = {r["version"]: r for r in self.store.read(c, business_key) or [] if r.get("profile")}
            for kind in ("annual", "interim"):
                business_part = next(p for p in job["materials"] if p["kind"] == kind)
                link = next((r for r in reversed(current) if r["kind"] == kind), None)
                edition = live.get((link["period_end"], link["published_at"], link["evidence"])) if link and not link.get("issue") else None
                total = edition["supplement"]["facts"].get("sales") if edition else None
                note = "本地缺少与本期报告对应的营业收入" if not total else ""
                if total:
                    lines = edition["supplement"].get("bank_income", [])
                    notes = {d: note for d in ("product", "industry", "region")}
                    if lines:
                        notes["product"] = "合并利润表的利息、手续费及其他净收入加总与当期营业收入一致"
                    version = edition["row"]["sha256"]
                    profile = profiles.pop(version, {})
                    businesses.append(dict(kind=kind, period=link["period_end"], published=link["published_at"],
                        version=version, source="麦蕊利润表", profile=profile.get("profile", ""),
                        profile_page=profile.get("profile_page"),
                        total=total["value"], lines=lines, notes=notes, net_income_breakdown=bool(lines)))
                business_part.update(state="ready" if total else "failed", coverage="partial", count=int(bool(total)),
                                     note=(index_issue or note) if not link else note)
            self.store.write(c, business_key, [*businesses, *profiles.values()])
            view = read_page(self.store, c, sid, for_job=True)
            gaps = view["finance_gaps"]
            absent = missing_fields(view["finance"], view["inapplicable"])
            ok = bool(view["finance"]) and not gaps and not absent and not source_issue
            note = source_issue
            if not note and not ok:
                note = (f"{len(gaps)} 个报告期缺数据，{absent} 项累计或单季字段待补"
                        if view["finance"] else "麦蕊接口暂无可展示的财务数据")
            part.update(state="ready" if view["finance"] else "failed", coverage="complete" if ok else "partial",
                        count=len(view["finance"]), note=note)
        (change or (lambda kind, action: self._update(sid, token, kind, action)))("finance", publish)

    def file(self, sid, kind, object_id):
        if kind == "prices":
            with self.store.db.read() as c:
                ids = self.store.stock_ids(c, sid)
                if any((self.store.read(c, "api-prices:" + key) or {}).get("version") == object_id for key in ids):
                    raw = Originals(self.store.db).get(object_id)
                    return dict(stock_id=sid, kind=kind, object_id=object_id, media_type="application/json",
                                content=base64.b64encode(raw).decode("ascii"))
        raise StockError("stock_file_missing", "此股票没有对应的本地文件。财报可通过披露链接查看", 404)
