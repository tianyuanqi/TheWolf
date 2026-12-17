# 自动生成：只修改 contracts/openapi.yaml，禁止手工修补。

from __future__ import annotations

from typing import Dict, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    RootModel,
    StrictBool,
    StrictFloat,
    StrictInt,
    StrictStr,
)


class DataConsoleKind(
    RootModel[Literal['price', 'shares', 'finance', 'nav', 'holdings']]
):
    root: Literal['price', 'shares', 'finance', 'nav', 'holdings']


class SavedAt(RootModel[StrictStr]):
    root: StrictStr = Field(..., pattern='^\\d{4}-\\d{2}-\\d{2}T')


class DataConsoleCertificate(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    alias: StrictStr
    account: StrictStr
    limit: StrictInt
    used: StrictInt
    remaining: StrictInt
    current: StrictBool


class Certificate(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    alias: StrictStr
    account: StrictStr


class DiskAt(RootModel[StrictStr]):
    root: StrictStr = Field(..., pattern='^\\d{4}-\\d{2}-\\d{2}T')


class Certificate1(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    alias: StrictStr
    account: StrictStr
    limit: StrictInt
    used: StrictInt
    remaining: StrictInt


class Health(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    status: Literal['ok']
    service: Literal['thewolf-local-service']
    storage: Literal['sqlite']


class ObjectId(RootModel[StrictStr]):
    model_config = ConfigDict(
        regex_engine="python-re",
    )
    root: StrictStr = Field(
        ...,
        description='内容或观察SHA-256；不是job ID或Git提交。',
        pattern='^[0-9a-f]{64}$(?![\\s\\S])',
    )


class Day(RootModel[StrictStr]):
    model_config = ConfigDict(
        regex_engine="python-re",
    )
    root: StrictStr = Field(..., pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}$(?![\\s\\S])')


class Point(RootModel[StrictStr]):
    model_config = ConfigDict(
        regex_engine="python-re",
    )
    root: StrictStr = Field(
        ...,
        description='原十进制点位字符串；单位与精度引用既有指数数据约定，不作浮点转换。',
        pattern='^[0-9]+\\.[0-9]{2}$(?![\\s\\S])',
    )


class Percent(RootModel[StrictStr]):
    model_config = ConfigDict(
        regex_engine="python-re",
    )
    root: StrictStr = Field(..., pattern='^-?[0-9]+\\.[0-9]{2}$(?![\\s\\S])')


class EvidenceRef(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    object_id: ObjectId
    locator: StrictStr


class Bar(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    trade_date: Day
    open: Point
    high: Point
    low: Point
    close: Point
    evidence_refs: list[EvidenceRef] = Field(..., max_length=2, min_length=2)


class RawValues(BaseModel):
    model_config = ConfigDict(
        extra='allow',
    )
    __annotations__ = {
        '__pydantic_extra__': Dict[str, StrictStr],
    }
    open: StrictStr
    high: StrictStr
    low: StrictStr
    close: StrictStr


class SourceRow(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    trade_date: Day
    open: Point
    high: Point
    low: Point
    close: Point
    locator: StrictStr
    raw_values: RawValues


class Source(RootModel[Literal['eastmoney', 'tencent', 'csindex']]):
    root: Literal['eastmoney', 'tencent', 'csindex']


class Evidence(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    source: Source
    object_id: ObjectId
    url: StrictStr
    rows: list[SourceRow] = Field(..., max_length=260, min_length=260)


class Sources(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    csindex: StrictStr
    tencent: StrictStr


class TencentSourceContract(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    date_selection: Literal[
        'exclude earlier rows; reject later, duplicate or unordered dates; retain original array index'
    ]
    identity_basis: Literal['PLAN-P01 official factsheet; H00300/N00300 excluded']
    normalization: Literal['decimal-two-places-v1']
    publication_time: Literal['unknown']
    request_qfq_semantics: Literal['SDK compatibility parameter; price index day only']
    sources: Sources
    tencent_branch: Literal['day']
    unused_fields: list[StrictStr]
    version: Literal['csi300-tencent-exact-ohlc-v2']


class SourceContract(RootModel[TencentSourceContract]):
    root: TencentSourceContract


class InputRef(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    close: Point
    trade_date: Day
    evidence_refs: list[EvidenceRef] = Field(..., max_length=2, min_length=2)


class Summary(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    close: Point
    trade_date: Day
    daily_change_pct: Percent | None
    reason: Literal['first_row_without_previous_close'] | None
    formula_version: Literal['adjacent-expected-close-pct-half-up-v1']
    input_refs: list[InputRef] = Field(..., max_length=2, min_length=1)


class RetrievalSource(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    source: Source
    object_id: ObjectId
    url: StrictStr
    started_at: StrictStr
    completed_at: StrictStr
    published_at: None


class Retrieval(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    observed_at: StrictStr
    snapshot_id: ObjectId
    sources: list[RetrievalSource] = Field(..., max_length=2, min_length=2)


class Source1(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    sha256: StrictStr
    url: StrictStr


class CompletionBasis(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    coverage: list[StrictStr]
    limits: StrictStr
    rule: StrictStr
    sources: list[Source1]
    version: StrictStr


class Instrument(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    code: Literal['000300']
    frequency: Literal['daily']
    id: Literal['csi:000300:price']
    name: Literal['沪深300']
    provider: Literal['中证']
    return_type: Literal['price']


class Window(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    start: Day
    end: Day
    expected_count: Literal[260]
    actual_count: Literal[260]


class IndexView(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    bars: list[Bar] = Field(..., max_length=260, min_length=260)
    calendar_dates: list[Day] = Field(..., max_length=260, min_length=260)
    completion_basis: CompletionBasis
    evidence: list[Evidence] = Field(..., max_length=2, min_length=2)
    instrument: Instrument
    pit_grade: Literal['latest_only']
    schema_version: Literal['csi300-price-snapshot-v1']
    source_contract: SourceContract
    summary: Summary
    timezone: Literal['Asia/Shanghai']
    unit: Literal['点']
    window: Window
    snapshot_id: ObjectId
    observation_id: ObjectId
    retrieval: Retrieval


class UpdateRequest(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )


class InternalError(RootModel[Literal['Internal Server Error']]):
    root: Literal['Internal Server Error']


class IndexEvidence(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    snapshot_id: ObjectId
    observation_id: ObjectId
    source: Source
    object_id: ObjectId
    url: StrictStr
    rows: list[SourceRow] = Field(..., max_length=260, min_length=260)
    retrieval: RetrievalSource
    verification: StrictStr
    unused_fields: list[StrictStr]
    text_preview: StrictStr
    preview_truncated: StrictBool


class PublicInstanceId(RootModel[StrictStr]):
    root: StrictStr = Field(
        ...,
        pattern='^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$',
    )


class PublicDigest(RootModel[StrictStr]):
    root: StrictStr = Field(..., pattern='^[0-9a-f]{64}$')


class RequestId(RootModel[StrictStr]):
    root: StrictStr = Field(
        ..., max_length=128, min_length=1, pattern='^[A-Za-z0-9._:-]+$'
    )


class Detail(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    code: Literal[
        'invalid_headers',
        'connection_context_required',
        'connection_context_invalid',
        'invalid_preflight',
    ]
    message: StrictStr


class BoundaryError400(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    detail: Detail


class Detail1(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    code: Literal[
        'bad_host',
        'bad_origin',
        'bad_fetch_metadata',
        'client_marker_required',
        'update_disabled',
        'index_update_disabled',
    ]
    message: StrictStr


class BoundaryError403(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    detail: Detail1


class Detail2(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    code: Literal['route_not_found']
    message: StrictStr


class BoundaryError404(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    detail: Detail2


class Detail3(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    code: Literal['method_not_allowed']
    message: StrictStr


class BoundaryError405(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    detail: Detail3


class Detail4(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    code: Literal['connection_context_mismatch', 'request_id_conflict']
    message: StrictStr


class BoundaryError409(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    detail: Detail4


class Detail5(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    code: Literal['unsupported_media_type']
    message: StrictStr


class BoundaryError415(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    detail: Detail5


class Detail6(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    code: Literal['invalid_request']
    message: StrictStr


class BoundaryError422(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    detail: Detail6


class Detail7(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    code: Literal['operation_capacity_exceeded']
    message: StrictStr


class BoundaryError503(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    detail: Detail7


class IndexSeriesId(
    RootModel[
        Literal[
            'csi:000300:price',
            'sse:000001:price',
            'csi:000852:price',
            'szse:399001:price',
            'szse:399006:price',
            'sse:000688:price',
        ]
    ]
):
    root: Literal[
        'csi:000300:price',
        'sse:000001:price',
        'csi:000852:price',
        'szse:399001:price',
        'szse:399006:price',
        'sse:000688:price',
    ]


class IndexSeriesSource(
    RootModel[Literal['csindex', 'cnindex', 'eastmoney', 'sse', 'szse']]
):
    root: Literal['csindex', 'cnindex', 'eastmoney', 'sse', 'szse']


class IndexSeriesSourcePolicy(
    RootModel[
        Literal[
            'index-csindex-eastmoney-exact-v1',
            'index-cnindex-eastmoney-rounding-aware-v1',
            'index-official-daily-v3',
        ]
    ]
):
    root: Literal[
        'index-csindex-eastmoney-exact-v1',
        'index-cnindex-eastmoney-rounding-aware-v1',
        'index-official-daily-v3',
    ]


class IndexSeriesPoint(RootModel[StrictStr]):
    model_config = ConfigDict(
        regex_engine="python-re",
    )
    root: StrictStr = Field(
        ...,
        description='官方原值以十进制字符串保留两位或四位；深圳四位值仅核验时HALF_UP到两位，不改写存储或计算输入。',
        pattern='^(?:0|[1-9][0-9]*)\\.[0-9]{2}(?:[0-9]{2})?$(?![\\s\\S])',
    )


class IndexSeriesRawPoint(RootModel[StrictStr]):
    model_config = ConfigDict(
        regex_engine="python-re",
    )
    root: StrictStr = Field(
        ..., max_length=40, pattern='^(?:0|[1-9][0-9]*)(?:\\.[0-9]+)?$(?![\\s\\S])'
    )


class IndexSeriesRawPriceFields(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    open: IndexSeriesRawPoint
    high: IndexSeriesRawPoint
    low: IndexSeriesRawPoint
    close: IndexSeriesRawPoint


class IndexSeriesComparisonFields(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    open: Point
    high: Point
    low: Point
    close: Point


class IndexSeriesField(RootModel[Literal['open', 'high', 'low', 'close']]):
    root: Literal['open', 'high', 'low', 'close']


class IndexSeriesNetworkPolicy(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    max_attempts: StrictInt
    max_bytes: StrictInt
    max_response_bytes: Literal[1048576]
    min_host_interval_seconds: Literal[5]
    deadline_seconds: Literal[45]


class Alias(RootModel[StrictStr]):
    root: StrictStr = Field(..., min_length=1)


class Capabilities(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    ohlc: Literal['available']
    amount: Literal['unavailable']
    valuation: Literal['unavailable']


class IndexSeriesCatalogEntry(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
        regex_engine="python-re",
    )
    index_id: IndexSeriesId
    code: StrictStr = Field(..., pattern='^[0-9]{6}$(?![\\s\\S])')
    name: StrictStr = Field(..., min_length=1)
    full_name: StrictStr | None
    provider: Literal['csindex', 'cnindex', 'sse', 'szse']
    return_type: Literal['price']
    frequency: Literal['daily']
    aliases: list[Alias]
    storage_decimals: Literal[2, 4]
    source_policy_version: IndexSeriesSourcePolicy
    capabilities: Capabilities
    limitations: list[StrictStr]
    writable: StrictBool


class Query(RootModel[StrictStr]):
    root: StrictStr = Field(..., max_length=160)


class IndexSeriesCatalog(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    catalog_version: Literal['index-catalog-v1']
    query: Query | None
    resolved_index_id: IndexSeriesId | None
    indices: list[IndexSeriesCatalogEntry] = Field(..., max_length=6)


class IndexSeriesInstrument(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
        regex_engine="python-re",
    )
    id: IndexSeriesId
    code: StrictStr = Field(..., pattern='^[0-9]{6}$(?![\\s\\S])')
    name: StrictStr = Field(..., min_length=1)
    full_name: StrictStr | None
    provider: Literal['csindex', 'cnindex', 'sse', 'szse']
    return_type: Literal['price']
    frequency: Literal['daily']


class IndexSeriesWindow(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    version: Literal[
        'three-natural-years-before-shanghai-day-v1',
        'three-natural-years-through-shanghai-close-v1',
        'overview-before-shanghai-day-v2',
        'overview-through-shanghai-close-v2',
    ]
    anchor_date: Day
    natural_start: Day
    start: Day
    end: Day
    expected_count: StrictInt
    actual_count: StrictInt


class IndexSeriesCalendarSource(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    year: Literal[2023, 2024, 2025, 2026]
    exchange: Literal['sse', 'szse']
    url: StrictStr
    evidence_kind: Literal['web_tool_text', 'http_original']
    evidence_sha256: ObjectId


class IndexSeriesCompletionBasis(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    rule: Literal[
        'exchange_weekdays_excluding_announced_full_day_closures_before_shanghai_today',
        'exchange_sessions_through_shanghai_close',
    ]
    timezone: Literal['Asia/Shanghai']
    exclude_anchor_day: StrictBool
    supported_years: list[
        Literal[2016, 2017, 2018, 2019, 2020, 2021, 2022, 2023, 2024, 2025, 2026]
    ] = Field(..., max_length=11, min_length=4)
    sources: list[IndexSeriesCalendarSource] = Field(..., max_length=8, min_length=8)
    limitations: list[StrictStr]


class IndexSeriesVerification(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    mode: Literal['exact', 'rounding_aware', 'official_only']
    primary_source: Literal['csindex', 'cnindex', 'sse', 'szse']
    verification_source: Literal['eastmoney'] | None
    comparison_decimals: Literal[2] | None
    comparison_rounding: Literal['ROUND_HALF_UP'] | None
    result: Literal['matched', 'locally_validated']
    limitations: list[StrictStr]


class IndexSeriesEvidenceRef(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    source: IndexSeriesSource
    object_id: ObjectId
    locator: StrictStr = Field(..., min_length=1)


class IndexSeriesBar(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    trade_date: Day
    open: IndexSeriesPoint
    high: IndexSeriesPoint
    low: IndexSeriesPoint
    close: IndexSeriesPoint
    evidence_refs: list[IndexSeriesEvidenceRef] = Field(..., max_length=2, min_length=1)


class IndexSeriesSourceRow(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    trade_date: Day
    open: IndexSeriesPoint
    high: IndexSeriesPoint
    low: IndexSeriesPoint
    close: IndexSeriesPoint
    locator: StrictStr = Field(..., min_length=1)
    raw_values: IndexSeriesRawPriceFields
    comparison_values: IndexSeriesComparisonFields


class IndexSeriesEvidence(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    source: IndexSeriesSource
    object_id: ObjectId
    url: StrictStr
    rows: list[IndexSeriesSourceRow] = Field(..., min_length=1)


class IndexSeriesSummaryInput(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    trade_date: Day
    close: IndexSeriesPoint
    evidence_refs: list[IndexSeriesEvidenceRef] = Field(..., max_length=2, min_length=1)


class IndexSeriesSummary(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    trade_date: Day
    close: IndexSeriesPoint
    daily_change_pct: Percent | None
    reason: Literal['first_row_without_previous_close'] | None
    formula_version: Literal['adjacent-expected-close-pct-half-up-v1']
    input_refs: list[IndexSeriesSummaryInput] = Field(..., max_length=2, min_length=1)


class IndexSeriesRetrievalSource(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    source: IndexSeriesSource
    object_id: ObjectId
    url: StrictStr
    started_at: StrictStr
    completed_at: StrictStr
    published_at: None


class IndexSeriesRetrieval(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    index_id: IndexSeriesId
    snapshot_id: ObjectId
    sources: list[IndexSeriesRetrievalSource] = Field(..., min_length=1)
    observed_at: StrictStr


class IndexSeriesSnapshot(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    schema_version: Literal['index-series-price-snapshot-v2']
    catalog_version: Literal['index-catalog-v1']
    instrument: IndexSeriesInstrument
    source_policy_version: IndexSeriesSourcePolicy
    calendar_version: Literal[
        'cn-indices-sse-szse-2023-2026-v1', 'cn-indices-sse-szse-2016-2026-v2'
    ]
    unit: Literal['点']
    timezone: Literal['Asia/Shanghai']
    pit_grade: Literal['latest_only']
    storage_decimals: Literal[2, 4]
    window: IndexSeriesWindow
    calendar_dates: list[Day] = Field(..., min_length=1)
    completion_basis: IndexSeriesCompletionBasis
    verification: IndexSeriesVerification
    bars: list[IndexSeriesBar] = Field(..., min_length=1)
    summary: IndexSeriesSummary
    evidence: list[IndexSeriesEvidence] = Field(..., min_length=1)
    snapshot_id: ObjectId
    observation_id: ObjectId
    retrieval: IndexSeriesRetrieval


class IndexSeriesView1(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    index_id: IndexSeriesId
    format: Literal['v2']
    snapshot: IndexSeriesSnapshot


class IndexSeriesView2(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    index_id: Literal['csi:000300:price']
    format: Literal['legacy_v1']
    snapshot: IndexView


class IndexSeriesView(RootModel[IndexSeriesView1 | IndexSeriesView2]):
    root: IndexSeriesView1 | IndexSeriesView2


class IndexSeriesEvidenceDetail(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    snapshot_id: ObjectId
    observation_id: ObjectId
    source: IndexSeriesSource
    object_id: ObjectId
    url: StrictStr
    rows: list[IndexSeriesSourceRow] = Field(..., min_length=1)
    retrieval: IndexSeriesRetrievalSource
    verification: IndexSeriesVerification
    text_preview: StrictStr
    preview_truncated: StrictBool


class IndexSeriesEvidenceView1(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    index_id: IndexSeriesId
    format: Literal['v2']
    evidence: IndexSeriesEvidenceDetail


class IndexSeriesEvidenceView2(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    index_id: Literal['csi:000300:price']
    format: Literal['legacy_v1']
    evidence: IndexEvidence


class IndexSeriesEvidenceView(
    RootModel[IndexSeriesEvidenceView1 | IndexSeriesEvidenceView2]
):
    root: IndexSeriesEvidenceView1 | IndexSeriesEvidenceView2


class Values(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    open: IndexSeriesPoint | None = None
    high: IndexSeriesPoint | None = None
    low: IndexSeriesPoint | None = None
    close: IndexSeriesPoint | None = None


class IndexSeriesRangeRow(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    trade_date: Day
    values: Values


class Coverage(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    start: Day
    end: Day


class IndexSeriesRange(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    index_id: IndexSeriesId
    format: Literal['v2', 'legacy_v1']
    snapshot_id: ObjectId
    start: Day
    end: Day
    fields: list[IndexSeriesField] = Field(..., max_length=4, min_length=1)
    unit: Literal['点']
    pit_grade: Literal['latest_only']
    storage_decimals: Literal[2, 4]
    coverage: Coverage
    rows: list[IndexSeriesRangeRow]


class IndexSeriesDifference(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    date: Day
    field: IndexSeriesField
    official_raw: IndexSeriesRawPoint
    comparison_value: Point
    eastmoney_raw: IndexSeriesRawPoint


class JobId(RootModel[StrictStr]):
    root: StrictStr = Field(..., min_length=1)


class IndexSeriesUpdateStatus(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    index_id: IndexSeriesId
    job_id: JobId | None
    trigger: Literal['manual', 'startup'] | None
    stage: Literal[
        'idle',
        'preparing',
        'fetching_csindex',
        'fetching_cnindex',
        'fetching_sse',
        'fetching_szse',
        'fetching_eastmoney',
        'validating',
        'publishing',
        'completed',
        'failed',
        'interrupted',
    ]
    result: (
        Literal[
            'business_changed',
            'evidence_changed',
            'unchanged',
            'source_not_ready',
            'failed',
            'interrupted',
        ]
        | None
    )
    started_at: StrictStr | None
    finished_at: StrictStr | None
    last_success_at: StrictStr | None
    message: StrictStr | None
    target_start: Day | None
    target_end: Day | None
    previous_snapshot_id: ObjectId | None
    snapshot_id: ObjectId | None
    observation_id: ObjectId | None
    added_dates: list[Day]
    revised_dates: list[Day]
    differences: list[IndexSeriesDifference]
    enabled: StrictBool


class Detail8(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    code: Literal[
        'index_series_empty',
        'index_series_snapshot_not_found',
        'index_series_unavailable',
        'index_series_invalid',
        'index_series_evidence_not_found',
        'index_range_invalid',
        'coverage_insufficient',
        'range_parameters_invalid',
        'range_coverage_insufficient',
        'storage_publication_not_found',
        'storage_observation_not_member',
        'storage_activity_binding_invalid',
        'storage_quarantined',
        'storage_integrity_check_due',
        'storage_maintenance_failed',
    ]
    message: StrictStr


class IndexSeriesError(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    detail: Detail8


class IndexSeriesRecordedRejection(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    status: Literal[409]
    body: IndexSeriesError


class IndexSeriesOperationKind(RootModel[Literal['index.series.update']]):
    root: Literal['index.series.update']


class IndexSeriesAcceptedOperation(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    instance_id: PublicInstanceId
    config_id: PublicDigest
    request_id: RequestId
    operation: IndexSeriesOperationKind
    state: Literal['accepted', 'running']
    job_id: StrictStr = Field(..., min_length=1)
    reused_job: StrictBool
    business_status: IndexSeriesUpdateStatus
    rejection: None
    index_id: IndexSeriesId


class IndexSeriesOperationResult(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    instance_id: PublicInstanceId
    config_id: PublicDigest
    request_id: RequestId
    operation: IndexSeriesOperationKind
    state: Literal[
        'accepted',
        'running',
        'completed',
        'failed',
        'interrupted',
        'rejected',
        'unknown',
    ]
    job_id: JobId | None
    reused_job: StrictBool | None
    business_status: IndexSeriesUpdateStatus | None
    rejection: IndexSeriesRecordedRejection | None
    index_id: IndexSeriesId


class IndexSeriesCalculationInput(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    index_id: IndexSeriesId
    snapshot_id: ObjectId
    start: Day | None
    end: Day


class IndexSeriesCalculationParameters(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    frequency: Literal['daily', 'weekly', 'monthly']
    period: Literal['1', '5', '10', '20', '30', '60', '120', '180', '250', '1y']


class Value(RootModel[StrictStr]):
    root: StrictStr = Field(
        ..., max_length=64, pattern='^-?[0-9]+\\.[0-9]{2}([0-9]{2})?$'
    )


class IndexSeriesCalculationScalar(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    value: Value | None
    reason: (
        Literal[
            'insufficient_samples', 'missing_previous_close', 'missing_year_baseline'
        ]
        | None
    )
    unit: Literal['%', '点']
    formula_version: Literal[
        'adjacent-expected-close-pct-half-up-v1',
        'period-close-pct-half-up-v1',
        'trading-window-close-pct-v1',
        'natural-year-close-pct-v1',
        'close-sma-half-up-4-v1',
    ]
    parameters: IndexSeriesCalculationParameters
    input_ref: IndexSeriesCalculationInput


class IndexSeriesCalculationBar(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    period_start: Day
    period_end: Day
    start: Day
    end: Day
    open: StrictStr = Field(
        ..., max_length=45, pattern='^[0-9]+\\.[0-9]{2}([0-9]{2})?$'
    )
    high: StrictStr = Field(
        ..., max_length=45, pattern='^[0-9]+\\.[0-9]{2}([0-9]{2})?$'
    )
    low: StrictStr = Field(..., max_length=45, pattern='^[0-9]+\\.[0-9]{2}([0-9]{2})?$')
    close: StrictStr = Field(
        ..., max_length=45, pattern='^[0-9]+\\.[0-9]{2}([0-9]{2})?$'
    )
    sample_count: StrictInt
    complete: StrictBool
    incomplete_reasons: list[
        Literal['window_start_truncated', 'period_in_progress', 'calendar_unknown']
    ] = Field(..., max_length=3)
    formula_version: Literal['raw-daily-price-v1', 'calendar-ohlc-v1']
    input_ref: IndexSeriesCalculationInput
    change_pct: IndexSeriesCalculationScalar
    ma: list[IndexSeriesCalculationScalar] = Field(..., max_length=8)


class IndexSeriesCalculationAvailability(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    period: Literal[5, 10, 20, 30, 60, 120, 180, 250]
    available: StrictBool
    sample_count: StrictInt
    required_count: Literal[5, 10, 20, 30, 60, 120, 180, 250]
    reason: Literal['insufficient_samples'] | None


class IndexSeriesCalculationSeries(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    frequency: Literal['daily', 'weekly', 'monthly']
    ma_availability: list[IndexSeriesCalculationAvailability] = Field(..., max_length=8)
    rows: list[IndexSeriesCalculationBar] = Field(..., max_length=3660)


class Performance(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    day_5: IndexSeriesCalculationScalar
    day_20: IndexSeriesCalculationScalar
    day_60: IndexSeriesCalculationScalar
    year_1: IndexSeriesCalculationScalar


class IndexSeriesCalculations(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    index_id: IndexSeriesId
    snapshot_id: ObjectId
    formula_version: Literal['index-price-calculations-v1']
    calendar_version: Literal[
        'cn-indices-sse-szse-2023-2026-v1', 'cn-indices-sse-szse-2016-2026-v2'
    ]
    anchor_date: Day
    pit_grade: Literal['latest_only']
    unit: Literal['点']
    daily: IndexSeriesCalculationSeries
    weekly: IndexSeriesCalculationSeries
    monthly: IndexSeriesCalculationSeries
    performance: Performance


class Detail9(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    code: Literal[
        'index_series_empty',
        'index_series_snapshot_not_found',
        'index_series_unavailable',
        'index_series_invalid',
        'index_series_evidence_not_found',
        'index_range_invalid',
        'coverage_insufficient',
        'calculation_parameters_invalid',
        'range_parameters_invalid',
        'range_coverage_insufficient',
        'storage_publication_not_found',
        'storage_observation_not_member',
        'storage_activity_binding_invalid',
        'storage_quarantined',
        'storage_integrity_check_due',
        'storage_maintenance_failed',
    ]
    message: StrictStr


class IndexSeriesCalculationError(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    detail: Detail9


class Source2(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    series: StrictStr
    source: StrictStr
    amount_unit: StrictStr
    amount_quantum: StrictStr
    volume_unit: StrictStr | None
    scope: StrictStr
    gaps: list[StrictStr]
    admitted: StrictBool
    version: StrictStr


class Network(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    max_attempts: StrictInt
    max_bytes: StrictInt
    max_response_bytes: StrictInt
    timeout_seconds: StrictInt
    deadline_seconds: StrictInt
    minimum_interval_seconds: StrictInt
    redirects: StrictBool
    retries: StrictInt
    max_operation_requests: StrictInt
    budget_cycle: StrictStr
    ledger_version: StrictStr
    ledger_scope: ObjectId | None


class Parser(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    version: StrictStr
    max_rows: StrictInt
    xlsx_members: StrictInt
    xlsx_expanded_bytes: StrictInt
    xlsx_cells: StrictInt


class MarketActivityPolicy(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    version: StrictStr
    binding_version: StrictStr
    window_years: Literal[3, 5, 10]
    sources: list[Source2]
    network: Network
    parser: Parser


class MarketActivityFact(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    value: StrictStr | None
    unit: Literal['股', '元']
    reason: StrictStr | None
    raw_value: StrictStr | None
    raw_unit: StrictStr
    source_quantum: StrictStr
    object_id: ObjectId | None
    locator: StrictStr | None


class MissingDate(RootModel[StrictStr]):
    root: StrictStr = Field(..., pattern='^\\d{4}-\\d{2}-\\d{2}$')


class MarketActivityCurrent(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    series_id: Literal[
        'sse:000001:price',
        'szse:399001:price',
        'szse:399006:price',
        'sse:000688:price',
        'cn-a-turnover',
        'cn-a-turnover-sse-szse',
    ]
    activity_id: ObjectId
    price_snapshot_id: ObjectId | None
    anchor_date: StrictStr = Field(..., pattern='^\\d{4}-\\d{2}-\\d{2}$')
    coverage_start: StrictStr = Field(..., pattern='^\\d{4}-\\d{2}-\\d{2}$')
    coverage_end: StrictStr = Field(..., pattern='^\\d{4}-\\d{2}-\\d{2}$')
    missing_dates: list[MissingDate]
    observation_id: ObjectId


class Parameters(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    field: StrictStr
    frequency: StrictStr
    operation: StrictStr
    period: StrictStr


class Start(RootModel[StrictStr]):
    root: StrictStr = Field(..., pattern='^\\d{4}-\\d{2}-\\d{2}$')


class InputRef1(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    series_id: Literal[
        'sse:000001:price',
        'szse:399001:price',
        'szse:399006:price',
        'sse:000688:price',
        'cn-a-turnover',
        'cn-a-turnover-sse-szse',
    ]
    activity_id: ObjectId
    price_snapshot_id: ObjectId | None
    start: Start | None
    end: StrictStr = Field(..., pattern='^\\d{4}-\\d{2}-\\d{2}$')


class MarketActivityScalar(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    value: StrictStr | None
    reason: StrictStr | None
    unit: StrictStr
    formula_version: Literal[
        'market-activity-calculations-v1', 'market-activity-calculations-sse-szse-v1'
    ]
    parameters: Parameters
    input_ref: InputRef1
    complete: StrictBool
    incomplete_reasons: list[StrictStr]


class Row(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    start: StrictStr = Field(..., pattern='^\\d{4}-\\d{2}-\\d{2}$')
    end: StrictStr = Field(..., pattern='^\\d{4}-\\d{2}-\\d{2}$')
    period_start: StrictStr = Field(..., pattern='^\\d{4}-\\d{2}-\\d{2}$')
    period_end: StrictStr = Field(..., pattern='^\\d{4}-\\d{2}-\\d{2}$')
    sample_count: StrictInt
    total: MarketActivityScalar
    change_pct: MarketActivityScalar
    ma: list[MarketActivityScalar]


class MaAvailabilityItem(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    period: StrictInt
    available: StrictBool
    sample_count: StrictInt
    required_count: StrictInt
    reason: StrictStr | None


class Series(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    frequency: Literal['daily', 'weekly', 'monthly']
    field: Literal['volume', 'amount']
    rows: list[Row]
    ma_availability: list[MaAvailabilityItem]


class Day5(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    baseline: MarketActivityScalar
    comparison: MarketActivityScalar
    sample_count: StrictInt


class Day20(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    baseline: MarketActivityScalar
    comparison: MarketActivityScalar
    sample_count: StrictInt


class Day60(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    baseline: MarketActivityScalar
    comparison: MarketActivityScalar
    sample_count: StrictInt


class Year1(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    baseline: MarketActivityScalar
    comparison: MarketActivityScalar
    sample_count: StrictInt


class Comparisons(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    day_5: Day5
    day_20: Day20
    day_60: Day60
    year_1: Year1


class MarketActivityCalculations(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    series_id: Literal[
        'sse:000001:price',
        'szse:399001:price',
        'szse:399006:price',
        'sse:000688:price',
        'cn-a-turnover',
        'cn-a-turnover-sse-szse',
    ]
    activity_id: ObjectId
    price_snapshot_id: ObjectId | None
    formula_version: Literal[
        'market-activity-calculations-v1', 'market-activity-calculations-sse-szse-v1'
    ]
    pit_grade: Literal['latest_only']
    series: list[Series]
    comparisons: Comparisons | None


class MarketActivityOperation(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    series_id: Literal[
        'sse:000001:price',
        'szse:399001:price',
        'szse:399006:price',
        'sse:000688:price',
        'cn-a-turnover',
        'cn-a-turnover-sse-szse',
    ]
    request_id: RequestId
    config_id: PublicDigest
    instance_id: PublicInstanceId
    target: StrictStr
    signature: ObjectId
    state: Literal['preparing', 'completed', 'failed', 'interrupted']
    activity_id: ObjectId | None
    reason: StrictStr | None
    recovered_from_instance: PublicInstanceId | None
    observation_id: ObjectId | None


class MarketActivityUpdateBody1(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    price_snapshot_id: ObjectId
    expected_activity_id: ObjectId | None


class MarketActivityUpdateBody2(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    anchor_date: StrictStr = Field(..., pattern='^\\d{4}-\\d{2}-\\d{2}$')
    expected_activity_id: ObjectId | None


class MarketActivityUpdateBody(
    RootModel[MarketActivityUpdateBody1 | MarketActivityUpdateBody2]
):
    root: MarketActivityUpdateBody1 | MarketActivityUpdateBody2


class Detail10(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    code: StrictStr
    message: StrictStr


class MarketActivityError(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    detail: Detail10


class BlockedSery(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    series_id: Literal[
        'sse:000001:price',
        'szse:399001:price',
        'szse:399006:price',
        'sse:000688:price',
        'cn-a-turnover',
        'cn-a-turnover-sse-szse',
    ]
    evidence_id: ObjectId
    reason: Literal['source_withdrawn']


class CalendarDate(RootModel[StrictStr]):
    root: StrictStr = Field(..., pattern='^\\d{4}-\\d{2}-\\d{2}$')


class Row1(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    trade_date: StrictStr = Field(..., pattern='^\\d{4}-\\d{2}-\\d{2}$')
    price_object_id: ObjectId | None = None
    activity_object_id: ObjectId | None = None
    price_locator: StrictStr
    activity_locator: StrictStr


class Binding(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    version: StrictStr
    price_object_id: ObjectId
    activity_object_id: ObjectId
    relation: Literal['same_source_object', 'different_source_objects']
    comparison: Literal['exact_available_values_match', 'instrument_and_date']
    rows: list[Row1]


class Source3(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    source: StrictStr
    object_id: ObjectId
    url: StrictStr


class Row2(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    trade_date: StrictStr = Field(..., pattern='^\\d{4}-\\d{2}-\\d{2}$')
    volume: MarketActivityFact
    amount: MarketActivityFact


class Row3(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    trade_date: StrictStr = Field(..., pattern='^\\d{4}-\\d{2}-\\d{2}$')
    price_locator: StrictStr
    activity_locator: StrictStr


class Binding1(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    version: StrictStr
    price_object_id: ObjectId
    activity_object_id: ObjectId
    relation: Literal['same_source_object', 'different_source_objects']
    comparison: Literal['exact_available_values_match']
    rows: list[Row3]


class Components(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    sse: list[MarketActivityFact] = Field(..., max_length=2, min_length=1)
    szse: list[MarketActivityFact] = Field(..., max_length=3, min_length=1)
    bse: list[MarketActivityFact] | None = Field(None, max_length=2, min_length=1)


class Row4(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    trade_date: StrictStr = Field(..., pattern='^\\d{4}-\\d{2}-\\d{2}$')
    components: Components


class MarketCalendars(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    sse: list[StrictStr] | None
    szse: list[StrictStr] | None
    bse: list[StrictStr] | None


class MarketActivityObservedSource(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    source: StrictStr
    object_id: ObjectId
    url: StrictStr
    started_at: StrictStr = Field(
        ...,
        pattern='^\\d{4}-\\d{2}-\\d{2}T\\d{2}:\\d{2}:\\d{2}(?:\\.\\d+)?(?:Z|[+-]\\d{2}:\\d{2})$',
    )
    completed_at: StrictStr = Field(
        ...,
        pattern='^\\d{4}-\\d{2}-\\d{2}T\\d{2}:\\d{2}:\\d{2}(?:\\.\\d+)?(?:Z|[+-]\\d{2}:\\d{2})$',
    )
    published_at: None


class MarketActivityObservation(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    series_id: Literal[
        'sse:000001:price',
        'szse:399001:price',
        'szse:399006:price',
        'sse:000688:price',
        'cn-a-turnover',
        'cn-a-turnover-sse-szse',
    ]
    activity_id: ObjectId
    price_snapshot_id: ObjectId | None
    observation_id: ObjectId
    request_id: RequestId
    sources: list[MarketActivityObservedSource] = Field(
        ..., max_length=10980, min_length=1
    )


class Components1(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    sse: list[MarketActivityFact] = Field(..., max_length=2, min_length=1)
    szse: list[MarketActivityFact] = Field(..., max_length=3, min_length=1)


class Row5(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    trade_date: StrictStr = Field(..., pattern='^\\d{4}-\\d{2}-\\d{2}$')
    components: Components1


class MarketCalendars1(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    sse: list[StrictStr] | None
    szse: list[StrictStr] | None


class MarketActivityTwoMarketSnapshot(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    schema_version: Literal['activity-facts-v1']
    series_id: Literal['cn-a-turnover-sse-szse']
    activity_id: ObjectId
    price_snapshot_id: None
    anchor_date: StrictStr = Field(..., pattern='^\\d{4}-\\d{2}-\\d{2}$')
    window: IndexSeriesWindow
    calendar_version: StrictStr
    calendar_dates: list[CalendarDate]
    source_policy_version: StrictStr
    parser_version: StrictStr
    pit_grade: Literal['latest_only']
    currency: Literal['CNY']
    source_scope: StrictStr
    source_revision_relation: Literal['unknown']
    source_revision_id: None
    binding: None
    sources: list[Source3]
    rows: list[Row5]
    completion_basis: IndexSeriesCompletionBasis
    market_calendars: MarketCalendars1
    observations: list[MarketActivityObservation] = Field(..., min_length=1)


class Manual(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    since: Day
    first_day: Day
    index_requests: StrictInt | None = Field(None, ge=1)
    activity_requests: StrictInt | None = Field(None, ge=1)
    daily_requests: StrictInt | None = Field(None, ge=1)


class OverviewPeriodicPolicy(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    version: Literal['overview-periodic-v1']
    timezone: Literal['Asia/Shanghai']
    check_time: Literal['07:00']
    daily_requests: StrictInt
    daily_bytes: StrictInt
    monthly_requests: StrictInt
    monthly_bytes: StrictInt
    charging: Literal['response-limit-no-refund']
    ledger_version: Literal['overview-periodic-ledger-v1']
    scope_id: StrictStr = Field(..., pattern='^[a-f0-9]{64}$')
    manual: Manual | None = None


class ThreeMarketCalendarSource(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    year: Literal[2023, 2024, 2025, 2026]
    exchange: Literal['sse', 'szse', 'bse']
    url: StrictStr
    evidence_kind: Literal['web_tool_text', 'http_original']
    evidence_sha256: ObjectId


class ThreeMarketCompletionBasis(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    rule: Literal[
        'exchange_weekdays_excluding_announced_full_day_closures_before_shanghai_today'
    ]
    timezone: Literal['Asia/Shanghai']
    exclude_anchor_day: Literal[True]
    supported_years: list[
        Literal[2016, 2017, 2018, 2019, 2020, 2021, 2022, 2023, 2024, 2025, 2026]
    ] = Field(..., max_length=11, min_length=4)
    sources: list[ThreeMarketCalendarSource] = Field(..., max_length=12, min_length=12)
    limitations: list[StrictStr]


class MarketActivityAnchors(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    sse_szse: StrictStr | None = Field(..., pattern='^\\d{4}-\\d{2}-\\d{2}$')
    sse_szse_bse: StrictStr | None = Field(..., pattern='^\\d{4}-\\d{2}-\\d{2}$')


class MarketActivitySeriesId(
    RootModel[
        Literal[
            'sse:000001:price',
            'szse:399001:price',
            'szse:399006:price',
            'sse:000688:price',
            'cn-a-turnover',
            'cn-a-turnover-sse-szse',
        ]
    ]
):
    root: Literal[
        'sse:000001:price',
        'szse:399001:price',
        'szse:399006:price',
        'sse:000688:price',
        'cn-a-turnover',
        'cn-a-turnover-sse-szse',
    ]


class BusinessError(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    detail: Detail10


class OverviewBudgetCounter(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    requests: StrictInt
    bytes: StrictInt


class MarketActivityDescriptor(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    endpoint: StrictStr = Field(..., min_length=1)
    service_id: Literal['thewolf-local-service']
    service_version: StrictStr = Field(..., min_length=1)
    contract_version: Literal['4.0.0']
    contract_sha256: PublicDigest
    data_scope_id: PublicDigest
    identity_format: Literal['wolf-activity-config-v1']
    feature_version: Literal['market-activity-v1']
    config_id: PublicDigest
    price_index_config_id: PublicDigest
    activity_scope_id: PublicDigest
    series: list[
        Literal[
            'sse:000001:price',
            'szse:399001:price',
            'szse:399006:price',
            'sse:000688:price',
            'cn-a-turnover',
            'cn-a-turnover-sse-szse',
        ]
    ]
    write_series: list[
        Literal[
            'sse:000001:price',
            'szse:399001:price',
            'szse:399006:price',
            'sse:000688:price',
            'cn-a-turnover',
            'cn-a-turnover-sse-szse',
        ]
    ]
    startup_series: list[
        Literal[
            'sse:000001:price',
            'szse:399001:price',
            'szse:399006:price',
            'sse:000688:price',
            'cn-a-turnover',
            'cn-a-turnover-sse-szse',
        ]
    ] = Field(..., max_length=6)
    blocked_series: list[BlockedSery]
    policy: MarketActivityPolicy


class ReportDate(RootModel[StrictStr]):
    root: StrictStr = Field(..., pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}$')


class EtfBasis(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    url: StrictStr = Field(..., max_length=2048, min_length=1, pattern='^https://')
    report_date: ReportDate | None
    published_date: StrictStr = Field(..., pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}$')
    locator: StrictStr = Field(..., max_length=500, min_length=1)


class IndexId(RootModel[StrictStr]):
    root: StrictStr = Field(..., pattern='^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$')


class DisabledDate(RootModel[StrictStr]):
    root: StrictStr = Field(..., pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}$')


class EtfMember(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    id: StrictStr = Field(..., pattern='^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$')
    code: StrictStr = Field(..., pattern='^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$')
    name: StrictStr = Field(..., max_length=200, min_length=1)
    manager: StrictStr = Field(..., max_length=200, min_length=1)
    exchange: StrictStr = Field(..., max_length=200, min_length=1)
    tracking_index: StrictStr = Field(..., max_length=200, min_length=1)
    index_id: IndexId | None
    group: StrictStr = Field(..., max_length=80, min_length=1)
    enabled_date: StrictStr = Field(..., pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}$')
    disabled_date: DisabledDate | None
    basis: EtfBasis


class PublishedAt(RootModel[StrictStr]):
    root: StrictStr = Field(
        ...,
        pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\\.[0-9]{1,6})?(Z|[+-][0-9]{2}:[0-9]{2})$',
    )


class EtfSource(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    object_id: PublicDigest
    publisher: StrictStr = Field(..., max_length=200, min_length=1)
    channel: StrictStr = Field(..., max_length=200, min_length=1)
    url: StrictStr = Field(..., max_length=2048, min_length=1, pattern='^https://')
    retrieved_at: StrictStr = Field(
        ...,
        pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\\.[0-9]{1,6})?(Z|[+-][0-9]{2}:[0-9]{2})$',
    )
    published_at: PublishedAt | None
    locator: StrictStr = Field(..., max_length=1000, min_length=1)
    original_unit: StrictStr = Field(..., max_length=200, min_length=1)
    precision: StrictStr = Field(..., max_length=200, min_length=1)


class Shares(RootModel[StrictStr]):
    root: StrictStr = Field(
        ..., max_length=400, pattern='^-?(0|[1-9][0-9]*)(\\.[0-9]+)?$'
    )


class ComparablePrevious(RootModel[StrictStr]):
    root: StrictStr = Field(
        ..., max_length=400, pattern='^-?(0|[1-9][0-9]*)(\\.[0-9]+)?$'
    )


class Delta(RootModel[StrictStr]):
    root: StrictStr = Field(
        ..., max_length=400, pattern='^-?(0|[1-9][0-9]*)(\\.[0-9]+)?$'
    )


class ChangeRate(RootModel[StrictStr]):
    root: StrictStr = Field(
        ..., max_length=400, pattern='^-?(0|[1-9][0-9]*)(\\.[0-9]+)?$'
    )


class Amount(RootModel[StrictStr]):
    root: StrictStr = Field(
        ..., max_length=400, pattern='^-?(0|[1-9][0-9]*)(\\.[0-9]+)?$'
    )


class Nav(RootModel[StrictStr]):
    root: StrictStr = Field(
        ..., max_length=400, pattern='^-?(0|[1-9][0-9]*)(\\.[0-9]+)?$'
    )


class Close(RootModel[StrictStr]):
    root: StrictStr = Field(
        ..., max_length=400, pattern='^-?(0|[1-9][0-9]*)(\\.[0-9]+)?$'
    )


class Turnover(RootModel[StrictStr]):
    root: StrictStr = Field(
        ..., max_length=400, pattern='^-?(0|[1-9][0-9]*)(\\.[0-9]+)?$'
    )


class Volume(RootModel[StrictStr]):
    root: StrictStr = Field(
        ..., max_length=400, pattern='^-?(0|[1-9][0-9]*)(\\.[0-9]+)?$'
    )


class NetAssets(RootModel[StrictStr]):
    root: StrictStr = Field(
        ..., max_length=400, pattern='^-?(0|[1-9][0-9]*)(\\.[0-9]+)?$'
    )


class Premium(RootModel[StrictStr]):
    root: StrictStr = Field(
        ..., max_length=400, pattern='^-?(0|[1-9][0-9]*)(\\.[0-9]+)?$'
    )


class TurnoverRatio(RootModel[StrictStr]):
    root: StrictStr = Field(
        ..., max_length=400, pattern='^-?(0|[1-9][0-9]*)(\\.[0-9]+)?$'
    )


class Reason(RootModel[StrictStr]):
    root: StrictStr = Field(..., pattern='^[a-z_]{1,100}$')


class EtfMetrics(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    shares: Shares | None
    comparable_previous: ComparablePrevious | None
    delta: Delta | None
    change_rate: ChangeRate | None
    amount: Amount | None
    nav: Nav | None
    close: Close | None
    turnover: Turnover | None
    volume: Volume | None
    net_assets: NetAssets | None
    premium: Premium | None
    turnover_ratio: TurnoverRatio | None
    date: StrictStr = Field(..., pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}$')
    adjustment: StrictBool
    reason: Reason | None


class Mean(RootModel[StrictStr]):
    root: StrictStr = Field(
        ..., max_length=400, pattern='^-?(0|[1-9][0-9]*)(\\.[0-9]+)?$'
    )


class StandardDeviation(RootModel[StrictStr]):
    root: StrictStr = Field(
        ..., max_length=400, pattern='^-?(0|[1-9][0-9]*)(\\.[0-9]+)?$'
    )


class Upper(RootModel[StrictStr]):
    root: StrictStr = Field(
        ..., max_length=400, pattern='^-?(0|[1-9][0-9]*)(\\.[0-9]+)?$'
    )


class Lower(RootModel[StrictStr]):
    root: StrictStr = Field(
        ..., max_length=400, pattern='^-?(0|[1-9][0-9]*)(\\.[0-9]+)?$'
    )


class PositiveRatio(RootModel[StrictStr]):
    root: StrictStr = Field(
        ..., max_length=400, pattern='^-?(0|[1-9][0-9]*)(\\.[0-9]+)?$'
    )


class NegativeRatio(RootModel[StrictStr]):
    root: StrictStr = Field(
        ..., max_length=400, pattern='^-?(0|[1-9][0-9]*)(\\.[0-9]+)?$'
    )


class Threshold(RootModel[StrictStr]):
    root: StrictStr = Field(
        ..., max_length=400, pattern='^-?(0|[1-9][0-9]*)(\\.[0-9]+)?$'
    )


class PositiveCount(RootModel[StrictInt]):
    root: StrictInt = Field(..., ge=0)


class NegativeCount(RootModel[StrictInt]):
    root: StrictInt = Field(..., ge=0)


class Denominator(RootModel[StrictInt]):
    root: StrictInt = Field(..., ge=0)


class EtfCondition(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    mean: Mean | None
    standard_deviation: StandardDeviation | None
    upper: Upper | None
    lower: Lower | None
    positive_ratio: PositiveRatio | None
    negative_ratio: NegativeRatio | None
    threshold: Threshold | None
    positive_count: PositiveCount | None
    negative_count: NegativeCount | None
    denominator: Denominator | None
    state: Literal['insufficient', 'parameters_pending', 'evaluated']
    reason: Reason | None
    incoming: StrictBool | None
    outgoing: StrictBool | None


class EtfExclusion(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    member_id: StrictStr = Field(..., pattern='^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$')
    reason: StrictStr = Field(..., pattern='^[a-z_]{1,100}$')


class ValidId(RootModel[StrictStr]):
    root: StrictStr = Field(..., pattern='^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$')


class EtfEvaluation(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    result_id: PublicDigest
    date: StrictStr = Field(..., pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}$')
    state: Literal[
        'insufficient',
        'parameters_pending',
        'abnormal_subscription',
        'abnormal_redemption',
        'not_triggered',
    ]
    amount: Amount | None
    partial: StrictBool
    active_count: StrictInt = Field(..., ge=0)
    ready_count: StrictInt = Field(..., ge=0)
    valid_count: StrictInt = Field(..., ge=0)
    valid_ids: list[ValidId]
    exclusions: list[EtfExclusion]
    c1: EtfCondition
    c2: EtfCondition
    pool_version: StrictStr = Field(..., pattern='^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$')
    rule_version: StrictStr = Field(..., pattern='^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$')
    input_version: PublicDigest
    calculated_at: StrictStr = Field(
        ...,
        pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\\.[0-9]{1,6})?(Z|[+-][0-9]{2}:[0-9]{2})$',
    )
    selection_at: StrictStr = Field(
        ...,
        pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\\.[0-9]{1,6})?(Z|[+-][0-9]{2}:[0-9]{2})$',
    )
    group_id: PublicDigest | None
    mode: Literal['current']


class EtfAdmission(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    id: PublicDigest
    member_id: StrictStr = Field(..., pattern='^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$')
    first_qualified_at: StrictStr = Field(
        ...,
        pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\\.[0-9]{1,6})?(Z|[+-][0-9]{2}:[0-9]{2})$',
    )
    checked_at: StrictStr = Field(
        ...,
        pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\\.[0-9]{1,6})?(Z|[+-][0-9]{2}:[0-9]{2})$',
    )
    start: StrictStr = Field(..., pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}$')
    end: StrictStr = Field(..., pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}$')
    required_days: StrictInt = Field(..., ge=321)
    input_version: PublicDigest


class Amount5(RootModel[StrictStr]):
    root: StrictStr = Field(
        ..., max_length=400, pattern='^-?(0|[1-9][0-9]*)(\\.[0-9]+)?$'
    )


class Amount20(RootModel[StrictStr]):
    root: StrictStr = Field(
        ..., max_length=400, pattern='^-?(0|[1-9][0-9]*)(\\.[0-9]+)?$'
    )


class Amount60(RootModel[StrictStr]):
    root: StrictStr = Field(
        ..., max_length=400, pattern='^-?(0|[1-9][0-9]*)(\\.[0-9]+)?$'
    )


class DailySource(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    field: Literal['shares', 'nav', 'close', 'amount', 'volume']
    public_day: Day
    host: StrictStr = Field(..., max_length=255)
    reference: PublicDigest


class MemberId(RootModel[StrictStr]):
    root: StrictStr = Field(..., pattern='^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$')


class EtfGroup(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    id: PublicDigest
    name: StrictStr = Field(..., max_length=80, min_length=1)
    member_ids: list[MemberId]


class Days(RootModel[StrictInt]):
    root: StrictInt = Field(..., ge=0)


class EtfStreak(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    state: Literal['parameters_pending', 'insufficient', 'not_met', 'met']
    direction: Literal['subscription', 'redemption'] | None
    days: Days | None
    amount: Amount | None


class EtfSummary(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    evaluation: EtfEvaluation | None
    amount_5: Amount5 | None
    amount_20: Amount20 | None
    streak: EtfStreak


class Cumulative(RootModel[StrictStr]):
    root: StrictStr = Field(
        ..., max_length=400, pattern='^-?(0|[1-9][0-9]*)(\\.[0-9]+)?$'
    )


class EtfPoint(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    date: StrictStr = Field(..., pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}$')
    state: Literal[
        'insufficient',
        'parameters_pending',
        'abnormal_subscription',
        'abnormal_redemption',
        'not_triggered',
    ]
    evaluation: EtfEvaluation | None
    cumulative: Cumulative | None


class Percentage(RootModel[StrictStr]):
    root: StrictStr = Field(
        ..., max_length=400, pattern='^-?(0|[1-9][0-9]*)(\\.[0-9]+)?$'
    )


class Classification(RootModel[StrictStr]):
    root: StrictStr = Field(..., max_length=200, min_length=1)


class ClassificationBasis(RootModel[StrictStr]):
    root: StrictStr = Field(..., max_length=1000, min_length=1)


class EtfHolder(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    name: StrictStr = Field(..., max_length=200, min_length=1)
    shares: Shares | None
    percentage: Percentage | None
    classification: Classification | None
    classification_basis: ClassificationBasis | None


class PublishedDate(RootModel[StrictStr]):
    root: StrictStr = Field(..., pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}$')


class EtfDisclosure(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    id: StrictStr = Field(..., pattern='^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$')
    member_id: StrictStr = Field(..., pattern='^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$')
    report_date: StrictStr = Field(..., pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}$')
    published_date: PublishedDate | None
    source_id: PublicDigest
    locator: StrictStr = Field(..., max_length=1000, min_length=1)
    state: Literal['disclosed', 'not_disclosed']
    holders: list[EtfHolder]
    note: StrictStr = Field(..., max_length=1000, min_length=1)
    url: StrictStr = Field(..., max_length=2048, min_length=1, pattern='^https://')
    retrieved_at: StrictStr = Field(
        ...,
        pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\\.[0-9]{1,6})?(Z|[+-][0-9]{2}:[0-9]{2})$',
    )
    known_date: StrictStr = Field(..., pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}$')
    knowledge: Literal['later_comparison', 'published_by_evaluation_day']
    publication_unknown: StrictBool


class OccurredStart(RootModel[StrictStr]):
    root: StrictStr = Field(..., pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}$')


class OccurredEnd(RootModel[StrictStr]):
    root: StrictStr = Field(..., pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}$')


class Subject(RootModel[StrictStr]):
    root: StrictStr = Field(..., max_length=200, min_length=1)


class EtfEvent(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    id: StrictStr = Field(..., pattern='^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$')
    member_ids: list[MemberId]
    occurred_start: OccurredStart | None
    occurred_end: OccurredEnd | None
    published_date: PublishedDate | None
    source_id: PublicDigest
    locator: StrictStr = Field(..., max_length=1000, min_length=1)
    description: StrictStr = Field(..., max_length=2000, min_length=1)
    subjects: list[Subject]
    marker_date: StrictStr = Field(..., pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}$')
    marker_kind: Literal['occurrence', 'announcement']
    url: StrictStr = Field(..., max_length=2048, min_length=1, pattern='^https://')
    retrieved_at: StrictStr = Field(
        ...,
        pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\\.[0-9]{1,6})?(Z|[+-][0-9]{2}:[0-9]{2})$',
    )
    known_date: StrictStr = Field(..., pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}$')
    knowledge: Literal['later_comparison', 'published_by_evaluation_day']
    publication_unknown: StrictBool


class ConfirmedAt(RootModel[StrictStr]):
    root: StrictStr = Field(
        ...,
        pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\\.[0-9]{1,6})?(Z|[+-][0-9]{2}:[0-9]{2})$',
    )


class Confirmation(RootModel[StrictStr]):
    root: StrictStr = Field(..., max_length=1000, min_length=1)


class K(RootModel[StrictStr]):
    root: StrictStr = Field(
        ..., max_length=400, pattern='^-?(0|[1-9][0-9]*)(\\.[0-9]+)?$'
    )


class MinIn(RootModel[StrictStr]):
    root: StrictStr = Field(
        ..., max_length=400, pattern='^-?(0|[1-9][0-9]*)(\\.[0-9]+)?$'
    )


class MinOut(RootModel[StrictStr]):
    root: StrictStr = Field(
        ..., max_length=400, pattern='^-?(0|[1-9][0-9]*)(\\.[0-9]+)?$'
    )


class DirectionRatio(RootModel[StrictStr]):
    root: StrictStr = Field(
        ..., max_length=400, pattern='^-?(0|[1-9][0-9]*)(\\.[0-9]+)?$'
    )


class StreakDays(RootModel[StrictInt]):
    root: StrictInt = Field(..., ge=2)


class EtfRule(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    version: StrictStr = Field(..., pattern='^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$')
    effective_date: StrictStr = Field(..., pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}$')
    confirmed_at: ConfirmedAt | None
    confirmation: Confirmation | None
    window: StrictInt = Field(..., ge=2)
    k: K | None
    min_in: MinIn | None
    min_out: MinOut | None
    direction_ratio: DirectionRatio | None
    streak_days: StreakDays | None


class EtfPool(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    version: StrictStr = Field(..., pattern='^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$')
    hash: PublicDigest
    effective_date: StrictStr = Field(..., pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}$')
    confirmed_at: StrictStr = Field(
        ...,
        pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\\.[0-9]{1,6})?(Z|[+-][0-9]{2}:[0-9]{2})$',
    )
    change: StrictStr = Field(..., max_length=1000, min_length=1)


class Return1(RootModel[StrictStr]):
    root: StrictStr = Field(
        ..., max_length=400, pattern='^-?(0|[1-9][0-9]*)(\\.[0-9]+)?$'
    )


class Return5(RootModel[StrictStr]):
    root: StrictStr = Field(
        ..., max_length=400, pattern='^-?(0|[1-9][0-9]*)(\\.[0-9]+)?$'
    )


class EtfIndexContext(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    index_id: StrictStr = Field(..., pattern='^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$')
    snapshot_id: PublicDigest
    formula_version: StrictStr = Field(
        ..., pattern='^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$'
    )
    date: StrictStr = Field(..., pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}$')
    return_1: Return1 | None
    return_5: Return5 | None
    input_basis: Literal['posthoc_context']
    calculated_at: StrictStr = Field(
        ...,
        pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\\.[0-9]{1,6})?(Z|[+-][0-9]{2}:[0-9]{2})$',
    )


class Ratio20(RootModel[StrictStr]):
    root: StrictStr = Field(
        ..., max_length=400, pattern='^-?(0|[1-9][0-9]*)(\\.[0-9]+)?$'
    )


class EtfMarketContext(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    series_id: StrictStr = Field(..., pattern='^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$')
    activity_id: PublicDigest
    formula_version: StrictStr = Field(
        ..., pattern='^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$'
    )
    date: StrictStr = Field(..., pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}$')
    scope_label: StrictStr = Field(..., max_length=200, min_length=1)
    turnover: Turnover | None
    ratio_20: Ratio20 | None
    input_basis: Literal['posthoc_context']
    calculated_at: StrictStr = Field(
        ...,
        pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\\.[0-9]{1,6})?(Z|[+-][0-9]{2}:[0-9]{2})$',
    )


class EtfContext(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    indices: list[EtfIndexContext]
    market: EtfMarketContext | None
    reason: Reason | None


class CompleteAmountThrough(RootModel[StrictStr]):
    root: StrictStr = Field(..., pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}$')


class EtfDataStatus(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    state: Literal[
        'insufficient',
        'parameters_pending',
        'abnormal_subscription',
        'abnormal_redemption',
        'not_triggered',
    ]
    input_basis: Literal['posthoc_inputs']
    evidence_version: StrictStr = Field(
        ..., pattern='^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$'
    )
    history_first: StrictStr = Field(..., pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}$')
    history_last: StrictStr = Field(..., pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}$')
    parameters_confirmed: StrictBool
    required_days: StrictInt = Field(..., ge=321)
    complete_amount_through: CompleteAmountThrough | None


class SelectedMemberId(RootModel[StrictStr]):
    root: StrictStr = Field(..., pattern='^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$')


class BatchId(RootModel[StrictStr]):
    root: StrictStr = Field(..., pattern='^[a-f0-9]{32}$')


class EtfOperation(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    request_id: StrictStr = Field(..., pattern='^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$')
    config_id: PublicDigest
    instance_id: PublicInstanceId
    operation_key: PublicDigest
    plan_id: PublicDigest
    expected_snapshot_id: PublicDigest | None
    state: Literal['queued', 'running', 'completed', 'failed', 'interrupted']
    reason: Reason | None
    snapshot_id: PublicDigest | None
    created_at: StrictStr = Field(
        ...,
        pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\\.[0-9]{1,6})?(Z|[+-][0-9]{2}:[0-9]{2})$',
    )
    updated_at: StrictStr = Field(
        ...,
        pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\\.[0-9]{1,6})?(Z|[+-][0-9]{2}:[0-9]{2})$',
    )
    batch_id: BatchId | None
    lease_closed: StrictBool
    recovered_from_instance: PublicInstanceId | None
    serving_instance_id: PublicInstanceId
    serving_config_id: PublicDigest
    recovery_required: StrictBool


class EtfUsage(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    grant_id: StrictStr = Field(..., pattern='^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$')
    requests: StrictInt = Field(..., ge=0)
    reserved_bytes: StrictInt = Field(..., ge=0)
    actual_bytes: StrictInt = Field(..., ge=0)
    unknown_attempts: StrictInt = Field(..., ge=0)
    max_requests: StrictInt = Field(..., ge=0)
    max_bytes: StrictInt = Field(..., ge=0)
    expires_at: StrictStr = Field(
        ...,
        pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\\.[0-9]{1,6})?(Z|[+-][0-9]{2}:[0-9]{2})$',
    )


class ReservedBytes(RootModel[StrictInt]):
    root: StrictInt = Field(..., ge=0)


class EtfPlan(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    id: PublicDigest
    start: StrictStr = Field(..., pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}$')
    end: StrictStr = Field(..., pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}$')
    member_ids: list[MemberId]
    request_count: StrictInt = Field(..., ge=0)
    cached_request_count: StrictInt = Field(..., ge=0)
    reserved_bytes: ReservedBytes | None


class EtfUnresolved(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    request_id: StrictStr = Field(..., pattern='^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$')
    config_id: PublicDigest
    instance_id: PublicInstanceId


class SelectionAt(RootModel[StrictStr]):
    root: StrictStr = Field(
        ...,
        pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\\.[0-9]{1,6})?(Z|[+-][0-9]{2}:[0-9]{2})$',
    )


class End(RootModel[StrictStr]):
    root: StrictStr = Field(..., pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}$')


class ConfigurationReason(RootModel[StrictStr]):
    root: StrictStr = Field(..., pattern='^[a-z_]{1,100}$')


class BlockedReason(RootModel[StrictStr]):
    root: StrictStr = Field(..., pattern='^[a-z_]{1,100}$')


class EtfCurrent(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    snapshot_id: PublicDigest | None
    selection_at: SelectionAt | None
    end: End | None
    server_day: StrictStr = Field(..., pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}$')
    configuration_pending: StrictBool
    configuration_reason: ConfigurationReason | None
    members: list[EtfMember]
    pool_version: StrictStr = Field(..., pattern='^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$')
    rule_version: StrictStr = Field(..., pattern='^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$')
    initialized: StrictBool
    write_enabled: StrictBool
    blocked_reason: BlockedReason | None
    usage: EtfUsage | None
    plan: EtfPlan
    operation: EtfOperation | None
    unresolved: list[EtfUnresolved]


class EtfEvidence(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    snapshot_id: PublicDigest
    object_id: PublicDigest
    bytes: StrictInt = Field(..., ge=0)
    references: list[EtfSource]


class EtfUpdateBody(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    expected_snapshot_id: PublicDigest | None
    plan_id: PublicDigest


class Detail12(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    code: StrictStr = Field(..., pattern='^[a-z_]{1,100}$')
    message: StrictStr = Field(..., max_length=500, min_length=1)


class EtfError(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    detail: Detail12


class GrantId(RootModel[StrictStr]):
    root: StrictStr = Field(..., pattern='^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$')


class RefreshRevision(RootModel[StrictStr]):
    root: StrictStr = Field(..., pattern='^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$')


class EtfDescriptor(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    endpoint: StrictStr = Field(..., pattern='^http://127\\.0\\.0\\.1:[1-9][0-9]{0,4}$')
    service_id: Literal['thewolf-local-service']
    service_version: StrictStr = Field(..., max_length=200, min_length=1)
    contract_version: Literal['4.0.0']
    contract_sha256: PublicDigest
    data_scope_id: PublicDigest
    feature_version: Literal['etf-flow-v1']
    identity_version: Literal['wolf-etf-flow-config-v1']
    etf_scope_id: PublicDigest
    config_id: PublicDigest
    configuration_hash: PublicDigest
    evidence_version: StrictStr = Field(
        ..., pattern='^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$'
    )
    write_enabled: StrictBool
    grant_id: GrantId | None
    refresh_revision: RefreshRevision | None


class EtfReady(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    service_id: Literal['thewolf-local-service']
    service_version: StrictStr = Field(..., max_length=200, min_length=1)
    contract_version: Literal['4.0.0']
    contract_sha256: PublicDigest
    data_scope_id: PublicDigest
    feature_version: Literal['etf-flow-v1']
    identity_version: Literal['wolf-etf-flow-config-v1']
    etf_scope_id: PublicDigest
    config_id: PublicDigest
    configuration_hash: PublicDigest
    evidence_version: StrictStr = Field(
        ..., pattern='^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$'
    )
    write_enabled: StrictBool
    grant_id: GrantId | None
    refresh_revision: RefreshRevision | None
    status: Literal['ready']
    instance_id: PublicInstanceId


class EtfAdjustmentDetail(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    kind: Literal['normal', 'adjustment']
    start: StrictStr = Field(..., pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}$')
    end: StrictStr = Field(..., pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}$')
    factor: StrictStr = Field(
        ..., max_length=400, pattern='^-?(0|[1-9][0-9]*)(\\.[0-9]+)?$'
    )
    tail: StrictStr = Field(
        ..., max_length=400, pattern='^-?(0|[1-9][0-9]*)(\\.[0-9]+)?$'
    )
    confirmed_at: StrictStr = Field(
        ...,
        pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\\.[0-9]{1,6})?(Z|[+-][0-9]{2}:[0-9]{2})$',
    )
    confirmation: StrictStr = Field(..., max_length=1000, min_length=1)
    source_ids: list[PublicDigest] = Field(..., min_length=1)


class CompactIndexDefinition(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    unit: Literal['%', '点']
    formula_version: Literal[
        'adjacent-expected-close-pct-half-up-v1',
        'period-close-pct-half-up-v1',
        'trading-window-close-pct-v1',
        'natural-year-close-pct-v1',
        'close-sma-half-up-4-v1',
    ]
    parameters: IndexSeriesCalculationParameters


class CompactIndexScalar(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    definition: Literal[
        0,
        1,
        2,
        3,
        4,
        5,
        6,
        7,
        8,
        9,
        10,
        11,
        12,
        13,
        14,
        15,
        16,
        17,
        18,
        19,
        20,
        21,
        22,
        23,
        24,
        25,
        26,
        27,
        28,
        29,
        30,
        31,
    ]
    value: Value | None
    reason: (
        Literal[
            'insufficient_samples', 'missing_previous_close', 'missing_year_baseline'
        ]
        | None
    )
    start: Day | None
    end: Day


class CompactActivityDefinition(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    unit: StrictStr
    formula_version: Literal[
        'market-activity-calculations-v1', 'market-activity-calculations-sse-szse-v1'
    ]
    parameters: Parameters


class CompactActivityScalar(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    definition: Literal[
        0,
        1,
        2,
        3,
        4,
        5,
        6,
        7,
        8,
        9,
        10,
        11,
        12,
        13,
        14,
        15,
        16,
        17,
        18,
        19,
        20,
        21,
        22,
        23,
        24,
        25,
        26,
        27,
        28,
        29,
        30,
        31,
        32,
        33,
        34,
        35,
        36,
        37,
        38,
        39,
        40,
        41,
        42,
        43,
        44,
        45,
        46,
        47,
        48,
        49,
        50,
        51,
        52,
        53,
        54,
        55,
        56,
        57,
        58,
        59,
        60,
        61,
        62,
        63,
    ]
    value: StrictStr | None
    reason: StrictStr | None
    start: Start | None
    end: StrictStr = Field(..., pattern='^\\d{4}-\\d{2}-\\d{2}$')
    complete: StrictBool
    incomplete_reasons: list[StrictStr]


class CompactIndexBar(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    period_start: Day
    period_end: Day
    start: Day
    end: Day
    open: StrictStr = Field(
        ..., max_length=45, pattern='^[0-9]+\\.[0-9]{2}([0-9]{2})?$'
    )
    high: StrictStr = Field(
        ..., max_length=45, pattern='^[0-9]+\\.[0-9]{2}([0-9]{2})?$'
    )
    low: StrictStr = Field(..., max_length=45, pattern='^[0-9]+\\.[0-9]{2}([0-9]{2})?$')
    close: StrictStr = Field(
        ..., max_length=45, pattern='^[0-9]+\\.[0-9]{2}([0-9]{2})?$'
    )
    sample_count: StrictInt
    complete: StrictBool
    incomplete_reasons: list[
        Literal['window_start_truncated', 'period_in_progress', 'calendar_unknown']
    ] = Field(..., max_length=3)
    formula_version: Literal['raw-daily-price-v1', 'calendar-ohlc-v1']
    change_pct: CompactIndexScalar
    ma: list[CompactIndexScalar] = Field(..., max_length=8)


class CompactIndexSeries(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    frequency: Literal['daily', 'weekly', 'monthly']
    ma_availability: list[IndexSeriesCalculationAvailability] = Field(..., max_length=8)
    rows: list[CompactIndexBar] = Field(..., max_length=3660)


class Performance1(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    day_5: CompactIndexScalar
    day_20: CompactIndexScalar
    day_60: CompactIndexScalar
    year_1: CompactIndexScalar


class CompactIndexCalculations(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    index_id: IndexSeriesId
    snapshot_id: ObjectId
    formula_version: Literal['index-price-calculations-v1']
    calendar_version: Literal[
        'cn-indices-sse-szse-2023-2026-v1', 'cn-indices-sse-szse-2016-2026-v2'
    ]
    anchor_date: Day
    pit_grade: Literal['latest_only']
    unit: Literal['点']
    daily: CompactIndexSeries
    weekly: CompactIndexSeries
    monthly: CompactIndexSeries
    performance: Performance1
    definitions: list[CompactIndexDefinition] = Field(..., max_length=32, min_length=1)


class Row6(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    start: StrictStr = Field(..., pattern='^\\d{4}-\\d{2}-\\d{2}$')
    end: StrictStr = Field(..., pattern='^\\d{4}-\\d{2}-\\d{2}$')
    period_start: StrictStr = Field(..., pattern='^\\d{4}-\\d{2}-\\d{2}$')
    period_end: StrictStr = Field(..., pattern='^\\d{4}-\\d{2}-\\d{2}$')
    sample_count: StrictInt
    total: CompactActivityScalar
    change_pct: CompactActivityScalar
    ma: list[CompactActivityScalar]


class Series1(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    frequency: Literal['daily', 'weekly', 'monthly']
    field: Literal['volume', 'amount']
    rows: list[Row6]
    ma_availability: list[MaAvailabilityItem]


class Day51(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    baseline: CompactActivityScalar
    comparison: CompactActivityScalar
    sample_count: StrictInt


class Day201(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    baseline: CompactActivityScalar
    comparison: CompactActivityScalar
    sample_count: StrictInt


class Day601(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    baseline: CompactActivityScalar
    comparison: CompactActivityScalar
    sample_count: StrictInt


class Year11(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    baseline: CompactActivityScalar
    comparison: CompactActivityScalar
    sample_count: StrictInt


class Comparisons1(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    day_5: Day51
    day_20: Day201
    day_60: Day601
    year_1: Year11


class CompactActivityCalculations(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    series_id: Literal[
        'sse:000001:price',
        'szse:399001:price',
        'szse:399006:price',
        'sse:000688:price',
        'cn-a-turnover',
        'cn-a-turnover-sse-szse',
    ]
    activity_id: ObjectId
    price_snapshot_id: ObjectId | None
    formula_version: Literal[
        'market-activity-calculations-v1', 'market-activity-calculations-sse-szse-v1'
    ]
    pit_grade: Literal['latest_only']
    series: list[Series1]
    comparisons: Comparisons1 | None
    definitions: list[CompactActivityDefinition] = Field(
        ..., max_length=64, min_length=1
    )


class IndexSeriesCombinedView(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    view: IndexSeriesView
    calculations: CompactIndexCalculations


class Performance2(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    day_5: IndexSeriesCalculationScalar
    day_20: IndexSeriesCalculationScalar
    day_60: IndexSeriesCalculationScalar
    year_1: IndexSeriesCalculationScalar


class IndexSeriesOverviewCalculations(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    index_id: IndexSeriesId
    snapshot_id: ObjectId
    formula_version: Literal['index-price-calculations-v1']
    calendar_version: Literal[
        'cn-indices-sse-szse-2023-2026-v1', 'cn-indices-sse-szse-2016-2026-v2'
    ]
    anchor_date: Day
    pit_grade: Literal['latest_only']
    unit: Literal['点']
    performance: Performance2


class Performance3(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    day_5: CompactIndexScalar
    day_20: CompactIndexScalar
    day_60: CompactIndexScalar
    year_1: CompactIndexScalar


class CompactIndexOverviewCalculations(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    index_id: IndexSeriesId
    snapshot_id: ObjectId
    formula_version: Literal['index-price-calculations-v1']
    calendar_version: Literal[
        'cn-indices-sse-szse-2023-2026-v1', 'cn-indices-sse-szse-2016-2026-v2'
    ]
    anchor_date: Day
    pit_grade: Literal['latest_only']
    unit: Literal['点']
    performance: Performance3
    definitions: list[CompactIndexDefinition] = Field(..., max_length=32, min_length=1)


class IndexSeriesOverviewView(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    view: IndexSeriesView
    calculations: CompactIndexOverviewCalculations


class IndexSeriesViewResponse(
    RootModel[IndexSeriesCombinedView | IndexSeriesOverviewView]
):
    root: IndexSeriesCombinedView | IndexSeriesOverviewView


class StoredDateRange(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    start: Day
    end: Day


class StoredVersion(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    publication_id: ObjectId
    observation_id: ObjectId | None
    first_observation_id: ObjectId | None
    source_coverage: StoredDateRange
    binding: StrictStr
    daily_revision: PublicDigest | None = None


class Indice(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    index_id: IndexSeriesId
    price: StoredVersion | None
    activity: StoredVersion | None


class Market(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    series_id: MarketActivitySeriesId
    activity: StoredVersion | None


class MarketVersions(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    store_id: StrictStr = Field(..., pattern='^[0-9a-f]{32}$')
    indices: list[Indice]
    markets: list[Market]
    etf: StoredVersion | None


class StorageStatus(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    quarantined: StrictBool
    reason: StrictStr | None
    last_structure: StrictStr | None
    last_full: StrictStr | None
    structure_due: StrictBool
    full_due: StrictBool
    available: StrictBool


class Performance4(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    day_5: IndexSeriesCalculationScalar
    day_20: IndexSeriesCalculationScalar
    day_60: IndexSeriesCalculationScalar
    year_1: IndexSeriesCalculationScalar


class Bar1(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    trade_date: Day
    open: IndexSeriesPoint
    high: IndexSeriesPoint
    low: IndexSeriesPoint
    close: IndexSeriesPoint


class StoredPriceOverview(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    index_id: IndexSeriesId
    snapshot_id: ObjectId
    formula_version: Literal['index-price-calculations-v1']
    calendar_version: Literal[
        'cn-indices-sse-szse-2023-2026-v1', 'cn-indices-sse-szse-2016-2026-v2'
    ]
    anchor_date: Day
    pit_grade: Literal['latest_only']
    unit: Literal['点']
    storage_decimals: Literal[2, 4]
    verification: IndexSeriesVerification
    observation_id: ObjectId
    source_coverage: StoredDateRange
    requested_range: StoredDateRange
    returned_range: StoredDateRange | None
    calculation_input_range: StoredDateRange | None
    sources: list[IndexSeriesRetrievalSource]
    instrument: IndexSeriesInstrument
    source_policy_version: IndexSeriesSourcePolicy
    summary: IndexSeriesSummary
    performance: Performance4
    observed_at: StrictStr
    bars: list[Bar1]


class StoredPriceRange(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    index_id: IndexSeriesId
    snapshot_id: ObjectId
    formula_version: Literal['index-price-calculations-v1']
    calendar_version: Literal[
        'cn-indices-sse-szse-2023-2026-v1', 'cn-indices-sse-szse-2016-2026-v2'
    ]
    anchor_date: Day
    pit_grade: Literal['latest_only']
    unit: Literal['点']
    storage_decimals: Literal[2, 4]
    verification: IndexSeriesVerification
    observation_id: ObjectId
    source_coverage: StoredDateRange
    requested_range: StoredDateRange
    returned_range: StoredDateRange | None
    calculation_input_range: StoredDateRange | None
    sources: list[IndexSeriesRetrievalSource]
    frequency: Literal['daily', 'weekly', 'monthly']
    ma_periods: list[Literal[5, 10, 20, 30, 60, 120, 180, 250]] = Field(
        ..., max_length=8
    )
    series: IndexSeriesCalculationSeries
    navigation_periods: list[StoredDateRange] = Field(
        ...,
        description='固定发布全覆盖的实际周期起止日，仅日期导航，不含范围外行情值。',
        max_length=3660,
        min_length=1,
    )


class StoredPriceView(RootModel[StoredPriceOverview | StoredPriceRange]):
    root: StoredPriceOverview | StoredPriceRange


class Row7(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    start: StrictStr = Field(..., pattern='^\\d{4}-\\d{2}-\\d{2}$')
    end: StrictStr = Field(..., pattern='^\\d{4}-\\d{2}-\\d{2}$')
    period_start: StrictStr = Field(..., pattern='^\\d{4}-\\d{2}-\\d{2}$')
    period_end: StrictStr = Field(..., pattern='^\\d{4}-\\d{2}-\\d{2}$')
    sample_count: StrictInt
    total: MarketActivityScalar
    change_pct: MarketActivityScalar
    ma: list[MarketActivityScalar]


class StoredActivitySeries(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    frequency: Literal['daily', 'weekly', 'monthly']
    field: Literal['volume', 'amount']
    rows: list[Row7]
    ma_availability: list[MaAvailabilityItem]


class Binding2(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    version: StrictStr
    price_object_id: ObjectId
    activity_object_id: ObjectId
    relation: Literal['same_source_object', 'different_source_objects']
    comparison: Literal['exact_available_values_match', 'instrument_and_date']


class StoredActivityRange(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    series_id: Literal[
        'sse:000001:price',
        'szse:399001:price',
        'szse:399006:price',
        'sse:000688:price',
        'cn-a-turnover',
        'cn-a-turnover-sse-szse',
    ]
    activity_id: ObjectId
    price_snapshot_id: ObjectId | None
    formula_version: Literal[
        'market-activity-calculations-v1', 'market-activity-calculations-sse-szse-v1'
    ]
    pit_grade: Literal['latest_only']
    observation_id: ObjectId
    anchor_date: StrictStr = Field(..., pattern='^\\d{4}-\\d{2}-\\d{2}$')
    calendar_version: StrictStr
    source_policy_version: StrictStr
    source_coverage: StoredDateRange
    requested_range: StoredDateRange
    returned_range: StoredDateRange | None
    calculation_input_range: StoredDateRange | None
    sources: list[MarketActivityObservedSource]
    frequency: Literal['daily', 'weekly', 'monthly']
    ma_periods: list[Literal[5, 10, 20, 30, 60, 120, 180, 250]] = Field(
        ..., max_length=8
    )
    field: Literal['volume', 'amount']
    series: StoredActivitySeries
    source_scope: StrictStr
    source_revision_relation: Literal['unknown']
    binding: Binding2 | None
    navigation_periods: list[StoredDateRange] = Field(
        ...,
        description='固定发布全覆盖的实际周期起止日，仅日期导航，不含范围外行情值。',
        max_length=3660,
        min_length=1,
    )


class Day52(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    baseline: MarketActivityScalar
    comparison: MarketActivityScalar
    sample_count: StrictInt


class Day202(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    baseline: MarketActivityScalar
    comparison: MarketActivityScalar
    sample_count: StrictInt


class Day602(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    baseline: MarketActivityScalar
    comparison: MarketActivityScalar
    sample_count: StrictInt


class Year12(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    baseline: MarketActivityScalar
    comparison: MarketActivityScalar
    sample_count: StrictInt


class Comparisons2(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    day_5: Day52
    day_20: Day202
    day_60: Day602
    year_1: Year12


class Binding3(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    version: StrictStr
    price_object_id: ObjectId
    activity_object_id: ObjectId
    relation: Literal['same_source_object', 'different_source_objects']
    comparison: Literal['exact_available_values_match']


class StoredMarketOverview(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    series_id: Literal[
        'sse:000001:price',
        'szse:399001:price',
        'szse:399006:price',
        'sse:000688:price',
        'cn-a-turnover',
        'cn-a-turnover-sse-szse',
    ]
    activity_id: ObjectId
    price_snapshot_id: ObjectId | None
    formula_version: Literal[
        'market-activity-calculations-v1', 'market-activity-calculations-sse-szse-v1'
    ]
    pit_grade: Literal['latest_only']
    observation_id: ObjectId
    anchor_date: StrictStr = Field(..., pattern='^\\d{4}-\\d{2}-\\d{2}$')
    calendar_version: StrictStr
    source_policy_version: StrictStr
    source_coverage: StoredDateRange
    requested_range: StoredDateRange
    returned_range: StoredDateRange | None
    calculation_input_range: StoredDateRange | None
    sources: list[MarketActivityObservedSource]
    series: StoredActivitySeries
    comparisons: Comparisons2 | None
    source_scope: StrictStr
    source_revision_relation: Literal['unknown']
    binding: Binding3 | None
    navigation_periods: list[StoredDateRange] = Field(
        ...,
        description='固定发布全覆盖的实际周期起止日，仅日期导航，不含范围外行情值。',
        max_length=3660,
        min_length=1,
    )


class StoredActivityView(RootModel[StoredActivityRange | StoredMarketOverview]):
    root: StoredActivityRange | StoredMarketOverview


class Value2(RootModel[StrictStr]):
    root: StrictStr = Field(
        ..., max_length=400, pattern='^-?(0|[1-9][0-9]*)(\\.[0-9]+)?$'
    )


class EtfHolderChange(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    state: Literal['increase', 'decrease', 'unchanged', 'new', 'unavailable']
    value: Value2 | None
    reason: Reason | None


class NationalRatio(RootModel[StrictStr]):
    root: StrictStr = Field(
        ..., max_length=400, pattern='^-?(0|[1-9][0-9]*)(\\.[0-9]+)?$'
    )


class NationalReason(RootModel[StrictStr]):
    root: StrictStr = Field(..., pattern='^[a-z_]{1,100}$')


class DefaultReportId(RootModel[StrictStr]):
    root: StrictStr = Field(..., pattern='^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$')


class Ratio(RootModel[StrictStr]):
    root: StrictStr = Field(
        ..., max_length=400, pattern='^-?(0|[1-9][0-9]*)(\\.[0-9]+)?$'
    )


class IdentityBasis(RootModel[StrictStr]):
    root: StrictStr = Field(..., max_length=1000, min_length=1)


class EtfReportHolder(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    subject_id: StrictStr = Field(..., pattern='^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$')
    name: StrictStr = Field(..., max_length=200, min_length=1)
    shares: StrictStr = Field(
        ..., max_length=400, pattern='^-?(0|[1-9][0-9]*)(\\.[0-9]+)?$'
    )
    ratio: Ratio | None
    identity_confirmed: StrictBool
    identity_basis: IdentityBasis | None
    identity_source_id: PublicDigest | None
    classification: Literal['included', 'excluded', 'unknown']
    classification_basis: ClassificationBasis | None
    classification_source_id: PublicDigest | None
    change: EtfHolderChange


class TotalShares(RootModel[StrictStr]):
    root: StrictStr = Field(
        ..., max_length=400, pattern='^-?(0|[1-9][0-9]*)(\\.[0-9]+)?$'
    )


class DenominatorBasis(RootModel[StrictStr]):
    root: StrictStr = Field(..., max_length=1000, min_length=1)


class TopTenShares(RootModel[StrictStr]):
    root: StrictStr = Field(
        ..., max_length=400, pattern='^-?(0|[1-9][0-9]*)(\\.[0-9]+)?$'
    )


class TopTenRatio(RootModel[StrictStr]):
    root: StrictStr = Field(
        ..., max_length=400, pattern='^-?(0|[1-9][0-9]*)(\\.[0-9]+)?$'
    )


class ComparisonReason(RootModel[StrictStr]):
    root: StrictStr = Field(..., pattern='^[a-z_]{1,100}$')


class PreviousReportId(RootModel[StrictStr]):
    root: StrictStr = Field(..., pattern='^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$')


class PreviousReportDate(RootModel[StrictStr]):
    root: StrictStr = Field(..., pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}$')


class ComparabilityBasis(RootModel[StrictStr]):
    root: StrictStr = Field(..., max_length=1000, min_length=1)


class EtfHolderReportDetail(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    id: StrictStr = Field(..., pattern='^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$')
    member_id: StrictStr = Field(..., pattern='^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$')
    label: StrictStr = Field(..., max_length=200, min_length=1)
    report_date: StrictStr = Field(..., pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}$')
    published_date: StrictStr = Field(..., pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}$')
    version: StrictStr = Field(..., pattern='^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$')
    source_id: PublicDigest
    locator: StrictStr = Field(..., max_length=1000, min_length=1)
    retrieved_at: StrictStr = Field(
        ...,
        pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\\.[0-9]{1,6})?(Z|[+-][0-9]{2}:[0-9]{2})$',
    )
    total_shares: TotalShares | None
    denominator_basis: DenominatorBasis | None
    completeness: Literal['complete', 'partial', 'unverified']
    national_ratio: NationalRatio | None
    national_reason: NationalReason | None
    rows: list[EtfReportHolder] = Field(..., max_length=10)
    top_ten_shares: TopTenShares | None
    top_ten_ratio: TopTenRatio | None
    change: EtfHolderChange
    comparison_reason: ComparisonReason | None
    previous_report_id: PreviousReportId | None
    previous_report_date: PreviousReportDate | None
    comparability_basis: ComparabilityBasis | None
    comparison_note: StrictStr = Field(..., max_length=1000, min_length=1)
    classification_note: StrictStr = Field(..., max_length=1000, min_length=1)
    sources: list[EtfSource]


class EtfHolderReport(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    schema_version: Literal['etf-holder-report-v1']
    snapshot_id: PublicDigest
    member_id: StrictStr = Field(..., pattern='^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$')
    observation_date: StrictStr = Field(..., pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}$')
    evidence_version: StrictStr = Field(
        ..., pattern='^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$'
    )
    confirmed_at: StrictStr = Field(
        ...,
        pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\\.[0-9]{1,6})?(Z|[+-][0-9]{2}:[0-9]{2})$',
    )
    confirmation: StrictStr = Field(..., max_length=1000, min_length=1)
    report: EtfHolderReportDetail


class Points(RootModel[StrictStr]):
    root: StrictStr = Field(
        ..., max_length=400, pattern='^-?(0|[1-9][0-9]*)(\\.[0-9]+)?$'
    )


class RatioReason(RootModel[StrictStr]):
    root: StrictStr = Field(..., pattern='^[a-z_]{1,100}$')


class PointsReason(RootModel[StrictStr]):
    root: StrictStr = Field(..., pattern='^[a-z_]{1,100}$')


class ChangeReason(RootModel[StrictStr]):
    root: StrictStr = Field(..., pattern='^[a-z_]{1,100}$')


class PreviousLabel(RootModel[StrictStr]):
    root: StrictStr = Field(..., max_length=200, min_length=1)


class Locator(RootModel[StrictStr]):
    root: StrictStr = Field(..., max_length=1000, min_length=1)


class DenominatorLocator(RootModel[StrictStr]):
    root: StrictStr = Field(..., max_length=1000, min_length=1)


class EtfInstitutionBasis(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    id: StrictStr = Field(..., pattern='^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$')
    label: StrictStr = Field(..., max_length=200, min_length=1)
    report_date: StrictStr = Field(..., pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}$')
    published_date: StrictStr = Field(..., pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}$')
    version: StrictStr = Field(..., pattern='^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$')
    shares: Shares | None
    source_id: PublicDigest | None
    locator: Locator | None
    total_shares: TotalShares | None
    denominator_basis: DenominatorBasis | None
    denominator_source_id: PublicDigest | None
    denominator_locator: DenominatorLocator | None


class StockLookupId(RootModel[StrictStr]):
    root: StrictStr = Field(..., pattern='^[0-9]{6}\\.(SH|SZ|BJ)$')


class StockMaterialKind(
    RootModel[Literal['prices', 'finance', 'annual', 'interim', 'capital']]
):
    root: Literal['prices', 'finance', 'annual', 'interim', 'capital']


class StockIdentity(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    id: StockLookupId
    code: StrictStr = Field(..., pattern='^[0-9]{6}$')
    market: Literal['SH', 'SZ', 'BJ']
    name: StrictStr | None
    pinyin: StrictStr | None
    kind: Literal['etf'] | None = None


class StockListQuote(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    id: StockLookupId
    date: Day
    close: StrictStr = Field(..., pattern='^[0-9]+(\\.[0-9]+)?$')
    change_pct: StrictStr | None = Field(..., pattern='^-?[0-9]+(\\.[0-9]+)?$')


class StockQuotes(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    items: list[StockListQuote] = Field(..., max_length=20)


class StockCatalog(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    items: list[StockIdentity]
    total: StrictInt = Field(..., ge=0)
    offset: StrictInt = Field(..., ge=0)
    catalog_count: StrictInt = Field(..., ge=0)
    complete: StrictBool
    updated_at: StrictStr | None
    issue: StrictStr | None
    etf_count: StrictInt | None = Field(None, ge=0)
    etf_complete: StrictBool | None = None
    etf_as_of: StrictStr | None = None


class StockFavorites(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    items: list[StockIdentity]


class StockFavoriteBody(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    selected: StrictBool


class StockDisplayValue(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    label: StrictStr
    value: StrictStr
    unit: StrictStr


class StockFilingCoverage(RootModel[Literal['partial', 'complete']]):
    root: Literal['partial', 'complete']


class PeriodsToCheckItem(RootModel[StrictStr]):
    root: StrictStr = Field(..., pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}$')


class StockMaterial(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    periods_to_check: list[PeriodsToCheckItem] | None = None
    coverage: StockFilingCoverage | None = None
    kind: StockMaterialKind
    state: Literal['missing', 'downloading', 'checking', 'ready', 'failed']
    period: StrictStr
    source: StrictStr | None
    note: StrictStr | None
    object_id: PublicDigest | None
    count: StrictInt = Field(..., ge=0)
    values: list[StockDisplayValue]


class StockDetail(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    job_active: StrictBool | None = None
    page_complete: StrictBool | None = Field(
        None, description='本次下载的五个模块全部应有字段已从 SQLite 核实可读。'
    )
    history_years: Literal[3, 5, 10] | None = None
    local_plan_id: PublicDigest | None = None
    requested_id: StockLookupId
    stock: StockIdentity
    as_of: StrictStr
    enabled: StrictBool
    reason: StrictStr | None
    plan_id: PublicDigest | None
    request_id: StrictStr | None
    materials: list[StockMaterial]


class StockFile(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    stock_id: StockLookupId
    kind: StockMaterialKind
    object_id: PublicDigest
    media_type: Literal['application/json', 'application/pdf']
    content: StrictStr


class StockDownloadBody(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    report_kind: Literal['finance', 'annual', 'interim', 'finance_index'] | None = None
    plan_id: PublicDigest


class StockCandle(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    start: StrictStr
    end: StrictStr
    open: StrictStr
    high: StrictStr
    low: StrictStr
    close: StrictStr
    volume: StrictStr
    amount: StrictStr
    ma5: StrictStr | None
    ma20: StrictStr | None
    change: StrictStr | None
    change_pct: StrictStr | None
    coverage: StrictStr


class StockPriceHistory(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    source: StrictStr
    version: StrictStr | None
    note: StrictStr
    daily: list[StockCandle]
    weekly: list[StockCandle]
    monthly: list[StockCandle]


class StockRevenueLine(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    dimension: StrictStr
    name: StrictStr
    amount: StrictStr
    pct: StrictStr | None
    page: StrictInt | None = None


class StockBusinessSourceTotals(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    product: StrictStr | None = None
    industry: StrictStr | None = None
    region: StrictStr | None = None
    business_segment: StrictStr | None = None


class Notes(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    product: StrictStr
    industry: StrictStr
    region: StrictStr


class StockBusinessReport(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    source_totals: StockBusinessSourceTotals | None = None
    net_income_breakdown: StrictBool | None = None
    kind: StrictStr
    period: StrictStr
    published: StrictStr
    version: StrictStr
    source: StrictStr
    profile: StrictStr
    profile_page: StrictInt | None
    total: StrictStr | None
    lines: list[StockRevenueLine]
    notes: Notes


class StockPeerRow(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    id: StockLookupId
    value: StrictStr | None
    rank: StrictInt | None


class StockPeerMetric(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    key: StrictStr
    date: StrictStr
    median: StrictStr | None
    rows: list[StockPeerRow]
    valid: StrictInt
    version: StrictStr


class StockPeerMember(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    source_id: StockLookupId
    stock: StockIdentity


class StockPeerIndustry(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    path: StrictStr
    observed: StrictStr
    table_period: StrictStr | None = None
    headline_count: StrictInt | None = None
    version: StrictStr
    members: list[StockPeerMember]
    metrics: list[StockPeerMetric]
    comparable_pe_period: StrictStr | None


class StockMultiple(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    key: StrictStr
    value: StrictStr | None
    base: StrictStr | None
    period: StrictStr
    published: StrictStr | None
    reason: StrictStr
    proof: StrictStr
    peer: StrictStr | None
    peer_note: StrictStr


class StockFilingLink(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    period: StrictStr = Field(..., pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}$')
    published: StrictStr = Field(..., pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}$')
    title: StrictStr
    url: StrictStr = Field(..., pattern='^https://')


class Issues(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    prices: StrictStr
    finance: StrictStr
    annual: StrictStr
    interim: StrictStr
    peers: StrictStr


class FinanceGap(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    period: StrictStr
    reason: StrictStr


class StockQuarterMethod(RootModel[Literal['披露', '复算', '估算']]):
    root: Literal['披露', '复算', '估算']


class StockQuarterPoint(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    method: StockQuarterMethod | None = None
    key: StrictStr
    quarter: StrictInt
    value: StrictStr | None
    proof: StrictStr
    reason: StrictStr


class StockQuarterSeries(RootModel[list[StockQuarterPoint]]):
    root: list[StockQuarterPoint]


class StockReportedQuarter(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    key: StrictStr
    quarter: StrictInt
    value: StrictStr
    proof: StrictStr


class StockRecent(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    items: list[StockIdentity] = Field(..., max_length=10)


class StockDefault(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    stock: StockIdentity | None


class StockPeerDownload(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    requested_id: StockLookupId
    as_of: StrictStr
    active: StrictBool
    enabled: StrictBool
    note: StrictStr
    request_id: RequestId | None


class StockDividendYield(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    value: StrictStr | None
    start: StrictStr | None
    end: StrictStr | None
    reason: StrictStr
    proof: StrictStr


class EtfDownloadRequest(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    after_close: StrictBool | None = None


class EtfQueryRow(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    date: StrictStr
    open: StrictFloat | None = None
    high: StrictFloat | None = None
    low: StrictFloat | None = None
    reported_size_cny: StrictFloat | None = None
    cumulative_nav: StrictFloat | None = None
    close: StrictFloat | None
    nav: StrictFloat | None
    shares: StrictFloat | None
    amount: StrictFloat | None
    volume: StrictFloat | None
    premium: StrictFloat | None
    size: StrictFloat | None
    change: StrictFloat | None
    flow: StrictFloat | None
    price_change: StrictFloat | None
    price_change_note: StrictStr | None = Field(
        None,
        description='场内涨跌幅的比较基数或暂时无法计算的原因。仅 etf-estimates-v3 返回。',
    )
    fund_return: StrictFloat | None
    benchmark_return: StrictFloat | None
    trade_currency: StrictStr | None = None
    nav_currency: StrictStr | None = None
    raw_change: StrictFloat | None = None
    raw_issue: StrictStr | None = None
    change_issue: StrictStr | None = None
    flow_issue: StrictStr | None = None
    conversion_status: Literal['verified', 'estimated', 'uncertain'] | None = None
    return_estimated: StrictBool | None = None
    return_issue: StrictStr | None = None


class EtfQueryMetricWindow(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    start: StrictStr
    end: StrictStr


class Periods(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    fund: EtfQueryMetricWindow | None = None
    benchmark: EtfQueryMetricWindow | None = None
    difference: EtfQueryMetricWindow | None = None
    drawdown: EtfQueryMetricWindow | None = None


class EtfQueryPerformance(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    fund: StrictFloat | None
    benchmark: StrictFloat | None
    difference: StrictFloat | None
    drawdown: StrictFloat | None
    fund_estimated: StrictBool | None = None
    periods: Periods | None = None
    difference_estimated: StrictBool | None = None
    drawdown_estimated: StrictBool | None = None


class LatestComplete(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    start: StrictStr
    end: StrictStr
    value: StrictFloat
    currency: StrictStr
    estimated: StrictBool


class EtfQueryTotal(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    latest_complete: LatestComplete | None = None
    days: StrictInt
    value: StrictFloat | None
    start: StrictStr | None = None
    end: StrictStr | None = None
    base_date: StrictStr | None = None
    valid_days: StrictInt | None = None
    gaps: list[StrictStr] | None = None
    status: (
        Literal[
            'covered', 'missing_input', 'history_incomplete', 'partial', 'incompatible'
        ]
        | None
    ) = None
    estimated_dates: list[StrictStr] | None = None
    currency: StrictStr | None = None


class EtfQueryLabel(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    name: StrictStr
    value: StrictStr


class EtfQueryWeight(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    name: StrictStr
    weight: StrictFloat | None


class EtfQueryPosition(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    rank: StrictInt | None = Field(None, ge=1)
    name: StrictStr
    code: StrictStr
    group: StrictStr
    weight: StrictFloat | None
    sector: StrictStr | None


class EtfReportFieldSource(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    field: Literal[
        'positions', 'assets', 'industries', 'personal', 'institution', 'shares'
    ]
    period: StrictStr
    public: StrictStr
    source: StrictStr


class EtfQueryPortfolio(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    field_sources: list[EtfReportFieldSource] | None = None
    period: StrictStr
    public: StrictStr
    source: StrictStr
    note: StrictStr
    positions: list[EtfQueryPosition]
    assets: list[EtfQueryWeight]
    industries: list[EtfQueryWeight]
    top_weight: StrictFloat | None


class EtfQueryHolders(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    field_sources: list[EtfReportFieldSource] | None = None
    period: StrictStr
    public: StrictStr
    source: StrictStr
    institution: StrictFloat | None
    personal: StrictFloat | None
    shares: StrictFloat | None
    points: StrictFloat | None
    change: StrictFloat | None


class EtfQueryNotice(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    date: StrictStr
    public: StrictStr
    title: StrictStr
    source: StrictStr


class LatestRows(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    quote: EtfQueryRow | None = None
    shares: EtfQueryRow | None = None
    flow: EtfQueryRow | None = None


class EtfManagerCoverageReason(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    code: Literal[
        'source_not_connected',
        'mapping_missing',
        'request_failed',
        'not_published',
        'history_incomplete',
        'not_checked',
        'covered',
    ]
    dates: list[StrictStr]


class EtfNavHistoryRow(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    date: StrictStr
    source: StrictStr
    nav: StrictFloat
    cumulative_nav: StrictFloat | None
    nav_currency: StrictStr | None
    premium: StrictFloat | None
    size: StrictFloat | None
    shares: StrictFloat | None
    raw_change: StrictFloat | None
    change: StrictFloat | None
    flow: StrictFloat | None
    flow_issue: StrictStr | None
    conversion_status: Literal['verified', 'estimated', 'uncertain'] | None = None


class EtfNavHistory(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    total: StrictInt = Field(..., ge=0)
    page: StrictInt = Field(..., ge=1)
    pages: StrictInt = Field(..., ge=0)
    latest: EtfNavHistoryRow | None
    rows: list[EtfNavHistoryRow] = Field(..., max_length=10)


class EtfDownloadIssue(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    asset: StockLookupId
    kind: StrictStr
    source: StrictStr
    first: Day
    last: Day
    stage: StrictStr
    code: Literal[
        'source_not_connected',
        'mapping_missing',
        'request_failed',
        'save_failed',
        'interrupted',
        'not_published',
        'missing_input',
        'history_incomplete',
        'inapplicable',
    ]
    reason: StrictStr


class Result(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    name: StrictStr = Field(..., max_length=80)
    state: Literal['success', 'no_new_data', 'failed']
    message: StrictStr = Field(..., max_length=400)
    updated_dates: list[Day]


class OverviewRun(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    request_id: RequestId
    instance_id: PublicInstanceId
    config_id: PublicDigest
    state: Literal['running', 'completed', 'failed', 'unknown']
    stage: StrictStr = Field(..., max_length=120)
    results: list[Result] = Field(..., max_length=6)


class DataConsoleCoverage(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    first: Day | None
    last: Day | None
    gaps: list[Day]
    issue: StrictStr
    count: StrictInt
    paused: StrictBool


class Materials(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    price: DataConsoleCoverage | None = None
    shares: DataConsoleCoverage | None = None
    finance: DataConsoleCoverage | None = None
    nav: DataConsoleCoverage | None = None
    holdings: DataConsoleCoverage | None = None


class DataConsoleAsset(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    id: StockLookupId
    name: StrictStr
    kind: Literal['stock', 'etf']
    saved_at: SavedAt | None
    cached: StrictBool
    materials: Materials


class DataConsoleItem(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    asset: StockLookupId
    name: StrictStr
    kind: DataConsoleKind
    status: Literal['queued', 'running', 'updated', 'current', 'failed', 'paused']
    note: StrictStr
    dates: list[Day]
    reused: StrictInt | None = None
    used: StrictInt


class DataConsoleRun(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    id: RequestId
    title: StrictStr
    started: StrictStr = Field(..., pattern='^\\d{4}-\\d{2}-\\d{2}T')
    certificate: Certificate | None
    items: list[DataConsoleItem]
    used: StrictInt
    active: StrictBool
    retry: StrictBool
    waiting: StrictBool


class DataConsoleSnapshot(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    day: Day
    disk_bytes: StrictInt | None
    disk_at: DiskAt | None
    certificates: list[DataConsoleCertificate]
    certificate_notice: StrictStr
    legacy_used: StrictInt
    assets: list[DataConsoleAsset]
    runs: list[DataConsoleRun]
    inventory_pending: StrictBool | None = Field(
        None,
        description='仅 quick=1 冷启动时可返回。清单只含首批已核实的标的，须随后完整读取，再计数或开启更新。',
    )


class DataConsolePriceWindow(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    asset: StockLookupId
    name: StrictStr
    kind: Literal['price', 'shares']
    first: Day
    last: Day
    missing: list[Day]
    earlier: StrictInt


class DataConsolePreview(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    scope_notes: list[StrictStr] | None = Field(
        None,
        description='console-scope-v1 客户端可见的更新范围说明，包括财报分表、净值、持仓及不在当前挂牌目录的 ETF 跳过原因',
    )
    price_windows: list[DataConsolePriceWindow] | None = None
    assets: StrictInt
    items: StrictInt
    estimated: StrictInt
    preview_id: ObjectId
    certificate: Certificate1 | None
    legacy_used: StrictInt


class DataConsoleRequest1(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    retry: RequestId


class DataConsoleRequest2(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    asset: StockLookupId | None
    preview_id: ObjectId
    price_scope: Literal['daily', 'history'] | None = None
    kinds: list[DataConsoleKind] = Field(..., max_length=5, min_length=1)


class DataConsoleRequest(RootModel[DataConsoleRequest1 | DataConsoleRequest2]):
    root: DataConsoleRequest1 | DataConsoleRequest2


class DataConsoleAccepted(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    id: RequestId


class Ready(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    status: Literal['ready']
    service_id: Literal['thewolf-local-service']
    service_version: StrictStr = Field(..., min_length=1)
    contract_version: Literal['4.0.0']
    contract_sha256: PublicDigest
    instance_id: PublicInstanceId
    data_scope_id: PublicDigest
    config_id: PublicDigest
    identity_format: Literal['wolf-config-v2']


class IndexSeriesPolicy(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    feature_version: Literal['index-series-v2']
    catalog_version: Literal['index-catalog-v1']
    calendar_version: Literal[
        'cn-indices-sse-szse-2023-2026-v1', 'cn-indices-sse-szse-2016-2026-v2'
    ]
    window_years: Literal[3, 5, 10]
    source_policy_versions: list[IndexSeriesSourcePolicy] = Field(
        ..., max_length=3, min_length=2
    )
    network: IndexSeriesNetworkPolicy
    periodic: OverviewPeriodicPolicy | None = None


class IndexSeriesReady(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    status: Literal['ready']
    service_id: Literal['thewolf-local-service']
    service_version: StrictStr = Field(..., min_length=1)
    contract_version: Literal['4.0.0']
    contract_sha256: PublicDigest
    instance_id: PublicInstanceId
    data_scope_id: PublicDigest
    config_id: PublicDigest
    identity_format: Literal['wolf-index-config-v2']
    feature_version: Literal['index-series-v2']
    write_indices: list[IndexSeriesId] = Field(..., max_length=6)
    startup_indices: list[IndexSeriesId] = Field(..., max_length=6)
    policy: IndexSeriesPolicy


class MarketActivityEvidence(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    series_id: Literal[
        'sse:000001:price',
        'szse:399001:price',
        'szse:399006:price',
        'sse:000688:price',
        'cn-a-turnover',
        'cn-a-turnover-sse-szse',
    ]
    activity_id: ObjectId
    object_id: ObjectId
    source: StrictStr
    url: StrictStr
    published_at: None
    content_base64: StrictStr
    byte_length: StrictInt
    price_snapshot_id: ObjectId | None
    observations: list[MarketActivityObservation] = Field(..., min_length=1)


class MarketActivityReady(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    service_id: Literal['thewolf-local-service']
    service_version: StrictStr = Field(..., min_length=1)
    contract_version: Literal['4.0.0']
    contract_sha256: PublicDigest
    data_scope_id: PublicDigest
    identity_format: Literal['wolf-activity-config-v1']
    feature_version: Literal['market-activity-v1']
    config_id: PublicDigest
    price_index_config_id: PublicDigest
    activity_scope_id: PublicDigest
    series: list[
        Literal[
            'sse:000001:price',
            'szse:399001:price',
            'szse:399006:price',
            'sse:000688:price',
            'cn-a-turnover',
            'cn-a-turnover-sse-szse',
        ]
    ]
    write_series: list[
        Literal[
            'sse:000001:price',
            'szse:399001:price',
            'szse:399006:price',
            'sse:000688:price',
            'cn-a-turnover',
            'cn-a-turnover-sse-szse',
        ]
    ]
    startup_series: list[
        Literal[
            'sse:000001:price',
            'szse:399001:price',
            'szse:399006:price',
            'sse:000688:price',
            'cn-a-turnover',
            'cn-a-turnover-sse-szse',
        ]
    ] = Field(..., max_length=6)
    blocked_series: list[BlockedSery]
    policy: MarketActivityPolicy
    instance_id: PublicInstanceId
    status: Literal['ready']
    market_anchor_date: StrictStr = Field(..., pattern='^\\d{4}-\\d{2}-\\d{2}$')
    market_anchors: MarketActivityAnchors | None = None


class MarketActivityIndexSnapshot(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    schema_version: Literal['activity-facts-v1']
    series_id: Literal[
        'sse:000001:price',
        'szse:399001:price',
        'szse:399006:price',
        'sse:000688:price',
        'cn-a-turnover',
    ]
    activity_id: ObjectId
    price_snapshot_id: ObjectId | None
    anchor_date: StrictStr = Field(..., pattern='^\\d{4}-\\d{2}-\\d{2}$')
    window: IndexSeriesWindow
    calendar_version: StrictStr
    calendar_dates: list[CalendarDate]
    source_policy_version: StrictStr
    parser_version: StrictStr
    pit_grade: Literal['latest_only']
    currency: Literal['CNY']
    source_scope: StrictStr
    source_revision_relation: Literal['unknown']
    source_revision_id: None
    binding: Binding | None
    sources: list[Source3]
    rows: list[Row2]
    completion_basis: IndexSeriesCompletionBasis
    observations: list[MarketActivityObservation] = Field(..., min_length=1)


class MarketActivityMarketSnapshot(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    schema_version: Literal['activity-facts-v1']
    series_id: Literal[
        'sse:000001:price',
        'szse:399001:price',
        'szse:399006:price',
        'sse:000688:price',
        'cn-a-turnover',
    ]
    activity_id: ObjectId
    price_snapshot_id: ObjectId | None
    anchor_date: StrictStr = Field(..., pattern='^\\d{4}-\\d{2}-\\d{2}$')
    window: IndexSeriesWindow
    calendar_version: StrictStr
    calendar_dates: list[CalendarDate]
    source_policy_version: StrictStr
    parser_version: StrictStr
    pit_grade: Literal['latest_only']
    currency: Literal['CNY']
    source_scope: StrictStr
    source_revision_relation: Literal['unknown']
    source_revision_id: None
    binding: Binding1 | None
    sources: list[Source3]
    rows: list[Row4]
    completion_basis: IndexSeriesCompletionBasis | ThreeMarketCompletionBasis
    market_calendars: MarketCalendars
    observations: list[MarketActivityObservation] = Field(..., min_length=1)


class OverviewUpdateStatus(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    revision: StrictInt
    state: Literal['idle', 'running', 'failed', 'blocked']
    reason: StrictStr | None = Field(..., max_length=100, pattern='^[a-z_]+$')
    market_anchor_date: StrictStr = Field(..., pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}$')
    server_day: StrictStr = Field(..., pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}$')
    next_check_at: StrictStr = Field(
        ..., pattern='^\\d{4}-\\d{2}-\\d{2}T\\d{2}:\\d{2}:\\d{2}\\+08:00$'
    )
    resume_at: StrictStr | None = Field(
        ..., pattern='^\\d{4}-\\d{2}-\\d{2}T\\d{2}:\\d{2}:\\d{2}\\+08:00$'
    )
    daily: OverviewBudgetCounter
    monthly: OverviewBudgetCounter
    reserved: OverviewBudgetCounter
    warning: StrictBool
    daily_resets_at: StrictStr = Field(
        ..., pattern='^\\d{4}-\\d{2}-\\d{2}T\\d{2}:\\d{2}:\\d{2}\\+08:00$'
    )
    monthly_resets_at: StrictStr = Field(
        ..., pattern='^\\d{4}-\\d{2}-\\d{2}T\\d{2}:\\d{2}:\\d{2}\\+08:00$'
    )
    market_anchors: MarketActivityAnchors | None = None


class IndexSeriesDescriptor(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    endpoint: StrictStr = Field(..., min_length=1)
    service_id: Literal['thewolf-local-service']
    service_version: StrictStr = Field(..., min_length=1)
    contract_version: Literal['4.0.0']
    contract_sha256: PublicDigest
    data_scope_id: PublicDigest
    config_id: PublicDigest
    identity_format: Literal['wolf-index-config-v2']
    feature_version: Literal['index-series-v2']
    write_indices: list[IndexSeriesId] = Field(..., max_length=6)
    startup_indices: list[IndexSeriesId] = Field(..., max_length=6)
    policy: IndexSeriesPolicy


class EtfMemberPoint(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    metrics: EtfMetrics
    source_ids: list[PublicDigest]
    adjustment_detail: EtfAdjustmentDetail | None


class EtfInstitutionSummary(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    shares: Shares | None
    ratio: Ratio | None
    points: Points | None
    change_rate: ChangeRate | None
    ratio_reason: RatioReason | None
    points_reason: PointsReason | None
    change_reason: ChangeReason | None
    previous_report_id: PreviousReportId | None
    previous_report_date: PreviousReportDate | None
    previous_label: PreviousLabel | None
    source_id: PublicDigest | None
    locator: Locator | None
    total_shares: TotalShares | None
    denominator_basis: DenominatorBasis | None
    denominator_source_id: PublicDigest | None
    denominator_locator: DenominatorLocator | None
    previous: EtfInstitutionBasis | None


class StockFinancialValue(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    key: StrictStr
    value: StrictStr | None
    reason: StrictStr
    proof: StrictStr
    quarter: StrictStr | None
    quarter_reason: StrictStr
    quarter_proof: StrictStr
    quarter_method: StockQuarterMethod | None = None
    yoy: StrictStr | None
    yoy_reason: StrictStr


class StockFinancialReport(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    period: StrictStr
    published: StrictStr
    version: StrictStr | None
    metrics: list[StockFinancialValue]
    quarter_series: StockQuarterSeries | None = None
    reported_quarters: list[StockReportedQuarter]
    ttm_parent: StrictStr | None = None
    ttm_sales: StrictStr | None = None
    disclosure: StrictStr | None = None


class StockValuation(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    a_share_cap: StrictStr | None = None
    a_share_note: StrictStr | None = None
    date: StrictStr | None
    close: StrictStr | None
    shares: StrictStr | None
    share_note: StrictStr
    cap: StrictStr | None
    cap_note: StrictStr
    items: list[StockMultiple]
    dividend: StockDividendYield | None = None


class StockResearch(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    filings: list[StockFilingLink] | None = None
    requested_id: StockLookupId
    prices: StockPriceHistory
    business: list[StockBusinessReport]
    finance: list[StockFinancialReport]
    peers: StockPeerIndustry | None
    valuation: StockValuation
    issues: Issues
    finance_gaps: list[FinanceGap] | None = None


class EtfManagerDataTypeCoverage(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    kind: Literal['nav', 'cumulative_nav', 'dividend', 'split', 'pcf']
    label: StrictStr
    summary: StrictStr
    count: StrictInt = Field(..., ge=0)
    first: StrictStr | None
    last: StrictStr | None
    reasons: list[EtfManagerCoverageReason]


class EtfDownloadResult(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    state: Literal['updated', 'current', 'partial', 'failed', 'interrupted']
    saved: StrictInt | None = Field(None, ge=0)
    issues: list[EtfDownloadIssue] | None = None


class MarketActivitySnapshot(
    RootModel[
        MarketActivityIndexSnapshot
        | MarketActivityMarketSnapshot
        | MarketActivityTwoMarketSnapshot
    ]
):
    root: (
        MarketActivityIndexSnapshot
        | MarketActivityMarketSnapshot
        | MarketActivityTwoMarketSnapshot
    )


class MarketActivityCombinedView(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    current: MarketActivityCurrent
    snapshot: MarketActivitySnapshot
    calculations: CompactActivityCalculations


class EtfHolderSummary(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    id: StrictStr = Field(..., pattern='^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$')
    label: StrictStr = Field(..., max_length=200, min_length=1)
    report_date: StrictStr = Field(..., pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}$')
    published_date: StrictStr = Field(..., pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}$')
    version: StrictStr = Field(..., pattern='^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$')
    national_ratio: NationalRatio | None
    national_reason: NationalReason | None
    completeness: Literal['complete', 'partial', 'unverified']
    institution: EtfInstitutionSummary | None = None


class EtfHolderCatalog(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    reports: list[EtfHolderSummary]
    default_report_id: DefaultReportId | None
    reason: Literal['no_public_report'] | None


class EtfQueryJob(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    active: StrictBool
    after_close: StrictBool | None = None
    attempted: StrictBool
    note: StrictStr
    result: EtfDownloadResult | None = None


class EtfManagerCoverage(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    company: StrictStr | None
    source: StrictStr | None
    start: StrictStr
    end: StrictStr
    fields: list[EtfManagerDataTypeCoverage]


class EtfMemberView(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    id: StrictStr = Field(..., pattern='^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$')
    code: StrictStr = Field(..., pattern='^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$')
    name: StrictStr = Field(..., max_length=200, min_length=1)
    manager: StrictStr = Field(..., max_length=200, min_length=1)
    exchange: StrictStr = Field(..., max_length=200, min_length=1)
    tracking_index: StrictStr = Field(..., max_length=200, min_length=1)
    index_id: IndexId | None
    group: StrictStr = Field(..., max_length=80, min_length=1)
    enabled_date: StrictStr = Field(..., pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}$')
    disabled_date: DisabledDate | None
    basis: EtfBasis
    group_id: PublicDigest
    active: StrictBool
    admission: EtfAdmission | None
    reason: Reason | None
    metrics: EtfMetrics
    amount_5: Amount5 | None
    amount_20: Amount20 | None
    series: list[EtfMemberPoint]
    input_basis: Literal['posthoc_inputs']
    input_version: PublicDigest
    input_selected_at: StrictStr = Field(
        ...,
        pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\\.[0-9]{1,6})?(Z|[+-][0-9]{2}:[0-9]{2})$',
    )
    holder_reports: EtfHolderCatalog
    amount_60: Amount60 | None = None
    daily_sources: list[DailySource] | None = None


class EtfView(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    schema_version: Literal['etf-flow-view-v3']
    snapshot_id: PublicDigest
    formula_version: Literal['etf-flow-v1']
    mode: Literal['current']
    end: StrictStr = Field(..., pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}$')
    period: Literal[20, 60, 120, 260]
    group_id: PublicDigest | None
    selection_at: StrictStr = Field(
        ...,
        pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\\.[0-9]{1,6})?(Z|[+-][0-9]{2}:[0-9]{2})$',
    )
    selected_member_ids: list[SelectedMemberId]
    pool_version: StrictStr = Field(..., pattern='^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$')
    rule_version: StrictStr = Field(..., pattern='^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$')
    input_version: PublicDigest
    calculated_at: StrictStr = Field(
        ...,
        pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\\.[0-9]{1,6})?(Z|[+-][0-9]{2}:[0-9]{2})$',
    )
    server_day: StrictStr = Field(..., pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}$')
    groups: list[EtfGroup]
    members: list[EtfMemberView]
    summary: EtfSummary
    series: list[EtfPoint]
    disclosures: list[EtfDisclosure]
    events: list[EtfEvent]
    sources: list[EtfSource]
    context: EtfContext
    data_status: EtfDataStatus
    rule: EtfRule
    pool: EtfPool
    daily_end: Day | None = None


class EtfQueryView(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    reports_pending: StrictBool | None = Field(
        None,
        description='仅 quick=1 时可返回。旧报告的分红证据仍需解析，依赖它的涨跌幅和跟踪收益留空。以相同参数去掉 quick 重读完整结果。',
    )
    latest_rows: LatestRows | None = None
    stock_holdings_status: Literal['none_held', 'inapplicable'] | None = None
    stock: StockIdentity
    as_of: StrictStr
    latest: StrictStr
    dates: list[StrictStr]
    trade_date: StrictStr | None
    job: EtfQueryJob
    issues: list[StrictStr]
    profile: list[EtfQueryLabel]
    rows: list[EtfQueryRow]
    totals: list[EtfQueryTotal]
    performance: EtfQueryPerformance
    benchmark_name: StrictStr | None
    currency: StrictStr | None
    periods: list[StrictStr]
    portfolio: EtfQueryPortfolio | None
    holders: EtfQueryHolders | None
    notices: list[EtfQueryNotice]
    manager_coverage: EtfManagerCoverage | None = None
    nav_history: EtfNavHistory | None = None
