"""在同步事务内发布可追溯的财务测算。历史以当日收盘前的披露版本选数。"""

from collections import defaultdict
from collections.abc import Iterator
from copy import copy
from datetime import datetime, timedelta

from pmi.market_data.storage.database import digest
from .financial_dates import before_close, disclosure_time
from .mairui_finance import already_public, edition_key
from .research_finance import Report, financial_history, period_key
from .research_valuation import trailing
from .sources import day
from .sse_reports import latest_editions

RULE = "stock-finance-2026-12-10.1"
PROFIT_FIELDS = {"parent", "ordinary", "preferred_distribution", "perpetual_distribution"}


def changed_quarter_fields(changes):
    fields = {k.removeprefix("quarter.").removeprefix("facts.") for k in changes}
    if fields & PROFIT_FIELDS:
        fields.update(("ordinary", "roe", "eps"))
    if fields & {"weighted_shares", "eps_share_periods"}:
        fields.add("eps")
    if fields & {"weighted_equity", "equity", "parent_equity", "other_equity", "preferred_equity", "perpetual_equity"}:
        fields.update(("weighted_equity", "roe"))
    return fields


def join_reports(older, newer):
    """同一期间的分表和局部更正按科目生效。仅沿用可比且未撤回的字段。"""
    if older is None or older.version == newer.version:
        return newer
    if not newer.basis or newer.data.get("trend", {}).get("changed"):
        return newer
    excluded = set(newer.reasons) | set(newer.data.get("conflicts", {}))
    excluded.update(k.removeprefix("facts.") for k in newer.data.get("conflicts", {}))
    carry = {k:v for k,v in older.facts.items() if k not in newer.facts and k not in excluded
             and older.field_basis(k) == newer.field_basis(k)}
    if any(k in newer.facts for k in ("parent_equity","other_equity","preferred_equity","perpetual_equity")):
        carry.pop("equity", None)
    revised_profit = {k for k in PROFIT_FIELDS if k in newer.facts and older.field(k).value is not None
                      and newer.field(k).value != older.field(k).value}
    if revised_profit:
        carry.pop("ordinary", None)
    report = copy(newer)
    report.facts = {**carry, **newer.facts}
    report.reasons = {**older.reasons, **newer.reasons}
    for k in report.facts:
        report.reasons.pop(k, None)
    report.data = dict(newer.data, field_published={**{k:older.field_published(k) for k in carry},
                       **newer.data.get("field_published", {})},
                       inapplicable={**older.data.get("inapplicable",{}),**newer.data.get("inapplicable",{})})
    # 保留原版依据。EPS 使用前还须核对利润、股数及更正发生的时间。
    if older.basis == newer.basis:
        for key in ("eps_filing", "eps_capital", "eps_capital_adjustments"):
            if key not in report.data and key in older.data and key not in excluded and key not in older.data.get("conflicts", {}):
                report.data[key] = older.data[key]
        if report.data.get("eps_capital"):
            source = newer if newer.data.get("eps_capital") else older
            report.data["eps_capital_version"] = source.data.get("eps_capital_version", source.version)
    # 后续累计更正时，原版的单季拆分不能冒充新披露。
    changed = excluded | {k for k,v in newer.facts.items() if older.field(k).value != v.value}
    if "weighted_shares" in newer.facts and any(
        older.data.get("facts", {}).get("weighted_shares", {}).get(k) != newer.data.get("facts", {}).get("weighted_shares", {}).get(k)
        for k in ("weighting","share_basis")
    ):
        changed.add("weighted_shares")
    if newer.data.get("eps_share_periods") and newer.data["eps_share_periods"] != older.data.get("eps_share_periods"):
        changed.add("eps_share_periods")
    quarter_changed = changed_quarter_fields(changed | {k for k,v in newer.direct.items()
                                          if k in older.direct and v.value != older.direct[k].value})
    report.direct = {**{k:v for k,v in older.direct.items() if k not in quarter_changed and
                     older.field_basis(k) == newer.field_basis(k)}, **newer.direct}
    report.data["quarter_published"] = {
        k:(newer.published if k in newer.direct else older.data.get("quarter_published", {}).get(k, older.published))
        for k in report.direct}
    for ratio in ("roe", "eps"):
        stamp = ratio + "_changed_at"
        if ratio in quarter_changed:
            report.data[stamp] = newer.published
        elif older.data.get(stamp):
            report.data[stamp] = older.data[stamp]
    if "eps" in carry and (revised_profit or "weighted_shares" in changed or "eps_share_periods" in changed):
        report.facts.pop("eps", None)
        carry.pop("eps")
    report.data["facts"] = {**{k:older.data.get("facts", {})[k] for k in carry if k in older.data.get("facts", {})},
                            **newer.data.get("facts", {})}
    if (not newer.data.get("eps_share_periods") and older.data.get("eps_share_periods")
            and "weighted_shares" not in changed and not newer.data.get("eps_basis", {}).get("weighted_changed")
            and older.basis == newer.basis):
        report.data["eps_share_periods"] = older.data["eps_share_periods"]
        report.data["eps_period_version"] = older.data.get("eps_period_version", older.version)
    elif newer.data.get("eps_share_periods"):
        report.data["eps_period_version"] = newer.version
    if older.data.get("eps_basis") and older.basis == newer.basis:
        previous_basis = dict(older.data["eps_basis"])
        if revised_profit or changed & {"preferred_equity","perpetual_equity","other_equity"}:
            previous_basis.pop("ordinary_basis", None)
        report.data["eps_basis"] = {**previous_basis, **newer.data.get("eps_basis", {})}
    if revised_profit or older.data.get("roe_profit_changed_at"):
        report.data["roe_profit_changed_at"] = newer.published if revised_profit else older.data["roe_profit_changed_at"]
    for group in ("prior","quarter"):
        invalidated = quarter_changed if group == "quarter" else changed
        inherited = {k:v for k,v in older.data.get(group,{}).items() if k not in invalidated and
                     group+"."+k not in excluded and older.field_basis(k) == newer.field_basis(k)}
        report.data[group] = {**inherited, **newer.data.get(group,{})}
    report.data["prior_published"] = {k:(newer.prior_published(k) if k in newer.data.get("prior",{}) else older.prior_published(k))
                                      for k in report.data.get("prior",{})}
    if carry or report.direct != newer.direct or any(report.data.get(k) for k in ("roe_profit_changed_at", "roe_changed_at", "eps_changed_at", "eps_share_periods", "eps_filing", "eps_capital")) or any(report.data[g] != newer.data.get(g,{}) for g in ("prior","quarter")):
        report.version = digest([older.version,newer.version,"分表合并"])
    return report


