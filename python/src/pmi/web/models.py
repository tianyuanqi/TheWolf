"""HTTP 边界。沿用服务的 dataclass，Decimal 由 Pydantic 以十进制字符串输出。"""

from datetime import date as Date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from pmi.services import catalog, etf, events, finance, flows, overview, pools, stock
from pmi.services.console import Balance

Kind = Literal["stock", "etf"]
Period = Literal["day", "week", "month"]
RecordStatus = Literal[
    "active", "attention", "queued", "running", "cancelling", "succeeded", "no_change",
    "partial", "failed", "quota_paused", "not_published", "incomplete", "cancelled", "unconfirmed",
]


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


class DeleteJobsInput(Input):
    job_ids: list[Annotated[int, Field(ge=1, le=2**63 - 1)]] = Field(min_length=1)


class JobDetail(BaseModel):
    job_id: int
    kind: str
    target: str
    target_name: str | None = None
    scope: str
    status: str
    reason: str | None
    sent_requests: int
    cert_alias: str | None
    retry_of: int | None
    retryable: bool
    created_at: str
    updated_at: str


def parse_date(value):
    """严格输入只接受日历日期，不允许时间戳被隐式换算成日期。"""
    if isinstance(value, str):
        parsed = Date.fromisoformat(value)
        if parsed.isoformat() != value:
            raise ValueError("请使用 YYYY-MM-DD 日期")
        return parsed
    return value


class AnchorInput(Input):
    sid: str | None = None
    slot: overview.Slot | None = None
    date: Date | None = None
    sync: bool

    _date = field_validator("date", mode="before")(parse_date)


class StockAnchorInput(Input):
    slot: overview.Slot
    date: Date | None = None

    _date = field_validator("date", mode="before")(parse_date)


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
    peer_names: dict[str, str] = Field(default_factory=dict)


class StockDetail(BaseModel):
    cached: bool
    security: catalog.Security
    chart: overview.Chart
    valuations: list[stock.Valuation]
    metrics: stock.StockMetrics
    anchors: stock.StockAnchors
    turnover_bars: list[stock.TurnoverPoint]
    dividends: list[Dividend]
    dividend_summary: finance.DividendSummary
    trends: list[finance.Trend]
    supplements: Supplements


class Report(Dividend):
    metric: str


class Institution(BaseModel):
    period: Date
    scope: str
    values: dict[str, Decimal]
    change_shares: Decimal | None
    change_ratio_pct: Decimal | None
    pct_delta: Decimal | None
    period_label: str
    basis: str | None


class Member(BaseModel):
    rows: list[etf.Daily]
    totals: dict[int, etf.Total]
    institution: Institution | None


class EtfDetail(Member):
    performance: etf.Performance
    perf_ranges: dict[str, etf.PerformanceRange]
    summary: etf.EtfSummary
    profile: dict[str, Report]
    notices: list[Report]
    portfolio: dict[str, list[Report]]
    holders: dict[str, list[Report]]


class PoolSelection(Input):
    pool_id: int | None = None


class CatalogSelection(Input):
    kind: Kind | None = None


class NewPool(Input):
    name: str
    members: list[str] = Field(default_factory=list)


class PoolEdit(Input):
    name: str | None = None
    members: list[str] | None = None


class FlowMember(Member):
    sid: str
    code: str
    market: str
    name: str
    short_name: str
    tracking_index: str | None
    cached: bool
    latest_assets_yuan: Decimal | None
    rows: list[flows.FlowMemberDaily]


class FlowSummary(BaseModel):
    streak: int
    total_assets_yuan: Decimal | None
    pool_totals: dict[int, etf.Total]
    inst_summary: flows.InstitutionSummary


class Flows(BaseModel):
    pools: list[pools.FlowPool]
    active_pool_id: int
    as_of: Date | None
    updated_at: str | None
    summary: FlowSummary
    daily: list[flows.PoolDaily]
    members: list[FlowMember]
    ref_indices: dict[str, list[overview.DailyClose]]


class EventEdit(Input):
    event_date: Date | None = None
    tag: events.Tag | None = None
    title: str | None = None
    url: str | None = None
    note: str | None = None
    starred: bool | None = None

    _date = field_validator("event_date", mode="before")(parse_date)


class NewEvent(EventEdit):
    event_date: Date
    title: str
    tag: events.Tag = "政策/会议"
    starred: bool = False


class DeletedEvent(BaseModel):
    deleted: events.MarketEvent
