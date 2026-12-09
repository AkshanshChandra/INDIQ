"""The dataset catalogue: sources, datasets, versions and indicators."""

from datetime import date, datetime

from sqlalchemy import (
    ARRAY,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, utcnow


class DatasetSource(TimestampMixin, Base):
    """An upstream publisher/endpoint (CPCB feed, IMD gridded archive, ...)."""

    __tablename__ = "dataset_sources"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    provider: Mapped[str] = mapped_column(String(200), nullable=False)
    homepage_url: Mapped[str] = mapped_column(Text, nullable=False)
    access_method: Mapped[str] = mapped_column(String(32), nullable=False)  # api | feed | download | manual
    requires_credentials: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # active | needs_credentials | unavailable | disabled
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)
    status_detail: Mapped[str | None] = mapped_column(Text)
    terms_notes: Mapped[str | None] = mapped_column(Text)

    datasets: Mapped[list["Dataset"]] = relationship(back_populates="source")


class Dataset(TimestampMixin, Base):
    __tablename__ = "datasets"

    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    source_id: Mapped[str] = mapped_column(ForeignKey("dataset_sources.id", ondelete="RESTRICT"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    tags: Mapped[list[str]] = mapped_column(ARRAY(String(48)), default=list, nullable=False)
    provider: Mapped[str] = mapped_column(String(200), nullable=False)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    license_name: Mapped[str] = mapped_column(String(160), nullable=False)
    license_url: Mapped[str | None] = mapped_column(Text)
    attribution: Mapped[str] = mapped_column(Text, nullable=False)
    citation: Mapped[str | None] = mapped_column(Text)
    update_frequency: Mapped[str] = mapped_column(String(32), nullable=False)  # hourly | daily | monthly | annual | decennial | static
    expected_update_days: Mapped[float | None] = mapped_column(Float)
    geographic_levels: Mapped[list[str]] = mapped_column(ARRAY(String(16)), default=list, nullable=False)
    source_format: Mapped[str] = mapped_column(String(32), nullable=False)
    export_formats: Mapped[list[str]] = mapped_column(ARRAY(String(16)), default=list, nullable=False)
    methodology: Mapped[str | None] = mapped_column(Text)
    caveats: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list, nullable=False)
    schema_fields: Mapped[list[dict]] = mapped_column(JSONB, default=list, nullable=False)
    # integrated | needs_credentials | planned
    integration_status: Mapped[str] = mapped_column(String(32), default="integrated", nullable=False)

    # Derived, refreshed after each ingestion run
    temporal_start: Mapped[date | None] = mapped_column(Date)
    temporal_end: Mapped[date | None] = mapped_column(Date)
    record_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    region_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    state_coverage: Mapped[list[str]] = mapped_column(ARRAY(String(80)), default=list, nullable=False)
    first_collected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_ingested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_source_update_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    quality: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)

    source: Mapped[DatasetSource] = relationship(back_populates="datasets")
    indicators: Mapped[list["Indicator"]] = relationship(back_populates="dataset", order_by="Indicator.sort_order")


class DatasetVersion(Base):
    """One successful ingestion run that changed (or re-validated) a dataset."""

    __tablename__ = "dataset_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    dataset_id: Mapped[str] = mapped_column(ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False, index=True)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    ingestion_job_id: Mapped[int | None] = mapped_column(ForeignKey("ingestion_jobs.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    source_checksum: Mapped[str | None] = mapped_column(String(64))
    raw_archive_path: Mapped[str | None] = mapped_column(Text)
    records_total: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    records_inserted: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    records_updated: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    temporal_start: Mapped[date | None] = mapped_column(Date)
    temporal_end: Mapped[date | None] = mapped_column(Date)
    validation: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (UniqueConstraint("dataset_id", "version_number", name="uq_dataset_versions_dataset_version"),)


class IndicatorCategory(Base):
    """Thematic grouping of indicators (e.g. the Economic Intelligence sections)."""

    __tablename__ = "indicator_categories"

    id: Mapped[str] = mapped_column(String(48), primary_key=True)
    module: Mapped[str] = mapped_column(String(32), nullable=False)  # economy
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class Indicator(Base):
    __tablename__ = "indicators"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    dataset_id: Mapped[str] = mapped_column(ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    short_name: Mapped[str] = mapped_column(String(48), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    unit: Mapped[str] = mapped_column(String(32), nullable=False)
    # Indicators sharing a comparability_key may be placed on one chart axis.
    comparability_key: Mapped[str] = mapped_column(String(64), nullable=False)
    granularity: Mapped[str] = mapped_column(String(16), nullable=False)  # hour | month | year | season | census
    aggregation: Mapped[str] = mapped_column(String(16), nullable=False)  # mean | sum | latest | count
    higher_is: Mapped[str] = mapped_column(String(16), default="neutral", nullable=False)  # better | worse | neutral
    geographic_levels: Mapped[list[str]] = mapped_column(ARRAY(String(16)), default=list, nullable=False)
    methodology: Mapped[str | None] = mapped_column(Text)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    # Economic metadata (all optional for non-economic indicators).
    category_id: Mapped[str | None] = mapped_column(ForeignKey("indicator_categories.id", ondelete="SET NULL"), index=True)
    price_basis: Mapped[str | None] = mapped_column(String(16))  # current | constant
    base_year: Mapped[str | None] = mapped_column(String(16))  # e.g. 2011-12
    # observed (administrative/census count) | survey_estimate | estimated (official model-based) | derived (computed by INDIQ)
    value_kind: Mapped[str] = mapped_column(String(24), default="observed", nullable=False)
    reference_period: Mapped[str | None] = mapped_column(String(24))  # fiscal_year | agricultural_year | calendar_year | survey_round | census
    breakdown: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)  # e.g. {"sector": "rural"}
    source_table: Mapped[str | None] = mapped_column(Text)

    dataset: Mapped[Dataset] = relationship(back_populates="indicators")
    category: Mapped["IndicatorCategory | None"] = relationship()
