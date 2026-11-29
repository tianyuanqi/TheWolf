"""单股手动请求一个 F10 三级行业。成员、行情组、财务组逐项保留可用版本。"""

from datetime import datetime, timedelta
from hashlib import sha256
import json
from time import sleep

from pmi.market_data.storage import StorageError
from pmi.market_data.storage.database import canonical, digest
from pmi.market_data.storage.documents import Documents
from pmi.market_data.storage.originals import Originals
from pmi.market_data.storage.schema import PEER_QUOTE_INPUT_SCHEMA
from .f10_source import BASE, disclosed, member_table, metric_batch, metric_url
from .exchange_inputs import retryable
from .peer_quotes import current_quote, latest_closed, post_close, publish_quote, verify_closes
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
            self.store.ensure_domain(c)
            record = dict(
                request_id=token,
                state="loading",
                expires=(clock() + timedelta(minutes=3)).isoformat(),
                note="正在核对同花顺 F10",
                refresh=bool(not inline and old and old.get("state") == "done" and old.get("complete")),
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

    def run(self, stock, cutoff, key, token, *, parent=None):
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

        def fetch(url):
            self.service.source.check_url(url)
            attempts = 2 if self.service.order_prefix == "api-job:" else 1
            for attempt in range(attempts):
                change(lambda c, job: job.update(requests=job.get("requests", 0) + 1))
                try:
                    raw = self.service.source.read_browser_document(
                        "stock_f10_read.cjs", "同花顺 F10", url, 8 * 1024 * 1024
                    )
                    break
                except StockError as exc:
                    if attempt + 1 == attempts or not retryable(exc):
                        raise
                    sleep(0.5)
            return raw, dict(url=url, object_id=sha256(raw).hexdigest(), retrieved_at=clock().isoformat())

        def source(url):
            locator = "f10-input:" + digest([stock["id"], cutoff, url])
            raw, ref = fetch(url)

            def save(c, job):
                media = "application/json" if "/basicapi/" in url else "text/html"
                old = self.store.read(c, locator)
                if old and old["object_id"] == ref["object_id"] and old["retrieved_at"][:10] == ref["retrieved_at"][:10]:
                    return old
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

        def finish(note, pending):
            change(lambda c, job: job.update(state="done", note=note, pending=pending, complete=not pending))

        try:
            with self.store.db.read() as c:
                catalog = {s["code"]: s for s in self.store.catalog_data(c)["stocks"]}
                ind = self.store.read(c, "f10-industry:" + stock["id"])
                saved = self.store.read(c, "f10-members:" + ind) if ind else None
                job = self.store.read(c, key)
                refresh, recheck_quote, retry = job["refresh"], job["recheck_quote"], job["pending"]
            own = stock["code"]
            today = clock().date().isoformat()
            financial_cutoff = (parent or {}).get("as_of") or today
            if (saved and saved.get("table_period") and saved["table_period"] <= financial_cutoff and not refresh
                    and saved.get("rechecked", saved["observed"]) >= (clock().date() - timedelta(days=7)).isoformat()):
                membership = saved
            else:
                membership, ref = checked(
                    BASE + "/" + own + "/field.html", lambda raw: member_table(raw, stock, catalog),
                    refresh=bool(saved),
                )
                if membership["table_period"] > financial_cutoff:
                    raise invalid("同花顺行业成员表的报告期晚于本次下载截止日")
                membership.update(observed=ref["retrieved_at"][:10], sources=[ref])
                if saved and saved["industry"] != membership["industry"]:
                    raise invalid("本股三级行业归属已变，原行业资料保留，归属待复核")
                if saved and set(saved["members"]) - set(membership["members"]):
                    other = next((sid for sid in membership["members"] if sid != stock["id"] and sid in saved["members"]), None)
                    if not other:
                        raise invalid("同行名单减少，尚缺其他成员的复核")
                    confirm, extra = checked(BASE + "/" + other[:6] + "/field.html",
                        lambda body: member_table(body, catalog[other[:6]], catalog), True)
                    if (confirm["industry"] != membership["industry"] or
                            confirm["table_period"] != membership["table_period"] or
                            set(confirm["members"]) != set(membership["members"])):
                        raise invalid("两家成员的三级行业名单不一致，保留原名单")
                    membership["sources"].append(extra)

                def publish_members(c, job):
                    ind = membership["industry"]
                    owner = self.store.read(c, "f10-task:" + ind)
                    other_job = self.store.read(c, owner) if owner and owner != key else None
                    if other_job and self.view(stock["id"], cutoff, True, other_job)["active"]:
                        raise invalid("该行业已有获取任务")
                    self.store.write(c, "f10-task:" + ind, key)
                    other = self.store.read(c, "f10-members:" + ind)
                    if (
                        other
                        and other["members"] == membership["members"]
                        and other.get("table_period") == membership["table_period"]
                    ):
                        if membership["observed"] > other.get("rechecked", other["observed"]):
                            other = dict(other, rechecked=membership["observed"], check_sources=membership["sources"])
                            head = self.store.write(c, "f10-members:" + ind, other)
                            bind(c, head, [s["object_id"] for s in other["sources"] + membership["sources"]])
                        return other
                    if other and other["observed"] > membership["observed"]:
                        raise invalid("已有行业名单与这次观察存在差异，保留已有版本")
                    docs = Documents(c)
                    mv = docs.put(membership)
                    originals = [s["object_id"] for s in membership["sources"]]
                    bind(c, mv, originals)
                    value = dict(membership, version=mv)
                    head = self.store.write(c, "f10-members:" + ind, value)
                    bind(c, head, originals)
                    for member in membership["members"]:
                        self.store.write(c, "f10-industry:" + member, ind)
                    return value

                membership = change(publish_members)
            notes, pending = [], []
            ind = membership["industry"]
            for name, keys in zip(("quote", "finance"), F10_GROUPS):
                group_name = "行情" if name == "quote" else "财务"
                metrics = {}
                try:
                    quote = name == "quote"
                    target = ((parent or {}).get("price_day") or latest_closed(stock["market"], clock())) if quote else membership["table_period"]
                    with self.store.db.read() as c:
                        current = current_quote(c, ind) if quote else None
                        current = current or self.store.read(c, "f10-" + name + ":" + ind)
                    finance_known = not quote and current and peer_finance_known(current, financial_cutoff) and (
                        not parent or current.get("latest_effective"))
                    if (not refresh and name not in retry and current and current["membership"] == membership["version"]
                            and set(current["metrics"]) == set(keys) and (quote or finance_known)
                            and all(v["date"] == target for v in current["metrics"].values())):
                        continue
                    refs, dates, originals = {}, {}, {}
                    missing_metrics = []
                    for metric in keys:
                        try:
                            url = metric_url(own, metric)
                            def validate(raw):
                                return metric_batch(raw, metric, stock, membership, catalog, financial_cutoff)
                            if quote:
                                batch, ref, body = self.quote_input(
                                    stock, cutoff, membership, metric, url, target, validate, fetch, change,
                                    refresh or recheck_quote,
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
                    if (
                        len({tuple(v["source_industry"]) for v in metrics.values()}) != 1
                        or len({tuple(sorted(r["id"] for r in v["rows"])) for v in metrics.values()}) != 1
                    ):
                        raise invalid("F10 三项指标的行业或公司集合不一致")
                    if quote:
                        with self.store.db.read() as c:
                            closing = verify_closes(self.store, c, stock, membership, metrics, refs, clock())
                    else:
                        # 同报告期、同名单且三份 F10 原值完全一致，复用上次已核过的披露依据。
                        if (finance_known and current["membership"] == membership["version"]
                                and all(k in current["metrics"] and all(current["metrics"][k][field] == metrics[k][field]
                                        for field in ("date", "rows", "median")) for k in keys)):
                            continue
                        ids = sorted(
                            {r["id"] for v in metrics.values() for r in v["rows"] if r["value"] is not None}
                        )
                        for member in ids:
                            try:
                                disclosure, ref = checked(
                                    BASE + "/" + member[:6] + "/event.html",
                                    lambda raw: disclosed(raw, target, financial_cutoff, catalog[member[:6]], include_revisions=True), refresh,
                                )
                            except StockError as exc:
                                raise invalid(member + " " + exc.message) from exc
                            dates[member] = dict(disclosure, source=ref)

                    def publish(c, job):
                        live = self.store.read(c, "f10-members:" + ind)
                        if not live or live["version"] != membership["version"]:
                            raise invalid("行业名单版本已变，可重新获取")
                        if quote:
                            publish_quote(self.store, c, membership, metrics, refs, originals, closing)
                            c.execute(PEER_QUOTE_INPUT_SCHEMA)
                            c.execute("DELETE FROM stock_peer_quote_input WHERE industry=? AND membership=?",
                                      (ind, membership["version"]))
                            return
                        group_key = "f10-finance:" + ind
                        prior = self.store.read(c, group_key)
                        if prior and prior["membership"] == membership["version"]:
                            if any(v["date"] > target for v in prior["metrics"].values()):
                                raise invalid("来源报告期早于已保存的同行财务")
                            if all(k in prior["metrics"] and all(prior["metrics"][k][field] == metrics[k][field]
                                   for field in ("rows", "date", "median")) for k in keys):
                                prior_proof = Documents(c).get(prior["metrics"][keys[0]]["version"])
                                old_dates = Documents(c).get(prior_proof["disclosures"]) if prior_proof.get("disclosures") else {}
                                if prior.get("latest_effective") and {
                                    k: (v["published"], v.get("effective")) for k, v in old_dates.items()
                                } == {
                                    k: (v["published"], v["effective"]) for k, v in dates.items()
                                }:
                                    return
                        docs = Documents(c)
                        result = {}
                        objects = [v["source"]["object_id"] for v in dates.values()]
                        if dates:
                            evidence = docs.put(dates)
                            bind(c, evidence, objects)
                        for m, batch in metrics.items():
                            proof = dict(
                                batch,
                                membership=membership["version"],
                                industry=ind,
                                source=refs[m],
                                as_of=today,
                            )
                            if dates:
                                proof["disclosures"] = evidence
                            version = docs.put(proof)
                            bind(c, version, [*objects, refs[m]["object_id"]])
                            result[m] = dict(
                                date=batch["date"],
                                median=batch["median"],
                                rows=batch["rows"],
                                version=version,
                            )
                        group = dict(
                            industry=ind, membership=membership["version"], as_of=today, metrics=result
                        )
                        if dates:
                            group["latest_disclosure"] = max(record["published"] for record in dates.values())
                            group["latest_effective"] = max(record["effective"] for record in dates.values())
                        head = self.store.write(c, group_key, group)
                        bind(c, head, [*objects, *(ref["object_id"] for ref in refs.values())])

                    change(publish)
                    if quote:
                        change(lambda c, job: job.update(recheck_quote=False))
                    if quote and closing["end"] < target:
                        pending.append(name)
                        notes.append(f"行情 · 最近可核实的盘后批次为 {closing['end']}，{target} 尚待更新")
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
