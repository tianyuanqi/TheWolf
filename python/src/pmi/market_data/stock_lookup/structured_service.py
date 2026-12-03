"""正式个股入口。一次任务发布接口事实和披露链接，读取不依赖原件池。"""

import base64
from datetime import datetime
import re
from time import time

from pmi.market_data.storage.database import digest, location
from pmi.market_data.storage.documents import Documents
from pmi.market_data.storage.originals import Originals
from .archived_ratios import with_archived_ratios
from .bse_reports import BseReports
from .business_f10 import EM, EM_HOST, THS, collect, response as business_response
from .dividends import combine_dividends, dividend_records
from .finance_results import observation_log, publish_results, released_inputs
from .exchange_inputs import ExchangeInputs, count_request
from .exchange_capital import issued_figure, read_total_shares
from .f10_source import HOST as F10_HOST
from .mairui_finance import MairuiClient, TABLES, combine_editions, edition_key, finance_editions, selected_receipt
from .market_sources import MarketDownload, Material, market_scope
from .peer_quotes import latest_closed
from .repository import DOMAIN
from .service import ACTIVE, StockLookup, parts_for
from .sources import SHANGHAI, StockError, day, invalid, decode, local_bytes, verify_material
from .sse_reports import SseReports, latest_editions
from .structured_view import read_page
from .szse import DAY_K_BASIS as SZSE_DAY_K_BASIS, SzseReports


def merge_versions(old, incoming, key):
    index = {key(row): row for row in old}
    index.update({key(row): row for row in incoming})
    return [index[k] for k in sorted(index)]


def materials_complete(materials: list[dict]) -> bool:
    return all(p["state"] == "ready" and p.get("coverage") != "partial" for p in materials)


def set_page_result(job: dict, page: dict) -> None:
    """按当前资料与估值口径计算下载结果，旧单可在只读副本上复用。"""
    job["peer_note"] = job.get("peer_note") or page["issues"]["peers"]
    valuation_ok = all(v["value"] is not None or v["base"] is not None and float(v["base"]) <= 0
                       or v["reason"].startswith("不适用") for v in page["valuation"]["items"])
    complete = bool(page["prices"]["daily"] and page["finance"] and page["business"] and page["peers"]
                    and not job["peer_note"] and not job.get("business_issue") and valuation_ok
                    and materials_complete(job["materials"]))
    issues = "。".join(filter(None, (job.get("business_issue"), job["peer_note"])))
    job.update(page_complete=complete, summary="五个模块均已从本地数据库读取" if complete else
               "部分资料尚未齐备。" + (issues or "查看下载明细可见缺项原因。"))


