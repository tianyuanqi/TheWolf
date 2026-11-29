"""麦蕊分表、分披露版本的财务原值。证券取自请求路径，披露链接来自交易所索引。"""

from collections import defaultdict
from datetime import datetime
from decimal import Decimal, InvalidOperation
import json
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, build_opener

from pmi.market_data.storage.database import digest
from .sources import SHANGHAI, STOCK_ID, StockError, _NoRedirect, day, invalid

TABLES = ("income", "pershareindex", "cashflow", "capital")
INCOME = {"revenue": "yyzsr", "sales": "yysr", "parent": "gsmgsyzzdjlr",
          "adjusted": "jlrhfcjcx", "net": "jlr", "cost": "yycb", "eps": "jbmgsy"}


def number(value):
    if type(value) in (Decimal, int):
        value = Decimal(value)
        if value.is_finite():
            return value
    return None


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
            raise invalid("麦蕊财务记录格式无效")
        stamp = str(row.get("bdrq", "")) if table == "capital" else row.get("jzrq")
        if table == "capital" and len(stamp) == 8 and stamp.isdecimal():
            stamp = f"{stamp[:4]}-{stamp[4:6]}-{stamp[6:]}"
        period, public = day(stamp).isoformat(), day(row.get("plrq")).isoformat()
        if period <= cutoff and public <= cutoff:
            grouped[period].append((public, row))
    return grouped


def version(rows, published, *, effective=False):
    if effective:
        published = max((d for d, _ in rows if d <= published), default=None)
    matches = [row for d, row in rows if d == published]
    return matches[0] if matches and all(r == matches[0] for r in matches) else {}


def complete_table_row(table, row, link):
    if table == "income":
        return all(number(row.get(k)) is not None for k in INCOME.values())
    if table == "pershareindex":
        gross = row.get("xsmlv")
        return number(row.get("jqjzcsyl")) is not None and (number(gross) is not None or
               gross == "-" and link["issuer"].endswith("银行"))
    if table == "cashflow":
        net, incoming, outgoing = (number(row.get(k)) for k in ("jyhdcsdxjlxj", "jyhdxjlrxj", "jyhdxjlcxj"))
        return net is not None and incoming is not None and outgoing is not None and abs(net - incoming + outgoing) <= Decimal("0.01")
    shares, restricted, floating = (number(row.get(k)) for k in ("zgb", "xsltgf", "ysltag"))
    return shares is not None and shares > 0 and restricted is not None and floating is not None and restricted + floating == shares


def before_close(link):
    stamp = link.get("published_time")
    if not stamp:
        return False
    when = datetime.fromisoformat(stamp).astimezone(SHANGHAI)
    return when.date().isoformat() == link["published_at"] and (when.hour, when.minute, when.second) <= (15, 0, 0)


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


