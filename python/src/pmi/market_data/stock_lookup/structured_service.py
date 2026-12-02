"""正式个股入口。一次任务发布接口事实和披露链接，读取不依赖原件池。"""

import base64
from datetime import datetime
import re
from time import time

from pmi.market_data.storage.database import digest, location
from pmi.market_data.storage.originals import Originals
from .bse_reports import BseReports
from .exchange_inputs import ExchangeInputs
from .exchange_capital import a_share_figure, beijing_class_evidence, checked_capital, read_total_shares
from .f10_source import HOST as F10_HOST
from .mairui_finance import MairuiClient, TABLES, combine_editions, complete_table_row, edition_key, finance_editions, table_rows, version
from .filing_coverage import period_checks
from .market_sources import MarketDownload, Material, market_scope
from .peer_quotes import latest_closed
from .service import ACTIVE, StockLookup, parts_for
from .sources import SHANGHAI, StockError, day, invalid, decode, local_bytes, verify_material
from .sse_reports import SseReports, latest_editions
from .structured_view import read_page
from .szse import DAY_K_BASIS as SZSE_DAY_K_BASIS, SzseReports


def merge_versions(old, incoming, key):
    index = {key(row): row for row in old}
    index.update({key(row): row for row in incoming})
    return [index[k] for k in sorted(index)]


def resumable(job, today):
    if job and (job.get("lease", 0) > 0 or job["as_of"] == today and not job.get("page_complete")):
        return job
    return None


