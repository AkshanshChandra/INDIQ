"""Geography: administrative regions, their boundaries and monitoring stations."""

from geoalchemy2 import Geometry
from sqlalchemy import (
    ARRAY,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin

# Region levels, from coarse to fine. "city" regions come from monitoring
# networks (e.g. CPCB city names) and have no official polygon.
REGION_LEVELS = ("country", "state", "district", "city")


class Region(TimestampMixin, Base):
    __tablename__ = "regions"

    id: Mapped[str] = mapped_column(String(80), primary_key=True)  # e.g. in, in-mh, in-mh-pune
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    level: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    parent_id: Mapped[str | None] = mapped_column(ForeignKey("regions.id", ondelete="SET NULL"), index=True)
    state_id: Mapped[str | None] = mapped_column(ForeignKey("regions.id", ondelete="SET NULL"), index=True)
    iso_code: Mapped[str | None] = mapped_column(String(10), unique=True)
    census_2011_code: Mapped[str | None] = mapped_column(String(16), index=True)
    name_variants: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list, nullable=False)
    area_km2: Mapped[float | None] = mapped_column(Float)
    centroid = mapped_column(Geometry("POINT", srid=4326, spatial_index=True))
    attributes: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)

    parent: Mapped["Region | None"] = relationship(remote_side=[id], foreign_keys=[parent_id])

    __table_args__ = (Index("ix_regions_name_trgm", "name", postgresql_using="gin", postgresql_ops={"name": "gin_trgm_ops"}),)


class GeographicBoundary(TimestampMixin, Base):
    __tablename__ = "geographic_boundaries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    region_id: Mapped[str] = mapped_column(ForeignKey("regions.id", ondelete="CASCADE"), nullable=False)
    dataset_version_id: Mapped[int | None] = mapped_column(ForeignKey("dataset_versions.id", ondelete="SET NULL"))
    source_feature_id: Mapped[str | None] = mapped_column(String(80))
    geom = mapped_column(Geometry("MULTIPOLYGON", srid=4326, spatial_index=True), nullable=False)
    # Pre-simplified geometry for web delivery (tolerance documented in docs/data.md).
    geom_web = mapped_column(Geometry("MULTIPOLYGON", srid=4326, spatial_index=False), nullable=False)

    __table_args__ = (UniqueConstraint("region_id", name="uq_geographic_boundaries_region"),)


class MonitoringStation(TimestampMixin, Base):
    __tablename__ = "monitoring_stations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_id: Mapped[str] = mapped_column(ForeignKey("dataset_sources.id", ondelete="CASCADE"), nullable=False)
    external_id: Mapped[str] = mapped_column(String(240), nullable=False)
    name: Mapped[str] = mapped_column(String(240), nullable=False)
    city_name: Mapped[str | None] = mapped_column(String(120))
    state_name: Mapped[str | None] = mapped_column(String(120))
    operator: Mapped[str | None] = mapped_column(String(120))
    geom = mapped_column(Geometry("POINT", srid=4326, spatial_index=True))
    district_id: Mapped[str | None] = mapped_column(ForeignKey("regions.id", ondelete="SET NULL"), index=True)
    city_region_id: Mapped[str | None] = mapped_column(ForeignKey("regions.id", ondelete="SET NULL"), index=True)
    state_id: Mapped[str | None] = mapped_column(ForeignKey("regions.id", ondelete="SET NULL"), index=True)
    attributes: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)

    __table_args__ = (UniqueConstraint("source_id", "external_id", name="uq_monitoring_stations_source_external"),)
