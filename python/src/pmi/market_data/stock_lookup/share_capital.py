"""单股收盘股本核实。读取已有凭据，或在调用任务内补核公告后原子发表。"""

from pmi.market_data.history_config import history_years
from datetime import date, time, timedelta
from hashlib import sha256
import re

from pmi.market_data.storage import StorageError
from pmi.market_data.storage.database import canonical, now
from pmi.market_data.storage.documents import Documents
from .capital_disclosures import CapitalDisclosures
from .capital_facts import (
    ACTION,
    DATE,
    DECISION,
    DISTRIBUTION,
    FINISHED,
    OPEN_ACTION,
    REPORT_CHANGE,
    compact,
    dated,
    extract_notice,
    filing_info,
    needs_document,
    public_day,
    reported_buyback,
    stock_dividend_change,
)
from .research_valuation import shares_at
from .sources import StockError, day, decode, exchange_sessions, invalid


def saved_check(checks, target):
    valid = [c for c in checks if c["start"] <= target <= c["end"]]
    if not valid:
        return None
    if len({canonical(c["record"]["classes"]) for c in valid}) != 1:
        raise invalid("本地存在相互冲突的同日股本依据")
    return min(valid, key=lambda c: c["end"])


def legacy_check(store, c, sid, target):
    """复用旧估值记录和财务回执中的已核实区间。仅复用原覆盖，增量核实另查公告。"""
    current, saved = store.stock_keys(c, sid)
    rows = list(store.read(c, "valuation-shares:" + current) or [])
    download = store.read(c, "download:" + saved) or {}
    receipt = download.get("receipts", {}).get("finance")
    sources = set()
    if receipt:
        try:
            proof = Documents(c).get(receipt)
        except StorageError:
            proof = {}
        if proof.get("stock_id") in (saved, current) and proof.get("kind") == "finance" and proof.get("shares"):
            rows.extend(proof["shares"])
            if proof.get("share_object") in proof.get("source_objects", []):
                sources.add(proof["share_object"])
    eligible = {canonical(r): r for r in rows if shares_at([r], target)[0].value is not None}
    if not eligible:
        return None
    if len(eligible) != 1:
        raise invalid("该收盘日的旧股本核实记录相互重叠")
    row = next(iter(eligible.values()))
    sources.update(ref["object_id"] for ref in row.get("evidence", []) if ref.get("object_id"))
    return dict(
        start=max(row["effective"], row["known_by"]),
        end=row["verified_through"],
        record=row,
        legacy=True,
        sources=sorted(sources),
        finance_receipt=receipt,
    )


