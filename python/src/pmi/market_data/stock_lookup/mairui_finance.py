"""麦蕊分表、分披露日期的财务原值，以及可匹配的交易所公告。"""

from collections import defaultdict
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from http.client import IncompleteRead
import json
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, build_opener

from pmi.market_data.storage.database import digest
from .quarter_eps import add_share_intervals
from .research_finance import merge_annual_ratios, suitable_ratio_cell
from .sources import SHANGHAI, STOCK_ID, SourceRequests, StockError, _NoRedirect, day, invalid, network_error
from .sources import source_number as number

TABLES = ("income", "pershareindex", "cashflow", "capital", "balance", "dividends")
INCOME = {"revenue": "yyzsr", "sales": "yysr", "parent": "gsmgsyzzdjlr",
          "adjusted": "jlrhfcjcx", "net": "jlr", "cost": "yycb", "eps": "jbmgsy"}


BALANCE = {"parent_equity": "gsmgdqsyhj", "assets": "zczj", "liabilities": "fzhj", "treasury_amount": "j_kcg"}
BANK_FIELDS = "lxzc sxfjyjzc yyzcb yylr lxsr sxfjyjsr tzsy gyjzbdsy hdsy qtywsr qtsy fldzcczsy".split()
COLUMNS = {
    "income": {*INCOME.values(), *BANK_FIELDS},
    "pershareindex": {"jqjzcsyl", "jbmgsy", "mgjyhdxjl", "xsmlv", "xsjlv"},
    "cashflow": {"jyhdcsdxjlxj", "jyhdxjlrxj", "jyhdxjlcxj"},
    "capital": {"zgb", "xsltgf", "ysltag", "bdrq"},
    "balance": set(BALANCE.values()),
    "dividends": set("sdate give change send line cdate edate hdate rdate".split()),
}


def finer_eps(first, second):
    """同一累计基本 EPS 在披露精度内一致时保留更多小数位。"""
    return first if Decimal(first["value"]).as_tuple().exponent < Decimal(second["value"]).as_tuple().exponent else second


def iso_day(value):
    stamp = str(value or "").strip()
    if re.fullmatch(r"\d{4}[-/]\d{2}[-/]\d{2}(?:[ T]00:00:00(?:\.0+)?)?", stamp):
        stamp = stamp[:10].replace("/", "-")
    if len(stamp) == 8 and stamp.isdecimal():
        stamp = f"{stamp[:4]}-{stamp[4:6]}-{stamp[6:]}"
    try:
        return day(stamp).isoformat()
    except StockError:
        return ""


def selected_receipt(raw, table, sid):
    """只留本模块需要的来源列；单行的错误不使同页其他期间作废。"""
    try:
        rows = json.loads(raw, parse_float=str)
    except (UnicodeError, ValueError, RecursionError):
        raise invalid("麦蕊财务接口未返回完整 JSON") from None
    if not isinstance(rows, list):
        raise invalid("麦蕊财务接口未返回报表记录")
    fields = COLUMNS[table] | {"jzrq", "plrq", "stock_id", "dm", "zqdm"}
    valid, rejected = [], 0
    for r in rows:
        if not isinstance(r, dict):
            rejected += 1
            continue
        normalized = {}
        for key, value in r.items():
            key = key.strip().lower()
            if key not in fields:
                continue
            if key in normalized and normalized[key] != value:
                normalized[key] = None
            else:
                normalized[key] = value
        r = normalized
        code, market = sid.split(".")
        if any(str(r[k]).strip().upper() not in (sid, code, market + code, market + "." + code)
               for k in ("stock_id", "dm", "zqdm") if k in r):
            rejected += 1
            continue
        if (table != "dividends" and not iso_day(r.get("bdrq" if table == "capital" else "jzrq"))
                or r.get("plrq") not in (None, "", "-") and not iso_day(r["plrq"])):
            rejected += 1
            continue
        valid.append({k: v for k, v in r.items() if k in fields and type(v) in (str, int, type(None))})
    return json.dumps(valid, ensure_ascii=False, sort_keys=True, separators=(",", ":")), rejected


