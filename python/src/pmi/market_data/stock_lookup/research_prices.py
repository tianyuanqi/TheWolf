"""已验证不复权原件的周期 K 线与均线；窗口截取在计算之后。"""

from calendar import monthrange
from datetime import date, timedelta
from decimal import Decimal
from itertools import groupby

from ..index_history_calendar import CALENDAR_VERSION, period_calendar
from ..price_formulas import change_pct_v1, close_sma_v1


def edge_coverage(raw: dict, frequency: str, bars: list) -> None:
    """只为窗口边缘附覆盖提示，停牌与将来的交易日不当成已有成交。"""
    if not bars or frequency == "daily":
        return
    for edge, bar in (("first", bars[0]), ("last", bars[-1])):
        d = date.fromisoformat(bar["start"] if edge == "first" else bar["end"])
        if frequency == "weekly":
            start = d - timedelta(days=d.weekday())
            end = start + timedelta(days=6)
        else:
            start = d.replace(day=1)
            end = d.replace(day=monthrange(d.year, d.month)[1])
        # 只有已核验范围内的沪深交易日历才区分未完周期，其余只列实际覆盖。
        days = (
            period_calendar(start, end, CALENDAR_VERSION)
            if raw.get("stock_id", "").endswith((".SH", ".SZ"))
            else None
        )
        if days and edge == "last" and days[-1] > raw.get("as_of", bar["end"]):
            bar["coverage"] = "未完周期截至 " + bar["end"]
        elif edge == "first" and (not days or days[0] < bar["start"]):
            bar["coverage"] = "本地窗口自 " + bar["start"] + " 起"
        elif not days and edge == "last":
            bar["coverage"] = "截至 " + bar["end"]


def price_history(raw: dict, version: str | None, source: str, issue: str, *, missing=(), latest_only=False) -> dict:
    history = dict(daily=[], weekly=[], monthly=[], source=source, version=version, note=issue)
    if not raw:
        return history
    if raw.get("price_type") != "不复权":
        history["note"] = "已保存的价格口径为“" + raw["price_type"] + "”，缺少已核验的不复权行情"
        return history
    if raw.get("turnover_basis") == "sse_day_k":
        history["note"] = "。".join(filter(None, (issue, "量额按上交所日 K 口径，全日成交合计待核")))
    if raw.get("turnover_basis") == "szse_day_k" and raw["rows"]:
        first, last = raw["rows"][0]["date"], raw["rows"][-1]["date"]
        history["note"] = "。".join(filter(None, (issue, f"深交所日 K 覆盖 {first} 至 {last}，量额按日 K 口径")))
    if raw.get("turnover_basis") == "szse_history_all_trades":
        history["note"] = "。".join(filter(None, (issue, "成交量、成交额为深交所股票报表的所有交易方式合计")))
    rows = [r for r in raw["rows"] if Decimal(r["volume"]) > 0]
    if latest_only:
        # 遇到缺日仍会按下方相同逻辑清除前收。列表不需要周/月线及长周期均线。
        rows = rows[-2:]
    for frequency in (("daily",) if latest_only else ("daily", "weekly", "monthly")):
        closes = []

        def bucket(stamp):
            if frequency == "weekly":
                return date.fromisoformat(stamp).isocalendar()[:2]
            return stamp[:7] if frequency == "monthly" else stamp

        gaps = (bucket(on) for on in missing)
        next_gap = next(gaps, None)
        for period, group in groupby(rows, lambda row: bucket(row["date"])):
            incomplete = False
            while next_gap is not None and next_gap <= period:
                closes.clear()
                incomplete = next_gap == period
                next_gap = next(gaps, None)
            if incomplete:
                continue
            items = list(group)
            first, last = items[0], items[-1]
            close = last["close"]
            change = str(Decimal(close) - Decimal(closes[-1])) if closes else None
            pct = change_pct_v1(close, closes[-1]) if closes else None
            closes.append(close)
            history[frequency].append(
                dict(
                    start=first["date"],
                    end=last["date"],
                    open=first["open"],
                    close=close,
                    high=max((r["high"] for r in items), key=Decimal),
                    low=min((r["low"] for r in items), key=Decimal),
                    volume=str(sum(Decimal(r["volume"]) for r in items)),
                    amount=str(sum(Decimal(r["amount"]) for r in items)),
                    coverage="",
                    change=change,
                    change_pct=pct,
                    ma5=close_sma_v1(closes[-5:]) if len(closes) >= 5 else None,
                    ma20=close_sma_v1(closes[-20:]) if len(closes) >= 20 else None,
                )
            )
        edge_coverage(raw, frequency, history[frequency])
    return history
