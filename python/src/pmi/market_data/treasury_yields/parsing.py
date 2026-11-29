"""只解析财政部原表的10年／30年列，完整字节由原件池保留。"""
from __future__ import annotations

import csv
from datetime import datetime, date
import io
import json
import re
from xml.etree import ElementTree as ET

from .model import SourceFile, YieldRow, YieldError, day, rate


def _text(raw: bytes) -> str:
    try:
        return raw.decode('utf-8-sig')
    except UnicodeError as error:
        raise YieldError('下载内容不是有效文本，未写入数据') from error


def _xml(raw: bytes, after: str | None = None) -> tuple[list[YieldRow], list[str]]:
    if b'<!DOCTYPE' in raw.upper() or b'<!ENTITY' in raw.upper():
        raise YieldError('下载内容含不支持的XML声明')
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as error:
        raise YieldError('财政部下载文件不完整或不是有效XML') from error
    if root.tag != '{http://www.w3.org/2005/Atom}feed':
        raise YieldError('财政部返回的不是收益率表，可能是错误页面')
    rows, dates = [], []
    for entry in root.findall('{http://www.w3.org/2005/Atom}entry'):
        props = [item for item in entry.iter() if item.tag.endswith('}properties')]
        if len(props) != 1:
            raise YieldError('财政部XML行结构不完整')
        values = {item.tag.rsplit('}', 1)[-1]: item.text for item in props[0]}
        if not {'NEW_DATE', 'BC_10YEAR', 'BC_30YEAR'} <= values.keys():
            raise YieldError('财政部原表缺少日期、10年或30年列')
        raw_day = values['NEW_DATE'] or ''
        if not re.fullmatch(r'\d{4}-\d{2}-\d{2}T00:00:00', raw_day):
            raise YieldError('财政部观察日期结构发生变化')
        observed = day(raw_day[:10])
        dates.append(observed)
        if after is not None and observed <= after:
            continue
        rows.append(YieldRow(observed, rate(values['BC_10YEAR']), rate(values['BC_30YEAR']), 'NEW_DATE=' + observed))
    return rows, dates


def _csv(raw: bytes, after: str | None = None) -> tuple[list[YieldRow], list[str]]:
    reader = csv.DictReader(io.StringIO(_text(raw)))
    columns = {name.strip().lower(): name for name in reader.fieldnames or []}
    if not {'date', '10 yr', '30 yr'} <= columns.keys():
        raise YieldError('财政部CSV缺少Date、10 Yr或30 Yr列')
    rows, dates = [], []
    for value in reader:
        if None in value or any(value.get(columns[key]) is None for key in ('date', '10 yr', '30 yr')):
            raise YieldError('财政部CSV行不完整')
        try:
            observed = datetime.strptime(value[columns['date']], '%m/%d/%Y').date().isoformat()
        except ValueError as error:
            raise YieldError('财政部CSV观察日期格式发生变化') from error
        dates.append(observed)
        if after is None or observed > after:
            rows.append(YieldRow(observed, rate(value[columns['10 yr']]), rate(value[columns['30 yr']]), 'Date=' + observed))
    return rows, dates


def inspect_treasury(source: SourceFile) -> tuple[list[YieldRow], list[str]]:
    """整份检查日期和期间，只解析新增数值；同时区分空响应与仅含旧日期。"""
    rows, dates = _xml(source.raw, source.parse_after) if source.format == 'xml' else _csv(source.raw, source.parse_after)
    found = set()
    period = source.period
    if not re.fullmatch(r'\d{4}(?:\d{2}|-\d{4})?', period):
        raise YieldError('原件期间不正确')
    for observed in dates:
        if (observed in found or date.fromisoformat(observed).weekday() > 4):
            raise YieldError('原表含重复观察日或周末记录，需核对来源')
        if ((len(period) == 6 and observed[:7].replace('-', '') != period)
                or (len(period) == 4 and observed[:4] != period)
                or (len(period) == 9 and not period[:4] <= observed[:4] <= period[-4:])):
            raise YieldError('原表日期超出请求期间，未写入数据')
        found.add(observed)
    for row in rows:
        row.fields()
    # SIFMA历史休市表（2010年）确认10月11日全天休市。
    # 财政部合档仍留一条全空占位；保留原字节，但休市不生成事实。
    # 不把其他全空日默认为休市，其他缺值继续进入待核清单。
    closed_placeholder = '2010-10-11'
    if any(row.observed == closed_placeholder and (row.ten is not None or row.thirty is not None) for row in rows):
        raise YieldError('已确认休市日出现收益率，需人工核对')
    for row in rows:
        if row.observed != closed_placeholder and row.ten is None and row.thirty is None:
            raise YieldError(row.observed + '两期限均缺值，须核实休市或来源缺数；本批未写入数据')
    return sorted((row for row in rows if row.observed != closed_placeholder), key=lambda row: row.observed), dates


def treasury(source: SourceFile) -> list[YieldRow]:
    """返回通过来源结构和期间检查的收益率行，兼容历史导入调用者。"""
    return inspect_treasury(source)[0]


def fred(raw: bytes, series: str, start: str, end: str) -> dict[str, str | None]:
    """FRED仅供对账；限定授权观察区间，不返回其他系列。"""
    if series not in ('DGS10', 'DGS30'):
        raise YieldError('FRED核对只允许DGS10和DGS30')
    day(start); day(end)
    reader = csv.DictReader(io.StringIO(_text(raw)))
    names = reader.fieldnames or []
    date_column = 'observation_date' if 'observation_date' in names else 'DATE'
    if date_column not in names or series not in names:
        raise YieldError('FRED下载文件缺少日期或指定序列')
    result = {}
    for row in reader:
        observed = day(row[date_column])
        if not start <= observed <= end:
            raise YieldError('FRED下载日期超出授权范围')
        if observed in result:
            raise YieldError('FRED下载包含重复日期')
        result[observed] = rate(row[series])
    return result


def fred_api(raw: bytes, series: str, start: str, end: str) -> dict[str, str | None]:
    """核验FRED官方JSON的范围、分页完整性和日频原值。"""
    if series not in ('DGS10', 'DGS30'):
        raise YieldError('FRED核对只允许两条已指定序列')
    day(start); day(end)
    try:
        payload = json.loads(raw)
        entries = payload['observations']
        if (payload.get('offset') != 0 or payload['count'] != len(entries)
                or payload.get('units') != 'lin' or payload.get('observation_start') != start
                or payload.get('observation_end') != end):
            raise YieldError('FRED返回范围、单位或分页不完整，不能完成对账')
        result = {}
        for item in entries:
            observed = day(item['date'])
            if not start <= observed <= end or observed in result:
                raise YieldError('FRED返回越界或重复观察日')
            result[observed] = rate(item['value'])
        return result
    except (ValueError, KeyError, TypeError) as error:
        if isinstance(error, YieldError):
            raise
        raise YieldError('FRED接口没有返回完整的收益率数据') from None
