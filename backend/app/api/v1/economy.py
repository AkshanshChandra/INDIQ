"""Economic Intelligence API: national, state and district economic profiles, distributions, comparisons and provenance.

Responses are cached for an hour and cleared whenever an ingestion job finishes.
"""

import hashlib
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import Paging, get_indicator_or_404, get_region_or_404
from app.core.cache import get_cache
from app.core.db import get_db
from app.models import Indicator
from app.schemas_economy import (
    AvailabilityRow,
    CategoryOut,
    DistributionOut,
    EconCompareOut,
    EconIndicatorWithCoverage,
    EconOverviewOut,
    ObservationsPage,
    ProfileOut,
    ProvenanceOut,
    SectorsOut,
)
from app.services import economy
from app.services.economy_catalogue import CATEGORY_IDS

router = APIRouter(prefix="/economy", tags=["economy"])
HOUR = 3600
LEVEL = Query("state", pattern="^(country|state|district)$", description="Geographic level: `country`, `state` (states and UTs) or `district`")


def _key(*parts: object) -> str:
    return "cp:econ:" + hashlib.sha1(":".join("" if p is None else str(p) for p in parts).encode()).hexdigest()[:24]


def _econ_indicator(db: Session, indicator_id: str) -> Indicator:
    ind = get_indicator_or_404(db, indicator_id)
    if economy.category_of(ind) is None:
        raise HTTPException(404, f"'{indicator_id}' is not an economic indicator; see /api/v1/economy/indicators")
    return ind


@router.get("/categories", response_model=list[CategoryOut], summary="Economic indicator categories with live coverage")
def categories(db: Session = Depends(get_db)) -> list[dict]:
    return get_cache().cached(_key("categories"), HOUR, lambda: economy.categories(db))


@router.get("/indicators", response_model=list[EconIndicatorWithCoverage], summary="Economic indicators that have stored data")
def indicators(category: str | None = Query(None, description="Category id, e.g. `econ-employment`"),
               level: str | None = Query(None, pattern="^(country|state|district)$", description="Only indicators with data at this level"),
               db: Session = Depends(get_db)) -> list[dict]:
    if category and category not in CATEGORY_IDS:
        raise HTTPException(422, f"Unknown category '{category}'. Known: {', '.join(sorted(CATEGORY_IDS))}")
    return get_cache().cached(_key("indicators", category, level), HOUR, lambda: economy.indicators(db, category, level))


@router.get("/indicators/{indicator_id}", response_model=ProvenanceOut, summary="Indicator passport: definition, source, methodology, coverage, versions")
def indicator_provenance(indicator_id: str, db: Session = Depends(get_db)) -> dict:
    ind = _econ_indicator(db, indicator_id)
    return get_cache().cached(_key("prov", ind.id), HOUR, lambda: economy.provenance(db, ind))


@router.get("/overview", response_model=EconOverviewOut, summary="National economic overview")
def overview(db: Session = Depends(get_db)) -> dict:
    return get_cache().cached(_key("overview"), HOUR, lambda: economy.overview(db))


@router.get("/regions/{region_id}/profile", response_model=ProfileOut, summary="Economic profile of India, a state/UT or a district")
def profile(region_id: str, db: Session = Depends(get_db)) -> dict:
    region = get_region_or_404(db, region_id)
    if region.level not in ("country", "state", "district", "former_state"):
        raise HTTPException(422, f"Economic profiles cover India, states/UTs and districts; '{region.id}' is a {region.level}.")
    return get_cache().cached(_key("profile", region.id), HOUR, lambda: economy.region_profile(db, region))


@router.get("/regions/{region_id}/sectors", response_model=SectorsOut, summary="Sector-wise GVA breakdown (primary, secondary, tertiary and 11 industries)")
def sectors(region_id: str, period: str | None = Query(None, description="Fiscal year label, e.g. `2023-24`; latest complete year by default"),
            db: Session = Depends(get_db)) -> dict:
    region = get_region_or_404(db, region_id)
    return get_cache().cached(_key("sectors", region.id, period), HOUR, lambda: economy.sectors(db, region, period))


@router.get("/distribution", response_model=DistributionOut, summary="Values of one indicator across states or districts, ranked")
def distribution(indicator: str = Query(..., description="Economic indicator id"), level: str = LEVEL,
                 period: str | None = Query(None, description="Period label as published (`2023-24`, `2025`, `NFHS-5 (2019-21)`) or ISO date; latest by default"),
                 state: str | None = Query(None, description="Restrict districts to one state, e.g. `in-br`"), db: Session = Depends(get_db)) -> dict:
    ind = _econ_indicator(db, indicator)
    out = get_cache().cached(_key("dist", ind.id, level, period, state), HOUR, lambda: economy.distribution(db, ind, level, period, state.lower() if state else None))
    if out["status"] == "period_not_found":
        raise HTTPException(404, f"No {ind.short_name} values for period '{period}' at {level} level")
    return out


@router.get("/observations", response_model=ObservationsPage, summary="Historical observations with provenance, paginated")
def observations(indicator: str = Query(...), region: str | None = Query(None, description="Region id"),
                 level: str | None = Query(None, pattern="^(country|state|district|former_state)$"), state: str | None = Query(None),
                 start: datetime | None = Query(None), end: datetime | None = Query(None), paging: Paging = Depends(), db: Session = Depends(get_db)) -> dict:
    ind = _econ_indicator(db, indicator)
    out = economy.observations(db, ind, region=region.lower() if region else None, level=level, state=state.lower() if state else None, start=start, end=end,
                               offset=paging.offset, limit=paging.page_size)
    return {**out, "page": paging.page, "page_size": paging.page_size}


@router.get("/compare", response_model=EconCompareOut, summary="Compare regions with compatibility checks and methodology disclosure")
def compare(regions: str = Query(..., description="Comma-separated region ids (2–8)"),
            indicators: str = Query("", description="Comma-separated economic indicator ids (up to 6)"),
            mode: str = Query("history", pattern="^(history|sectors)$", description="`history` (time series) or `sectors` (GVA composition)"),
            db: Session = Depends(get_db)) -> dict:
    rids = list(dict.fromkeys(r.strip().lower() for r in regions.split(",") if r.strip()))
    iids = list(dict.fromkeys(i.strip() for i in indicators.split(",") if i.strip()))
    if not 2 <= len(rids) <= 8:
        raise HTTPException(422, "Choose between 2 and 8 regions")
    if len(iids) > 6 or (mode == "history" and not iids):
        raise HTTPException(422, "Choose between 1 and 6 indicators")
    regs = [get_region_or_404(db, r) for r in rids]
    inds = [_econ_indicator(db, i) for i in iids]
    return get_cache().cached(_key("compare", ",".join(rids), ",".join(iids), mode), HOUR, lambda: economy.compare(db, regs, inds, mode))


@router.get("/availability", response_model=list[AvailabilityRow], summary="Indicator availability matrix: sources, coverage, years, status and limitations")
def availability(db: Session = Depends(get_db)) -> list[dict]:
    return get_cache().cached(_key("availability"), HOUR, lambda: economy.availability(db))