def observations(source, notice):
    """解析一份已定位的披露。影响数量的公告没有可用结果时，留下日期和标题。"""
    sid = source.sid
    title = compact(notice.title)
    filing = filing_info(notice, sid)
    capital_title = bool(ACTION.search(title))
    if not needs_document(title, filing, capital_title):
        return None, [], None, None
    if "解除限售" in title and not re.search(r"新增|激励|回购|注销|转股|归属登记", title):
        # 仅解除限售不改变在外股数。若公告还涉及发行或注销，下方仍核正文。
        capital_title = False
    try:
        pages, version = source.document(notice)
        text = compact("".join(pages))
        scope, numbers = extract_notice(notice, sid, pages, version)
        if not filing and not capital_title and not DISTRIBUTION.search(title):
            if not numbers and not ACTION.search(text):
                return None, [], None, None
            if "解除限售" in title and not re.search(
                r"本次(?:新增|注销|发行|回购)|同时(?:新增|注销|发行|回购)", text
            ):
                return None, [], None, None
    except StockError as exc:
        if exc.code != "stock_input_invalid":
            raise StockError(
                exc.code, f"{notice.published}《{notice.title}》原件未取得。{exc.message}", exc.status
            ) from exc
        return None, [], str(exc), None

    known = str(public_day(notice))
    evidence = f"{notice.published}《{notice.title}》"
    rights = (
        dict(
            scope=scope,
            effective=filing["period_end"] if filing else str(notice.published),
            known_by=known,
            proof=evidence,
            file=version,
            url=notice.url,
        )
        if scope
        else None
    )
    facts = [
        dict(
            effective=str(effective),
            published=str(notice.published),
            published_time=notice.clock.isoformat() if notice.clock else None,
            known_by=known,
            file=version,
            proof=f"{evidence} 第 {page} 页",
            url=notice.url,
            **(counts if "delta" in counts or "classes" in counts or "issue" in counts else {"counts": counts}),
        )
        for effective, counts, page in numbers
    ]
    ongoing = None
    if capital_title and OPEN_ACTION.search(title) and not FINISHED.search(title):
        ongoing = "repurchase" if "回购" in title else "conversion"
    if capital_title and FINISHED.search(title):
        ongoing = "end-repurchase" if "回购" in title else "end-conversion" if "转股" in title else None
    if re.search(r"更正|撤回|取消|撤销", title) and (
        capital_title or DISTRIBUTION.search(title) or "报告" in title
    ):
        return rights, [], "更正或撤回公告与生效版本尚待核对", ongoing
    if DISTRIBUTION.search(title):
        change = stock_dividend_change(text)
        if change:
            effective, missing = change
            if effective is None:
                return rights, facts, missing, ongoing
            facts.append(
                dict(
                    effective=str(effective),
                    known_by=known,
                    file=version,
                    url=notice.url,
                    proof=evidence,
                    issue=missing,
                )
            )
        return rights, facts, None, ongoing
    if (
        capital_title
        and not FINISHED.search(title)
        and re.search(r"预案|议案|方案", title)
        and re.search(
            r"尚[须需]提交.{0,30}(?:审议|批准)|尚未(?:获批|实施).{0,15}(?:发行|回购)|尚需.{0,20}同意注册", text
        )
    ):
        return rights, [], None, None
    if capital_title:
        scheduled = {
            str(dated(m))
            for m in re.finditer(r"生效日(?:期)?[为:]+" + DATE, text)
            if not re.search(r"拟|预计|暂定|假设", text[max(0, m.start() - 12) : m.start()])
        }
        for effective in sorted(scheduled - {f["effective"] for f in facts}):
            facts.append(
                dict(
                    effective=effective,
                    known_by=known,
                    file=version,
                    url=notice.url,
                    proof=evidence,
                    issue="缺少该项变动生效后的准确股数",
                )
            )
    if facts and capital_title and not filing:
        return rights, facts, None, ongoing
    if filing:
        period_end = filing["period_end"]
        has_closing_count = any(
            f["effective"] == period_end and ("counts" in f or "classes" in f) for f in facts
        )
        if has_closing_count or not REPORT_CHANGE.search(text):
            return rights, facts, None, ongoing
        referenced = reported_buyback(pages)
        if referenced:
            page, ref = referenced
            facts.append(
                dict(
                    effective=period_end,
                    known_by=known,
                    file=version,
                    url=notice.url,
                    proof=f"{evidence} 第 {page} 页",
                    reported_buyback=ref,
                    issue="报告中的回购注销尚需与原公告及实际在外股数对应",
                )
            )
            return rights, facts, None, ongoing
        return rights, facts, "报告载有股本变动，缺少变动后的准确股数", ongoing
    if capital_title or ACTION.search(text):
        return rights, [], "公告中的生效日期、股份类别或变动后股数尚待核对", ongoing
    return rights, [], None, ongoing