def bank_income_lines(income, proof, link):
    """通用收入列只有同版期间另有经核实的净额列报依据时才标为银行净收入。"""
    if not isinstance(proof, dict) or (proof.get("stock_id"), proof.get("period"), proof.get("published"), proof.get("filing")) != (
            link["stock_id"], link["period_end"], link["published_at"], link["evidence"]):
        return []
    if any(income.get(k) != "-" for k in ("lxzc", "sxfjyjzc")):
        return []
    names = ("yysr", "yyzsr", "yyzcb", "yylr", "lxsr", "sxfjyjsr", "tzsy",
             "gyjzbdsy", "hdsy", "qtywsr", "qtsy", "fldzcczsy")
    values = [number(income.get(k)) for k in names]
    if any(n is None for n in values):
        return []
    revenue, total, expense, operating, interest, fees, *other = values
    expected = proof.get("net_amounts")
    if not isinstance(expected, list) or len(expected) != 4:
        return []
    try:
        verified = [Decimal(str(n)) for n in expected]
    except (ValueError, InvalidOperation):
        return []
    if (not all(n.is_finite() for n in verified) or verified != [revenue, interest, fees, sum(other)]
            or not proof.get("reference") or revenue <= 0 or total != revenue
            or total - expense != operating or interest + fees + sum(other) != total):
        return []
    return [dict(dimension="product", name=name, amount=str(amount), pct=str(amount * 100 / revenue))
            for name, amount in (("利息净收入", interest), ("手续费及佣金净收入", fees), ("其他非利息净收入", sum(other)))]


def table_rows(raw, table, cutoff, *, keep_all_windows=False):
    if isinstance(raw, list):
        versions = {}
        for response in raw:
            updates = defaultdict(list)
            for period, items in table_rows(response, table, cutoff).items():
                for public, item in items:
                    updates[period, public].append(item)
            if keep_all_windows:
                for key, rows in updates.items():
                    versions.setdefault(key, []).extend(rows)
            else:
                versions.update(updates)
        merged = defaultdict(list)
        for (period, public), items in versions.items():
            merged[period].extend((public, item) for item in items)
        return merged
    try:
        rows = json.loads(raw, parse_float=Decimal)
    except (UnicodeError, ValueError, RecursionError):
        raise invalid("麦蕊财务接口未返回完整 JSON") from None
    if not isinstance(rows, list):
        raise invalid("麦蕊财务接口未返回报表记录")
    grouped = defaultdict(list)
    for row in rows:
        if not isinstance(row, dict):
            continue
        stamp = str(row.get("bdrq", "")) if table == "capital" else row.get("jzrq")
        period, public = iso_day(stamp), iso_day(row.get("plrq"))
        if period and period <= cutoff and (not public or period <= public <= cutoff or table == "capital" and public <= cutoff):
            grouped[period].append((public, row))
    return grouped


def version(rows, published, *, effective=False):
    if effective:
        published = max((d for d, _ in rows if d <= published), default=None)
    matches = [row for d, row in rows if d == published]
    result, conflicts = {}, {}
    for row in matches:
        for key, value in row.items():
            prior = number(result.get(key))
            current = number(value)
            if prior is None:
                result[key] = value
            elif current is not None:
                if prior != current:
                    conflicts.setdefault(key, [str(result[key])]).append(str(value))
                elif key == "jbmgsy" and current.as_tuple().exponent < prior.as_tuple().exponent:
                    result[key] = value
    for key in conflicts:
        result.pop(key, None)
    return dict(result, _conflicts=conflicts) if conflicts else result


def complete_capital_row(row):
    shares, restricted, floating = (number(row.get(k)) for k in ("zgb", "xsltgf", "ysltag"))
    return shares is not None and shares > 0 and restricted is not None and floating is not None and restricted + floating == shares


def closing_capital(history, period, public):
    """总股本取截至报告披露时可知、期末已经生效的最后一条变动。明细可只覆盖 A 股。"""
    if not public:
        return None
    for effective in sorted((on for on in history if on <= period), reverse=True):
        records = history[effective]
        eligible = [d for d, _ in records if d <= public]
        if not eligible:
            continue
        released = max(eligible)
        row = version(records, released)
        count = number(row.get("zgb"))
        if (not released or count is None or count <= 0 or count != count.to_integral_value()
                or any(number(r.get("zgb")) != count for d, r in records if not d)):
            return None
        parts = [number(row.get(k)) for k in ("xsltgf", "ysltag")]
        if any(n < 0 or n > count for n in parts if n is not None) or sum(n for n in parts if n is not None) > count:
            return None
        basis = "期末记录" if effective == period else "按最近已生效变动估算期末股数"
        return dict(value=str(int(count)), table="capital", column="zgb", unit="股", capital_effective=effective,
                    capital_published=released, proof=f"麦蕊 capital.zgb，{effective} 生效，{released} 披露，{basis}")
    return None