def finance_editions(sid, links, tables, cutoff, *, bank_proofs=None, profit_receipts=()):
    """仅与同一期交易所披露版本配对。期末总股本只参与经营现金流每股值。"""
    typed = {name: table_rows(raw, name, cutoff) for name, raw in tables.items() if name in TABLES}
    capital_history = typed.get("capital", {})
    if isinstance(tables.get("capital"), list) and len(tables["capital"]) > 1:
        capital_history = table_rows(tables["capital"], "capital", cutoff, keep_all_windows=True)
    period_shares = baostock_share_counts(profit_receipts, sid)
    result = []
    for link in unambiguous_filings(links):
        if link["stock_id"] != sid or link.get("issue"):
            continue
        period, public = link["period_end"], link["published_at"]
        if public > cutoff:
            continue
        income, index, cash, capital = (
            version(typed.get(k, {}).get(period, []), public, effective=k == "capital") for k in TABLES
        )
        if not income and not index and not cash:
            continue
        facts = {}

        def add(key, row, original, table):
            value = number(row.get(original))
            if value is not None:
                facts[key] = {"value": str(value), "proof": f"麦蕊 {table}.{original} · {public}"}

        for key, source in INCOME.items():
            add(key, income, source, "income")
        add("roe", index, "jqjzcsyl", "pershareindex")
        if "eps" not in facts:
            add("eps", index, "jbmgsy", "pershareindex")
        shares = number(capital.get("zgb"))
        candidates = period_shares.get((period, public), set()).copy()
        capital_rows = capital_history.get(period, [])
        effective = max((d for d, _ in capital_rows if d <= public), default=None)
        for d, capital_row in capital_rows:
            if d == effective and (n := number(capital_row.get("zgb"))) is not None:
                candidates.add(n)
        share_conflict = len(candidates) > 1
        if not share_conflict and complete_table_row("capital", capital, link):
            add("shares", capital, "zgb", "capital")
        net, incoming, outgoing = (number(cash.get(k)) for k in ("jyhdcsdxjlxj", "jyhdxjlrxj", "jyhdxjlcxj"))
        if net is not None and incoming is not None and outgoing is not None and abs(net - (incoming - outgoing)) <= Decimal("0.01"):
            add("cash", cash, "jyhdcsdxjlxj", "cashflow")
            counts = period_shares.get((period, public))
            count = next(iter(counts)) if counts and not share_conflict else None
            per_share = number(index.get("mgjyhdxjl"))
            if ("shares" not in facts and count and count > 0 and shares in (None, count) and per_share is not None
                    and abs(net / count - per_share) <= Decimal("0.00005")):
                facts["shares"] = dict(value=str(int(count)),
                    proof=f"BaoStock query_profit_data.totalShare（股）· {period} · 披露日 {public}；现金净额除以股数与麦蕊每股经营现金流交叉核对")
        # 金融报表的「营业支出」可能进入供应商通用成本列。只有可核的销售毛利率才映射销售成本。
        inapplicable = {}
        reasons = {}
        if number(index.get("xsmlv")) is None:
            facts.pop("cost", None)
            if index.get("xsmlv") == "-" and link.get("issuer", "").endswith("银行") and number(income.get("lxsr")) is not None:
                inapplicable["gross_margin"] = "银行按净收入列报，缺少与销售收入配对的营业成本"
                reasons["ps"] = "银行按净收入列报，滚动营业收入口径待核"
        if not facts:
            continue
        changed = any(t in link.get("title", "") for t in ("更正", "更新", "修订", "补充"))
        supplement = {"facts": facts, "stock_id": sid, "inapplicable": inapplicable, "reasons": reasons,
                      "basis": None if changed else ["麦蕊财务报表", sid, "人民币元"],
                      "trend": {"changed": changed}, "public_by_close": before_close(link), "source_url": link["evidence"]}
        if share_conflict:
            supplement["conflicts"] = {"shares": sorted(str(n) for n in candidates)}
            reasons["shares"] = "同一报告期的股数来源存在冲突"
        if "gross_margin" in inapplicable and link["kind"] in ("annual", "interim"):
            proof = (bank_proofs or {}).get(link["evidence"])
            supplement["bank_income"] = bank_income_lines(income, proof, link)
            if supplement["bank_income"]:
                supplement["bank_income_reference"] = proof["reference"]
        row = {"date": period, "published_at": public, "values": [],
               "sha256": digest([sid, period, link["evidence"], public, supplement])}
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
                if Decimal(old[field]["value"]) != Decimal(new[field]["value"]):
                    conflicts[field] = [old[field], new[field]]
            for field in conflicts:
                facts.pop(field, None)
                reasons[field] = "同一披露版本的接口返回不同数值，待核对更正依据"
            after = dict(after, facts=facts, inapplicable={**before["inapplicable"], **after["inapplicable"]}, reasons=reasons)
            if partial and before.get("bank_income") and "bank_income" not in after:
                after["bank_income"] = before["bank_income"]
                if before.get("bank_income_reference"):
                    after["bank_income_reference"] = before["bank_income_reference"]
            if conflicts:
                after["conflicts"] = conflicts
                if conflicts.keys() - {"shares"}:
                    after.update(basis=None, trend={"changed": True})
                if "sales" in conflicts:
                    after.pop("bank_income", None)
                    after.pop("bank_income_reference", None)
            stamp = digest([after["stock_id"], period, url, public, after])
            entry = {"row": dict(entry["row"], sha256=stamp), "supplement": after}
        editions[key] = entry
    return [editions[k] for k in sorted(editions)]


class MairuiClient:
    """证书始终只发送给发布方。每次发送前由调用方在共用账本中预扣一次。"""
    def __init__(self, certificate, reserve):
        self.certificate = certificate
        self.reserve = reserve
        self.client = build_opener(_NoRedirect())

    def fetch(self, sid, table, first, last):
        if not STOCK_ID.fullmatch(sid) or table not in TABLES or day(first) > day(last):
            raise invalid("麦蕊请求的股票、报表或区间无效")
        route = "bj" if sid.endswith(".BJ") else "hsstock"
        params = urlencode({"st": first.replace("-", ""), "et": last.replace("-", "")})
        url = f"https://api.mairuiapi.com/{route}/financial/{table}/{sid}/{self.certificate}?{params}"
        req = Request(url, headers={"User-Agent": "TheWolf/1.0"})
        self.reserve()
        try:
            with self.client.open(req, timeout=20) as response:
                raw = response.read(8 * 1024 * 1024 + 1)
        except HTTPError as exc:
            reason = "服务端限流" if exc.code == 429 else f"HTTP {exc.code}"
            raise StockError("stock_finance_source", "麦蕊财务接口未完成 · " + reason) from None
        except (URLError, OSError):
            raise StockError("stock_finance_source", "麦蕊财务接口连接失败") from None
        if len(raw) > 8 * 1024 * 1024 or self.certificate.lower().encode() in raw.lower():
            raise invalid("麦蕊财务接口响应无效")
        return raw