def _revision(link: dict) -> bool:
    return any(word in link.get("title", "") for word in ("更正", "修订", "勘误", "更新"))


def _ordered_revision(group: list[dict]) -> dict | None:
    """同一发行人同一期的多份公告，仅在时序明确且最后一份明确为修订全文时选用。"""
    if len({(r["stock_id"], r.get("issuer"), r.get("kind")) for r in group}) != 1:
        return None
    by_time = {disclosure_time(r): r for r in group}
    if None in by_time or len(by_time) != len(group) or len({r["evidence"] for r in group}) != len(group):
        return None
    last = by_time[max(by_time)]
    if not last.get("issue") and _revision(last) and "公告" not in last["title"]:
        return last
    return None


def _version_inputs(editions: list[dict], links: list[dict]) -> tuple[list[dict], list[dict]]:
    """在本次可见的公告内按期、日和全文选版。普通单版仍可使用缺少链接的分表。"""
    groups = defaultdict(list)
    for link in links:
        groups[link["period_end"], link["published_at"]].append(link)
    selected = {}
    for key, group in groups.items():
        valid = latest_editions(group)
        if not valid:
            continue
        link = valid[0]
        if len(group) > 1 and link.get("issue"):
            link = _ordered_revision(group) or link
        selected[key] = link
    accepted = []
    for edition in editions:
        period, public, url = edition_key(edition)
        link = selected.get((period, public))
        if link:
            # 旧版按股票分区保存，摘录未重复写代码，仍核对报告期、日期和原文链接。
            stock_id = edition["supplement"].get("stock_id")
            if link.get("issue") or (stock_id is not None and stock_id != link["stock_id"]):
                continue
            if url and url != link["evidence"]:
                continue
            if not url and (len(groups[period, public]) > 1 or _revision(link)):
                continue
        accepted.append(edition)
    return accepted, list(selected.values())