def capital_since_year_start(history, period, public):
    """保留上年末至本期末、该披露日已知的股本记录，供单季与累计分别核算。"""
    opening = f"{int(period[:4])-1}-12-31"
    points = []
    for end in sorted(k for k in history if opening <= k <= period):
        dates = {p for p,_ in history[end] if p <= public}
        # 没有公开日的变动保留为待核记录，不能把这段误当成股数从未变动。
        latest = max(dates, default="")
        releases = [latest] if latest else []
        if "" in dates:
            releases.append("")
        for released in releases:
            row = version(history[end], released)
            count = number(row.get("zgb"))
            valid = (complete_capital_row(row) and count == count.to_integral_value()
                     and min(number(row["xsltgf"]), number(row["ysltag"])) >= 0)
            points.append(dict(day=end, published=released, shares=str(int(count)) if valid else None))
    return points


def before_close(link):
    stamp = link.get("published_time")
    if not stamp:
        return False
    try:
        when = datetime.fromisoformat(stamp)
        if when.tzinfo is None:
            return False
        when = when.astimezone(SHANGHAI)
    except (ValueError, TypeError):
        return False
    return when.date().isoformat() == link["published_at"] and (when.hour, when.minute, when.second, when.microsecond) <= (15, 0, 0, 0)


def already_public(filing, observed):
    if filing["published_at"] != observed.date().isoformat():
        return filing["published_at"] < observed.date().isoformat()
    try:
        stamp = datetime.fromisoformat(filing.get("published_time") or "")
        return stamp.tzinfo is None or stamp <= observed
    except (ValueError,TypeError):
        return True  # 页面可用已观察到的日期；收盘回看另查时分。


