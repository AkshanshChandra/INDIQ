"""Pydantic request/response schemas for the public API."""

from datetime import date, datetime
from typing import Any, Generic, Literal, TypeVar

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, HttpUrl

T = TypeVar("T")


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int


class ErrorBody(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorBody


# ---------------------------------------------------------------- catalogue
class SourceOut(ORM):
    id: str
    name: str
    provider: str
    homepage_url: str
    access_method: str
    requires_credentials: bool
    status: str
    status_detail: str | None
    terms_notes: str | None


class IndicatorOut(ORM):
    id: str
    dataset_id: str
    name: str
    short_name: str
    description: str
    unit: str
    comparability_key: str
    granularity: str
    aggregation: str
    higher_is: str
    geographic_levels: list[str]
    methodology: str | None
    # Economic metadata (None for indicators outside the Economic Intelligence module)
    category_id: str | None = None
    price_basis: str | None = None
    base_year: str | None = None
    value_kind: str = "observed"
    reference_period: str | None = None
    breakdown: dict[str, Any] = {}
    source_table: str | None = None


class QualityComponent(BaseModel):
    key: str
    label: str
    value: float
    weight: float
    detail: str


class QualityOut(BaseModel):
    score: float | None
    grade: str | None
    components: list[QualityComponent] = []
    not_applicable: list[str] = []
    disclaimer: str


class DatasetSummary(ORM):
    id: str
    title: str
    summary: str
    category: str
    tags: list[str]
    provider: str
    source_id: str
    license_name: str
    update_frequency: str
    geographic_levels: list[str]
    source_format: str
    export_formats: list[str]
    integration_status: str
    temporal_start: date | None
    temporal_end: date | None
    record_count: int
    region_count: int
    last_ingested_at: datetime | None
    last_source_update_at: datetime | None
    quality_score: float | None = None
    quality_grade: str | None = None


class DatasetDetail(DatasetSummary):
    description: str
    source_url: str
    license_url: str | None
    attribution: str
    citation: str | None
    methodology: str | None
    caveats: list[str]
    schema_fields: list[dict[str, Any]]
    state_coverage: list[str]
    first_collected_at: datetime | None
    expected_update_days: float | None
    quality: QualityOut | None
    source: SourceOut
    indicators: list[IndicatorOut]


class VersionOut(ORM):
    id: int
    version_number: int
    created_at: datetime
    source_checksum: str | None
    records_total: int
    records_inserted: int
    records_updated: int
    temporal_start: date | None
    temporal_end: date | None
    validation: dict[str, Any]
    notes: str | None
    ingestion_job_id: int | None


class RecordOut(BaseModel):
    indicator_id: str
    region_id: str | None
    region_name: str | None
    station: str | None
    period_start: datetime
    period_end: datetime
    granularity: str
    value: float | None
    unit: str
    quality_flag: str
    attributes: dict[str, Any]


# ---------------------------------------------------------------- regions
class RegionOut(ORM):
    id: str
    name: str
    level: str
    parent_id: str | None
    state_id: str | None
    iso_code: str | None
    area_km2: float | None
    lon: float | None = None
    lat: float | None = None


class RegionDetail(RegionOut):
    census_2011_code: str | None
    name_variants: list[str]
    attributes: dict[str, Any]
    parent: RegionOut | None
    state: RegionOut | None
    children_count: int
    has_boundary: bool
    station_count: int


class SeriesPoint(BaseModel):
    t: datetime
    value: float | None
    n: int | None = None
    flag: str | None = None


class RegionIndicatorOut(BaseModel):
    indicator: IndicatorOut
    dataset_title: str
    latest_value: float | None
    latest_period: datetime | None
    granularity: str
    resolved_region_id: str
    note: str | None
    sparkline: list[SeriesPoint]


class SeriesOut(BaseModel):
    region_id: str
    resolved_region_id: str
    indicator: IndicatorOut
    note: str | None
    points: list[SeriesPoint]


# ---------------------------------------------------------------- explore / compare
class LegendBin(BaseModel):
    min: float
    max: float
    label: str
    color_index: int


class MapValuesOut(BaseModel):
    indicator: IndicatorOut
    level: str
    period: datetime | None
    periods: list[datetime]
    values: dict[str, float]
    counts: dict[str, int] = {}
    legend: list[LegendBin]
    legend_kind: Literal["sequential", "categorical"]
    coverage: dict[str, int]
    note: str | None


class ChoroplethStats(BaseModel):
    min: float | None
    max: float | None
    mean: float | None
    count: int


class ChoroplethOut(MapValuesOut):
    """Map values plus what the numbers mean (value_type), how they are classed, and data-quality flags."""

    requested_date: datetime | None = None
    flags: dict[str, str] = {}
    stats: ChoroplethStats
    classification: Literal["quantile", "cpcb_categories"]
    value_type: str
    measurement: str


class GeoIndicator(BaseModel):
    id: str
    name: str
    short_name: str
    unit: str
    granularity: str
    dataset_id: str
    dataset_title: str
    provider: str
    license_name: str
    levels: list[str]
    has_points: bool
    value_type: str
    measurement: str
    periods: int
    first_period: datetime | None
    last_period: datetime | None
    observations: int
    higher_is: str


class GeoLayerGroup(BaseModel):
    id: str
    label: str
    available: bool
    reason: str | None = None
    indicators: list[GeoIndicator]


class GeoIndicatorsOut(BaseModel):
    groups: list[GeoLayerGroup]


class CompareSeries(BaseModel):
    region: RegionOut
    resolved_region_id: str | None
    note: str | None
    points: list[SeriesPoint]
    summary: dict[str, float | None]


class CompareIndicator(BaseModel):
    indicator: IndicatorOut
    comparable: bool
    issues: list[str]
    series: list[CompareSeries]


class CompareOut(BaseModel):
    regions: list[RegionOut]
    indicators: list[CompareIndicator]
    start: datetime | None
    end: datetime | None
    generated_at: datetime


class SaveComparisonIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    region_ids: list[str] = Field(min_length=1, max_length=6)
    indicator_ids: list[str] = Field(min_length=1, max_length=8)
    config: dict[str, Any] = {}


class SavedComparisonOut(ORM):
    slug: str
    title: str
    region_ids: list[str]
    indicator_ids: list[str]
    config: dict[str, Any]
    created_at: datetime


# ---------------------------------------------------------------- insights / search / ops
class InsightOut(ORM):
    id: str = Field(validation_alias=AliasChoices("fingerprint", "id"))
    rule: str
    title: str
    summary: str
    kind: str
    direction: str | None
    indicator_id: str
    dataset_id: str
    region_id: str | None
    region_name: str | None = None
    related_region_ids: list[str]
    period_start: date
    period_end: date
    magnitude: float
    evidence: dict[str, Any]
    method: str
    generated_at: datetime


class SearchHit(BaseModel):
    type: Literal["region", "dataset", "indicator", "insight"]
    id: str
    title: str
    subtitle: str | None
    href: str
    score: float


class SearchOut(BaseModel):
    query: str
    groups: dict[str, list[SearchHit]]


class JobOut(ORM):
    id: int
    adapter: str
    trigger: str
    status: str
    params: dict[str, Any]
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    attempts: int
    stats: dict[str, Any]
    error: str | None


class JobLogOut(ORM):
    created_at: datetime
    level: str
    message: str
    context: dict[str, Any]


class JobDetail(JobOut):
    logs: list[JobLogOut]


class JobCreate(BaseModel):
    adapter: str = Field(pattern=r"^[a-z0-9-]{2,40}$")
    params: dict[str, Any] = {}


class UploadMeta(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    provider: str = Field(min_length=2, max_length=200)
    source_url: HttpUrl
    license_name: str = Field(min_length=2, max_length=160)
    indicator_name: str = Field(min_length=2, max_length=120)
    unit: str = Field(default="", max_length=32)
    category: str = Field(default="other", pattern=r"^[a-z-]{2,40}$")
    summary: str | None = Field(default=None, max_length=280)
    methodology: str | None = Field(default=None, max_length=2000)


class OverviewOut(BaseModel):
    datasets_integrated: int
    datasets_total: int
    sources: int
    sources_active: int
    regions: dict[str, int]
    records: int
    stations: int
    categories: list[dict[str, Any]]
    coverage: list[dict[str, Any]]
    activity: list[dict[str, Any]]
    latest_versions: list[dict[str, Any]]
    insights: int
    generated_at: datetime
