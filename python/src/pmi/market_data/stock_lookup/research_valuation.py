"""按收盘日固定可知财报及同权在外股数，各卡独立处理分母与可比资料。"""

from decimal import Decimal, InvalidOperation

from .research_finance import ENDS, Figure, Report, missing, period_key
from .sources import StockError, day


PE_OUT_OF_SCOPE = "本阶段暂不覆盖"


def shares_at(records: list, close_day: str) -> tuple[Figure, bool]:
    """已核对的生效及有效区间须覆盖指定收盘日，不能外推最后一次观察。"""
    try:
        at_close = day(close_day)
        valid = [
            row
            for row in records
            if day(row["effective"]) <= at_close <= day(row["verified_through"])
            and day(row["known_by"]) <= at_close
        ]
    except (KeyError, TypeError, StockError):
        return missing("股本记录有效期间待核"), False
    if len(valid) != 1 or valid[0].get("equal_rights") is not True or not valid[0].get("proof"):
        return missing("缺少该收盘日已核实的同权在外普通股数"), False
    total = Decimal(0)
    groups = valid[0].get("classes")
    if not isinstance(groups, list) or not groups:
        return missing("同权普通股类别覆盖待核"), False
    for group in groups:
        if not isinstance(group, dict) or any(
            not isinstance(group.get(key), str) or not group[key].strip() for key in ("class", "market")
        ):
            return missing("同权普通股类别覆盖待核"), False
    markets = {group["market"].strip() for group in groups}
    if "A" not in markets or len({group["class"].strip() for group in groups}) != len(groups):
        return missing("同权普通股类别覆盖待核"), False

    def count(value):
        if type(value) not in (str, int):
            return None
        try:
            n = Decimal(value)
        except InvalidOperation:
            return None
        return n if n.is_finite() and n >= 0 and n == n.to_integral_value() else None

    for group in groups:
        if group.get("outstanding") is not None:
            amount = count(group["outstanding"])
            if amount is None:
                return missing("在外股数未通过核对"), False
        elif group.get("issued") is not None and group.get("treasury") is not None:
            issued, treasury = count(group["issued"]), count(group["treasury"])
            if issued is None or treasury is None or treasury > issued:
                return missing("发行数量与库存股扣除依据待核"), False
            amount = issued - treasury
        else:
            return missing("缺少在外股数或库存股扣除依据"), False
        total += amount
    if total <= 0:
        return missing("在外普通股总数无法核实"), False
    return Figure(total, valid[0]["proof"]), markets == {"A"}


def annual_breakdown(annual: Report, key: str) -> dict[str, Figure]:
    """年报分季表可以单独支持四个季度。使用前与同一份年报的全年金额核对。"""
    table = annual.data.get("reported_quarters")
    if not isinstance(table, list):
        return {}
    quarters = {}
    for row in table:
        if not isinstance(row, dict) or row.get("key") != key:
            continue
        quarter = row.get("quarter")
        if type(quarter) is not int or not 1 <= quarter <= 4:
            return {}
        end = annual.period[:5] + ENDS[quarter - 1]
        if end in quarters or not isinstance(row.get("proof"), str) or not row["proof"].strip():
            return {}
        try:
            value = Decimal(row.get("value"))
        except (InvalidOperation, TypeError):
            return {}
        if not value.is_finite():
            return {}
        quarters[end] = Figure(value, row["proof"])
    if len(quarters) == 4 and sum(q.value for q in quarters.values()) == annual.field(key).value:
        return quarters
    return {}


def bse_year_bridge(reports, annual, latest, key):
    """年报四季先用当年各期合并表逐项复算，本期比较列再核对一次上年同期。"""
    if (key not in ("sales", "parent") or not latest.data.get("no_restatement")
            or not annual.data.get("no_restatement") or not latest.data.get("bse_extract_version")):
        return ""
    stock = latest.data.get("stock_id")
    quarters = annual_breakdown(annual, key)
    if not stock or not quarters or not latest.data.get("currency_proof"):
        return ""
    running = Decimal(0)
    comparative = latest.parse_fields(latest.data.get("prior", {})).get(key)
    for end, figure in sorted(quarters.items()):
        running += figure.value
        report = reports.get(end)
        if (not report or report.data.get("stock_id") != stock or not report.data.get("currency_proof")
                or report.published > annual.published or annual.published > latest.published
                or report.field(key).value != running):
            return ""
        if end[5:] == latest.period[5:] and (not comparative or comparative.value != running):
            return ""
    return "上年四季与当年各期合并表一致，本期比较列与上年同期一致 · " + " / ".join(q.proof for q in quarters.values())


