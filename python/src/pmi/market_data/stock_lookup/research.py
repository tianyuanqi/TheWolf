"""股票详情只读投影。固定下载记录后读取原件与已核对的报告摘录，不在浏览时解析 PDF。"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from pathlib import Path

from pmi.market_data.storage import StorageError
from pmi.market_data.storage.originals import Originals
from pmi.market_data.storage.documents import Documents
from pmi.market_data.storage.database import digest, identifier
from .research_finance import Report, financial_history
from .research_prices import price_history
from .research_valuation import valuation
from .peer_quotes import current_quote
from .sources import STOCK_ID, StockError, decode, local_bytes, invalid, day

DIMENSIONS = ("product", "industry", "region")
F10_GROUPS = (
    ("market_value", "change_rate_5_days", "pe_ttm"),
    ("operating_income_total", "parent_holder_net_profit", "index_weighted_avg_roe"),
)


def peer_finance_known(batch, cutoff):
    # 既有逐股核验版本保留披露依据。F10 当前版本从实际观察日开始可知。
    known = batch.get("latest_effective") or batch.get("as_of")
    return not cutoff or bool(known and day(known) <= day(cutoff))


def extract_for(root: Path | None, sid: str, version: str, period: str, published: str) -> dict:
    """读取按原报告 SHA 固定的本地提取件。身份、期间、披露日或版本不合即拒用。"""
    if not root or not version:
        return {}
    identifier(version)
    try:
        envelope = decode(local_bytes(root / sid / "research" / (version + ".json"), 2 * 1024 * 1024))
    except FileNotFoundError:
        return {}
    item = envelope["report"]
    if digest(item) != envelope["digest"]:
        raise invalid("报告提取文件摘要不符")
    if (item.get("stock_id"), item.get("period"), item.get("published"), item.get("version")) != (
        sid,
        period,
        published,
        version,
    ):
        raise invalid("报告提取版本、身份或期间不一致")
    return item


def business(part: dict, extract: dict) -> dict:
    values = {v["label"]: v["value"] for v in part["values"]}
    content = extract.get("business", {})
    total = content.get("total")
    lines = []
    notes = {}
    for dim in DIMENSIONS:
        rows = [r for r in content.get("lines", []) if r["dimension"] == dim]
        if len({r["name"] for r in rows}) != len(rows):
            raise invalid("收入构成项目重复")
        for row in rows:
            value = Decimal(row["amount"])
            if not value.is_finite():
                raise invalid("收入构成金额无法核对")
            # 内部抵销单列金额，不作为一般项目展示占比。
            pct = (
                str(value * 100 / Decimal(total))
                if total and Decimal(total) > 0 and not row.get("elimination")
                else None
            )
            lines.append(
                dict(dimension=dim, name=row["name"], amount=row["amount"], page=row["page"], pct=pct)
            )
        notes[dim] = content.get("notes", {}).get(dim, "" if rows else "该维度尚未提取核对")
        if (
            rows
            and total
            and Decimal(total) > 0
            and not notes[dim]
            and not any(r.get("elimination") for r in rows)
        ):
            coverage = sum(Decimal(r["amount"]) for r in rows) * 100 / Decimal(total)
            if coverage < 100:
                notes[dim] = f"已核对覆盖 {coverage:.2f}%，其余未分拆"
    return dict(
        kind=part["kind"],
        period=values["报告期末"],
        published=values["披露日"],
        version=part["object_id"],
        source=part["source"] or "公司正式报告",
        profile=content.get("profile", ""),
        profile_page=content.get("profile_page"),
        total=total,
        lines=lines,
        notes=notes,
        **({"net_income_breakdown": True} if content.get("net_income_breakdown") is True else {}),
    )


def read_peers(store, c, sid: str, cutoff: str | None = None) -> dict | None:
    """在相同 SQLite 读事务内固定归属、名单和两组已保存 F10 批次。"""
    aliases = store.catalog_data(c).get("aliases", {})
    canonical = aliases.get(sid, sid)
    target_ids = [canonical, *(old for old, current in aliases.items() if current == canonical)]
    industry = next((value for k in target_ids if (value := store.read(c, "f10-industry:" + k))), None)
    if not industry:
        return None
    membership = store.read(c, "f10-members:" + industry)
    if not membership:
        return None
    metrics = []
    source_members = {}
    comparable = None
    for name, keys in zip(("quote", "finance"), F10_GROUPS):
        try:
            key = "f10-" + name + ":" + industry
            pinned = store.read(c, key + ":" + cutoff) if cutoff else None
            rolling = current_quote(c, industry) if name == "quote" else None
            batches = (pinned, rolling, store.read(c, key))
            batch = next((b for b in batches if b and b["industry"] == industry
                          and (name != "quote" or not cutoff or
                               all(v["date"] == cutoff for v in b["metrics"].values()))), None)
            if not batch:
                continue
            if batch["membership"] != membership["version"]:
                fixed = Documents(c).get(batch["membership"])
                if fixed.get("industry") != industry:
                    continue
            if set(batch["metrics"]) != set(keys):
                continue
            if name == "finance" and not peer_finance_known(batch, cutoff):
                continue
            dates = {day(batch["metrics"][k]["date"]) for k in keys}
            if len(dates) != 1:
                continue
            if cutoff and (max(dates).isoformat() > cutoff or name == "quote" and max(dates).isoformat() != cutoff):
                continue
            group = []
            for key in keys:
                item = batch["metrics"][key]
                rows = item["rows"]
                ids = {r["id"] for r in rows}
                if not rows or len(ids) != len(rows) or not all(STOCK_ID.fullmatch(s) for s in ids):
                    raise invalid("同行来源批次的身份或覆盖无效")
                if not ids.intersection(target_ids):
                    break
                for val in [item["median"], *(r["value"] for r in rows)]:
                    if val is not None and (not isinstance(val, str) or not Decimal(val).is_finite()):
                        raise invalid("同行来源原值无效")
                if any(
                    r["rank"] is not None and (type(r["rank"]) is not int or r["rank"] < 1) for r in rows
                ):
                    raise invalid("同行来源名次无效")
                group.append(
                    dict(
                        key=key,
                        date=item["date"],
                        median=item["median"],
                        rows=rows,
                        valid=sum(r["value"] is not None for r in rows),
                        version=item["version"],
                    )
                )
            else:
                metrics.extend(group)
                names = batch.get("names", {})
                for item in group:
                    for row in item["rows"]:
                        member = row["id"]
                        source_members[member] = source_members.get(member) or names.get(member)
                if name == "quote":
                    comparable = batch.get("comparable_parent_pe_ttm_period")
        except (StockError, StorageError, TypeError, AttributeError, ValueError, KeyError, InvalidOperation):
            # 同一次读取保留名单和另一完整组，失败组不取旧日期补项。
            continue
    if not metrics:
        if not any(member in target_ids for member in membership["members"]):
            return None
        source_members = dict.fromkeys(membership["members"])
    members = []
    for member, name in source_members.items():
        if not STOCK_ID.fullmatch(member):
            raise invalid("F10 名单内的证券身份待核")
        try:
            stock = store.identity(c, member)
            if name:
                stock = dict(stock, name=name)
        except StockError as error:
            if error.code != "stock_not_found":
                raise
            stock = dict(id=member, code=member[:6], market=member[-2:], name=None, pinyin=None)
        members.append(dict(source_id=member, stock=stock))
    return dict(
        path=membership["path"],
        version=membership["version"],
        observed=membership["observed"],
        **{k: membership[k] for k in ("table_period", "headline_count") if k in membership},
        members=members,
        metrics=metrics,
        comparable_pe_period=comparable,
    )


def read_research(service, sid: str, *, quarter_series=False) -> dict:
    """读取同一股票已成功的分项。单项来源异常只影响自身，不替换有效报告。"""
    store = service.store
    with store.db.read() as c:
        store.identity(c, sid)
        current, saved = store.stock_keys(c, sid)
        record = store.read(c, "download:" + saved) or {}
        receipts = record.get("receipts", {})
        parts = {p["kind"]: p for p in record.get("materials", []) if p["state"] == "ready" or
                 (p["object_id"] and p["kind"] in receipts and (p["kind"] == "finance"
                  or record.get("retained_business", {}).get(p["kind"]) == p["object_id"]))}
        proofs, unreadable = {}, set()
        for kind, ref in receipts.items():
            if kind in parts:
                try:
                    proofs[kind] = Documents(c).get(ref)
                except StorageError:
                    unreadable.add(kind)
        finance_proof = proofs.get("finance", {})
        shares = store.read(c, "valuation-shares:" + current) or []
        capital_checks = store.read(c, "share-verification:" + current) or []
        capital_part = next((p for p in record.get("materials", []) if p["kind"] == "capital"), {})
        peer_issue = ""
        valuation_peers = None
        price_dates = proofs.get("prices", {}).get("evidence", {}).get("dates")
        expected_price_day = price_dates[-1] if price_dates else None
        try:
            peers = read_peers(store, c, current)
            if peers and expected_price_day:
                # 股价可能停在截至日之前的交易日。历史估值始终选择实际收盘日的可比批次。
                valuation_peers = read_peers(store, c, current, expected_price_day)
            else:
                valuation_peers = peers
        except (KeyError, TypeError, ValueError, StockError):
            peers, peer_issue = None, "已保存的 F10 名单或指标批次读取失败"
            unreadable.add("peers")
    raw_price, reports, businesses = {}, {}, []
    issues = {k: "" for k in ("prices", "finance", "annual", "interim", "peers")}
    failures = record.get("financial_failures", {})
    finance_gaps = [dict(period=end, reason=reason) for end, reason in sorted(failures.items())]
    issues["peers"] = peer_issue
    root = service.source.root if service.source else None
    for kind in ("prices", "finance", "annual", "interim"):
        part = parts.get(kind)
        if not part:
            issues[kind] = (
                next(
                    (p["note"] for p in record.get("materials", []) if p["kind"] == kind and p.get("note")),
                    None,
                )
                or "本项资料尚未就绪"
            )
            continue
        try:
            proof = proofs.get(kind, {})
            owner = proof.get("stock_id", saved)
            if (kind in unreadable or owner not in (current, saved) or proof and
                    (proof.get("kind") != kind or proof.get("evidence", {}).get("sha256") != part["object_id"])):
                raise invalid("已保存的分项与原件版本无法核对")
            if kind in ("annual", "interim"):
                values = {v["label"]: v["value"] for v in part["values"]}
                Originals(store.db).get(part["object_id"])
                extract = proof.get("report_extracts", {}).get(part["object_id"]) or extract_for(
                    root, owner, part["object_id"], values["报告期末"], values["披露日"]
                )
                businesses.append(business(part, extract))
            else:
                data = decode(Originals(store.db).get(part["object_id"]))
                if data["stock_id"] != owner or data["kind"] != kind:
                    raise invalid("已保存的原件身份无法核对")
                if kind == "prices":
                    raw_price = data
                else:
                    gaps = proof.get("evidence", {}).get("finance_gaps", {})
                    pending = proof.get("evidence", {}).get("pending_reports", {})
                    reasons = {**proof.get("evidence", {}).get("period_checks", {}),
                               **{end: gap["reason"] for end, gap in gaps.items()}, **pending,
                               **proof.get("evidence", {}).get("refresh_issues", {}), **failures}
                    issues[kind] = "；".join(f"{end} · {reasons[end]}" for end in sorted(reasons))
                    finance_gaps = [dict(period=end, reason=reasons[end]) for end in sorted(reasons)]
                    for row in data["rows"]:
                        if row["date"] in record.get("withdrawn_finance_periods", []):
                            continue
                        supplement = {}
                        try:
                            supplement = proof.get("report_extracts", {}).get(
                                row.get("sha256")
                            ) or extract_for(
                                root, owner, row.get("sha256"), row["date"], row["published_at"]
                            )
                            report = Report(row, supplement)
                        except (ValueError, KeyError, TypeError, StockError, OSError, InvalidOperation):
                            report = Report(row, {})
                            issues[kind] = "部分报告的补充字段未通过版本核对，已保留原表指标"
                        reports[row["date"]] = report
        except (KeyError, TypeError, StockError, StorageError, OSError, ValueError, InvalidOperation):
            issues[kind] = "已保存资料或摘录未通过本地读取核对"
            unreadable.add(kind)
    p = parts.get("prices", {})
    prices = price_history(raw_price, p.get("object_id"), p.get("source") or "", issues["prices"])
    if peers and prices["daily"] and prices["daily"][-1]["end"] != expected_price_day:
        # 较早的单股资料不一定在回执里列出交易日，从已核验日线取实际估值日。
        with store.db.read() as c:
            valuation_peers = read_peers(store, c, current, prices["daily"][-1]["end"])
    finance = financial_history(reports, quarter_series=quarter_series)
    if "finance" not in unreadable and finance_proof.get("shares"):
        shares = list({digest(r): r for r in [*shares, *finance_proof["shares"]]}.values())
    share_issue = finance_proof.get("share_issue") if "finance" not in unreadable else None
    if prices["daily"]:
        from .share_capital import saved_check
        from .research_valuation import shares_at
        target = prices["daily"][-1]["end"]
        if capital_part.get("state") == "failed" and target in capital_part["period"]:
            share_issue = capital_part["note"]
        try:
            check = saved_check(capital_checks, target)
            if check:
                legacy, _ = shares_at(shares, target)
                checked, _ = shares_at([check["record"]], target)
                if checked.value is None or legacy.value is not None and legacy.value != checked.value:
                    raise StockError("stock_capital_conflict", "该收盘日的股本依据相互冲突")
                shares = [check["record"]]
        except StockError as exc:
            shares, share_issue = [], exc.message
    values = valuation(prices, reports, shares, valuation_peers)
    if share_issue and values["date"] and values["shares"] is None:
        if values["cap_note"] == values["share_note"]:
            values["cap_note"] = share_issue
        for item in values["items"]:
            if item["reason"] == values["share_note"]:
                item["reason"] = share_issue
        values["share_note"] = share_issue
    view = dict(
        requested_id=sid,
        prices=prices,
        business=businesses,
        finance=finance,
        peers=peers,
        valuation=values,
        issues=issues,
        finance_gaps=finance_gaps,
    )
    if not has_displayable_detail(view):
        if unreadable:
            raise StockError("stock_cache_unreadable", "已保存的股票详情读取失败，请重新读取")
        # 仅有报告封面日期或全空的原表时，保留缺项解释，不能把原件登记当成缓存命中。
        view.update(business=[], finance=[])
    return view


def has_displayable_detail(view: dict) -> bool:
    """按当前证券的已核验投影判断，真实零值及已核对的行业归属均可展示。"""
    return bool(
        view["prices"]["daily"] or view["peers"] or
        any(r["profile"] or r["lines"] or r["total"] is not None for r in view["business"]) or
        any(m["value"] is not None or m["quarter"] is not None for r in view["finance"] for m in r["metrics"]) or
        any(item["value"] is not None for item in view["valuation"]["items"])
    )
