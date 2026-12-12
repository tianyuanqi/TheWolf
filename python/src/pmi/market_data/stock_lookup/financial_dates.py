"""财报和分红来源共用的日期解析、收盘可见性及数值入口。"""
from datetime import datetime
import re

from .sources import day, SHANGHAI, StockError, source_number as number

__all__ = ["iso_day", "disclosure_time", "before_close", "number"]


def iso_day(value) -> str:
    """统一来源中的日期写法。无法核实时留空。"""
    stamp = str(value or "").strip()
    if re.fullmatch(r"\d{4}[-/]\d{2}[-/]\d{2}(?:[ T]00:00:00(?:\.0+)?)?", stamp):
        stamp = stamp[:10].replace("/", "-")
    if len(stamp) == 8 and stamp.isdecimal():
        stamp = f"{stamp[:4]}-{stamp[4:6]}-{stamp[6:]}"
    try:
        return day(stamp).isoformat()
    except StockError:
        return ""


def disclosure_time(link: dict) -> datetime | None:
    """只用有时区且与披露日相符的时刻判断公告先后。"""
    stamp = link.get("published_time")
    if not stamp:
        return None
    try:
        when = datetime.fromisoformat(stamp)
        if when.tzinfo is None:
            return None
        when = when.astimezone(SHANGHAI)
    except (ValueError, TypeError):
        return None
    return when if when.date().isoformat() == link["published_at"] else None


def before_close(link: dict) -> bool:
    """仅接收有时区、日期相符且不晚于北京时间 15 时的披露时刻。"""
    when = disclosure_time(link)
    return when is not None and (when.hour, when.minute, when.second, when.microsecond) <= (15, 0, 0, 0)