class StructuredStockLookup(StockLookup):
    order_prefix = "api-job:"

    def _plan(self, sid, record=None, *, now=None):
        if self.source is None:
            return None, "尚未配置股票接口来源"
        if now is None:
            now = datetime.now(SHANGHAI)
        today = now.date()
        with self.store.db.read() as c:
            catalog = self.store.catalog_data(c)
            listed = any(r["id"] == sid for r in catalog["stocks"])
        if not listed:
            return None, "股票不在当前上市目录内"
        try:
            cutoff = (record or {}).get("as_of") or today.isoformat()
            business_source = "、".join(label for host, label in ((F10_HOST, THS), (EM_HOST, EM))
                                       if host in self.source.hosts)
            plan = market_scope(self.source.root, sid, today, cutoff, hosts=self.source.hosts,
                                catalog_member=True, business_source=business_source)
            if not plan["registered"]:
                return None, plan.get("reason") or "尚未配置本市场的公开数据接口"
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
        with self.store.db.read() as c:
            stock = self.store.identity(c, sid)
            _, saved_id = self.store.stock_keys(c, sid)
            saved = self.store.read(c, "api-job:" + stock["id"])
            key = stock["id"] if saved else saved_id
            saved = saved or self.store.read(c, "api-job:" + key)
            if saved and saved.get("lease", 0) <= time():
                self._current_capital_status(c, key, saved)
        now = datetime.now(SHANGHAI)
        current_day = now.date().isoformat()
        plan, reason = self._plan(stock["id"], now=now)
        as_of = plan["as_of"] if plan else current_day
        preview = dict(saved, stock=stock) if saved else dict(stock=stock, as_of=as_of, materials=parts_for(day(as_of), plan), request_id=None)
        plan_id = self._plan_id(plan)
        view = self._view(preview, bool(plan), reason or preview.get("summary"), plan_id)
        view["page_complete"] = bool(preview.get("page_complete"))
        view["job_active"] = preview.get("lease", 0) > time()
        return view

    def _current_capital_status(self, c, sid: str, job: dict) -> None:
        """旧单当时的分类核实结果保留在库，只在返回的详情中按交易所总数解释。"""
        part = next((p for p in job["materials"] if p["kind"] == "capital"), None)
        target = job.get("price_day")
        if not target or not part or part.get("source") != "所属交易所 A 股总股本":
            return
        part.update(period=f"{target} 收盘的交易所总股数", source="所属交易所总股数")
        if part["state"] not in ("ready", "failed"):
            return
        # 失败的旧更新可能没有自己的对象编号，同日此前发布的交易所回执仍可用。
        row = c.execute("SELECT revision FROM state WHERE domain_id=? AND key=?",
                        (DOMAIN, f"api-total-shares:{sid}:{target}")).fetchone()
        revision = row[0] if row else None
        saved = Documents(c).get(revision) if revision else None
        total = issued_figure(saved, sid, target, f"缺少 {target} 收盘日的交易所总股数",
                              read_original=Originals(self.store.db).get)
        part["object_id"] = revision
        if total.value is None:
            part.update(state="failed", coverage="partial", count=0, note=total.reason)
        else:
            part.update(state="ready", coverage="complete", count=1, note=None)
        if materials_complete(job["materials"]):
            set_page_result(job, read_page(self.store, c, sid))
        elif job.get("page_complete"):
            job.update(page_complete=False, summary="部分资料尚未齐备。查看下载明细可见缺项原因。")

    @staticmethod
    def _plan_id(plan):
        return digest(["structured-stock-v3", plan["stock_id"], plan["as_of"], plan["price_day"],
                       plan["parts"], plan.get("peer_enabled"), plan["max_requests"], plan.get("valid_until")]) if plan else None

    def start(self, sid, request_id, expected_plan=None, report_kind=None):
        self.check_writes()
        if report_kind is not None:
            raise invalid("请使用个股的「下载数据」更新结构化资料")
        with self.work_lock, self.store.transaction() as c:
            stock = self.store.identity(c, sid)
            sid = stock["id"]
            key = "api-job:" + sid
            previous = self.store.read(c, key)
            intent = self.store.read(c, "request:" + request_id)
            if intent is not None and intent != ["structured-download", sid]:
                raise StockError("stock_request_conflict", "请求标识已用于其他操作")
            if intent is not None or previous and (previous["request_id"] in self.running or previous.get("lease", 0) > time()):
                return self.details(sid)
            moment = datetime.now(SHANGHAI)
            plan, reason = self._plan(sid, now=moment)
            if not plan or expected_plan and expected_plan != self._plan_id(plan):
                raise StockError("stock_plan_changed", reason or "股票下载范围已变化，请重新读取")
            self.store.ensure_domain(c)
            plan["refresh_sources"] = previous is not None
            plan["first_click_at"] = moment.isoformat()
            meter = "exchange-usage:" + sid + ":" + plan["as_of"]
            materials = parts_for(day(plan["as_of"]), plan)
            for part in materials:
                part.update(state="downloading", note=None)
            job = dict(stock=stock, as_of=plan["as_of"], price_day=plan["price_day"], materials=materials, first_click_at=plan["first_click_at"],
                       request_id=request_id, lease=int(time()) + 180, requests=self.store.read(c, meter) or 0,
                       max_requests=plan["max_requests"], page_complete=False,
                       refresh_sources=plan["refresh_sources"])
            self.store.write(c, key, job)
            self.store.write(c, "request:" + request_id, ["structured-download", sid])
        with self.work_lock:
            self.running.add(request_id)
            future = self.pool.submit(self._download, sid, request_id, plan)
            future.add_done_callback(lambda done: self._finished(request_id, done))
        return self.details(sid)

    def _update(self, sid, token, kind, action):
        self.check_writes()
        with self.store.transaction() as c:
            key = "api-job:" + sid
            job = self.store.read(c, key)
            if not job or job["request_id"] != token:
                raise invalid("下载任务已变更")
            part = next((p for p in job["materials"] if p["kind"] == kind), None)
            spent = job["requests"]
            job["lease"] = int(time()) + 180
            action(c, job, part)
            if job["requests"] != spent:
                self.store.write(c, "exchange-usage:" + sid + ":" + job["as_of"], job["requests"])
            self.store.write(c, key, job)
        return True

    def _market(self, sid, token, plan):
        folder = self.catalog_root / plan["listing_catalog_date"] if self.catalog_root and plan.get("listing_catalog_date") else None
        market = MarketDownload(self.source, plan, listing_folder=folder)
        inputs = ExchangeInputs(self.store, self.source, plan, lambda kind, fn: self._update(sid, token, kind, fn), self.check_writes)
        market.inputs = inputs
        market.remote = {"SH": SseReports, "SZ": SzseReports, "BJ": BseReports}[plan["market"]](sid, day(plan["as_of"]), inputs)
        return market

    def _financial_tables(self, sid, plan, *, revised=()):
        def table_key(table):
            return "api-mairui:" + sid + ":" + table

        with self.store.db.read() as c:
            existing = {table: self.store.read(c, table_key(table)) for table in TABLES}
        billing_day = datetime.now(SHANGHAI).date().isoformat()
        end = plan["as_of"]
        start = f"{day(end).year - 5}-01-01"
        tables, pending = {}, []
        for k in TABLES:
            if k == "dividends" and sid.endswith(".BJ"):
                continue
            # 最早一年一月的股数须有上年末依据。只扩股本表，不增加财报期数。
            first = f"{day(start).year - 1}-12-31" if k == "capital" else start
            record = existing[k] or {}
            if record.get("windows"):
                tables[k] = record["windows"]
            if (record.get("checked") != billing_day or record.get("requested") != [first, end] or revised or
                    plan.get("refresh_sources")):
                pending.append((k, first))
        if not pending:
            return tables, None
        path = self.source.root / "mairui.licence"
        if not path.is_file():
            return tables, ("已使用本地麦蕊回执，缺少已配置的正式使用证书补查缺表或新版本" if tables else
                            "麦蕊财务接口尚未配置可用于正式本地保存的证书")
        info = location(path)
        if info.st_mode & 0o077 or info.st_size > 128:
            raise invalid("麦蕊证书文件权限或格式无效")
        certificate = local_bytes(path, 128).decode("ascii").strip()
        if not re.fullmatch(r"[A-Za-z0-9-]{16,80}", certificate):
            raise invalid("麦蕊证书格式无效")

        def reserve():
            self.check_writes()
            with self.store.transaction() as c:
                key = "mairui-used:" + datetime.now(SHANGHAI).date().isoformat()
                used = self.store.read(c, key) or 0
                if used >= 500:
                    raise StockError("stock_budget", "本机今日麦蕊请求已达 500 次上限")
                self.store.write(c, key, used + 1)

        client = MairuiClient(certificate, reserve)
        issues = []
        for table, first in pending:
            try:
                lower = first
                previous = existing[table] or {}
                if (previous.get("checked") and previous.get("requested") and previous.get("windows")
                        and previous["requested"][0] <= first
                        and not plan.get("refresh_sources")):
                    lower = max(first, f"{day(previous['requested'][1]).year - 1}-01-01")
                    if revised:
                        lower = max(first, min(lower, *revised))
                raw = client.fetch(sid, table, lower, end)
                payload, invalid_rows = selected_receipt(raw, table, sid)
                with self.store.transaction() as c:
                    current = self.store.read(c, table_key(table)) or {}
                    windows = list(current.get("windows", []))
                    if payload not in windows:
                        windows.append(payload)
                    self.store.write(c, table_key(table), dict(current, windows=windows, requested=[first, end],
                                     checked=billing_day if not invalid_rows else None, rejected=invalid_rows,
                                     click=plan.get("first_click_at")))
                tables[table] = windows
                if invalid_rows:
                    issues.append(f"{table} 有 {invalid_rows} 行身份或报告期待核")
            except StockError as exc:
                issues.append(f"{table} · {exc.message}")
                if exc.code == "stock_budget":
                    break
        return tables, "；".join(issues) or None

    def _download(self, sid, token, plan):
        def update(kind, fn):
            return self._update(sid, token, kind, fn)

        def failed(kind, note):
            update(kind, lambda c, job, part: part.update(state="failed", coverage="partial", note=note))

        try:
            market = self._market(sid, token, plan)
            try:
                if "prices" not in plan["parts"]:
                    raise invalid(plan["issues"].get("prices") or "交易所日行情尚未配置")
                with self.store.db.read() as c:
                    quote = self.store.read(c, "api-prices:" + sid)
                if (not plan["refresh_sources"] and quote and quote.get("through") == plan["price_day"] and
                        (sid[-2:] != "SZ" or quote["data"].get("turnover_basis") == SZSE_DAY_K_BASIS)):
                    update("prices", lambda c, job, part: part.update(state="ready", coverage="complete",
                           count=len(quote["data"]["rows"]), object_id=quote["version"], values=quote["values"], note=None,
                           period=f"{quote['data']['rows'][0]['date']} 至 {quote['through']}（含成交量、成交额）"))
                else:
                    material = market.read("prices")
                    count, values = verify_material(material.raw, sid, "prices", material.spec, day(plan["as_of"]))
                    quote = {"data": decode(material.raw), "version": material.spec["sha256"], "values": values,
                             "through": plan["price_day"], "source": material.spec["source"], "acquired": datetime.now(SHANGHAI).isoformat()}
                    def publish_prices(c, job, part):
                        obj = Originals(self.store.db).put(material.raw, "application/json")
                        revision = self.store.write(c, "api-prices:" + sid, quote)
                        c.execute("INSERT OR IGNORE INTO document_original VALUES (?,?)", (revision, obj))
                        part.update(state="ready", coverage="complete", count=count, object_id=obj, values=values, note=None,
                                    period=f"{quote['data']['rows'][0]['date']} 至 {quote['through']}（含成交量、成交额）")
                    update("prices", publish_prices)
            except (ValueError, OSError, KeyError, StockError) as exc:
                note = exc.message if isinstance(exc, StockError) else "交易所日行情未通过校验"
                failed("prices", f"目标收盘日 {plan['price_day']} · {note}")

            if "capital" in plan["parts"]:
                try:
                    with self.store.db.read() as c:
                        saved_quote = self.store.read(c, "api-prices:" + sid)
                    bars = (saved_quote or {}).get("data", {}).get("rows", [])
                    if not bars or bars[-1]["date"] != plan["price_day"]:
                        raise invalid("缺少目标交易日已核实的不复权收盘价")
                    bar = bars[-1]
                    key = f"api-total-shares:{sid}:{bar['date']}"
                    with self.store.db.read() as c:
                        previous = self.store.read(c, key)
                    capital = previous
                    if plan["refresh_sources"] or issued_figure(previous, sid, bar["date"]).value is None:
                        capital = read_total_shares(market.inputs, bar)
                    def publish_capital(c, job, part):
                        revision = self.store.write(c, key, capital)
                        c.executemany("INSERT OR IGNORE INTO document_original VALUES (?,?)",
                                      ((revision, ref["object_id"]) for ref in capital["sources"]))
                        part.update(state="ready", count=1, coverage="complete", object_id=revision, note=None)
                    update("capital", publish_capital)
                except (ValueError, OSError, KeyError, TypeError, StockError) as exc:
                    failed("capital", exc.message if isinstance(exc, StockError) else "交易所总股数响应无法读取")

            try:
                if "finance" not in plan["parts"]:
                    raise invalid(plan["issues"].get("finance") or "交易所披露目录尚未配置")
                index_issue = None
                try:
                    links, _ = market.remote.disclosures("finance", Material(b"", {}))
                    links = market.remote.editions or links
                    index_issue = market.remote.history_issue
                except (ValueError, OSError, KeyError, StockError) as exc:
                    links = []
                    index_issue = exc.message if isinstance(exc, StockError) else "交易所公告未能读取"
                with self.store.db.read() as c:
                    previous_links = self.store.read(c, "api-links:" + sid) or []
                    saved_editions = self.store.read(c, "api-finance:" + sid) or []
                    bank_proofs = self.store.read(c, "bank-net-income-proof:" + sid) or {}
                    share_checks = [*(self.store.read(c, "share-verification:" + sid) or []),
                                    *(self.store.read(c, "valuation-shares:" + sid) or [])]
                old_versions = {(r["period_end"], r["published_at"], r["evidence"]) for r in previous_links}
                changed = {r["period_end"] for r in links if (r["period_end"], r["published_at"], r["evidence"]) not in old_versions}
                tables, source_issue = self._financial_tables(sid, plan, revised=changed)
                links = merge_versions(previous_links, links, lambda r: (r["period_end"], r["published_at"], r["evidence"]))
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
                editions = with_archived_ratios(self.source.root, sid, editions, saved_editions)
                self._publish_finance(sid, token, editions, links, source_issue, index_issue,
                                      partial=bool(source_issue), distributions=distributions)
            except (ValueError, OSError, KeyError, StockError) as exc:
                message = exc.message if isinstance(exc, StockError) else "财务数据或披露链接未通过校验"
                for kind in ("finance", "annual", "interim"):
                    failed(kind, message)

            if plan.get("business_enabled"):
                try:
                    self._refresh_business(sid, token, plan)
                except (ValueError, OSError, KeyError, StockError) as exc:
                    message = exc.message if isinstance(exc, StockError) else "经营分项更新未完成"
                    for kind in ("annual", "interim"):
                        failed(kind, message)

            if plan.get("peer_enabled"):
                try:
                    peer = self.peers.start(sid, token, inline=True)
                    update(None, lambda c, job, part: job.update(peer_note=peer["note"]))
                except StockError as exc:
                    update(None, lambda c, job, part: job.update(peer_note=exc.message))
        finally:
            def finish(c, job, _):
                view = read_page(self.store, c, sid)
                for part in job["materials"]:
                    if part["state"] in ACTIVE:
                        part.update(state="failed", note="此项接口未完成，可补取")
                set_page_result(job, view)
                job["lease"] = 0
            update(None, finish)

    def _refresh_business(self, sid, token, plan):
        key = "api-f10-business:" + sid
        with self.store.db.read() as c:
            cached = self.store.read(c, key) or {}
            links = self.store.read(c, "api-links:" + sid) or []

        def fetch(url):
            self.source.check_url(url)
            self._update(sid, token, None, lambda c, job, part: count_request(job, plan))
            data, body, fingerprint = business_response(self.source, url)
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
                job["business_issue"] = "经营分析更新 · " + "；".join(dict.fromkeys(issues))
            for part in job["materials"]:
                kind = part["kind"]
                if kind not in ("annual", "interim"):
                    continue
                record = records.get(kind)
                if record and record["report"]["lines"]:
                    part.update(state="ready", count=1, period=record["report"]["period"],
                                note="已保存 F10 收入分项")
                elif record:
                    part.update(state="ready", coverage="partial", count=1, period=record["report"]["period"],
                                note="已保存 F10 分组合计，本期接口未返回收入分项")
                elif cached.get(kind, {}).get("report", {}).get("lines"):
                    part.update(state="ready", coverage="partial", count=1, note="本次未取得新分项，显示上次下载的数据")
                else:
                    part["note"] = "本次接口未返回该类报告的收入分项"
        self._update(sid, token, None, publish)

    def _publish_finance(self, sid, token, editions, links, source_issue, index_issue, *, partial, distributions=None):
        def publish(c, job, part):
            previous = self.store.read(c, "api-finance:" + sid) or []
            moment = datetime.now(SHANGHAI)
            eligible, links_now = released_inputs(editions, links, moment)
            combined = combine_editions(previous, eligible, partial=partial)
            self.store.write(c, "api-finance:" + sid, combined)
            if links_now:
                self.store.write(c, "api-links:" + sid, links_now)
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
            cutoff = day(job["as_of"])
            first = f"{cutoff.year - 5}-01-01"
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
            view = read_page(self.store, c, sid)
            gaps = view["finance_gaps"]
            absent = sum(1 for row in view["finance"] for m in row["metrics"]
                         if not m["reason"].startswith("不适用") and (m["value"] is None or m["quarter"] is None))
            ok = bool(view["finance"]) and not gaps and not absent and not source_issue
            note = source_issue
            if not note and not ok:
                note = (f"{len(gaps)} 个报告期缺数据，{absent} 项累计或单季字段待补"
                        if view["finance"] else "麦蕊接口暂无可展示的财务数据")
            part.update(state="ready" if view["finance"] else "failed", coverage="complete" if ok else "partial",
                        count=len(view["finance"]), note=note)
        self._update(sid, token, "finance", publish)

    def file(self, sid, kind, object_id):
        if kind == "prices":
            with self.store.db.read() as c:
                current, saved = self.store.stock_keys(c, sid)
                quote = self.store.read(c, "api-prices:" + current) or self.store.read(c, "api-prices:" + saved)
                if quote and quote["version"] == object_id:
                    raw = Originals(self.store.db).get(object_id)
                    return dict(stock_id=sid, kind=kind, object_id=object_id, media_type="application/json",
                                content=base64.b64encode(raw).decode("ascii"))
        raise StockError("stock_file_missing", "此股票没有对应的本地文件。财报可通过披露链接查看", 404)
