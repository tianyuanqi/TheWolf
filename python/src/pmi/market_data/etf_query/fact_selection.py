"""按披露时点投影净值、币种与行情，不依赖采集服务。"""
from decimal import Decimal, InvalidOperation

from .history import PRICE_FIELDS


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
