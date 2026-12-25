"""外部字段只按各自约定的单位、日期和身份解释。"""

import json
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, localcontext

from pmi.store.database import BEIJING

from .calendar import is_session


class Invalid(ValueError):
    """只含可对用户显示的原因，不拼接响应原文、URL 或请求头。"""


class Incomplete(Invalid):
    """来源有数据，但本次返回尚不足以覆盖已知范围。"""


class ShortPage(Invalid):
    """总数、页码和页长可核实，但实收行数不足，可由任务执行者缩小日期范围。"""

    def __init__(self, total: int):
        super().__init__("深交所公告分页不完整")
        self.total = total


def check(ok, reason):
    if not ok:
        raise Invalid(reason)


def _object(pairs):
    result = dict(pairs)
    check(len(result) == len(pairs), "响应含重复字段")
    return result


def _invalid_constant(_):
    raise Invalid("数值不是有限十进制数")


def decode(raw: bytes):
    try:
        return json.loads(raw, parse_float=Decimal, parse_constant=_invalid_constant, object_pairs_hook=_object)
    except (UnicodeError, json.JSONDecodeError):
        raise Invalid("响应不是完整 JSON") from None


def records(rows):
    check(isinstance(rows, list) and all(isinstance(r, dict) for r in rows), "缺少数据行或行格式不符")
    return rows


def missing(value):
    return value is None or isinstance(value, str) and value.strip() in ("", "-", "--", "—", "null", "N/A")


def text(value, name):
    check(isinstance(value, str) and not missing(value), f"{name} 缺失或格式不符")
    return value.strip()


def number(value, name, *, optional=False, positive=False, signed=False, integer=False, scale=1) -> Decimal | None:
    """由原始十进制数按明示单位换算，空值和真实零分别保留。"""
    if missing(value):
        check(optional, f"{name} 缺失")
        return None
    if isinstance(value, str):
        value = value.strip()
        if "," in value:
            check(re.fullmatch(r"[+-]?\d{1,3}(?:,\d{3})+(?:\.\d+)?", value), f"{name} 千分位不符")
            value = value.replace(",", "")
    check(type(value) in (int, str, Decimal), f"{name} 格式不符")
    try:
        result = Decimal(value)
    except InvalidOperation:
        raise Invalid(f"{name} 不是十进制数") from None
    check(result.is_finite(), f"{name} 不是有限数")
    check(signed or result >= 0, f"{name} 不能为负")
    check(not positive or result > 0, f"{name} 应为正数")
    if scale != 1:
        with localcontext() as ctx:
            ctx.prec = len(result.as_tuple().digits) + len(str(scale))
            result *= scale
    check(not integer or result == result.to_integral_value(), f"{name} 应为整数")
    return result


def day(value, name="日期", *, trading=False, optional=False) -> date | None:
    if optional and missing(value):
        return None
    raw = str(value).strip()
    check(re.fullmatch(r"\d{8}|\d{4}-\d\d-\d\d(?:[ T]\d\d:\d\d:\d\d)?", raw), f"{name} 格式不符")
    try:
        result = datetime.fromisoformat(raw).date()
        if trading:
            check(is_session(result), f"{name} 为休市日")
    except Invalid:
        raise
    except ValueError:
        raise Invalid(f"{name} 无效或超出已确认日历") from None
    return result


def publication(value, at: datetime, *, since: date | None = None) -> date | datetime | None:
    """不以取得日填披露日。午夜日期占位继续按仅知日期处理。"""
    on = day(value, "披露日", optional=True)
    if on is None:
        return None
    check((not since or since <= on) and on <= at.date(), "披露日早于所属期或晚于取得日")
    stamp = datetime.fromisoformat(str(value).strip())
    if not (stamp.hour or stamp.minute or stamp.second):
        return on
    stamp = stamp.replace(tzinfo=BEIJING)
    check(stamp <= at, "披露时刻晚于取得时刻")
    return stamp


def symbol(sid: str) -> tuple[str, str]:
    check(re.fullmatch(r"[0-9]{6}\.(SH|SZ)", sid), "仅支持沪深六位代码和市场后缀，北股暂关")
    return sid[:6], sid[-2:]


def window(first: date, last: date):
    check(type(first) is date and type(last) is date and first <= last, "请求日期区间不符")
    return {"start": first.isoformat(), "end": last.isoformat()}


def prices(values) -> dict[str, Decimal]:
    """仅解析实际交易的四价，停牌由源适配器单独标记。"""
    fields = ("open", "high", "low", "close")
    prices = {k: number(v, k, positive=True) for k, v in zip(fields, values, strict=True)}
    o, h, low, c = prices.values()
    check(low <= min(o, c) <= max(o, c) <= h, "开高低收关系不符")
    return prices
