"""为产品文件明确指定的、交易所可核实的人民币价格指数补取收盘点位。"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from itertools import groupby
import re
import unicodedata

from .history import trading_dates
from pmi.market_data.index_catalog import ETF_DAY_K, ETF_MANUAL_DAY_K, benchmark_identity
from pmi.market_data.stock_lookup.sources import StockError
from pmi.market_data.stock_lookup.sse_prices import price_rows, price_url


def _index(description, tracking=None):
    if not isinstance(description, str):
        return None
    text = "".join(unicodedata.normalize("NFKC", description).split()).strip("。.;；")
    text = re.sub(r"^(?:本基金(?:的)?)?业绩比较基准(?:为|是|:)", "", text)
    text = re.sub(r"^标的指数(?:收益率)?[。;；](?:本基金(?:的)?)?标的指数(?:为|是|:)", "", text)
    if text in ("标的指数", "标的指数收益率"):
        text = tracking if isinstance(tracking, str) else ""
    text = re.sub(r"(?:同期)?收益率$", "", text).strip("“”「」《》\"")
    text = re.sub(r"(?:同期)?收益率$", "", text)
    match = re.fullmatch(r"(.+?)\((?:指数代码[:：]?)?([0-9A-Za-z.]+)\)", text)
    if match:
        index = benchmark_identity(match[1])
        return index if index == benchmark_identity(match[2]) else None
    return benchmark_identity(text)


def assignments(facts, sessions, cutoff):
    """只将明确披露的基准分配到适用区间。仅在同一产品文件内解引用“标的指数”。"""
    documents = {}
    for row in facts:
        if row["kind"] == "profile" and row["public"] <= cutoff:
            key = (row["date"], row["public"], row["source"].partition("#")[0])
            documents.setdefault(key, {}).update(row["data"])
    disclosures = {}
    for key, data in documents.items():
        name = data.get("benchmark_name")
        if isinstance(name, str) and name.strip():
            identity = _index(name, data.get("tracking_index"))
            disclosures.setdefault(key[:2], {})[identity.index_id if identity else name] = (name, identity)
    changes = []
    for (effective, _), choices in sorted(disclosures.items()):
        value = next(iter(choices.values())) if len(choices) == 1 else ("、".join(name for name, _ in choices.values()), None)
        changes.append((effective, value))
    result, pos, current = {}, 0, None
    for on in sessions:
        while pos < len(changes) and changes[pos][0] <= on:
            current = changes[pos][1]
            pos += 1
        if current:
            result[on] = current
    return result


def history(get, fund: dict, job: dict, known_facts: list[dict], stop):
    """复用官方日 K 口径及逐日校验。仅在用户发起的下载内请求缺失窗口。"""
    from .official import Batch

    first, end, received = job["start"], job["end"], job["clicked"][:10]
    sessions = trading_dates(first, end)
    disclosed = assignments(known_facts, sessions, received)
    stored = {}
    for fact in sorted(known_facts, key=lambda row: row["public"]):
        if fact["kind"] == "daily":
            stored.setdefault(fact["date"], {}).update(fact["data"])
    matches = {}
    routes = ETF_MANUAL_DAY_K if job.get("manual_benchmark") else ETF_DAY_K
    for entry, dates in groupby(sessions, key=disclosed.get):
        span = list(dates)
        name, identity = entry or ("", None)
        if identity and identity.index_id in routes:
            matches.update(dict.fromkeys(span, routes[identity.index_id]))
            continue
        if identity and identity.index_id in ETF_MANUAL_DAY_K:
            span = [on for on in span if stored.get(on, {}).get("benchmark_id") != identity.index_id
                    or stored[on].get("benchmark") is None or stored[on].get("benchmark_currency") != "CNY"]
            if not span:
                continue
            reason = f"{identity.name}的点位可由手动更新补取"
            yield Batch([], None).problem("benchmark", identity.name, span[0], span[-1], reason,
                code="source_not_connected", stage="mapping")
            continue
        reason = ("缺基金比较基准的适用文件" if not name else
                  f"{identity.name}已识别，正式历史点位来源未接入" if identity else
                  f"产品文件披露“{name}”，该基准口径未接入")
        yield Batch([], None).problem("benchmark", "基金产品文件", span[0], span[-1], reason,
            code="source_not_connected" if name else "missing_input", stage="mapping" if name else "calculation")
    needed = []
    for on, index in matches.items():
        old = stored.get(on, {})
        if (
            old.get("benchmark") is None
            or old.get("benchmark_id") != index.index_id
            or old.get("benchmark_currency") != "CNY"
        ):
            needed.append(on)
    needed.reverse()
    cursor = 0
    failures = 0
    positions = {on: i for i, on in enumerate(sessions)}
    while cursor < len(needed):
        if stop.is_set():
            raise InterruptedError
        last = date.fromisoformat(needed[cursor])
        index = matches[needed[cursor]]
        batch = []
        while cursor < len(needed) and matches[needed[cursor]] == index:
            on = needed[cursor]
            if date.fromisoformat(on) < last - timedelta(days=90) or batch and positions[on] != positions[batch[-1]] - 1:
                break
            batch.append(on)
            cursor += 1
        batch.reverse()
        start = date.fromisoformat(batch[0])
        url = price_url(index.code + ".SH", start, last)
        try:
            raw = get(url)
            parsed = price_rows(raw, index.code + ".SH", start, last)
            selected = {r["date"]: r["close"] for r in parsed if r["date"] in batch and Decimal(r["close"]) > 0}
            output = [
                dict(
                    kind="daily",
                    date=on,
                    public=received,
                    first_seen=True,
                    source=url,
                    data={
                        "benchmark": selected[on],
                        "benchmark_id": index.index_id,
                        "benchmark_currency": "CNY",
                    },
                )
                for on in batch if on in selected
            ]
            yield Batch(output, raw), ""
            failures = 0
            missing = sorted(set(batch) - selected.keys())
            if missing:
                yield Batch([], None).problem("benchmark", index.name, missing[0], missing[-1],
                    "比较基准部分日期未返回", code="not_published", stage="coverage")
        except InterruptedError:
            raise
        except (StockError, ValueError, TypeError, KeyError, OSError) as error:
            yield Batch([], None).problem("benchmark", index.name, str(start), str(last),
                f"{index.name} {start} 至 {last} 比较基准缺少可核实的交易所点位。", error=error)
            failures += 1
            if failures >= 3 or getattr(error, "upstream_status", None) in (401, 403, 429):
                if cursor < len(needed):
                    yield Batch([], None).problem("benchmark", "上交所日 K", needed[-1], needed[cursor],
                        "基准来源暂缓，余下缺日留待续传", error=error)
                break