def report_set(editions, links, cutoff=None, *, keep_missing=False):
    """按观察日收盘筛选公告，只返回能对应到全文的版本，按需保留待核期。"""
    eligible = [r for r in links if not cutoff or r["published_at"] < cutoff
                or r["published_at"] == cutoff and before_close(r)]
    return _linked_reports(*_version_inputs(editions, eligible), keep_missing=keep_missing)


def _linked_reports(editions: list[dict], eligible: list[dict], *, keep_missing: bool) -> dict[str, Report]:
    """按已选定的每日版本合并跨日分表，同日各版不互相借用字段。"""
    supported = {(r["period_end"], r["published_at"], r["evidence"]) for r in eligible if not r.get("issue")}
    by_link = {edition_key(e): e for e in editions}
    result = {}
    for link in latest_editions(eligible):
        period = link["period_end"]
        key = period, link["published_at"], link["evidence"]
        edition = by_link.get(key)
        if edition and not link.get("issue") and key in supported:
            older = None
            for prior in sorted((k for k in supported if k[0] == period and k[1] < key[1] and k in by_link)):
                source = by_link[prior]
                older = join_reports(older, Report(source["row"],source["supplement"]))
            result[period] = join_reports(older, Report(edition["row"], edition["supplement"]))
        elif keep_missing:
            reason = link.get("issue") or "该报告期已披露，尚缺对应版本的结构化字段"
            result[period] = Report(dict(date=period, published_at=link["published_at"], values=[]),
                                    dict(public_by_close=before_close(link), stock_id=link["stock_id"],
                                         reasons=dict.fromkeys(("parent","sales","equity","parent_equity","other_equity"), reason)))
    return result


def observation_log(previous, editions, observed):
    """同一披露版的补列和来源冲突保留发现时点，重复同步沿用已有记录。"""
    log = dict(previous or {})
    for e in editions:
        key = digest(edition_key(e))
        revisions = log.get(key, [])
        if not revisions or revisions[-1]["edition"] != e:
            log[key] = [*revisions, {"observed":observed, "edition":e}]
    return log


def at_close(log, cutoff):
    stamp = cutoff + "T15:00:00"
    result = []
    for versions in log.values():
        # 首次收录的明确公告原版可依其公开时点回看。其后同一版的冲突按发现时间处理。
        prior = [v for v in versions if not v["observed"] or v["observed"][:19] <= stamp]
        result.append((prior[-1] if prior else versions[0])["edition"])
    return result


