from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_indicator_or_404, get_region_or_404, region_out
from app.core.cache import get_cache
from app.core.db import get_db
from app.models import Indicator, Region, SavedComparison
from app.schemas import CompareOut, MapValuesOut, SaveComparisonIn, SavedComparisonOut
from app.services.compare import compare
from app.services.series import map_values, station_points

router = APIRouter(tags=["explore"])


@router.get("/explore/map", response_model=MapValuesOut, summary="Indicator values per region for the choropleth")
def explore_map(indicator: str = "rainfall_annual", level: str = Query("state", pattern="^(state|district)$"),
                period: datetime | None = None, db: Session = Depends(get_db)):
    ind = get_indicator_or_404(db, indicator)
    key = f"cp:map:{indicator}:{level}:{period.isoformat() if period else 'latest'}"
    data = get_cache().get(key)
    if data is None:
        data = map_values(db, ind, level, period)
        get_cache().set(key, MapValuesOut.model_validate({"indicator": ind, "level": level, **data}).model_dump(mode="json"), 300)
        return {"indicator": ind, "level": level, **data}
    return data


@router.get("/explore/stations", summary="Latest station observations as GeoJSON points")
def explore_stations(indicator: str = "aqi", db: Session = Depends(get_db)):
    ind = get_indicator_or_404(db, indicator)
    if ind.dataset_id != "cpcb-aqi-realtime":
        raise HTTPException(422, "Station points are available for CPCB air-quality indicators only")
    return get_cache().cached(f"cp:stations:{indicator}", 120, lambda: station_points(db, indicator))


@router.get("/compare", response_model=CompareOut, summary="Compare regions across indicators with compatibility checks")
def compare_regions(regions: str = Query(..., description="Comma-separated region ids (2-6)"),
                    indicators: str = Query(..., description="Comma-separated indicator ids (1-8)"),
                    start: datetime | None = None, end: datetime | None = None, db: Session = Depends(get_db)):
    rids = [r.strip() for r in regions.split(",") if r.strip()]
    iids = [i.strip() for i in indicators.split(",") if i.strip()]
    if not 1 <= len(rids) <= 6 or not 1 <= len(iids) <= 8:
        raise HTTPException(422, "Provide 1-6 regions and 1-8 indicators")
    regs = [get_region_or_404(db, r) for r in rids]
    inds = [get_indicator_or_404(db, i) for i in iids]
    result = compare(db, regs, inds, start, end)
    result["regions"] = [region_out(r) for r in regs]
    for item in result["indicators"]:
        for s in item["series"]:
            s["region"] = region_out(s["region"])
    return result


@router.post("/comparisons", response_model=SavedComparisonOut, status_code=201, summary="Save a comparison and get a shareable slug")
def save_comparison(body: SaveComparisonIn, db: Session = Depends(get_db)):
    import secrets

    for r in body.region_ids:
        get_region_or_404(db, r)
    known = set(db.scalars(select(Indicator.id).where(Indicator.id.in_(body.indicator_ids))))
    if missing := set(body.indicator_ids) - known:
        raise HTTPException(422, f"Unknown indicators: {', '.join(sorted(missing))}")
    item = SavedComparison(slug=secrets.token_urlsafe(8), title=body.title, region_ids=body.region_ids, indicator_ids=body.indicator_ids,
                           config=body.config)
    db.add(item)
    db.commit()
    return item


@router.get("/comparisons/{slug}", response_model=SavedComparisonOut, summary="Load a saved comparison")
def load_comparison(slug: str, db: Session = Depends(get_db)):
    item = db.scalar(select(SavedComparison).where(SavedComparison.slug == slug))
    if item is None:
        raise HTTPException(404, "Comparison not found")
    return item


@router.get("/cities", summary="Monitoring-network cities (for selectors)")
def list_cities(db: Session = Depends(get_db)):
    rows = db.scalars(select(Region).where(Region.level == "city").order_by(Region.name)).all()
    return [region_out(r) for r in rows]
