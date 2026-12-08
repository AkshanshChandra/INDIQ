"""Geographic data API for the interactive map.

All geometry comes from PostGIS. Boundary payloads are cached for a day (they change only when the boundary
dataset is re-ingested, which clears the cache); observation payloads for a few minutes.
"""

import hashlib
import json
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import Paging, get_indicator_or_404, get_region_or_404
from app.core.cache import get_cache
from app.core.db import get_db
from app.schemas import ChoroplethOut, GeoIndicatorsOut
from app.services import geo
from app.services.series import is_station_indicator

router = APIRouter(prefix="/geo", tags=["geo"])

BBOX_DOC = "Bounding box `minLon,minLat,maxLon,maxLat` (WGS84). Only features intersecting it are returned."
GEOJSON = "application/geo+json"
DAY = 86400


def _bbox(raw: str | None) -> geo.BBox | None:
    try:
        return geo.parse_bbox(raw)
    except ValueError as exc:
        raise HTTPException(422, f"bbox: {exc}") from None


def _key(*parts: object) -> str:
    raw = ":".join("" if p is None else str(p) for p in parts)
    return "cp:geo:" + hashlib.sha1(raw.encode()).hexdigest()[:20]


def _regions(level: str, bbox: str | None, state: str | None, ids: str | None, geometry: str, simplify: float, paging: Paging, db: Session) -> Response:
    box = _bbox(bbox)
    id_list = [i.strip().lower() for i in ids.split(",") if i.strip()][:500] if ids else None
    key = _key("regions", level, box, state, ",".join(id_list or []), geometry, simplify, paging.page, paging.page_size)

    def build() -> dict:
        fc = geo.region_features(db, level, bbox=box, state=state, ids=id_list, geometry=geometry, simplify=simplify,
                                 offset=paging.offset, limit=paging.page_size)
        return {**fc, "page": paging.page, "page_size": paging.page_size}

    body = get_cache().cached(key, DAY, build)
    return Response(json.dumps(body, separators=(",", ":"), default=str), media_type=GEOJSON, headers={"Cache-Control": "public, max-age=3600"})


GEOMETRY = Query("simplified", pattern="^(simplified|full|point|none)$",
                 description="`simplified` web geometry, `full` resolution, `point` (label point inside the polygon) or `none`")
SIMPLIFY = Query(0.0, ge=0, le=0.1, description="Extra simplification tolerance in degrees, applied to the simplified geometry")


@router.get("/states", summary="State and UT boundaries as GeoJSON", response_class=Response,
            responses={200: {"content": {GEOJSON: {}}}})
def geo_states(bbox: str | None = Query(None, description=BBOX_DOC), ids: str | None = Query(None, description="Comma-separated region ids"),
               geometry: str = GEOMETRY, simplify: float = SIMPLIFY, paging: Paging = Depends(), db: Session = Depends(get_db)):
    return _regions("state", bbox, None, ids, geometry, simplify, paging, db)


@router.get("/districts", summary="District boundaries as GeoJSON", response_class=Response,
            responses={200: {"content": {GEOJSON: {}}}})
def geo_districts(bbox: str | None = Query(None, description=BBOX_DOC), state: str | None = Query(None, description="State region id, e.g. `in-mh`"),
                  ids: str | None = Query(None, description="Comma-separated region ids"), geometry: str = GEOMETRY, simplify: float = SIMPLIFY,
                  paging: Paging = Depends(), db: Session = Depends(get_db)):
    return _regions("district", bbox, state, ids, geometry, simplify, paging, db)


@router.get("/boundaries/{region_id}", summary="One region's boundary at full resolution, with bounding box and provenance")
def geo_boundary(region_id: str, simplify: float = Query(0.0, ge=0, le=0.1, description="Optional simplification tolerance in degrees"),
                 db: Session = Depends(get_db)):
    r = get_region_or_404(db, region_id)
    feat = get_cache().cached(_key("boundary", r.id, simplify), DAY, lambda: geo.boundary(db, r.id, simplify))
    if feat is None:
        raise HTTPException(404, f"Region '{r.id}' has no boundary polygon (monitoring-network cities have none)")
    return feat