def apply_comparatives(reports):
    """后报的明确比较列只修订相应字段。其他字段保留各自的来源版本。"""
    out = dict(reports)
    for source in sorted(reports.values(), key=lambda r:(r.published,r.period)):
        prior = source.data.get("prior", {})
        if not prior:
            continue
        end = period_key(source.period, -4)
        old = out.get(end)
        fields = {k:v for k,v in source.parse_fields(prior, "比较列").items()
                  if not old or old.field_published(k) <= source.prior_published(k)}
        if not fields:
            continue
        if not old:
            old = Report(dict(date=end, published_at=source.published, values=[]),
                         dict(stock_id=source.data.get("stock_id"), basis=source.basis))
        revised = copy(old)
        revised.facts = dict(old.facts, **fields)
        changed = {k for k, f in fields.items() if old.field(k).value != f.value}
        if "weighted_shares" in fields and any(
            old.data.get("facts", {}).get("weighted_shares", {}).get(k) != prior["weighted_shares"].get(k)
            for k in ("weighting","share_basis")
        ):
            changed.add("weighted_shares")
        invalidated = changed_quarter_fields(changed)
        revised.direct = {k:v for k,v in old.direct.items() if k not in invalidated}
        revised.data = dict(old.data, facts={**old.data.get("facts", {}), **{k:prior[k] for k in fields}},
                            quarter={k:v for k,v in old.data.get("quarter",{}).items() if k not in invalidated},
                            field_published={**old.data.get("field_published",{}), **{k:source.prior_published(k) for k in fields}})
        if old.data.get("eps_capital"):
            revised.data["eps_capital_version"] = old.data.get("eps_capital_version", old.version)
        # 送转比较列用于累计可比口径。原季度有直报且利润未更正时，同时保留当时每股口径。
        share_labels = " ".join(str(prior[k].get(name,"")) for k in fields.keys() & {"eps","weighted_shares"}
                                for name in ("column","proof","share_basis"))
        share_adjusted = any(word in share_labels for word in ("送转","转增","送股","拆股","并股"))
        if share_adjusted:
            revised.data["eps_capital_restated"] = True
        if "eps" in invalidated and not changed & PROFIT_FIELDS and share_adjusted:
            direct = old.direct.get("eps")
            if direct is None and end.endswith("03-31") and "eps" not in old.quarter_limits:
                direct = old.field("eps")
            if direct and direct.value is not None:
                revised.direct["eps"] = direct
                revised.data["quarter_published"] = {**old.data.get("quarter_published",{}),
                    "eps":old.data.get("quarter_published",{}).get("eps",old.field_published("eps"))}
        for ratio in ("roe", "eps"):
            if ratio in invalidated:
                changed_at = max(source.prior_published(k) for k in changed if ratio in changed_quarter_fields({k}))
                stamp = ratio + "_changed_at"
                revised.data[stamp] = max(changed_at, old.data.get(stamp, ""))
        if "eps" in invalidated and "eps" not in fields:
            revised.facts.pop("eps", None)
            revised.data["facts"].pop("eps", None)
        if "weighted_shares" in changed:
            revised.data.pop("eps_share_periods", None)
        profit_changes = changed & PROFIT_FIELDS
        if profit_changes:
            revised.data["roe_profit_changed_at"] = max(old.data.get("roe_profit_changed_at", ""),
                                                        *(source.prior_published(k) for k in profit_changes))
            if "ordinary" not in fields:
                revised.facts.pop("ordinary", None)
                revised.data["facts"].pop("ordinary", None)
                revised.data["eps_basis"] = {k:v for k,v in revised.data.get("eps_basis",{}).items() if k != "ordinary_basis"}
        if changed:
            revised.data["reported_quarters"] = [q for q in old.data.get("reported_quarters", []) if q["key"] not in invalidated]
        revised.version = digest([old.version, source.version, prior])
        revised.data["basis_by_field"] = {**old.data.get("basis_by_field", {}), **{k:source.field_basis(k) for k in fields}}
        revised.data["comparative_versions"] = {**old.data.get("comparative_versions", {}), **{k:source.version for k in fields}}
        out[end] = revised
    return out