def quarter_amounts(reports: dict[str, Report], latest: Report, key: str) -> dict[str, Figure]:
    ends = [period_key(latest.period, offset) for offset in range(-3, 1)]
    quarters = {}
    if key == "parent":
        for year in sorted({end[:4] for end in ends}):
            annual = reports.get(year + "-12-31")
            prior = reports.get(period_key(latest.period, -4))
            matched = annual and prior and prior.period[:4] == year and not any(r.basis for r in (annual, prior, latest)) and matched_parent_period(annual, prior, latest)
            if annual and (annual is latest or latest.basis and annual.basis == latest.basis
                           or matched or bse_year_bridge(reports, annual, latest, key)):
                quarters.update(annual_breakdown(annual, key))
        # 本年三季、半年及一季的合并金额都能核对时，拆出本年第二季度。
        half = reports.get(period_key(latest.period, -1))
        first = reports.get(period_key(latest.period, -2))
        if (half and first and first.published <= half.published and half.data.get("no_restatement")
                and first.data.get("stock_id") == latest.data.get("stock_id")
                and first.data.get("currency_proof") and latest.bse_interim_matches(half)):
            one, two = first.field(key), half.field(key)
            if one.value is not None and two.value is not None:
                quarters[first.period] = one
                quarters[half.period] = Figure(two.value - one.value, two.proof + " − " + one.proof)
    result = {}
    for end in ends:
        disclosed = quarters.get(end)
        report = reports.get(end)
        if not (report is latest or report and latest.field_basis(key) and report.field_basis(key) == latest.field_basis(key)):
            result[end] = disclosed or missing("缺少同口径的季度资料")
            continue
        disclosed = disclosed or report.direct.get(key)
        cumulative = report.cumulative_quarter(key, reports.get(period_key(end, -1)))
        if key == "parent" and disclosed and cumulative.value is not None and disclosed.value != cumulative.value:
            proof = (f"单季表 {disclosed.value:,f} 元（{disclosed.proof}），"
                     f"累计数折算 {cumulative.value:,f} 元（{cumulative.proof}）")
            result[end] = Figure(None, proof, "单季拆分待核")
        else:
            result[end] = disclosed or cumulative
    # 用与趋势相同的可比累计区间补齐唯一未知季度，跨年仍按同一科目口径约束。
    from .quarter_trend import QuarterTrend

    basis = latest.field_basis(key)
    if basis:
        comparable = {p:r for p,r in reports.items() if p <= latest.period and r.field_basis(key) == basis}
        for year in {end[:4] for end in ends}:
            year_ends = [p for p in comparable if p[:4] == year]
            if not year_ends:
                continue
            frame = comparable[max(year_ends)]
            trend = QuarterTrend(comparable, frame, known_through=max(r.published for r in comparable.values()))
            for end in ends:
                if (end[:4] == year and end <= frame.period and result[end].value is None and
                        "拆分待核" not in result[end].reason and "冲突" not in result[end].reason):
                    q = trend.amount(end, key)
                    if q.value is not None:
                        result[end] = q
    return result


