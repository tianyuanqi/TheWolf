"""按交易日、字段和既有回执拆出待请求区间。"""
from collections import defaultdict
from datetime import date, timedelta

from ..index_history_calendar import TradingRange, missing_ranges
from .nav_coverage import reported_days


def _dates_in_fields(batch, fields):
    disclosed = defaultdict(set)
    for row in batch:
        for field in fields:
            if row["data"].get(field) is not None:
                disclosed[field].add(row["date"])
    return disclosed


def _missing_windows(first, last, sessions, required, known, prior):
    """只请求缺少字段的日期。月索引已完整读过时，未披露的非交易日也可复用。"""
    begin, end = date.fromisoformat(first), date.fromisoformat(last)
    days = sessions or tuple((begin + timedelta(days=i)).isoformat() for i in range((end - begin).days + 1))
    covered = {on for on in days if set(required) <= known.get(on, set())}
    if prior and prior[0] and not sessions:
        pending = {on for key, dates in prior[3].items() for on in dates
                   if key in required or key.startswith(("not_published:", "history_incomplete:"))}
        pending.update(reported_days(prior))
        for field in required:
            pending.update(prior[2].get(field, ()))
        if "no_disclosure" not in prior[3] and not any(k.startswith("request_failed:") for k in prior[3]):
            covered.update(on for on in days if on <= prior[0] and on not in pending)
    return missing_ranges(TradingRange(tuple(days)), covered)