def released_inputs(editions: list[dict], links: list[dict], observed: str | datetime) -> tuple[list[dict], list[dict]]:
    """未来公告只挡住其对应版及无法区分的同日分表，保留已公开且已绑定的原版。"""
    moment = datetime.fromisoformat(observed) if isinstance(observed, str) else observed
    visible, known, future = [], set(), set()
    for link in links:
        key = link["period_end"], link["published_at"]
        if already_public(link, moment):
            visible.append(link)
            known.add((*key, link["evidence"]))
        else:
            future.add(key)
    today = moment.date().isoformat()
    released = []
    for edition in editions:
        key = edition_key(edition)
        if key[1] <= today and (key[:2] not in future or key in known):
            released.append(edition)
    return released, visible


def current_reports(editions, links, cutoff):
    """当前页和收盘回看共用公告匹配，当前页另可使用已取得的无披露日字段。"""
    editions, links = _version_inputs(editions, [r for r in links if r["published_at"] <= cutoff])
    official = _linked_reports(editions, links, keep_missing=True)
    reports = {}
    for e in sorted(editions, key=edition_key):
        row, data = e["row"], e["supplement"]
        end, public = row["date"], row["published_at"]
        if end > cutoff or public > cutoff:
            continue
        reports[end] = join_reports(reports.get(end), Report(row,data))
    # 后续正式更正已知而新字段未到时，不能继续使用原分母。
    for end, r in official.items():
        old = reports.get(end)
        # 同日字段已经过全文匹配，不能再用只有部分分表的公告覆盖合并结果。
        if old and r.published <= old.published:
            continue
        revised = any(f.get("issue") or _revision(f) for f in links
                      if f["period_end"] == end and f["published_at"] == r.published)
        if not old or revised or (old.published and r.version):
            reports[end] = r
    return apply_comparatives(reports)


def close_reports(editions, links, cutoff):
    """收盘时已公开的版本。仅给披露日的供应商字段从次日可用。"""
    eligible = [r for r in links if r["published_at"] < cutoff or r["published_at"] == cutoff and before_close(r)]
    editions, eligible = _version_inputs(editions, eligible)
    official = _linked_reports(editions, eligible, keep_missing=True)
    by_period = {}
    for e in editions:
        period, public, url = edition_key(e)
        if url or not public or not period <= public < cutoff:
            continue
        by_period.setdefault(period, []).append(Report(e["row"], e["supplement"]))
    for period, versions in by_period.items():
        if period in official and (official[period].version or
                                   not any(r.published == official[period].published for r in versions)):
            versions.append(official[period])
        combined = None
        for report in sorted(versions, key=lambda r: r.published):
            combined = join_reports(combined, report)
        official[period] = combined
    return apply_comparatives(official)


def packed(f):
    return dict(value=f.text(), proof=f.proof, reason=f.reason, formula=f.formula or f.proof, inputs=[list(ref) for ref in f.inputs])


def projection(reports):
    calculations = {}
    rows = financial_history(reports, quarter_series=True, revisited=True, calculations=calculations)
    bases = {}
    for row in rows:
        end = row["period"]
        r = reports[end]
        inputs = {p:v for p,v in reports.items() if p <= end}
        base = {"pe":packed(trailing(inputs,r,"parent")), "ps":packed(trailing(inputs,r,"sales")),
                "pb":packed(r.ordinary_equity(inputs.values()))}
        row.update(ttm_parent=base["pe"]["value"], ttm_sales=base["ps"]["value"],
                   disclosure=r.data.get("disclosure_check", "已核对" if r.data.get("source_url") else "未核对"))
        bases[end] = base
    return {"history":rows, "bases":bases, "quarters":calculations}


def financial_gaps(reports: dict, cutoff: str, listed: str | None) -> dict:
    """清单和详情只统计核对窗口内已到期、且无可用字段的期间。"""
    from .filing_coverage import period_checks
    known = {p: {"published_at": r.published} for p, r in reports.items() if r.facts}
    gaps = period_checks(known, {}, day(cutoff), day(listed) if listed else None,
                         missing_reason="本地暂无该报告期的麦蕊财务数据")
    for p, r in reports.items():
        if p not in known and p <= cutoff and (not listed or p >= listed):
            gaps[p] = "已披露，最新版本结构化字段待核"
    return dict(sorted(gaps.items()))