@router.get("/tiles/{level}/{z}/{x}/{y}.pbf", summary="State or district polygons as Mapbox Vector Tiles", response_class=Response,
            responses={200: {"content": {"application/vnd.mapbox-vector-tile": {}}}})
def geo_tile(level: str = Path(..., pattern="^(state|district)$"), z: int = Path(..., ge=0, le=14), x: int = Path(..., ge=0),
             y: int = Path(..., ge=0), db: Session = Depends(get_db)):
    if x >= 2**z or y >= 2**z:
        raise HTTPException(404, "Tile out of range")
    key = f"cp:geo:tile:{level}:{z}:{x}:{y}"
    cache = get_cache()
    body = cache.get_bytes(key)
    if body is None:
        body = geo.region_tile(db, level, z, x, y)
        cache.set_bytes(key, body, DAY)
    headers = {"Cache-Control": "public, max-age=86400"}
    if not body:
        return Response(status_code=204, headers=headers)
    return Response(body, media_type="application/vnd.mapbox-vector-tile", headers=headers)


@router.get("/indicators", response_model=GeoIndicatorsOut, summary="Mappable indicators grouped into layers, with temporal coverage")
def geo_indicators(db: Session = Depends(get_db)):
    return get_cache().cached("cp:geo:indicators", 300, lambda: GeoIndicatorsOut.model_validate(geo.map_indicators(db)).model_dump(mode="json"))


@router.get("/choropleth", response_model=ChoroplethOut, summary="Indicator values per region for one period, with legend classes")
def geo_choropleth(indicator: str, level: str = Query("state", pattern="^(state|district)$"),
                   date: datetime | None = Query(None, description="Use the latest stored period at or before this time (default: latest)"),
                   start: datetime | None = Query(None, description="Only list periods from this time (timeline range)"),
                   end: datetime | None = Query(None, description="Only list periods up to this time (timeline range)"),
                   state: str | None = Query(None, description="Restrict to one state's districts (or the state itself)"),
                   bbox: str | None = Query(None, description=BBOX_DOC), db: Session = Depends(get_db)):
    ind = get_indicator_or_404(db, indicator)
    if start and end and start > end:
        raise HTTPException(422, "start must be before end")
    if level not in ind.geographic_levels and not is_station_indicator(ind):
        raise HTTPException(422, f"{ind.short_name} is not published at {level} level")
    box = _bbox(bbox)
    key = _key("choro", ind.id, level, date, start, end, state, box)
    return get_cache().cached(key, 300, lambda: ChoroplethOut.model_validate(
        {"indicator": ind, "level": level, **geo.choropleth(db, ind, level, date=date, start=start, end=end, state=state, bbox=box)}).model_dump(mode="json"))


@router.get("/observations", summary="Point observations (monitoring stations) as GeoJSON, for one snapshot", response_class=Response,
            responses={200: {"content": {GEOJSON: {}}}})
def geo_observations(indicator: str = "aqi", date: datetime | None = Query(None, description="Snapshot at or before this time (default: latest)"),
                     bbox: str | None = Query(None, description=BBOX_DOC), state: str | None = None, district: str | None = None,
                     page: int = Query(1, ge=1, le=10_000), page_size: int = Query(1000, ge=1, le=2000), db: Session = Depends(get_db)):
    ind = get_indicator_or_404(db, indicator)
    if not is_station_indicator(ind):
        raise HTTPException(422, f"{ind.short_name} has no point observations; use /geo/choropleth")
    box = _bbox(bbox)
    key = _key("obs", ind.id, date, box, state, district, page, page_size)
    body = get_cache().cached(key, 120, lambda: {**geo.observations(db, ind, date=date, bbox=box, state=state, district=district,
                                                                   offset=(page - 1) * page_size, limit=page_size), "page": page, "page_size": page_size})
    return Response(json.dumps(body, separators=(",", ":"), default=str), media_type=GEOJSON)