def baostock_share_counts(receipts, sid):
    """BaoStock 盈利表的股数为股，按证券、报告期、披露日绑定。冲突的版本留空。"""
    code, market = sid.split(".")
    stock = market.lower() + "." + code
    amounts = defaultdict(set)
    for receipt in receipts:
        if not isinstance(receipt, dict) or receipt.get("method") != "query_profit_data" or receipt.get("stock") != stock:
            continue
        fields = receipt.get("fields", [])
        if (not isinstance(fields, list) or not all(isinstance(key, str) for key in fields)
                or len(fields) != len(set(fields)) or not isinstance(receipt.get("rows"), list)):
            continue
        for row in receipt.get("rows", []):
            if not isinstance(row, list) or len(row) != len(fields):
                continue
            data = dict(zip(fields, row))
            period, published = data.get("statDate"), data.get("pubDate")
            if not isinstance(period, str) or not re.fullmatch(r"\d{4}-(?:03-31|06-30|09-30|12-31)", period) or not isinstance(published, str):
                continue
            if receipt.get("params") != [period[:4], str(int(period[5:7]) // 3)]:
                continue
            value = data.get("totalShare", "")
            if data.get("code") == stock and re.fullmatch(r"[0-9]+(?:\.0+)?", str(value)):
                amounts[period, published].add(Decimal(value))
    return amounts


def finance_editions(sid, links, tables, cutoff, *, issuer=None, bank_proofs=None, profit_receipts=(), statement_columns=(), share_checks=(), distribution_coverage=()):
    """已知证券名称时允许直接使用麦蕊期间，能对应的公告作为版本凭据。"""
    from .dividends import eps_share_adjustments

    typed = {name: table_rows(raw, name, cutoff, keep_all_windows=True) for name, raw in tables.items() if name in TABLES and name != "dividends"}
    capital_history = typed.get("capital", {})
    adjustments = eps_share_adjustments(tables.get("dividends", []), distribution_coverage)
    period_shares = baostock_share_counts(profit_receipts, sid)
    filings = {(r["period_end"], r["published_at"]): r for r in unambiguous_filings(links) if r["stock_id"] == sid}
    dates = set(filings)
    if issuer is not None:
        dates.update((period, public) for table in ("income", "pershareindex", "cashflow", "balance")
                     for period, rows in typed.get(table, {}).items() for public, _ in rows)
    first_public = {}
    result = []
    for period, public in sorted(dates):
        if period[5:] not in ("03-31", "06-30", "09-30", "12-31") or public and not period <= public <= cutoff:
            continue
        first_public.setdefault(period, public)
        link = filings.get((period, public))
        income, index, cash, capital, balance = (
            version(typed.get(k, {}).get(period, []), public, effective=k == "capital") for k in ("income", "pershareindex", "cashflow", "capital", "balance")
        )
        matching_columns = [item for item in statement_columns if isinstance(item,dict) and link and
                            (item.get("stock_id"),item.get("period"),item.get("published"),item.get("reference")) ==
                            (sid,period,public,link["evidence"])]
        if not any((income, index, cash, balance, matching_columns)):
            continue
        facts = {}

        inapplicable, reasons, conflicts = {}, {}, {}

        def add(key, row, original, table):
            supplied = row.get("_conflicts", {}).get(original)
            if supplied:
                facts.pop(key, None)
                conflicts[key] = supplied
                reasons[key] = "同一披露版本的来源数值冲突"
                return
            if key in conflicts:
                return
            value = number(row.get(original))
            if value is not None:
                unit = ("股" if key == "shares" else "%" if key in ("roe", "reported_gross", "reported_margin")
                        else "元/股" if key in ("eps", "reported_cash_ps") else "元")
                cell = dict(value=format(value, "f"), table=table, column=original, unit=unit,
                            precision=value.as_tuple().exponent, proof=f"麦蕊 {table}.{original} · {public or '披露日未核对'}")
                if key == "eps" and key in facts:
                    if conflicting_cells(key, facts[key], cell):
                        conflicts[key] = [facts.pop(key), cell]
                        reasons[key] = "同一披露版本的两张来源表累计基本 EPS 不一致"
                        return
                    cell = finer_eps(cell, facts[key])
                facts[key] = cell
                reasons.pop(key, None)
            elif original in row and key not in facts:
                reasons[key] = "未披露" if row[original] == "-" else "资料待补 · 来源字段为空"

        for key, source in BALANCE.items():
            add(key, balance, source, "balance")
        for key, source in (("reported_cash_ps", "mgjyhdxjl"), ("reported_gross", "xsmlv"), ("reported_margin", "xsjlv")):
            add(key, index, source, "pershareindex")
        for key, source in INCOME.items():
            add(key, income, source, "income")
        add("roe", index, "jqjzcsyl", "pershareindex")
        add("eps", index, "jbmgsy", "pershareindex")
        shares = number(capital.get("zgb"))
        candidates = period_shares.get((period, public), set()).copy()
        capital_rows = capital_history.get(period, [])
        effective = max((d for d, _ in capital_rows if d <= public), default=None)
        for d, capital_row in capital_rows:
            if d == effective and (n := number(capital_row.get("zgb"))) is not None:
                candidates.add(n)
        share_conflict = len(candidates) > 1
        closing = closing_capital(capital_history, period, public)
        if closing and candidates and number(closing["value"]) not in candidates:
            candidates.add(number(closing["value"]))
            share_conflict = True
        if closing and not share_conflict:
            facts["shares"] = closing
        net, incoming, outgoing = (number(cash.get(k)) for k in ("jyhdcsdxjlxj", "jyhdxjlrxj", "jyhdxjlcxj"))
        add("cash_in", cash, "jyhdxjlrxj", "cashflow")
        add("cash_out", cash, "jyhdxjlcxj", "cashflow")
        if net is not None and incoming is not None and outgoing is not None and abs(net - (incoming - outgoing)) > Decimal("0.01"):
            add("reported_cash", cash, "jyhdcsdxjlxj", "cashflow")
            reasons["cash"] = "经营活动现金净额与流入减流出不一致"
            conflicts["cash"] = [str(net), str(incoming - outgoing)]
        else:
            add("cash", cash, "jyhdcsdxjlxj", "cashflow")
            counts = period_shares.get((period, public))
            count = next(iter(counts)) if counts and not share_conflict else None
            per_share = number(index.get("mgjyhdxjl"))
            if (net is not None and "shares" not in facts and count and count > 0 and shares in (None, count) and per_share is not None
                    and abs(net / count - per_share) <= Decimal("0.00005")):
                facts["shares"] = dict(value=str(int(count)),
                    proof=f"BaoStock query_profit_data.totalShare（股）· {period} · 披露日 {public}；现金净额除以股数与麦蕊每股经营现金流交叉核对")
        name = (link["issuer"] if link else issuer) or ""
        net_interest_model = (number(income.get("lxsr")) is not None and number(income.get("sxfjyjsr")) is not None
                              and income.get("lxzc") == income.get("sxfjyjzc") == "-")
        if income and (name.endswith(("银行", "证券", "保险")) or net_interest_model) and number(index.get("xsmlv")) is None:
            inapplicable["gross_margin"] = "金融企业按净收入列报，缺少与销售收入配对的营业成本"
            inapplicable["ps"] = "金融企业的净收入与销售收入口径不可比"
        if not facts and not reasons and not matching_columns:
            continue
        changed = first_public[period] != public or bool(link and any(t in link.get("title", "") for t in ("更正", "更新", "修订", "补充")))
        url = link["evidence"] if link else ""
        supplement = {"facts": facts, "stock_id": sid, "inapplicable": inapplicable, "reasons": reasons,
                      "currency": "CNY", "scope": "合并", "report_type": {"03-31":"Q1","06-30":"H1","09-30":"Q3","12-31":"FY"}[period[5:]],
                      "basis": ["麦蕊财务报表", sid, "人民币元"], "corrected": changed,
                      "disclosure_check": "已核对" if link else "未核对",
                      "trend": {"changed": False}, "public_by_close": bool(link and before_close(link)), "source_url": url}
        if link and any(word in link.get("title", "") for word in ("会计政策", "追溯调整", "合并范围", "重述")):
            supplement["basis"] = None
            supplement["trend"]["changed"] = True
        if conflicts:
            supplement["conflicts"] = conflicts
        if capital_history:
            supplement["eps_capital"] = capital_since_year_start(capital_history, period, public)
            known = [effective for announced, effective in adjustments
                     if announced <= public and period[:4] + "-01-01" <= effective <= public]
            if known:
                supplement["eps_capital_adjustments"] = sorted(set(known))
        if share_conflict:
            supplement.setdefault("conflicts", {})["shares"] = sorted(str(n) for n in candidates)
            reasons["shares"] = "同一报告期的股数来源存在冲突"
        if "gross_margin" in inapplicable and link and link["kind"] in ("annual", "interim"):
            proof = (bank_proofs or {}).get(url)
            supplement["bank_income"] = bank_income_lines(income, proof, link)
            if supplement["bank_income"]:
                supplement["bank_income_reference"] = proof["reference"]
        for item in matching_columns:
            if not isinstance(item, dict) or (item.get("stock_id"), item.get("period"), item.get("published"),
                    item.get("reference"), item.get("scope"), item.get("currency")) != (sid, period, public, url, "合并", "CNY") or not url:
                continue
            group, key = item.get("kind"), item.get("field")
            if group == "eps_shares":
                add_share_intervals(supplement, item, share_checks, period, public)
                continue
            target = str(int(period[:4])-1) + period[4:] if group == "prior" else period
            units = {**dict.fromkeys(("equity","parent_equity","other_equity","preferred_equity","perpetual_equity",
                     "preferred_distribution","perpetual_distribution","ordinary","weighted_equity","parent","adjusted",
                     "revenue","sales","cost","cash","net"), "元"), "weighted_shares":"股", "shares":"股",
                     "treasury_shares":"股","eps":"元/股","roe":"%"}
            n = number(item.get("value"))
            if not suitable_ratio_cell(key, item, period, single=group == "quarter"):
                continue
            if (group not in ("facts", "prior", "quarter") or key not in units or item.get("unit") != units[key]
                    or not item.get("column") or not item.get("table") or item.get("target_period") != target or n is None):
                continue
            cell = {"value":format(n,"f"), "unit":units[key], "column":item["column"], "table":item["table"],
                    "source_period":period, "target_period":target, "proof":f"{url} {item['table']} {item['column']}"}
            if key == "weighted_shares":
                if item.get("weighting") is not None and item["weighting"] not in ("days", "months"):
                    continue
                cell.update({k:item[k] for k in ("weighting","share_basis") if isinstance(item.get(k),str) and item[k]})
            dest = supplement.setdefault(group, {})
            if key in dest and conflicting_cells(key, dest[key], cell):
                dest.pop(key)
                supplement.setdefault("conflicts", {})[group+"."+key] = ["同版金额冲突", cell["value"]]
            elif group+"."+key not in supplement.get("conflicts", {}):
                dest[key] = finer_eps(dest[key], cell) if key == "eps" and key in dest else cell
            if item.get("basis_id"):
                supplement.setdefault("basis_by_field", {})[key] = [sid, str(item["basis_id"]), "合并", "CNY"]
        row = {"date": period, "published_at": public, "values": [],
               "sha256": digest([sid, period, url, public, supplement])}
        result.append({"row": row, "supplement": supplement})
    return result


def unambiguous_filings(links):
    from .sse_reports import latest_editions
    by_date = defaultdict(list)
    for link in links:
        by_date[link["published_at"]].append(link)
    return [r for group in by_date.values() for r in latest_editions(group) if not r.get("issue")]


def edition_key(edition):
    row = edition["row"]
    return row["date"], row["published_at"], edition["supplement"]["source_url"]


def conflicting_cells(key, first, second):
    a, b = Decimal(first["value"]), Decimal(second["value"])
    if key == "eps" and a != b:
        coarse, precise = sorted((a,b), key=lambda n:n.as_tuple().exponent, reverse=True)
        if precise.as_tuple().exponent < coarse.as_tuple().exponent < 0:
            try:
                return precise.quantize(coarse, rounding=ROUND_HALF_UP) != coarse
            except InvalidOperation:
                return True
    return (a != b or key == "weighted_shares" and
            any(first.get(k) and second.get(k) and first[k] != second[k] for k in ("weighting", "share_basis")))


def capital_release(data, period):
    cell = data["facts"].get("shares", {})
    if cell.get("table") != "capital":
        return ""
    if cell.get("capital_published"):
        return (cell.get("capital_effective", period), cell["capital_published"])
    # 兼容尚未记录股本披露日的旧财报版本。
    disclosed = max((p["published"] for p in data.get("eps_capital", ()) if p["day"] == period
                     and number(p["shares"]) == number(cell["value"]) and p["published"]), default="")
    return (period, disclosed) if disclosed else ""


def combine_editions(previous, incoming, *, partial):
    editions = {edition_key(e): e for e in previous}
    for entry in incoming:
        period, public, url = key = edition_key(entry)
        after = entry["supplement"]
        if key in editions:
            before = editions[key]["supplement"]
            old, new = before["facts"], after["facts"]
            facts = {**old, **new}
            reasons = {**before.get("reasons", {}), **after.get("reasons", {})}
            conflicts = {**before.get("conflicts", {}), **after.get("conflicts", {})}
            for field in old.keys() & new.keys():
                if field == "shares" and (old_date := capital_release(before, period)) and (new_date := capital_release(after, period)) and old_date != new_date:
                    facts[field] = new[field] if new_date > old_date else old[field]
                elif conflicting_cells(field, old[field], new[field]):
                    conflicts[field] = [old[field], new[field]]
                elif field == "weighted_shares":
                    facts[field] = {**old[field], **new[field]}
                elif field == "eps":
                    facts[field] = finer_eps(old[field], new[field])
            for field in conflicts:
                facts.pop(field, None)
                reasons[field] = "同一披露版本的接口返回不同数值，待核对更正依据"
            after = dict(after, facts=facts, inapplicable={**before["inapplicable"], **after["inapplicable"]}, reasons=reasons)
            for evidence in ("eps_filing", "eps_capital"):
                if evidence not in after and evidence in before:
                    after[evidence] = before[evidence]
            if before.get("eps_capital_adjustments"):
                after["eps_capital_adjustments"] = sorted(set(before["eps_capital_adjustments"]) |
                                                         set(after.get("eps_capital_adjustments", ())))
            if before.get("eps_capital") and after.get("eps_capital"):
                points = [*before["eps_capital"]]
                points.extend(p for p in after["eps_capital"] if p not in points)
                after["eps_capital"] = sorted(points, key=lambda p:(p["day"],p["published"],p["shares"] or ""))
            if before.get("eps_filing") and after.get("eps_filing") and before["eps_filing"]["version"] != after["eps_filing"]["version"]:
                conflicts["eps_filing"] = [before["eps_filing"]["version"], after["eps_filing"]["version"]]
            merge_annual_ratios(after, before.get("reported_quarters", []), before.get("quarter_conflicts", []))
            if before.get("eps_share_periods"):
                periods = [*before["eps_share_periods"]]
                periods.extend(span for span in after.get("eps_share_periods", []) if span not in periods)
                after["eps_share_periods"] = periods
            for group in ("prior", "quarter"):
                if group in before or group in after:
                    combined = {**before.get(group, {}), **after.get(group, {})}
                    for field in before.get(group, {}).keys() & after.get(group, {}).keys():
                        x, y = before[group][field], after[group][field]
                        if conflicting_cells(field, x, y):
                            conflicts[group+"."+field] = [x, y]
                        elif field == "weighted_shares":
                            combined[field] = {**x, **y}
                        elif field == "eps":
                            combined[field] = finer_eps(x, y)
                    after[group] = {k:v for k,v in combined.items() if group+"."+k not in conflicts}
            for name in conflicts:
                if name.startswith("facts."):
                    facts.pop(name.removeprefix("facts."), None)
            if partial and before.get("bank_income") and "bank_income" not in after:
                after["bank_income"] = before["bank_income"]
                if before.get("bank_income_reference"):
                    after["bank_income_reference"] = before["bank_income_reference"]
            if conflicts:
                after["conflicts"] = conflicts
                if "sales" in conflicts:
                    after.pop("bank_income", None)
                    after.pop("bank_income_reference", None)
            stamp = digest([after["stock_id"], period, url, public, after])
            entry = {"row": dict(entry["row"], sha256=stamp), "supplement": after}
        editions[key] = entry
    return [editions[k] for k in sorted(editions)]


class MairuiClient:
    """证书始终只发送给发布方。每次发送前由调用方在共用账本中预扣一次。"""
    def __init__(self, certificate, reserve, stop=None, *, store=None, check_writes=None):
        self.certificate = certificate
        self.reserve = reserve
        self.client = build_opener(_NoRedirect())
        self.requests = SourceRequests(stop, store=store, check_writes=check_writes)

    def fetch(self, sid, table, first, last):
        if not STOCK_ID.fullmatch(sid) or table not in TABLES or day(first) > day(last):
            raise invalid("麦蕊请求的股票、报表或区间无效")
        route = "bj" if sid.endswith(".BJ") else "hsstock"
        params = urlencode({"st": first.replace("-", ""), "et": last.replace("-", "")})
        if table == "dividends":
            if sid.endswith(".BJ"):
                raise invalid("北交所分红实施事件来源待核")
            url = f"https://api.mairuiapi.com/hscp/jnfh/{sid[:6]}/{self.certificate}"
        else:
            url = f"https://api.mairuiapi.com/{route}/financial/{table}/{sid}/{self.certificate}?{params}"
        req = Request(url, headers={"User-Agent": "TheWolf/1.0"})
        def send():
            try:
                with self.client.open(req, timeout=20) as response:
                    length = getattr(response, "length", None)
                    raw = response.read(8 * 1024 * 1024 + 1)
                    if type(length) is int and len(raw) < min(length, 8 * 1024 * 1024 + 1):
                        raise IncompleteRead(b"", length - len(raw))
                    return raw
            except (URLError, OSError, IncompleteRead) as exc:
                raise network_error(exc, "stock_finance_source", "麦蕊财务接口") from None
        raw = self.requests.run("mairui", send, reserve=self.reserve)
        if len(raw) > 8 * 1024 * 1024 or self.certificate.lower().encode() in raw.lower():
            raise invalid("麦蕊财务接口响应无效")
        return raw