def cumulative_ttm(reports: dict[str, Report], latest: Report, key: str) -> Figure:
    if latest.period.endswith("12-31"):
        return latest.field(key)
    prior_end = period_key(latest.period, -4)
    prior_report = reports.get(prior_end)
    annual = reports.get(str(int(latest.period[:4]) - 1) + "-12-31")
    if not annual:
        return missing("缺少上年全年报告")
    bridge = ""
    if not latest.field_basis(key) or annual.field_basis(key) != latest.field_basis(key):
        bridge = bse_year_bridge(reports, annual, latest, key)
        if not bridge and key == "parent" and prior_report and not any(r.basis for r in (annual, prior_report, latest)):
            bridge = matched_parent_period(annual, prior_report, latest)
        if not bridge:
            return missing("已存上年年报，与本期累计数是否同口径待核")
    prior = missing("缺少同口径的上年同期数")
    if prior_report and prior_report.field_basis(key) == latest.field_basis(key):
        prior = prior_report.field(key)
    # 已按报告版本提取的本期比较列也可提供同比基数。跨年计算仍须与全年口径一致。
    comparative = latest.data.get("prior", {}).get(key) if not prior_report or prior_report.field_published(key) <= latest.prior_published(key) else None
    if isinstance(comparative, dict) and comparative.get("proof"):
        try:
            column = latest.parse_fields({key: comparative})[key]
            if column.value.is_finite():
                if prior.value is not None and prior.value != column.value:
                    note = (f"{column.proof} · 本期比较列 {column.value:,f} 元，"
                            f"同期原报 {prior.value:,f} 元（{prior.proof}）")
                    column = Figure(column.value, note, formula=column.formula, inputs=column.inputs)
                prior = column
        except (KeyError, InvalidOperation, TypeError):
            pass
    values = [annual.field(key), latest.field(key), prior]
    periods = (annual.period, latest.period, prior_end)
    if any(v.value is None for v in values):
        gap = "、".join(f"{end} {v.reason}" for end, v in zip(periods, values) if v.value is None)
        known = " / ".join(f"{v.value:,f} 元（{v.proof}）" for v in values if v.value is not None)
        return Figure(None, known, gap)
    a, b, c = (v.value for v in values)
    proof = "上年全年 + 本年累计 − 上年同期 · " + " / ".join(v.proof for v in values)
    if bridge:
        proof += " · " + bridge
    return Figure(a + b - c, proof, formula="上年全年＋本期累计−上年同期",
                  inputs=tuple(dict.fromkeys(ref for f in values for ref in f.inputs)))


def matched_parent_period(annual: Report, prior: Report, latest: Report) -> str:
    """同一发行人的两期合并表、年报分季表和本期比较列须共同证实上年同期归母利润。"""
    reports = (annual, prior, latest)
    if (not all(r.data.get("parent_basis_page") for r in reports)
            or len({r.data.get("stock_id") for r in reports}) != 1 or not latest.data.get("stock_id")):
        return ""
    quarters = annual_breakdown(annual, "parent")
    comparative = latest.parse_fields(latest.data.get("prior", {})).get("parent")
    if not quarters or not comparative:
        return ""
    covered = [v for end, v in quarters.items() if end <= prior.period]
    if sum(v.value for v in covered) != comparative.value or comparative.value != prior.field("parent").value:
        return ""
    pages = "、".join(f"{r.period} p.{r.data['parent_basis_page']}" for r in reports)
    return f"三份报告同列集团归母利润（{pages}），本期比较列与同期原报及年报分季合计一致：" + " / ".join(v.proof for v in covered)


def trailing(reports: dict[str, Report], latest: Report, key: str) -> Figure:
    """使用收盘前已知的可比报告。累计式和连续四季都能独立支持 TTM。"""
    base = cumulative_ttm(reports, latest, key)
    if key != "parent" and base.value is not None:
        return base
    quarters = quarter_amounts(reports, latest, key)
    total = sum(q.value for q in quarters.values()) if all(q.value is not None for q in quarters.values()) else None
    if base.value is None and total is not None:
        base = Figure(total, "连续四季合计 · " + " / ".join(q.proof for q in quarters.values()), formula="连续四季合计",
                      inputs=tuple(dict.fromkeys(ref for f in quarters.values() for ref in f.inputs)))
    if key != "parent":
        return base
    lines = [base.proof] if base.proof else []
    conflicting_total = total is not None and total != base.value
    if conflicting_total:
        lines.append("各季披露数合计与累计口径存在差异，单季拆分待核。")
    for end, q in quarters.items():
        quarter = "一二三四"[ENDS.index(end[5:])]
        if q.value is None:
            note = " · ".join(filter(None, (q.reason, q.proof)))
        else:
            note = f"{q.value:,f} 元（{q.proof}）"
            if conflicting_total:
                note = "单季拆分待核 · " + note
        lines.append(f"{end[:4]} 年{quarter}季度　{note}")
    return Figure(base.value, "\n".join(lines), base.reason, base.formula, base.inputs)


