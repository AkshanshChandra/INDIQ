from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.api.deps import Paging, get_indicator_or_404, get_region_or_404, region_out
from app.api.v1.datasets import dataset_summary
from app.core.cache import get_cache
from app.core.db import get_db
from app.models import (
    Dataset,
    DatasetRecord,
    GeographicBoundary,
    Indicator,
    MonitoringStation,
    Region,
)
from app.schemas import (
    DatasetSummary,
    Page,
    RegionDetail,
    RegionIndicatorOut,
    RegionOut,
    SeriesOut,
)
from app.services.series import is_station_indicator, series

router = APIRouter(prefix="/regions", tags=["regions"])
LEVELS = "^(country|state|district|city|former_state)$"


@router.get("", response_model=Page[RegionOut], summary="List regions")
def list_regions(level: str | None = Query(None, pattern=LEVELS), state: str | None = None, q: str | None = Query(None, max_length=80),
                 paging: Paging = Depends(), db: Session = Depends(get_db)):
    stmt = select(Region)
    if level:
        stmt = stmt.where(Region.level == level)
    if state:
        stmt = stmt.where(Region.state_id == state.lower())
    if q:
        stmt = stmt.where(Region.name.ilike(f"%{q}%"))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(Region.name).offset(paging.offset).limit(paging.page_size)).all()
    return {"items": [region_out(r) for r in rows], "total": total, "page": paging.page, "page_size": paging.page_size}


@router.get("/geojson", summary="Region boundaries as GeoJSON (web-simplified)")
def regions_geojson(level: str = Query("state", pattern="^(state|district)$"), state: str | None = None, db: Session = Depends(get_db)):
    key = f"cp:geojson:{level}:{state or 'all'}"

    def build() -> str:
        return db.scalar(text(
            """
            SELECT json_build_object('type','FeatureCollection','features', coalesce(json_agg(json_build_object(
                'type','Feature','id', r.id,
                'properties', json_build_object('id', r.id, 'name', r.name, 'level', r.level, 'state_id', r.state_id, 'area_km2', round(r.area_km2::numeric,1)),
                'geometry', ST_AsGeoJSON(b.geom_web, 4)::json)), '[]'::json))::text
            FROM regions r JOIN geographic_boundaries b ON b.region_id = r.id
            WHERE r.level = :level AND (CAST(:state AS text) IS NULL OR r.state_id = :state)
            """
        ), {"level": level, "state": state.lower() if state else None})

    body = get_cache().cached(key, 86400, build)
    return Response(body, media_type="application/geo+json", headers={"Cache-Control": "public, max-age=3600"})


@router.get("/{region_id}", response_model=RegionDetail, summary="Region detail")
def get_region(region_id: str, db: Session = Depends(get_db)):
    r = get_region_or_404(db, region_id)
    parent = db.get(Region, r.parent_id) if r.parent_id else None
    state = db.get(Region, r.state_id) if r.state_id else None
    children = db.scalar(select(func.count()).where(Region.parent_id == r.id)) or 0
    has_boundary = db.scalar(select(func.count()).where(GeographicBoundary.region_id == r.id)) > 0
    col = {"city": MonitoringStation.city_region_id, "district": MonitoringStation.district_id, "state": MonitoringStation.state_id}.get(r.level)
    stations = db.scalar(select(func.count()).where(col == r.id)) if col is not None else db.scalar(select(func.count(MonitoringStation.id)))
    return {**region_out(r), "census_2011_code": r.census_2011_code, "name_variants": r.name_variants, "attributes": r.attributes,
            "parent": region_out(parent) if parent else None, "state": region_out(state) if state else None,
            "children_count": children, "has_boundary": has_boundary, "station_count": stations or 0}


@router.get("/{region_id}/children", response_model=list[RegionOut], summary="Direct sub-regions")
def region_children(region_id: str, level: str | None = Query(None, pattern=LEVELS), db: Session = Depends(get_db)):
    r = get_region_or_404(db, region_id)
    stmt = select(Region).where((Region.parent_id == r.id) | (Region.state_id == r.id))
    if level:
        stmt = stmt.where(Region.level == level)
    return [region_out(x) for x in db.scalars(stmt.order_by(Region.name)).all()]


@router.get("/{region_id}/indicators", response_model=list[RegionIndicatorOut], summary="Latest value of every indicator available for a region")
def region_indicators(region_id: str, db: Session = Depends(get_db)):
    r = get_region_or_404(db, region_id)
    out = []
    for ind in db.scalars(select(Indicator).join(Dataset).where(Dataset.integration_status == "integrated").order_by(Dataset.category, Indicator.sort_order)):
        if ind.granularity == "month":
            continue  # monthly series are reached through the annual/seasonal views
        rid, note, pts = series(db, r, ind, limit=48 if is_station_indicator(ind) else 40)
        if not pts or all(p["value"] is None for p in pts):
            continue
        last = next((p for p in reversed(pts) if p["value"] is not None), None)
        out.append({"indicator": ind, "dataset_title": ind.dataset.title, "latest_value": last["value"] if last else None,
                    "latest_period": last["t"] if last else None, "granularity": ind.granularity, "resolved_region_id": rid, "note": note,
                    "sparkline": pts[-24:]})
    return out


@router.get("/{region_id}/series", response_model=SeriesOut, summary="Time series of one indicator for a region")
def region_series(region_id: str, indicator: str, start: datetime | None = None, end: datetime | None = None, db: Session = Depends(get_db)):
    r = get_region_or_404(db, region_id)
    ind = get_indicator_or_404(db, indicator)
    if start and end and start > end:
        raise HTTPException(422, "start must be before end")
    rid, note, pts = series(db, r, ind, start, end)
    return {"region_id": r.id, "resolved_region_id": rid or r.id, "indicator": ind, "note": note, "points": pts}


@router.get("/{region_id}/datasets", response_model=list[DatasetSummary], summary="Datasets with records for this region")
def region_datasets(region_id: str, db: Session = Depends(get_db)):
    r = get_region_or_404(db, region_id)
    ids = set(db.scalars(select(DatasetRecord.dataset_id).where(DatasetRecord.region_id == r.id).distinct()))
    if r.level in ("district", "state", "country"):
        col = {"district": MonitoringStation.district_id, "state": MonitoringStation.state_id}.get(r.level)
        q = select(DatasetRecord.dataset_id).join(MonitoringStation, MonitoringStation.id == DatasetRecord.station_id)
        if col is not None:
            q = q.where(col == r.id)
        ids |= set(db.scalars(q.distinct().limit(10)))
    if r.level in ("state", "district", "country"):
        ids.add("india-admin-boundaries")
    if r.level == "city" and r.parent_id:
        ids |= set(db.scalars(select(DatasetRecord.dataset_id).where(DatasetRecord.region_id == r.parent_id).distinct()))
    return [dataset_summary(d) for d in db.scalars(select(Dataset).where(Dataset.id.in_(ids)).order_by(Dataset.title))]