def compute(source, target: date, previous):
    sid = source.sid
    start_limit = date(day(source.inputs.plan["as_of"]).year - history_years(), 1, 1)
    boundary = day(previous["end"]) if previous else None
    facts = list(previous["pending"]) if previous else []
    rights = [previous["rights"]] if previous else []
    base = previous["record"] if previous else None
    if base:
        facts.append(
            dict(
                effective=base["effective"],
                known_by=base["known_by"],
                classes=base["classes"],
                proof=base["proof"],
                file=previous["object_id"],
            )
        )
    events = []
    deferred = []
    seen = set()

    def inspect(notice):
        scope, numbers, issue, ongoing = observations(source, notice)
        if public_day(notice) > target:
            if issue or numbers or ongoing or scope:
                events.append(
                    (str(target), notice.title, "无法确认公告是在当日收盘前还是盘后公开", "uncertain")
                )
            return
        if scope:
            rights.append(scope)
        facts.extend(numbers)
        events.append((str(notice.published), notice.title, issue, ongoing))

    end = target
    while True:
        begin = boundary if boundary else max(start_limit, end - timedelta(days=185))
        try:
            notices = source.between(begin, end)
        except StockError as exc:
            raise StockError(
                exc.code, f"{begin} 至 {end} 的公司公告目录未核全。{exc.message}", exc.status
            ) from exc
        for notice in notices:
            if notice.url in seen:
                raise invalid("股本公告在不相交的日期区间重复出现")
            seen.add(notice.url)
            if notice.published == target and notice.clock and notice.clock > time(15):
                continue
            if boundary and notice.published == boundary and notice.clock and notice.clock <= time(15):
                continue
            if (
                boundary
                or filing_info(notice, sid)
                or DISTRIBUTION.search(notice.title)
                or ACTION.search(notice.title)
            ):
                inspect(notice)
            else:
                deferred.append(notice)
        candidates = [r for r in facts if not ("delta" in r or "issue" in r) and r["effective"] <= str(target)]
        if (
            boundary
            or begin == start_limit
            or (rights and candidates and max(r["effective"] for r in candidates) >= str(begin))
        ):
            break
        end = begin - timedelta(days=1)
    first = max((r["effective"] for r in candidates), default=None)
    for notice in deferred:
        # 起点前的日常公告无须逐份重读。可能载有待生效决定的决议仍核正文。
        if first and (str(notice.published) >= first or DECISION.search(compact(notice.title))):
            inspect(notice)
    candidates = [r for r in facts if not ("delta" in r or "issue" in r) and r["effective"] <= str(target)]
    if not candidates:
        latest_issue = next(
            (
                f"{d}《{title}》{issue}"
                for d, title, issue, _ in sorted(events, reverse=True, key=lambda e: e[:2])
                if issue
            ),
            None,
        )
        raise invalid(
            "缺少有明确日期的发行在外普通股数，或同日已发行数和库存股数"
            + ("。" + latest_issue if latest_issue else "")
        )
    if not rights:
        raise invalid("公司公告尚未核全普通股类别及同权范围")
    last_scope = max(r["effective"] for r in rights)
    current_rights = [r for r in rights if r["effective"] == last_scope]
    if len({r["scope"] for r in current_rights}) != 1:
        raise invalid("同日披露的股份类别相互冲突")
    scope = current_rights[0]
    effective = max(r["effective"] for r in candidates)
    if not previous and effective < str(begin):
        raise invalid(f"股数基准日为 {effective}，完整公告目录仅覆盖 {begin} 起的变动")
    latest = [r for r in candidates if r["effective"] == effective]
    programs = list(previous.get("completed_buybacks", [])) if previous else []
    programs.extend(r for r in facts if "completed_buyback" in r)
    programs = list({canonical(p): p for p in programs}.values())
    corroboration = []
    for r in facts:
        if r.get("issue") and effective < r["effective"] <= str(target):
            original = _corroborating_buyback(r, programs, latest) if scope["scope"] == "A" else None
            if original:
                corroboration.extend([original, r])
                continue
            raise invalid(f"{r['proof']}，{r['effective']} 起的股数缺少依据。{r['issue']}")
        if (
            "delta" in r
            and r["effective"] == effective
            and not any(s.get("url") == r.get("url") or s["known_by"] > r["known_by"] for s in latest)
        ):
            raise invalid(f"{r['proof']}的变动与同日股数基准是否已合并披露尚待核对")
    for fact in latest:
        if (
            fact.get("url")
            and fact["effective"] > fact["known_by"]
            and any(
                fact["known_by"] <= other["effective"] < effective and other.get("url") != fact["url"]
                for other in facts
            )
        ):
            raise invalid("预先披露的生效股数与期间新增变动需要重新核对")
    groups = []
    for fact in latest:
        classes = fact.get("classes")
        if classes is None:
            if scope["scope"] != "A":
                raise invalid("尚缺各上市地同权普通股类别和分别扣除库存股后的股数")
            classes = [dict(market="A", **{"class": "人民币普通股（含限售）"}, **fact["counts"])]
        if (scope["scope"] == "multi") != (len({r["market"] for r in classes}) > 1):
            raise invalid("普通股类别与作为股数依据的公告范围不符")
        groups.append(classes)

    ongoing = dict(previous["ongoing"]) if previous else {}
    for public, title, issue, event in sorted(events, key=lambda e: e[:2]):
        if event == "uncertain":
            raise invalid(f"{public}《{title}》{issue}")
        if event and event.startswith("end-"):
            ongoing.pop(event[4:], None)
        elif event:
            ongoing[event] = f"{public}《{title}》"
        if issue and public >= effective and (not boundary or public >= str(boundary)):
            raise invalid(f"{public}《{title}》{issue}")
    basis_facts = [*latest, *corroboration]
    proof = "；".join(dict.fromkeys([*(f["proof"] for f in basis_facts), scope["proof"]]))
    record = dict(
        effective=effective,
        verified_through=str(target),
        known_by=max(scope["known_by"], *(r["known_by"] for r in basis_facts)),
        equal_rights=True,
        classes=groups[0],
        proof=proof,
    )
    values = [shares_at([dict(record, classes=g)], str(target))[0].value for g in groups]

    def positions(group):
        return sorted(
            (
                v["market"],
                v["class"],
                int(v["outstanding"]) if "outstanding" in v else int(v["issued"]) - int(v["treasury"]),
            )
            for v in group
        )

    if None in values or len(set(values)) != 1 or any(positions(g) != positions(groups[0]) for g in groups[1:]):
        raise invalid("同一生效日的普通股数量或类别相互冲突")
    changes = {
        canonical(r): r
        for r in facts
        if "delta" in r
        and effective < r["effective"] <= str(target)
        and (not previous or r["known_by"] > previous["end"] or r["effective"] > previous["end"])
    }
    applied = set()
    for change in sorted(changes.values(), key=lambda r: r["effective"]):
        date_of_change = change["effective"]
        if scope["scope"] != "A" or date_of_change in applied:
            raise invalid(f"{date_of_change} 的变动不能唯一对应到已核实的普通股类别或数量")
        applied.add(date_of_change)
        group = dict(record["classes"][0])
        issued_delta, treasury_delta = change["delta"]
        if "issued" in group:
            group["issued"] = str(int(group["issued"]) + issued_delta)
            group["treasury"] = str(int(group["treasury"]) + treasury_delta)
        else:
            group["outstanding"] = str(int(group["outstanding"]) + issued_delta - treasury_delta)
        record.update(
            effective=date_of_change,
            known_by=max(record["known_by"], change["known_by"]),
            classes=[group],
            proof=record["proof"] + "；" + change["proof"],
        )
        if shares_at([record], str(target))[0].value is None:
            raise invalid(f"{date_of_change} 变动后的发行或库存股数与原依据不符")
    if ongoing and effective < str(target):
        raise invalid(next(iter(ongoing.values())) + "仍需核实实施期间截至该收盘日的实际在外股数")
    pending = list({canonical(r): r for r in facts if r["effective"] > str(target)}.values())
    basis = [
        {
            k: v
            for k, v in f.items()
            if k in ("file", "url", "proof", "effective", "known_by", "published", "published_time")
        }
        for f in [*basis_facts, *changes.values()]
    ]
    return dict(
        start=max(record["effective"], record["known_by"], str(boundary) if boundary else effective),
        end=str(target),
        record=record,
        rights=scope,
        pending=pending,
        ongoing=ongoing,
        completed_buybacks=programs,
        previous=previous["object_id"] if previous else None,
        sources=sorted(source.objects),
        basis=basis,
        indexes=source.index_evidence,
    )