def valuation(prices: dict, reports: dict[str, Report], shares: list, peers: dict | None,
              *, issued: Figure | None = None, a_shares: Figure | None = None,
              pe_out_of_scope: bool = False, current=False, bases=None) -> dict:
    latest_bar = next(iter(prices["daily"][-1:]), None)
    close = latest_bar["close"] if latest_bar else None
    date = latest_bar["end"] if latest_bar else None
    price_issue = "" if date and close is not None else "缺少已核实的 A 股收盘价和交易日"
    if a_shares is not None:
        share, share_scope = a_shares, "同日有效的 A 股总股本"
    elif issued is None:
        share, only_a = shares_at(shares, date) if date else (missing(price_issue), False)
        share_scope = "全部 A 股同权在外普通股" if only_a else "各市场同权在外普通股合计"
    else:
        share = issued
        share_scope = "同日有效的普通股总股本"
    market_cap = Decimal(close) * share.value if close is not None and share.value is not None else None
    a_share_cap = (Decimal(close) * a_shares.value
                   if close is not None and a_shares is not None and a_shares.value is not None else None)
    known = {
        end: r
        for end, r in reports.items()
        if current or date and (r.published < date or (r.published == date and r.data.get("public_by_close") is True))
    }
    latest = known[max(known)] if known else None
    cards = []
    for key, field, label in (
        ("pe", "parent", "归母净利润"),
        ("pb", "equity", "普通股净资产"),
        ("ps", "sales", "营业收入"),
    ):
        base = missing("估值日已公开的财报资料待补")
        period = "报告期待核"
        if latest:
            start = day(period_key(latest.period, -3)).replace(
                day=1, month=day(period_key(latest.period, -3)).month - 2
            )
            period = latest.period if key == "pb" else str(start) + " 至 " + latest.period
            if bases is not None:
                b = bases[key]
                base = Figure(Decimal(b["value"]) if b["value"] is not None else None, b["proof"], b["reason"])
            else:
                base = latest.ordinary_equity() if key == "pb" else trailing(known, latest, field)
        reason = share.reason or base.reason
        if latest and key in latest.data.get("inapplicable", {}):
            base = missing("不适用 · " + latest.data["inapplicable"][key])
            reason = base.reason
        elif latest and key == "ps" and latest.data.get("reasons", {}).get("ps"):
            note = latest.data["reasons"]["ps"]
            if "银行按净收入" in note and latest.data.get("inapplicable", {}).get("gross_margin"):
                note = "不适用 · 金融企业按净收入列报"
            base = missing(note)
            reason = base.reason
        if base.value is not None and base.value <= 0:
            reason = label + ("为零" if base.value == 0 else "为负")
        if price_issue:
            reason = price_issue
        cap = market_cap
        proof = base.proof
        if a_shares is not None:
            cap = a_share_cap
            if not price_issue and base.value is not None and base.value > 0:
                reason = a_shares.reason
                if cap is not None:
                    share_proof = f"{date} · A 股不复权收盘价 {close} 元 × {a_shares.value:,} 股 A 股（{a_shares.proof}）"
                    proof = "\n".join(filter(None, (share_proof, proof)))
            elif not price_issue and base.value is None:
                reason = base.reason or "最新已公开报告的估值分母待补"
            if pe_out_of_scope:
                cap, reason = None, PE_OUT_OF_SCOPE
        value = str(cap / base.value) if cap is not None and base.value is not None and base.value > 0 else None
        peer, peer_note = None, "暂无可比资料"
        if key == "pe" and not pe_out_of_scope and peers and latest and peers.get("comparable_pe_period") == latest.period:
            batch = next((b for b in peers["metrics"] if b["key"] == "pe_ttm" and b["date"] == date), None)
            if batch and batch["median"] is not None:
                peer = batch["median"]
                peer_note = f"同花顺 F10 · {peers['path']} · {date} · 来源 {len(batch['rows'])} 家，有值 {batch['valid']} 家"
        cards.append(
            dict(
                key=key,
                value=value,
                base=base.text(),
                period=period,
                published=latest.published if latest else None,
                reason=reason,
                proof=proof,
                peer=peer,
                peer_note=peer_note,
            )
        )
    result = dict(
        date=date,
        close=close,
        shares=share.text(),
        share_note=share.proof or share.reason,
        cap=str(market_cap) if market_cap is not None else None,
        cap_note=(
            f"{date} · A 股收盘价 × {share_scope}"
            if market_cap is not None
            else share.reason or "缺少该交易日的不复权收盘价"
        ),
        items=cards,
    )
    if a_shares is not None:
        result["a_share_cap"] = str(a_share_cap) if a_share_cap is not None else None
        result["a_share_note"] = (f"{date} · 收盘价 × {a_shares.value:,} 股 A 股" if a_share_cap is not None else
                                  a_shares.reason if close is not None else "缺少交易所未复权 A 股收盘价")
    return result
