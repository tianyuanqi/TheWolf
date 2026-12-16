"""交易所日 K。价格、手数与金额从同一行提取，不使用当日盘中记录。"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from urllib.parse import urlencode

from . import SnapshotError
from .activity.model import ActivityError, source_number
from .index_catalog import IndexDefinition, OVERVIEW_IDS
from .index_history_calendar import FrozenWindow, TradingRange, missing_ranges
from .overview_policy import SZSE_RECENT_SESSIONS
from .history_config import HISTORY_LIMIT

EXCHANGE_HOSTS = {"sse": "yunhq.sse.com.cn", "szse": "www.szse.cn"}


@dataclass(frozen=True)
class Candle:
    day: str
    prices: tuple[str, str, str, str]
    volume: str
    amount: str
    locator: str


def exchange(index: IndexDefinition) -> str:
    """总览四指数用沪深交易所，其余登记指数沿用编制机构官方来源。"""
    if index.index_id not in OVERVIEW_IDS:
        return index.provider
    return index.index_id.split(':', 1)[0]


def price_plan(index: IndexDefinition, window: FrozenWindow, covered=()) -> list[tuple[TradingRange, tuple[str, ...]]]:
    """只查缺失的连续区间。官网滚动日 K 无日期参数，单轮内复用同一份响应。"""
    if not window.years:
        return [(span, index.sources) for span in missing_ranges(window, covered)]
    primary = exchange(index)
    if primary != "szse":
        return [(span, (primary,)) for span in missing_ranges(window, covered)]
    split = max(0, len(window.dates) - SZSE_RECENT_SESSIONS)
    saved = frozenset(covered)
    return [(span, (source,))
            for source, days in (("cnindex", window.dates[:split]), ("szse", window.dates[split:]))
            for span in missing_ranges(TradingRange(days), saved)]


def endpoint(index: IndexDefinition, window: TradingRange) -> str:
    """上海按日期请求，深圳官网只支持固定日线周期。"""
    if exchange(index) not in EXCHANGE_HOSTS:
        raise SnapshotError("wrong_index_identity")
    if exchange(index) == 'sse':
        return 'https://yunhq.sse.com.cn:32042/v1/sh1/dayk/' + index.code + '?' + urlencode({
            'begin': window.start.replace('-', ''), 'end': window.end.replace('-', ''), 'period': 'day',
            'select': 'date,open,high,low,close,volume,amount'})
    return 'https://www.szse.cn/api/market/ssjjhq/getHistoryData?' + urlencode({
        'cycleType': '32', 'marketId': '1', 'code': index.code})


def quantity(volume: str, amount: str) -> tuple[Decimal, Decimal]:
    """成交量为整手、金额为元。科学计数法只经十进制解析。"""
    try:
        lots = source_number(volume, integer=True)
        money = source_number(amount)
        if lots <= 0 or money <= 0 or money % Decimal('0.01'):
            raise SnapshotError('invalid_index_quantity')
        return lots, money
    except ActivityError as exc:
        raise SnapshotError('invalid_index_quantity') from exc


def candles(index: IndexDefinition, source: str, data: dict, window: TradingRange) -> list[Candle]:
    """精确绑定代码、日期和行号。滚动响应仅取请求范围，超出范围的值不进入核对。"""
    if exchange(index) != source:
        raise SnapshotError("wrong_source")
    result = []
    if source == 'sse':
        rows = data['kline']
        if data['code'] != index.code or type(data['code']) is not str:
            raise SnapshotError('wrong_index_identity')
        if (not isinstance(rows, list) or len(rows) > HISTORY_LIMIT
                or not all(isinstance(data[k], str) and data[k].isascii() and data[k].isdecimal()
                           and len(data[k]) <= 10 for k in ('total','begin','end'))
                or int(data['end']) - int(data['begin']) != len(rows) or int(data['end']) > int(data['total'])):
            raise SnapshotError('invalid_sse_response')
        for pos, row in enumerate(rows):
            if not isinstance(row, list) or len(row) != 7 or not all(isinstance(v, str) for v in row) or len(row[0]) != 8:
                raise SnapshotError('invalid_sse_response')
            day = date.fromisoformat(row[0]).isoformat()
            result.append(Candle(day, tuple(str(x) for x in row[1:5]), str(row[5]), str(row[6]), f'kline[{pos}]'))
    else:
        block = data['data']
        if (data['code'] != '0' or not isinstance(block, dict) or block['code'] != index.code
                or type(block['code']) is not str or block['name'] != index.name):
            raise SnapshotError('wrong_index_identity')
        rows, lower = block['picupdata'], block['picdowndata']
        if not isinstance(rows, list) or not isinstance(lower, list) or len(rows) != len(lower) or len(rows) > 1000:
            raise SnapshotError('invalid_szse_response')
        for pos, (row, vol) in enumerate(zip(rows, lower)):
            if not isinstance(row, list) or len(row) != 9 or type(row[0]) is not str or date.fromisoformat(row[0]).isoformat() != row[0]:
                raise SnapshotError('invalid_szse_response')
            if not window.start <= row[0] <= window.end:
                continue
            if (not isinstance(vol, list) or len(vol) < 2 or row[0] != vol[0]
                    or not all(isinstance(row[j], str) for j in (1, 2, 3, 4, 7, 8))
                    or quantity(row[7], row[8])[0] != quantity(vol[1], row[8])[0]):
                raise SnapshotError('invalid_szse_response')
            result.append(Candle(row[0], tuple(str(row[j]) for j in (1, 4, 3, 2)), str(row[7]), str(row[8]),
                                 f'data.picupdata[{pos}]'))
    return result