def _corroborating_buyback(report, programs, bases):
    """报告引述的回购须在股数基准日前已执行。注销同一批库存股不再减少在外数。"""
    ref = report.get("reported_buyback")
    if not ref:
        return None
    for basis in bases:
        counts = basis.get("counts")
        if not counts:
            groups = basis.get("classes", [])
            if len(groups) != 1 or groups[0]["market"] != "A":
                return None
            counts = groups[0]
        net = counts.get("outstanding")
        if net is None:
            net = str(int(counts["issued"]) - int(counts["treasury"]))
        if net != ref["issued_after"]:
            return None
    matches = [
        p
        for p in programs
        if p["published"] == ref["published"]
        and p["title"] == ref["title"]
        and p["completed_buyback"] == ref["quantity"]
        and p["effective"] < bases[0]["effective"]
        and p["known_by"] <= report["known_by"]
    ]
    return matches[0] if len(matches) == 1 else None


def verify_share_capital(stock_id: str, close_day: str, inputs):
    """在获准的单股任务内核实并保存目标收盘日股本。重复调用返回同一凭据。"""
    at_close = day(close_day)
    plan = inputs.plan
    if (
        stock_id != plan["stock_id"]
        or not plan.get("parts", {}).get("capital")
        or at_close < date(day(plan["as_of"]).year - history_years(), 1, 1)
        or close_day > plan["parts"]["capital"]["close_day"]
        or exchange_sessions(stock_id[-2:], at_close, at_close) != [close_day]
    ):
        raise invalid("股本核实的证券或交易日超出本次单股范围")

    def evidence(index):
        packed = decode(inputs.originals.get(index["object_id"]))
        if packed.get("stock_id") != stock_id or any(packed[k] != index[k] for k in ("start", "end", "record")):
            raise invalid("股本凭据与本股已核实区间不一致")
        return dict(packed, object_id=index["object_id"])

    key = "share-verification:" + stock_id
    with inputs.store.db.read() as c:
        checks = inputs.store.read(c, key) or []
        found = saved_check(checks, close_day)
        if found:
            return evidence(found)
        legacy = legacy_check(inputs.store, c, stock_id, close_day)
    earlier = max(
        (r for r in checks if not r.get("legacy") and r["end"] < close_day),
        key=lambda r: r["end"],
        default=None,
    )
    previous = evidence(earlier) if earlier else None
    source = CapitalDisclosures(inputs)
    try:
        verified = legacy or compute(source, at_close, previous)
    except StockError as exc:
        if exc.code == "stock_input_invalid":
            source.recheck_indexes()
        raise
    result = dict(stock_id=stock_id, verified_at=now(), **verified)
    body = canonical(result)
    check = dict(result, object_id=sha256(body).hexdigest())
    inputs.check_writes()

    def publish(c, record, part):
        current = inputs.store.read(c, key) or []
        if current != checks:
            raise invalid("本股在核实期间已有新凭据，请重试")
        # 正文与索引原件已按内容指纹入池。发表版本固定覆盖区间、前次凭据和本次原件。
        inputs.originals.put(body, "application/json")
        index = {k: check[k] for k in ("start", "end", "record", "object_id", "legacy") if k in check}
        revision = inputs.store.write(c, key, [*current, index])
        refs = {check["object_id"], *check["sources"]}
        if previous and not legacy:
            refs.add(previous["object_id"])
        c.executemany(
            "INSERT OR IGNORE INTO document_original VALUES (?,?)", ((revision, version) for version in refs)
        )

    if not inputs.change("capital", publish):
        raise invalid("该股下载任务已变更")
    return check