class StructuredStockLookup(StockLookup):
    order_prefix = "api-job:"

    def _plan(self, sid, record=None):
        if self.source is None:
            return None, "尚未配置股票接口来源"
        now = datetime.now(SHANGHAI)
        today = now.date()
        with self.store.db.read() as c:
            catalog = self.store.catalog_data(c)
            listed = any(r["id"] == sid for r in catalog["stocks"])
        if not listed:
            return None, "股票不在当前上市目录内"
        try:
            cutoff = (record or {}).get("as_of") or today.isoformat()
            plan = market_scope(self.source.root, sid, today, cutoff, hosts=self.source.hosts, catalog_member=True)
            if not plan["registered"]:
                return None, plan.get("reason") or "尚未配置本市场的公开数据接口"
            observed = datetime.fromisoformat(record["first_click_at"]) if record and record.get("first_click_at") else now
            through = latest_closed(plan["market"], observed)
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
                plan["parts"]["capital"]["source"] = "所属交易所 A 股总股本"
            if plan.get("manual") and F10_HOST in self.source.hosts:
                plan["peer_enabled"] = True
            for kind in ("finance", "annual", "interim"):
                if kind in plan["parts"]:
                    plan["parts"][kind]["source"] = "交易所披露索引、麦蕊财务接口"
            return plan, None
        except (OSError, ValueError, KeyError, StopIteration, StockError):
            return None, "股票来源范围或交易日历暂不能核实"

    def research(self, sid, *, quarter_series=False):
        with self.store.db.read() as c:
            self.store.identity(c, sid)
            return read_page(self.store, c, sid, quarter_series=quarter_series)

    def details(self, sid):
        with self.store.db.read() as c:
            stock = self.store.identity(c, sid)
            _, saved_id = self.store.stock_keys(c, sid)
            saved = self.store.read(c, "api-job:" + stock["id"]) or self.store.read(c, "api-job:" + saved_id)
        # 同日补缺沿用原观察时点；新的交易日或披露日可以从同一按钮检查更新。
        current_day = datetime.now(SHANGHAI).date().isoformat()
        resume = resumable(saved, current_day)
        plan, reason = self._plan(stock["id"], resume)
        as_of = plan["as_of"] if plan else current_day
        preview = dict(saved, stock=stock) if saved else dict(stock=stock, as_of=as_of, materials=parts_for(day(as_of), plan), request_id=None)
        plan_id = self._plan_id(plan)
        view = self._view(preview, bool(plan), reason or preview.get("summary"), plan_id)
        view["page_complete"] = bool(preview.get("page_complete"))
        view["job_active"] = preview.get("lease", 0) > time()
        return view

    @staticmethod
    def _plan_id(plan):
        return digest(["structured-stock-v2", plan["stock_id"], plan["as_of"], plan["price_day"],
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
            resume = resumable(previous, moment.date().isoformat())
            plan, reason = self._plan(sid, resume)
            if not plan or expected_plan and expected_plan != self._plan_id(plan):
                raise StockError("stock_plan_changed", reason or "股票下载范围已变化，请重新读取")
            self.store.ensure_domain(c)
            plan["first_click_at"] = resume["first_click_at"] if resume else moment.isoformat()
            plan["retry_click"] = bool(resume)
            plan["observed_disclosures"] = (resume or {}).get("observed_disclosures", [])
            meter = "exchange-usage:" + sid + ":" + plan["as_of"]
            materials = parts_for(day(plan["as_of"]), plan)
            for part in materials:
                part.update(state="downloading", note=None)
            job = dict(stock=stock, as_of=plan["as_of"], price_day=plan["price_day"], materials=materials, first_click_at=plan["first_click_at"],
                       request_id=request_id, lease=int(time()) + 180, requests=self.store.read(c, meter) or 0,
                       max_requests=plan["max_requests"], page_complete=False,
                       observed_disclosures=plan["observed_disclosures"])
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

    def _financial_tables(self, sid, plan):
        def table_key(table):
            return "api-mairui:" + sid + ":" + table

        with self.store.db.read() as c:
            existing = {table: self.store.read(c, table_key(table)) for table in TABLES}
        billing_day = datetime.now(SHANGHAI).date().isoformat()
        first = str(day(plan["as_of"]).year - 5) + "-01-01"
        filings = {r["period_end"]: r for r in latest_editions(plan["finance_links"]) if not r.get("issue")
                   and r["period_end"] >= first and r["published_at"] <= plan["as_of"]}
        stamps = {end: digest([end, r["published_at"], r["evidence"]]) for end, r in filings.items()}
        tables, ranges = {}, {}
        for k in TABLES:
            record = existing[k] or {}
            if record.get("windows"):
                tables[k] = record["windows"]
            seen = record.get("covered", {})
            pending = [end for end in stamps if seen.get(end) != stamps[end]]
            if pending and not (record.get("checked") == billing_day and record.get("attempted") == stamps):
                ranges[k] = (min(pending), max(filings[p]["published_at"] for p in pending))
        if not ranges:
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
        try:
            for table, (start, end) in ranges.items():
                raw = client.fetch(sid, table, start, end)
                rows = table_rows(raw, table, plan["as_of"])
                current = existing[table] or {}
                covered = dict(current.get("covered", {}))
                for period, link in filings.items():
                    if start <= period <= end:
                        matched = version(rows.get(period, []), link["published_at"], effective=table == "capital")
                        if complete_table_row(table, matched, link):
                            covered[period] = stamps[period]
                        else:
                            covered.pop(period, None)
                windows = list(current.get("windows", []))
                payload = raw.decode("utf-8")
                if payload not in windows:
                    windows.append(payload)
                with self.store.transaction() as c:
                    self.store.write(c, table_key(table), dict(windows=windows, covered=covered, attempted=stamps, checked=billing_day))
                tables[table] = windows
        except StockError as exc:
            return tables, exc.message
        return tables, None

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
                if (quote and quote.get("through") == plan["price_day"] and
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
                        capital = self.store.read(c, key)
                    if not checked_capital(capital, sid, bar["date"]) or capital.get("retry_company"):
                        capital = read_total_shares(market.inputs, bar, plan["issuer"])
                    if sid.endswith(".BJ") and not capital.get("a_shares"):
                        capital = beijing_class_evidence(market.inputs, capital)
                    def publish_capital(c, job, part):
                        revision = self.store.write(c, key, capital)
                        c.executemany("INSERT OR IGNORE INTO document_original VALUES (?,?)",
                                      ((revision, ref["object_id"]) for ref in capital["sources"]))
                        if capital.get("class_evidence"):
                            c.execute("INSERT OR IGNORE INTO document_original VALUES (?,?)", (revision, capital["class_evidence"]))
                        headline = a_share_figure(capital, sid, bar["date"])
                        if headline.value is None:
                            part.update(state="failed", count=0, coverage="partial", object_id=revision, note=headline.reason)
                        else:
                            part.update(state="ready", count=1, coverage="complete", object_id=revision, note=None)
                    update("capital", publish_capital)
                except (ValueError, OSError, KeyError, TypeError, StockError) as exc:
                    failed("capital", exc.message if isinstance(exc, StockError) else "交易所普通股总股本响应未通过核对")

            try:
                if "finance" not in plan["parts"]:
                    raise invalid(plan["issues"].get("finance") or "交易所披露目录尚未配置")
                links, _ = market.remote.disclosures("finance", Material(b"", {}))
                links = merge_versions([], market.remote.editions or links, lambda r: (r["period_end"], r["published_at"], r["evidence"]))
                def save_links(c, job, part):
                    previous = self.store.read(c, "api-links:" + sid) or []
                    combined = merge_versions(previous, links, lambda r: (r["period_end"], r["published_at"], r["evidence"]))
                    self.store.write(c, "api-links:" + sid, combined)
                    plan["finance_links"] = combined
                update("finance", save_links)
                tables, source_issue = self._financial_tables(sid, plan)
                with self.store.db.read() as c:
                    bank_proofs = self.store.read(c, "bank-net-income-proof:" + sid) or {}
                checked = {}
                local = self.source.root / "verified-finance" / (sid + ".json")
                try:
                    bundle = decode(local_bytes(local, 1024 * 1024))
                    if bundle.get("stock_id") == sid and isinstance(bundle.get("baostock_profit", []), list) and isinstance(
                            bundle.get("bank_net_references", {}), dict):
                        checked = bundle
                except (StockError, ValueError, OSError):
                    pass  # 缺少或损坏的可选佐证只影响依赖它的字段。
                editions = finance_editions(sid, plan["finance_links"], tables, plan["as_of"],
                    bank_proofs={**checked.get("bank_net_references", {}), **bank_proofs},
                    profit_receipts=checked.get("baostock_profit", []))
                if not editions:
                    raise invalid(source_issue or "财务接口字段与该股披露期或版本尚未匹配")
                self._publish_finance(sid, token, editions, source_issue or market.remote.history_issue,
                                      partial=bool(source_issue or set(tables) != set(TABLES)))
            except (ValueError, OSError, KeyError, StockError) as exc:
                message = exc.message if isinstance(exc, StockError) else "财务数据或披露链接未通过校验"
                for kind in ("finance", "annual", "interim"):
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
                job["peer_note"] = view["issues"]["peers"]
                valuation_ok = all(v["value"] is not None or v["base"] is not None and float(v["base"]) <= 0
                                   or v["reason"].startswith("不适用") for v in view["valuation"]["items"])
                complete = bool(view["prices"]["daily"] and view["finance"] and view["business"]
                                and view["peers"] and not view["issues"]["peers"] and valuation_ok
                                and all(p["state"] == "ready" and p.get("coverage") != "partial" for p in job["materials"]))
                job.update(lease=0, page_complete=complete,
                           summary="五个模块均已从本地数据库读取" if complete else
                           "部分资料尚未齐备。" + (job["peer_note"] or "查看下载明细可见缺项原因。"))
            update(None, finish)

    def _publish_finance(self, sid, token, editions, index_issue, *, partial):
        def publish(c, job, part):
            previous = self.store.read(c, "api-finance:" + sid) or []
            combined = combine_editions(previous, editions, partial=partial)
            self.store.write(c, "api-finance:" + sid, combined)
            cutoff = day(job["as_of"])
            first = f"{cutoff.year - 5}-01-01"
            current = latest_editions([r for r in self.store.read(c, "api-links:" + sid) or []
                                       if r["period_end"] >= first and r["published_at"] <= job["as_of"]])
            live = {edition_key(r): r for r in combined}
            businesses, gaps = [], []
            quote = self.store.read(c, "api-prices:" + sid) or {}
            listed = quote.get("data", {}).get("listed_on")
            missing = period_checks({r["period_end"]: r for r in current}, {}, cutoff, day(listed) if listed else None)
            gaps.extend({"period": period, "reason": why} for period, why in missing.items())
            for link in current:
                key = (link["period_end"], link["published_at"], link["evidence"])
                if link.get("issue") or key not in live:
                    gaps.append({"period": key[0], "reason": link.get("issue") or "接口缺少同版财务字段"})
            for kind in ("annual", "interim"):
                business_part = next(p for p in job["materials"] if p["kind"] == kind)
                link = next((r for r in reversed(current) if r["kind"] == kind), None)
                edition = live.get((link["period_end"], link["published_at"], link["evidence"])) if link and not link.get("issue") else None
                total = edition["supplement"]["facts"].get("sales") if edition else None
                note = "尚缺与本期对应的主业介绍和完整收入构成接口"
                if total:
                    lines = edition["supplement"].get("bank_income", [])
                    notes = {d: note for d in ("product", "industry", "region")}
                    if lines:
                        notes["product"] = "合并利润表的利息、手续费及其他净收入加总与当期营业收入一致"
                    businesses.append(dict(kind=kind, period=link["period_end"], published=link["published_at"],
                        version=edition["row"]["sha256"], source="麦蕊利润表", profile="", profile_page=None,
                        total=total["value"], lines=lines, notes=notes, net_income_breakdown=bool(lines)))
                business_part.update(state="ready" if total else "failed", coverage="partial", count=int(bool(total)), note=note)
            self.store.write(c, "api-business:" + sid, businesses)
            job["finance_gaps"] = gaps
            # 根据页面实际可用的累计和单季逐格评估；一份收入表或一个链接不足以判为齐全。
            view = read_page(self.store, c, sid)
            absent = sum(1 for row in view["finance"] for m in row["metrics"]
                         if not m["reason"].startswith("不适用") and (m["value"] is None or m["quarter"] is None))
            ok = bool(view["finance"]) and not gaps and not absent and not index_issue
            note = index_issue or (f"{len(gaps)} 个报告期缺同版数据，{absent} 项累计或单季字段待补" if not ok else None)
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
