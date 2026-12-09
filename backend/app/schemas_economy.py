"""Response schemas for the Economic Intelligence API (/api/v1/economy).

Nested indicator blocks share one shape (``EconIndicator``); everything a number needs for verification
(unit, price basis, base year, nature of the value, source) travels with it.
"""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict


class _Open(BaseModel):
    model_config = ConfigDict(extra="allow")


class EconIndicator(_Open):
    id: str
    name: str
    short_name: str
    description: str
    unit: str
    category_id: str | None
    granularity: str
    aggregation: str
    higher_is: str
    value_kind: str
    value_kind_label: str
    price_basis: str | None
    base_year: str | None
    reference_period: str | None
    breakdown: dict[str, Any]
    comparability_key: str
    dataset_id: str
    dataset_title: str | None
    provider: str | None
    source_url: str | None
    license_name: str | None


class LevelCoverage(_Open):
    regions: int
    records: int
    first: datetime
    last: datetime
    first_label: str | None = None
    last_label: str | None = None


class EconIndicatorWithCoverage(EconIndicator):
    coverage: dict[str, LevelCoverage]
    levels: list[str]


class CategoryOut(_Open):
    id: str
    name: str
    description: str
    indicator_count: int
    levels_with_data: list[str]
    families: dict[str, int]


class ProvenanceOut(_Open):
    indicator: EconIndicator
    dataset: dict[str, Any]
    source: dict[str, Any]
    methodology: str | None
    source_table: str | None
    reporting_periods: list[str]
    latest_source_period: str | None
    last_updated: datetime | None
    version: dict[str, Any] | None
    coverage: dict[str, dict[str, Any]]
    geographic_resolution: list[str]
    unavailable_levels: list[str]
    revision_stages: dict[str, int]
    unit: str
    price_basis: str | None
    base_year: str | None
    value_kind: str
    value_kind_label: str


class DistributionItem(_Open):
    region_id: str
    name: str
    state_id: str | None
    state_name: str | None
    value: float
    rank: int
    revision: str | None
    notes: list[str]


class DistributionOut(_Open):
    indicator: EconIndicator
    level: str
    period: datetime | None
    period_label: str | None
    periods: list[dict[str, Any]]
    items: list[DistributionItem]
    stats: dict[str, Any]
    national: dict[str, Any] | None
    coverage: dict[str, int]
    status: Literal["ok", "unavailable_at_level", "period_not_found"]


class ProfileCard(_Open):
    indicator: EconIndicator
    status: Literal["available", "unavailable_at_level", "no_data_for_region"]


class ProfileCategory(_Open):
    id: str
    name: str
    description: str
    available: int
    cards: list[ProfileCard]


class ProfileOut(_Open):
    region: dict[str, Any]
    breadcrumbs: list[dict[str, Any]]
    headline: list[ProfileCard]
    categories: list[ProfileCategory]
    district_note: dict[str, Any] | None
    children: list[dict[str, Any]]


class SectorsOut(_Open):
    region_id: str
    status: str
    periods: list[str]


class ObservationOut(_Open):
    region_id: str
    region_name: str
    level: str
    period_start: datetime
    period_end: datetime
    period_label: str
    value: float
    unit: str
    quality_flag: str
    status: str
    revision: str | None
    dataset_version_id: int | None
    notes: list[str]


class ObservationsPage(_Open):
    indicator: EconIndicator
    items: list[ObservationOut]
    total: int
    page: int
    page_size: int


class ComparePanel(_Open):
    indicator: EconIndicator
    status: Literal["ok", "caution", "blocked"]
    reasons: list[str]
    cautions: list[str]
    notes: list[str] = []
    excluded: list[dict[str, Any]]
    series: list[dict[str, Any]]
    latest_common_period: str | None
    latest: list[dict[str, Any]]
    disclosure: dict[str, Any]


class EconCompareOut(_Open):
    regions: list[dict[str, Any]]
    mode: str
    panels: list[ComparePanel]
    cross_indicator_notes: list[str]
    sectors: dict[str, Any] | None = None


class AvailabilityRow(_Open):
    key: str
    family: str
    category: str
    indicators: list[str]
    source: str
    source_url: str | None
    levels: list[str]
    frequency: str
    unit: str
    access: str
    status: Literal["integrated", "partial", "not_integrated", "not_ingested"]
    limitations: str
    available_years: str | None
    regions_with_data: dict[str, int]
    records: int


class EconOverviewOut(_Open):
    kpis: list[dict[str, Any]]
    per_capita: dict[str, Any] | None
    growth: dict[str, Any] | None
    unemployment: dict[str, Any] | None
    poverty: dict[str, Any] | None
    sectors: dict[str, Any] | None
    datasets: list[dict[str, Any]]
    coverage: dict[str, int]
    indicator_count: int
    notes: list[str]
