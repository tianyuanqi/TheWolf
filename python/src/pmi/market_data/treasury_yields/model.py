"""美债序列的观察日期、精确单位、停发和原件边界。"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import hashlib
import re
from urllib.parse import urlparse, parse_qs

from pmi.market_data.history_config import history_start
from pmi.market_data.storage.database import StorageError

SERIES = ('UST:PAR:10Y', 'UST:PAR:30Y')
METRIC = 'nominal_par_yield'
UNIT = 'percent_per_annum'
DOMAIN = 'treasury-yields'
POLICY = 'treasury-par-yields-v1'
START = '1990-01-02'
STOP_START, STOP_END = '2002-02-18', '2006-02-08'
CALENDAR = 'US-TREASURY-OBSERVATIONS'


class YieldError(StorageError):
    """可以直接展示的简短中文错误，不包含凭据或私有路径。"""


def day(value: str) -> str:
    """只接受明确的美国观察日期，不转换成亚洲自然日。"""
    try:
        if date.fromisoformat(value).isoformat() != value:
            raise ValueError()
    except (ValueError, TypeError) as error:
        raise YieldError('观察日期格式不正确') from error
    return value


def rate(value: str | None) -> str | None:
    """财政部与FRED以百分数发布；保留两位精度，缺失不填零。"""
    if value is None or value.strip() in ('', '.', 'N/A', 'NA', 'ND'):
        return None
    try:
        number = Decimal(value.strip())
        if not number.is_finite() or abs(number) > 100 or number != number.quantize(Decimal('0.01')):
            raise ValueError()
        return format(number, '.2f')
    except (InvalidOperation, ValueError) as error:
        raise YieldError('收益率格式或精度不正确；未写入数据') from error


def missing(series: str, observed: str, value: str | None) -> str | None:
    """只有30年期的已确认停发区间标记停发，拒收替代估计值。"""
    if series not in SERIES:
        raise YieldError('只允许10年和30年两条序列')
    if series == SERIES[1] and STOP_START <= observed <= STOP_END:
        if value is not None:
            raise YieldError('30年期停发区间出现数值，需核对原件，未写入数据')
        return 'series_discontinued'
    return 'source_missing' if value is None else None


@dataclass(frozen=True)
class SourceFile:
    """完整原始响应及实际取得时间；历史发布时间未知，不倒签。"""

    raw: bytes
    url: str
    started_at: str
    retrieved_at: str
    period: str
    format: str
    parse_after: str | None = None

    def __post_init__(self) -> None:
        if self.parse_after is not None:
            day(self.parse_after)
        parsed = urlparse(self.url)
        if (parsed.scheme != 'https' or parsed.hostname != 'home.treasury.gov'
                or parsed.username or parsed.password or parsed.port is not None
                or parsed.fragment or self.format not in ('xml', 'csv')):
            raise YieldError('财政部原件的来源或格式不正确')
        if self.format == 'xml':
            key = 'field_tdr_date_value_month' if len(self.period) == 6 else 'field_tdr_date_value'
            valid = (re.fullmatch(r'\d{4}(?:\d{2})?', self.period) is not None
                     and parsed.path == '/resource-center/data-chart-center/interest-rates/pages/xml'
                     and parse_qs(parsed.query, keep_blank_values=True) == {'data': ['daily_treasury_yield_curve'], key: [self.period]})
        else:
            valid = (self.period in ('1990-2023', '1990-1999', '2000-2009', '2010-2019', '2020-2023')
                     and parsed.path == '/resource-center/data-chart-center/interest-rates/daily-treasury-rate-archives/par-yield-curve-rates-' + self.period + '.csv'
                     and not parsed.query)
        if not valid:
            raise YieldError('原件不是已指定的财政部名义平价收益率系列或请求期间不一致')
        try:
            begin, end = (datetime.fromisoformat(value) for value in (self.started_at, self.retrieved_at))
            if begin.utcoffset() is None or end.utcoffset() is None or begin > end:
                raise ValueError()
        except (TypeError, ValueError) as error:
            raise YieldError('原件取得时间缺失或没有时区') from error
        if not self.raw or len(self.raw) > 32 * 1024 * 1024:
            raise YieldError('财政部原件为空或过大')

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.raw).hexdigest()

    def metadata(self) -> dict:
        result = {'source': 'US Treasury', 'object_id': self.sha256, 'url': self.url,
                'started_at': self.started_at, 'retrieved_at': self.retrieved_at,
                'published_at': None, 'period': self.period, 'format': self.format}
        if self.parse_after is not None:
            result['parse_after'] = self.parse_after
        return result


@dataclass(frozen=True)
class YieldRow:
    observed: str
    ten: str | None
    thirty: str | None
    locator: str

    def fields(self) -> tuple[tuple[str, str | None, str | None], ...]:
        return tuple((series, value, missing(series, self.observed, value))
                     for series, value in zip(SERIES, (self.ten, self.thirty)))


def earliest(until: str) -> str:
    """统一取数范围，仅影响新请求，不重写以往的审计依据。"""
    return history_start(date.fromisoformat(until), date.fromisoformat(START)).isoformat()


def months_since(last: dict[str, str], until: str) -> list[str]:
    """从较早的序列末条所在月取至本月，包含跨月时尚无数据的新月。"""
    day(until)
    if set(last) != set(SERIES):
        raise YieldError('两条美债序列尚未完成初始化，请先回补历史')
    for value in last.values():
        day(value)
    start = max(min(last.values()), earliest(until))
    if start > until:
        raise YieldError('截止日期早于已存数据')
    year, month = int(start[:4]), int(start[5:7])
    result = []
    while f'{year:04d}-{month:02d}' <= until[:7]:
        result.append(f'{year:04d}{month:02d}')
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return result