def missing_metrics(history: list, inapplicable: dict) -> Iterator[tuple[str, dict]]:
    """累计或单季缺项按指标计一次，排除行业不适用项。"""
    for row in history:
        excluded = inapplicable.get(row["period"], ())
        for metric in row["metrics"]:
            if metric["key"] not in excluded and (metric["value"] is None or metric["quarter"] is None):
                yield row["period"], metric


def missing_fields(history: list, inapplicable: dict) -> int:
    """与个股下载明细共用扣除行业不适用项后的计数。"""
    return sum(1 for _ in missing_metrics(history, inapplicable))


def input_versions(reports: dict) -> dict:
    """同一组期间、披露版本和缺项依据唯一确定一份测算结果。"""
    return {p: r.version or digest([r.published, r.data]) for p, r in reports.items()}


def published_finance(store, c, sid, editions, links, *, close=None, fallback=None):
    """只按发布清单选期。旧结果核对输入版本，不能拿其他期间的分母拼接。"""
    manifest = store.read(c, "api-finance-results:" + sid) or {}
    slot = None
    if manifest.get("rule") == RULE:
        if close:
            boundary = max((d for d in manifest["closes"] if d <= close), default=None)
            slot = manifest["closes"].get(boundary)
        else:
            slot = manifest["current"]
    result = store.read(c, slot) if slot else None
    cutoff = close or manifest.get("cutoff") or fallback
    if not close:
        # 旧清单没有核对日。旧订单可能早于后来由控制台发布的报告。
        latest = max((row["published_at"] for row in (e["row"] for e in editions)), default="")
        cutoff = max([cutoff or "", latest] + [r["published_at"] for r in links])
    reports = close_reports(editions, links, close) if close else current_reports(editions, links, cutoff or "9999-12-31")
    if result and (result.get("inputs") != input_versions(reports)
                   or set(result["bases"]) != set(reports)
                   or any(r["period"] not in reports or r["published"] != reports[r["period"]].published
                          for r in result["history"])):
        result = None
    return reports, result, cutoff


def publish_results(store, c, sid, editions, links, log, cutoff, observed):
    """每组不同的可见输入只计算一次；相同报告期结果由 SQLite 内容寻址复用。"""
    editions, links = released_inputs(editions, links, observed)
    memo, versions = {}, {}
    def save(reports):
        refs = input_versions(reports)
        key = digest([RULE, refs])
        if key not in memo:
            slot = "api-finance-result:" + sid + ":" + key
            if not store.read(c, slot):
                result = projection(reports)
                result.update(inputs=refs, rule=RULE, calculated=observed)
                store.write(c, slot, result)
            memo[key] = slot
        return memo[key]
    previous = store.read(c, "api-finance-results:" + sid) or {}
    cutoff = max([cutoff, previous.get("cutoff", "")]
                 + [e["row"]["published_at"] for e in editions] + [r["published_at"] for r in links])
    current = save(current_reports(editions, links, cutoff))
    boundaries = {r["published_at"] if before_close(r) else (day(r["published_at"])+timedelta(days=1)).isoformat()
                  for r in links}
    boundaries.update((day(public) + timedelta(days=1)).isoformat() for _, public, url in map(edition_key, editions)
                      if public and not url)
    for versions_for_key in log.values():
        for v in versions_for_key[1:]:
            stamp = v["observed"]
            d = day(stamp[:10])
            boundaries.add((d if stamp[11:19] <= "15:00:00" else d+timedelta(days=1)).isoformat())
    for close_day in sorted(boundaries):
        versions[close_day] = save(close_reports(at_close(log, close_day), links, close_day))
    store.write(c,"api-finance-results:"+sid, dict(rule=RULE, current=current, closes=versions, cutoff=cutoff))
