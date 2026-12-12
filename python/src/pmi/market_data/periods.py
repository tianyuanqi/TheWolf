"""自然日、周、月边界。交易日和发布完整性由调用者单独校验。"""
from calendar import monthrange
from datetime import date, timedelta


def period_bounds(day: str, frequency: str) -> tuple[date, date]:
    """返回含首尾两日的自然期间，不推断交易所是否开市。"""
    current = date.fromisoformat(day)
    if frequency == "daily":
        return current, current
    if frequency == "weekly":
        start = current - timedelta(days=current.weekday())
        return start, start + timedelta(days=6)
    if frequency != "monthly":
        raise ValueError("未知周期")
    return current.replace(day=1), current.replace(day=monthrange(current.year, current.month)[1])
