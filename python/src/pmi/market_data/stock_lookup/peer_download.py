"""单股手动请求一个 F10 三级行业。成员、行情组、财务组逐项保留可用版本。"""

from datetime import datetime, timedelta
from hashlib import sha256
import json
from urllib.parse import urlsplit

from pmi.market_data import run_log
from pmi.market_data.storage import StorageError
from pmi.market_data.storage.database import canonical, digest
from pmi.market_data.storage.documents import Documents
from pmi.market_data.storage.originals import Originals
from pmi.market_data.storage.schema import PEER_QUOTE_INPUT_SCHEMA
from .f10_source import BASE, member_table, metric_batch, metric_url
from .sources import SourceRequests
from .peer_quotes import check_quote_day, current_quote, latest_closed, post_close, publish_quote
from .research import F10_GROUPS, peer_finance_known
from .sources import SHANGHAI, StockError, invalid


def clock():
    return datetime.now(SHANGHAI)


def bind(c, ref, objects):
    c.executemany(
        "INSERT OR IGNORE INTO document_original VALUES (?,?)", ((ref, obj) for obj in set(objects))
    )


class PeerDownload:
    def __init__(self, service):
        self.service, self.store = service, service.store

    def context(self, c, sid, *, order=None):
        stock = self.store.identity(c, sid)
        current, saved = self.store.stock_keys(c, sid)
        record = order or self.store.read(c, self.service.order_prefix + saved)
        if not order and self.service.order_prefix == "api-job:" and record and record["as_of"] != clock().date().isoformat():
            record = None
        plan, _ = self.service._plan(current, record)
        cutoff = (plan or {}).get("as_of") or clock().date().isoformat()
        enabled = bool(plan and plan.get("peer_enabled"))
        key = "f10-download:" + current + ":" + cutoff
        industry = self.store.read(c, "f10-industry:" + current)
        if industry:
            key = self.store.read(c, "f10-task:" + industry) or key
        return stock, cutoff, enabled, key

    @staticmethod
    def view(sid, cutoff, enabled, record):
        active = bool(record and record["state"] == "loading" and record["expires"] > clock().isoformat())
        note = (record or {}).get("note", "")
        if record and "complete" not in record and "缺少指定日" in note:
            note = "行情 · 上次尚未发布盘后同行行情，可补取"
        if record and record["state"] == "loading" and not active:
            note = "上次获取中断，可继续补取"
        return dict(
            requested_id=sid,
            as_of=cutoff,
            enabled=enabled,
            active=active,
            note=note,
            request_id=(record or {}).get("request_id"),
        )

    def status(self, sid):
        with self.store.db.read() as c:
            _, cutoff, enabled, key = self.context(c, sid)
            return self.view(sid, cutoff, enabled, self.store.read(c, key))

    def start(self, sid, token, *, inline=False):
        self.service.check_writes()
        with self.store.transaction() as c:
            parent = self.store.read(c, self.service.order_prefix + sid) if inline else None
            stock, cutoff, enabled, key = self.context(c, sid, order=parent)
            if not enabled:
                raise StockError("stock_peer_source", "当前股票和截至日尚未登记同行下载范围", 409)
            old = self.store.read(c, key)
            view = self.view(sid, cutoff, enabled, old)
            if view["active"] or old and old["request_id"] == token and (not inline or old.get("complete")):
                return view
            key = "f10-download:" + stock["id"] + ":" + cutoff
            own = self.store.read(c, key)
            if own and own["request_id"] == token and (not inline or own.get("complete")):
                return self.view(sid, cutoff, enabled, own)
            self.store.ensure_domain(c)
            record = dict(
                request_id=token,
                state="loading",
                expires=(clock() + timedelta(minutes=3)).isoformat(),
                note="正在获取同花顺 F10 同行数据",
                refresh=bool(parent and parent.get("refresh_sources") or
                             not inline and old and old.get("state") == "done" and old.get("complete")),
                recheck_quote=bool(old and old.get("recheck_quote")),
                pending=(old or {}).get("pending", []),
            )
            industry = self.store.read(c, "f10-industry:" + stock["id"])
            if industry:
                self.store.write(c, "f10-task:" + industry, key)
            self.store.write(c, key, record)
        if inline:
            self.run(stock, cutoff, key, token, parent=parent)
            with self.store.db.read() as c:
                return self.view(sid, cutoff, enabled, self.store.read(c, key))
        self.service.pool.submit(self.run, stock, cutoff, key, token)
        return self.view(sid, cutoff, enabled, record)

    def _receipts(self, stock, cutoff, key, token, parent):
        """共用原件与请求记账，保存失败时不重发已取得的响应。"""
        pool = Originals(self.store.db)

        def change(action):
            self.service.check_writes()
            with self.store.transaction() as c:
                job = self.store.read(c, key)
                if not job or job["request_id"] != token or job["state"] != "loading":
                    raise invalid("同行获取任务已变更")
                result = action(c, job)
                job["expires"] = (clock() + timedelta(minutes=3)).isoformat()
                self.store.write(c, key, job)
                if parent and parent.get("request_id") == token:
                    order_key = self.service.order_prefix + stock["id"]
                    order = self.store.read(c, order_key)
                    if order and order["request_id"] == token and order.get("lease"):
                        order["lease"] = int(datetime.fromisoformat(job["expires"]).timestamp())
                        self.store.write(c, order_key, order)
                return result

        requests = SourceRequests(self.service.stop_event, store=self.store, check_writes=self.service.check_writes)
        def fetch(url):
            self.service.source.check_url(url)
            host = urlsplit(url).hostname
            def reserve():
                if self.service.stop_event.is_set():
                    raise InterruptedError("下载已取消")
                change(lambda c, job: job.update(requests=job.get("requests", 0) + 1))
                run_log.event("source.send", host=host)
            with run_log.fields(asset=stock["id"], request=token, kind="peers"):
                raw = requests.run(host, lambda: self.service.source.read_browser_document(
                    "stock_f10_read.cjs", "同花顺 F10", url, 8 * 1024 * 1024, before_send=reserve))
            return raw, dict(url=url, object_id=sha256(raw).hexdigest(), retrieved_at=clock().isoformat())

        def source(url):
            locator = "f10-input:" + digest([stock["id"], cutoff, url])
            raw, ref = fetch(url)

            def save(c, job):
                media = "application/json" if "/basicapi/" in url else "text/html"
                pool.put(raw, media)
                version = self.store.write(c, locator, ref)
                bind(c, version, [ref["object_id"]])
                return ref

            return raw, change(save)

        def checked(url, validate, refresh=False):
            locator = "f10-input:" + digest([stock["id"], cutoff, url])
            with self.store.db.read() as c:
                previous = self.store.read(c, locator)
            issue = None
            if previous and not refresh:
                try:
                    return validate(pool.get(previous["object_id"])), previous
                except (StockError, ValueError, KeyError, TypeError) as exc:
                    issue = exc
            try:
                raw, ref = source(url)
            except StockError:
                if isinstance(issue, StockError):
                    raise issue
                raise
            return validate(raw), ref

        return change, fetch, checked

    def _members(self, stock, catalog, cutoff, financial_cutoff, key, saved, prior_industry, refresh, retry, checked, change):
        own = stock["code"]
        membership_issue = None
        if (saved and not refresh and "members" not in retry
                and saved.get("rechecked", saved["observed"]) >= (clock().date() - timedelta(days=7)).isoformat()):
            membership = saved
        else:

            def field(raw):
                value = member_table(raw, stock, catalog)
                if value.get("table_period", "") > financial_cutoff:
                    value.update(members=[], actual_count=0)
                return value

            try:
                membership, ref = checked(BASE + "/" + own + "/field.html", field, refresh=refresh or bool(saved))
            except (StockError, ValueError, KeyError, TypeError, UnicodeError):
                if not saved:
                    raise
                membership = saved
                membership_issue = "同行名单更新失败，已保留上次名单"
            else:
                membership.update(observed=ref["retrieved_at"][:10], sources=[ref])

            def publish_members(c, job):
                new_industry = membership["industry"]
                owner = self.store.read(c, "f10-task:" + new_industry)
                other_job = self.store.read(c, owner) if owner and owner != key else None
                if other_job and self.view(stock["id"], cutoff, True, other_job)["active"]:
                    raise invalid("该行业已有获取任务")
                self.store.write(c, "f10-task:" + new_industry, key)
                if not prior_industry:
                    self.store.write(c, "f10-industry:" + stock["id"], new_industry)
                members_key = "f10-members:" + new_industry
                other = self.store.read(c, members_key)
                if other and other["members"] and not membership["members"]:
                    return other
                if (
                    other
                    and other["members"] == membership["members"]
                    and other.get("table_period") == membership["table_period"]
                ):
                    if membership["observed"] > other.get("rechecked", other["observed"]):
                        other = dict(other, rechecked=membership["observed"], check_sources=membership["sources"])
                        head = self.store.write(c, members_key, other)
                        bind(c, head, [s["object_id"] for s in other["sources"] + membership["sources"]])
                    return other
                if other and other["observed"] > membership["observed"]:
                    raise invalid("已有行业名单与这次观察存在差异，保留已有版本")
                docs = Documents(c)
                mv = docs.put(membership)
                originals = [s["object_id"] for s in membership["sources"]]
                bind(c, mv, originals)
                value = dict(membership, version=mv)
                head = self.store.write(c, members_key, value)
                bind(c, head, originals)
                for member in membership["members"]:
                    relation = "f10-industry:" + member
                    if not self.store.read(c, relation):
                        self.store.write(c, relation, new_industry)
                return value

            if membership is not saved:
                membership = change(publish_members)
        return membership, membership_issue

    def _metric_inputs(self, stock, cutoff, catalog, financial_cutoff, membership,
                       keys, metrics, target, fetch, checked, change, refresh):
        own, quote = stock["code"], target is not None
        refs, originals = {}, {}
        missing_metrics = []
        for metric in keys:
            try:
                url = metric_url(own, metric)
                def validate(raw):
                    return metric_batch(raw, metric, stock, membership, catalog, financial_cutoff)
                if quote:
                    batch, ref, body = self.quote_input(
                        stock, cutoff, membership, metric, url, target, validate, fetch, change,
                        refresh,
                    )
                    metrics[metric], refs[metric], originals[metric] = batch, ref, body
                else:
                    metrics[metric], refs[metric] = checked(url, validate, refresh)
            except (StockError, ValueError, KeyError, TypeError, UnicodeError) as exc:
                issue = exc.message if isinstance(exc, StockError) else "来源字段未通过核对"
                if issue not in missing_metrics:
                    missing_metrics.append(issue)
        if missing_metrics:
            raise invalid("。".join(missing_metrics))
        return refs, originals

    def _publish_finance(self, c, ind, membership, metrics, names, refs, batch_day):
        keys = tuple(metrics)
        group_key = "f10-finance:" + ind
        prior = self.store.read(c, group_key)
        if prior:
            if any(v["date"] > batch_day for v in prior["metrics"].values()):
                raise invalid("来源报告期早于已保存的同行财务")
            if (prior["membership"] == membership["version"] and prior.get("names") == names
                    and all(k in prior["metrics"] and all(prior["metrics"][k][field] == metrics[k][field]
                            for field in ("rows", "date", "median")) for k in keys)):
                return
            if (prior.get("sources") and any(
                    datetime.fromisoformat(refs[k]["retrieved_at"]) <
                    datetime.fromisoformat(prior["sources"][k]["retrieved_at"])
                    for k in keys if k in prior["sources"] and k in prior["metrics"]
                    and prior["metrics"][k]["date"] == batch_day)):
                raise invalid("已保存该报告期较晚取得的同行财务")
        docs = Documents(c)
        result = {}
        observed = max(ref["retrieved_at"] for ref in refs.values())[:10]
        for m, batch in metrics.items():
            proof = dict(
                batch,
                membership=membership["version"],
                industry=ind,
                source=refs[m],
                as_of=observed,
            )
            version = docs.put(proof)
            bind(c, version, [refs[m]["object_id"]])
            result[m] = dict(
                date=batch["date"],
                median=batch["median"],
                rows=batch["rows"],
                version=version,
            )
        group = dict(
            industry=ind, membership=membership["version"], as_of=observed,
            metrics=result, names=names, sources=refs
        )
        head = self.store.write(c, group_key, group)
        bind(c, head, [ref["object_id"] for ref in refs.values()])

    def run(self, stock, cutoff, key, token, *, parent=None):
        change, fetch, checked = self._receipts(stock, cutoff, key, token, parent)

        def finish(note, pending):
            change(lambda c, job: job.update(state="done", note=note, pending=pending, complete=not pending))

        try:
            with self.store.db.read() as c:
                catalog = {s["code"]: s for s in self.store.catalog_data(c)["stocks"]}
                prior_industry = self.store.read(c, "f10-industry:" + stock["id"])
                saved = self.store.read(c, "f10-members:" + prior_industry) if prior_industry else None
                job = self.store.read(c, key)
                refresh, recheck_quote, retry = job["refresh"], job["recheck_quote"], job["pending"]
            today = clock().date().isoformat()
            financial_cutoff = (parent or {}).get("as_of") or today
            membership, membership_issue = self._members(stock, catalog, cutoff, financial_cutoff, key,
                                                         saved, prior_industry, refresh, retry, checked, change)
            notes = [membership_issue] if membership_issue else []
            pending = ["members"] if membership_issue else []
            ind = membership["industry"]
            moved = bool(prior_industry and prior_industry != ind)
            for name, keys in zip(("quote", "finance"), F10_GROUPS):
                group_name = "行情" if name == "quote" else "财务"
                metrics = {}
                try:
                    quote = name == "quote"
                    target = ((parent or {}).get("price_day") or latest_closed(stock["market"], clock())) if quote else None
                    with self.store.db.read() as c:
                        current = current_quote(c, ind) if quote else None
                        current = current or self.store.read(c, "f10-" + name + ":" + ind)
                    finance_known = not quote and current and peer_finance_known(current, financial_cutoff)
                    if (not refresh and not moved and name not in retry and current and current["membership"] == membership["version"]
                            and set(current["metrics"]) == set(keys)
                            and (all(v["date"] == target for v in current["metrics"].values()) if quote
                                 else finance_known and current.get("as_of") == today)):
                        continue
                    refs, originals = self._metric_inputs(stock, cutoff, catalog, financial_cutoff, membership,
                        keys, metrics, target, fetch, checked, change, refresh or (recheck_quote if quote else name in retry))
                    if (
                        len({tuple(v["source_industry"]) for v in metrics.values()}) != 1
                        or len({tuple(sorted(r["id"] for r in v["rows"])) for v in metrics.values()}) != 1
                    ):
                        raise invalid("F10 三项指标的行业或公司集合不一致")
                    dates = {item["date"] for item in metrics.values()}
                    if len(dates) != 1:
                        raise invalid(f"三项同行{group_name}的来源日期不一致")
                    batch_day = dates.pop()
                    if quote:
                        check_quote_day(stock["market"], batch_day, refs, clock())
                        if batch_day > target:
                            raise invalid("F10 行情日期晚于本次目标交易日")
                    names = metrics[keys[0]]["names"]

                    def publish(c, job):
                        live = self.store.read(c, "f10-members:" + ind)
                        if not live or live["version"] != membership["version"]:
                            raise invalid("行业名单版本已变，可重新获取")
                        if moved:
                            self.store.write(c, "f10-industry:" + stock["id"], ind)
                            if self.store.read(c, "f10-task:" + prior_industry) == key:
                                self.store.write(c, "f10-task:" + prior_industry, None)
                        for member in names:
                            if (catalog.get(member[:6], {}).get("id") == member
                                    and not self.store.read(c, "f10-industry:" + member)):
                                self.store.write(c, "f10-industry:" + member, ind)
                        if quote:
                            publish_quote(self.store, c, membership, metrics, refs, originals)
                            c.execute(PEER_QUOTE_INPUT_SCHEMA)
                            c.execute("DELETE FROM stock_peer_quote_input WHERE industry=? AND membership=?",
                                      (ind, membership["version"]))
                            return
                        self._publish_finance(c, ind, membership, metrics, names, refs, batch_day)

                    change(publish)
                    if quote:
                        change(lambda c, job: job.update(recheck_quote=False))
                    if quote and batch_day < target:
                        pending.append(name)
                        notes.append(f"行情 · 最近可核实的盘后批次为 {batch_day}，{target} 尚待更新")
                except (StockError, StorageError, OSError, ValueError, KeyError, TypeError, UnicodeError) as exc:
                    pending.append(name)
                    if name == "quote":
                        change(lambda c, job: job.update(recheck_quote=len(metrics) == len(keys)
                              and len({m["date"] for m in metrics.values()}) == 1))
                    notes.append(
                        group_name
                        + " · "
                        + (exc.message if isinstance(exc, StockError) else "来源字段未通过核对")
                    )
            if moved and "quote" in pending and "finance" in pending and "members" not in pending:
                pending.append("members")
            finish("。".join(notes), pending)
        except (StockError, OSError, ValueError, KeyError, TypeError, UnicodeError, RuntimeError) as exc:
            finish(exc.message if isinstance(exc, StockError) else "同行来源读取或保存未完成，可重试", ["members"])

    def quote_input(self, stock, cutoff, membership, metric, url, target, validate, fetch, change, refresh):
        """未发布的有效单项只保留一份，重试复用同一目标交易日、同一名单的输入。"""
        ind = membership["industry"]
        with self.store.db.read() as c:
            staged = None
            if c.execute("SELECT 1 FROM sqlite_master WHERE name='stock_peer_quote_input'").fetchone():
                staged = c.execute("""SELECT source,body FROM stock_peer_quote_input
                                      WHERE industry=? AND metric=? AND membership=? AND trade_date=?""",
                                   (ind, metric, membership["version"], target)).fetchone()
            old = self.store.read(c, "f10-input:" + digest([stock["id"], cutoff, url]))
        if not refresh:
            pool = Originals(self.store.db)
            candidates = [(json.loads(staged[0]), staged[1])] if staged else []
            if old and old.get("url") == url and post_close(old["retrieved_at"], target, clock()):
                try:
                    candidates.append((old, pool.get(old["object_id"])))
                except (OSError, StorageError):
                    pass
            for ref, raw in candidates:
                try:
                    batch = validate(raw)
                    if (batch["date"] == target and ref["url"] == url and
                            ref["object_id"] == sha256(raw).hexdigest() and post_close(ref["retrieved_at"], target, clock())):
                        return batch, ref, raw
                except (StockError, ValueError, TypeError, KeyError):
                    continue
        raw, ref = fetch(url)
        batch = validate(raw)
        if not post_close(ref["retrieved_at"], batch["date"], clock()):
            raise invalid(f"{batch['date']} 的同行行情尚未核实为盘后数据")
        def stage(c, job):
            c.execute(PEER_QUOTE_INPUT_SCHEMA)
            c.execute("INSERT OR REPLACE INTO stock_peer_quote_input VALUES(?,?,?,?,?,?)",
                      (ind, metric, membership["version"], batch["date"], canonical(ref), raw))
        change(stage)
        return batch, ref, raw
