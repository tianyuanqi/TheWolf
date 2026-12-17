"""按披露时点投影净值、币种与行情，不依赖采集服务。"""
from decimal import Decimal, InvalidOperation
import json
from sqlite3 import Connection

from ..etf_flow.model import FlowError
from .history import PRICE_FIELDS, trading_dates
from .identity import visible_profile
from .performance import number


def visible_listing(c: Connection, sid: str, fund: dict | None, catalog_day: str | None,
                    today: str) -> str | None:
    """单只查询和观察池按相同的可知日合并目录与档案中的上市日期。"""
    rows = c.execute("""SELECT as_of,public_day,payload FROM etf_query_fact
        WHERE fund=? AND kind='profile' AND as_of<=? AND public_day<=?
        AND json_extract(payload,'$.listed') IS NOT NULL ORDER BY ordinal""", (sid, today, today))
    profiles = ((on, public, json.loads(payload)) for on, public, payload in rows)
    identity, _ = visible_profile(fund or {}, catalog_day, profiles, today)
    return identity.get("listed")


def daily_date(c: Connection, sid: str, first: str | None, today: str, *, listed=None, latest=False) -> str | None:
    """已有覆盖期只需一条有效日值。清空后从两端找边界，不逐条解码多年的行情。"""
    lower = max(first or "", listed or "")
    query = """SELECT kind,CASE WHEN kind='pcf' THEN json_extract(payload,'$.nav_date')
                                ELSE as_of END AS value_day,payload FROM etf_query_fact
        WHERE fund=? AND kind IN ('daily','manager_nav','exchange_nav','pcf','kline')
        AND as_of BETWEEN ? AND ? AND public_day<=?"""
    if first is None:
        query += " ORDER BY value_day DESC" if latest else " ORDER BY value_day"
    for kind, on, payload in c.execute(query, (sid, lower, today, today)):
        # 申赎清单可能在上市后发布，净值归属日仍在上市前。
        if not isinstance(on, str) or not lower <= on <= today:
            continue
        data = json.loads(payload)
        # 与 display_facts 和 daily_rows 一致。沪市只认日 K 收盘，零份额也是有效读数。
        shares = number(data.get("shares")) if kind == "daily" else None
        price_source = kind == "kline" or (kind == "daily" and sid.endswith(".SZ"))
        if ((shares is None or shares < 0) and number(data.get("nav"), positive=True) is None
                and (not price_source or number(data.get("close"), positive=True) is None)):
            continue
        try:
            if trading_dates(on, on):
                return on
        except FlowError as exc:
            if exc.code != "etf_calendar_uncovered":
                raise
    return None


def _equal_value(lhs, rhs):
    if isinstance(lhs, bool) or isinstance(rhs, bool) or lhs is None or rhs is None:
        return type(lhs) is type(rhs) and lhs == rhs
    try:
        return Decimal(str(lhs)) == Decimal(str(rhs))
    except (InvalidOperation, ValueError):
        return lhs == rhs


def _nav_currency_supplements(rows, preferred):
    """补回同一份额、同日同值的已披露币种。原件的更正和可知日仍然有效。"""
    from .performance import currency_code

    if not preferred:
        return
    evidence = {}
    for row in rows:
        kind, on, data = row["kind"], row["date"], row["data"]
        if on not in preferred or kind not in ("daily", "exchange_nav", "manager_nav"):
            continue
        if "nav" not in data and "nav_currency" not in data:
            continue
        # 交易所报表和管理人净值各有一条日序列；分页参数会随请求变化。
        key = (on, kind, row["source"] if kind == "daily" else kind)
        entry = evidence.setdefault(key, {})
        if "nav" in data:
            entry["nav"] = data["nav"]
        if "nav_currency" in data:
            entry["unit"] = currency_code(data["nav_currency"])
            entry["source"] = data.get("nav_currency_source") or row["source"]
        entry["public"] = row["public"]

    candidates, has_own_unit = {}, set()
    for (on, kind, _), proof in evidence.items():
        chosen = preferred[on]
        if not proof.get("unit") or not _equal_value(proof.get("nav"), chosen["data"]["nav"]):
            continue
        if kind == chosen["kind"]:
            has_own_unit.add(on)
        else:
            candidates.setdefault(on, []).append(proof)
    for on, matches in candidates.items():
        if on in has_own_unit:
            continue
        proof = max(matches, key=lambda r: r["public"])
        payload = ({"nav_currency": proof["unit"], "nav_currency_source": proof["source"]}
                   if all(r["unit"] == proof["unit"] for r in matches) else {"nav_currency_conflict": True})
        yield dict(kind="daily", date=on, public=max(preferred[on]["public"], proof["public"]),
                   source=proof["source"], data=payload)


def display_facts(facts, sid, cutoff=None):
    """按观察时点选取管理人净值；沪市成交只认该基金一条完整的日 K。"""
    visible = sorted((r for r in facts if cutoff is None or r["public"] <= cutoff), key=lambda r: r["public"])
    preferred = {}
    for row in visible:
        kind, on = row["kind"], row["date"]
        if kind not in ("exchange_nav", "manager_nav") or "nav" not in row["data"]:
            continue
        if kind == "manager_nav" or on not in preferred or preferred[on]["kind"] == "exchange_nav":
            preferred[on] = row
    prices = set(PRICE_FIELDS) | {"trade_currency"}
    for row in visible:
        kind = row["kind"]
        if kind == "pcf":
            nav_date = row["data"].get("nav_date")
            if nav_date and nav_date not in preferred:
                yield dict(row, kind="daily", date=nav_date, data={"nav":row["data"]["nav"]})
            continue
        if kind not in ("kline", "exchange_nav", "manager_nav", "daily"):
            yield row
            continue
        data = row["data"].copy()
        if sid.endswith(".SH") and kind != "kline":
            for key in prices:
                data.pop(key, None)
        if row["date"] in preferred and kind != preferred[row["date"]]["kind"]:
            for key in ("nav", "nav_currency", "nav_currency_source"):
                data.pop(key, None)
        if data:
            yield dict(row, kind="daily", data=data)
    yield from _nav_currency_supplements(visible, preferred)
