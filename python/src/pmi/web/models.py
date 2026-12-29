"""HTTP 边界。沿用服务的 dataclass，Decimal 由 Pydantic 以十进制字符串输出。"""

from datetime import date as Date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from pmi.services import etf, finance, overview, stock
from pmi.services.console import Balance

Kind = Literal["stock", "etf"]
Period = Literal["day", "week", "month"]


class Health(BaseModel):
    instance_id: str
    db_id: str
    schema_version: int
    writable: bool


class RequestError(BaseModel):
    detail: str


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Settings(Input):
    years: Literal[3, 5, 10]


class Favorite(Input):
    enabled: bool


class Calibration(Input):
    alias: str
    used: int = Field(ge=0, le=2**63 - 1)


class Options(Input):
    daily: bool = False
    finance: bool = False
    business: bool = False
    peers: bool = False


class Selection(Input):
    sid: str | None = None
    finance: bool = False
    history: bool = False


class Estimate(BaseModel):
    count: int
    targets: tuple[str, ...]
    estimated_requests: int
    balances: tuple[Balance, ...]
    first: Date | None
    last: Date | None


class Confirm(Selection):
    targets: list[str]
    first: str | None
    last: str | None


class JobDetail(BaseModel):
    job_id: int
    kind: str
    target: str
    scope: str
    status: str
    reason: str | None
    sent_requests: int
    cert_alias: str | None
    retry_of: int | None
    retryable: bool
    created_at: str
    updated_at: str


class AnchorInput(Input):
    sid: str | None = None
    slot: overview.Slot | None = None
    date: Date | None = None
    sync: bool

    @field_validator("date", mode="before")
    @classmethod
    def parse_date(cls, value):
        # 严格输入只接受日历日期，不允许时间戳被隐式换算成日期。
        if isinstance(value, str):
            parsed = Date.fromisoformat(value)
            if parsed.isoformat() != value:
                raise ValueError("请使用 YYYY-MM-DD 日期")
            return parsed
        return value


class Market(BaseModel):
    as_of: Date | None = Field(description="四指数中最新有效收盘日")
    updated_at: str | None
    indices: dict[str, overview.IndexChart]
    turnover: list[overview.Turnover]
    turnover_bars: list[overview.TurnoverBar]
    turnover_percentile: overview.TurnoverPercentile
    anchors: overview.Anchors
    national_team: overview.NationalTeam


class Fact(BaseModel):
    as_of_date: Date
    published_at: str | None
    fetched_at: str
    version: int
    original_id: int
    source: str
    kind: str
    item: str
    value: str | None
    unit: str | None


class Dividend(Fact):
    text_value: str | None
    disclosure_url: str | None


class Supplement(Fact):
    metric: str
    report_date: Date | None
    batch_id: str | None


class Supplements(BaseModel):
    business: dict[str, dict[str, list[Supplement]]]
    industry: str | None
    members: list[str]
    as_of: Date | None
    peers: dict[str, list[Supplement]]


class StockDetail(BaseModel):
    cached: bool
    chart: overview.Chart
    valuations: list[stock.Valuation]
    dividends: list[Dividend]
    trends: list[finance.Trend]
    supplements: Supplements


class Report(Dividend):
    metric: str


class Institution(BaseModel):
    period: Date
    scope: str
    values: dict[str, Decimal]
    change_shares: Decimal | None
    basis: str | None


class Member(BaseModel):
    rows: list[etf.Daily]
    totals: dict[int, etf.Total]
    institution: Institution | None


class EtfDetail(Member):
    performance: etf.Performance
    profile: dict[str, Report]
    notices: list[Report]
    portfolio: dict[str, list[Report]]
    holders: dict[str, list[Report]]


class Flows(BaseModel):
    members: dict[str, Member]
    amount_yuan: Decimal | None
    valid_members: int
