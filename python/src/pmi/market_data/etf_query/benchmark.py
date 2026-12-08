"""为产品文件明确指定的、交易所可核实的人民币价格指数补取收盘点位。"""

from __future__ import annotations

from datetime import date, timedelta
import re

from .history import trading_dates
from pmi.market_data.index_catalog import INDICES
from pmi.market_data.stock_lookup.sources import StockError
from pmi.market_data.stock_lookup.sse_prices import price_rows, price_url


def _normalized(name: str) -> str:
    return "".join(name.split()).removesuffix("收益率")


def _index(name: str | None):
    if not isinstance(name, str):
        return None
    plain = _normalized(name)
    for index in INDICES:
        if index.index_id.startswith("szse:"):
            continue
        if plain in {alias for alias in index.aliases if re.search("[一-龥]", alias)}:
            return index
    return None


def _assignments(facts: list[dict], sessions: tuple[str, ...]) -> dict:
    """按产品文件匹配已知的人民币价格指数。基金份额币种另用于判断收益是否可比。"""
    changes = sorted((f for f in facts if f["kind"] == "profile"), key=lambda f: (f["date"], f["public"]))
    result, profile, pos = {}, {}, 0
    for on in sessions:
        while pos < len(changes) and changes[pos]["date"] <= on:
            profile.update(changes[pos]["data"])
            pos += 1
        index = _index(profile.get("benchmark_name"))
        if index:
            result[on] = index
    return result


def history(get, fund: dict, job: dict, known_facts: list[dict], stop):
    """复用官方日 K 口径及逐日校验。仅在用户发起的下载内请求缺失窗口。"""
    from .official import Batch

    first, end, received = job["start"], job["end"], job["clicked"][:10]
    sessions = trading_dates(first, end)
    matches = _assignments(known_facts, sessions)
    if not matches:
        yield [], "缺可核实的基金业绩比较基准或适用日期。"
        return
    stored = {}
    for fact in sorted(known_facts, key=lambda row: row["public"]):
        if fact["kind"] == "daily":
            stored.setdefault(fact["date"], {}).update(fact["data"])
    needed = []
    for on, index in matches.items():
        old = stored.get(on, {})
        if (
            old.get("benchmark") is None
            or old.get("benchmark_id") != index.index_id
            or old.get("benchmark_currency") != "CNY"
        ):
            needed.append(on)
    cursor = 0
    while cursor < len(needed):
        if stop.is_set():
            raise InterruptedError
        start = date.fromisoformat(needed[cursor])
        index = matches[needed[cursor]]
        batch = []
        while cursor < len(needed) and matches[needed[cursor]] == index:
            on = needed[cursor]
            if date.fromisoformat(on) > start + timedelta(days=90):
                break
            batch.append(on)
            cursor += 1
        last = date.fromisoformat(batch[-1])
        url = price_url(index.code + ".SH", start, last)
        try:
            raw = get(url)
            parsed = price_rows(raw, index.code + ".SH", start, last)
            selected = {r["date"]: r["close"] for r in parsed if r["date"] in batch}
            if set(selected) != set(batch):
                raise ValueError("本批交易日未全部返回")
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
                for on in batch
            ]
            yield Batch(output, raw), ""
        except (StockError, ValueError, TypeError, KeyError, OSError):
            yield [], f"{index.name} {start} 至 {last} 比较基准缺少可核实的交易所点位。"
