"""Observations. One row per (indicator, place, period)."""

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    DateTime,
    Float,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, utcnow


class DatasetRecord(Base):
    __tablename__ = "dataset_records"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    dataset_id: Mapped[str] = mapped_column(ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False)
    indicator_id: Mapped[str] = mapped_column(ForeignKey("indicators.id", ondelete="CASCADE"), nullable=False)
    region_id: Mapped[str | None] = mapped_column(ForeignKey("regions.id", ondelete="CASCADE"))
    station_id: Mapped[int | None] = mapped_column(ForeignKey("monitoring_stations.id", ondelete="CASCADE"))
    period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    granularity: Mapped[str] = mapped_column(String(16), nullable=False)
    value: Mapped[float | None] = mapped_column(Float)
    quality_flag: Mapped[str] = mapped_column(String(24), default="ok", nullable=False)  # ok | estimated | missing | suspect
    version_id: Mapped[int | None] = mapped_column(ForeignKey("dataset_versions.id", ondelete="SET NULL"))
    attributes: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    ingested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint(
            "indicator_id", "region_id", "station_id", "period_start", "granularity",
            name="uq_dataset_records_obs", postgresql_nulls_not_distinct=True,
        ),
        Index("ix_dataset_records_indicator_region_period", "indicator_id", "region_id", "period_start"),
        Index("ix_dataset_records_indicator_station_period", "indicator_id", "station_id", "period_start"),
        Index("ix_dataset_records_dataset_period", "dataset_id", "period_start"),
        Index("ix_dataset_records_indicator_period", "indicator_id", "period_start"),  # migration 0002
    )


