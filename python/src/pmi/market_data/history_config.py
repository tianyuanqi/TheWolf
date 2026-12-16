"""各页面共用的历史取数年限。改好后重启后端即可生效。"""
from calendar import monthrange
from datetime import date

# 所有历史下载仅改这一行。可选 3、5 或 10 年，不影响已保存原件的重放。
HISTORY_YEARS = 3

ALLOWED_YEARS = (3, 5, 10)
HISTORY_LIMIT = 366 * max(ALLOWED_YEARS)


def history_years() -> int:
    """拒绝错误的配置，避免意外发起超范围的批量下载。"""
    if type(HISTORY_YEARS) is not int or HISTORY_YEARS not in ALLOWED_YEARS:
        raise ValueError("invalid_history_years")
    return HISTORY_YEARS


def history_start(end: date, earliest: date | None = None, *, years: int | None = None) -> date:
    """按自然年退回。闰日对应二月末，成立日或市场开市日更晚时从该日起算。"""
    years = history_years() if years is None else years
    if type(years) is not int or years not in ALLOWED_YEARS:
        raise ValueError("invalid_history_years")
    year = end.year - years
    start = end.replace(year=year, day=min(end.day, monthrange(year, end.month)[1]))
    return max(start, earliest) if earliest else start
