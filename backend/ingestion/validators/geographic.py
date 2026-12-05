"""Geographic validation: coordinates inside India, region references exist."""

import pandas as pd
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models import Region
from ingestion.validators.report import ValidationReport

# Generous bounding box for India incl. Andaman & Nicobar and Lakshadweep.
INDIA_BBOX = (68.0, 6.0, 97.6, 37.2)  # min lon, min lat, max lon, max lat


def in_india_bbox(lon: float | None, lat: float | None) -> bool:
    if lon is None or lat is None:
        return False
    return INDIA_BBOX[0] <= lon <= INDIA_BBOX[2] and INDIA_BBOX[1] <= lat <= INDIA_BBOX[3]


def check_region_refs(db: Session, df: pd.DataFrame, report: ValidationReport) -> pd.DataFrame:
    ids = set(df["region_id"].dropna().unique())
    if not ids:
        return df
    known = set(db.scalars(select(Region.id).where(Region.id.in_(ids))))
    bad = df["region_id"].notna() & ~df["region_id"].isin(known)
    report.add_issue("unknown_region", int(bad.sum()), next(iter(df.loc[bad, "region_id"]), None))
    report.check("geo.region_refs", not bad.any(), f"{len(ids - known)} unknown region ids")
    report.rows_rejected += int(bad.sum())
    return df[~bad]


def point_in_country(db: Session, lon: float, lat: float) -> bool:
    """True if the point lies inside (or within ~5 km of) India's boundary."""
    return bool(db.scalar(text(
        "SELECT EXISTS (SELECT 1 FROM geographic_boundaries b JOIN regions r ON r.id=b.region_id "
        "WHERE r.level='state' AND ST_DWithin(b.geom, ST_SetSRID(ST_MakePoint(:lon,:lat),4326), 0.05))"
    ), {"lon": lon, "lat": lat}))
