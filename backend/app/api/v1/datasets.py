from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select, text
from sqlalchemy.orm import Session, selectinload

from app.api.deps import Paging
from app.core.db import get_db
from app.models import Dataset, DatasetSource, DatasetVersion, Indicator
from app.schemas import (
    DatasetDetail,
    DatasetSummary,
    IndicatorOut,
    Page,
    QualityOut,
    RecordOut,
    SourceOut,
    VersionOut,
)
from app.services.quality import DISCLAIMER

router = APIRouter(tags=["datasets"])
SORTS = {"title": Dataset.title, "updated": Dataset.last_source_update_at.desc().nulls_last(), "records": Dataset.record_count.desc(),
         "quality": Dataset.quality["score"].as_float().desc().nulls_last()}


def dataset_summary(d: Dataset) -> dict:
    data = {c: getattr(d, c) for c in DatasetSummary.model_fields if hasattr(d, c)}
    data["quality_score"] = (d.quality or {}).get("score")
    data["quality_grade"] = (d.quality or {}).get("grade")
    return data


def _get(db: Session, dataset_id: str) -> Dataset:
    d = db.get(Dataset, dataset_id, options=[selectinload(Dataset.indicators), selectinload(Dataset.source)])
    if d is None:
        raise HTTPException(404, f"Dataset '{dataset_id}' not found")
    return d


@router.get("/datasets", response_model=Page[DatasetSummary], summary="Search and filter the dataset catalogue")
def list_datasets(
    q: str | None = Query(None, max_length=100), category: list[str] = Query([]), state: str | None = None,
    district: str | None = None, source: list[str] = Query([]), format: list[str] = Query([]), frequency: list[str] = Query([]),
    status: str | None = Query(None, pattern="^(integrated|catalogued|needs_credentials|planned)$"),
    start: datetime | None = None, end: datetime | None = None,
    sort: str = Query("updated", pattern="^(title|updated|records|quality)$"), paging: Paging = Depends(), db: Session = Depends(get_db),
):
    stmt = select(Dataset)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(Dataset.title.ilike(like), Dataset.summary.ilike(like), Dataset.provider.ilike(like),
                              Dataset.category.ilike(like), func.array_to_string(Dataset.tags, " ").ilike(like)))
    if category:
        stmt = stmt.where(Dataset.category.in_(category))
    if source:
        stmt = stmt.where(Dataset.source_id.in_(source))
    if format:
        stmt = stmt.where(Dataset.source_format.in_(format))
    if frequency:
        stmt = stmt.where(Dataset.update_frequency.in_(frequency))
    if status:
        stmt = stmt.where(Dataset.integration_status == status)
    if state:
        stmt = stmt.where(Dataset.state_coverage.any(state.lower()))
    if district:
        stmt = stmt.where(text(
            "datasets.id IN (SELECT DISTINCT dataset_id FROM dataset_records WHERE region_id = :dist "
            "UNION SELECT DISTINCT r.dataset_id FROM dataset_records r JOIN monitoring_stations s ON s.id=r.station_id WHERE s.district_id = :dist "
            "UNION SELECT 'india-admin-boundaries')"
        ).bindparams(dist=district.lower()))
    if start:
        stmt = stmt.where(or_(Dataset.temporal_end.is_(None), Dataset.temporal_end >= start.date()))
    if end:
        stmt = stmt.where(or_(Dataset.temporal_start.is_(None), Dataset.temporal_start <= end.date()))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(SORTS[sort], Dataset.title).offset(paging.offset).limit(paging.page_size)).all()
    return {"items": [dataset_summary(d) for d in rows], "total": total, "page": paging.page, "page_size": paging.page_size}


@router.get("/datasets/facets", summary="Filter options with counts")
def dataset_facets(db: Session = Depends(get_db)):
    def facet(col):  # noqa: ANN001, ANN202
        return [{"value": v, "count": c} for v, c in db.execute(select(col, func.count()).group_by(col).order_by(func.count().desc()))]

    return {"category": facet(Dataset.category), "source": facet(Dataset.source_id), "format": facet(Dataset.source_format),
            "frequency": facet(Dataset.update_frequency), "status": facet(Dataset.integration_status)}


@router.get("/datasets/{dataset_id}", response_model=DatasetDetail, summary="Dataset Passport: full metadata and provenance")
def get_dataset(dataset_id: str, db: Session = Depends(get_db)):
    d = _get(db, dataset_id)
    return {**dataset_summary(d), **{c: getattr(d, c) for c in DatasetDetail.model_fields if hasattr(d, c) and c not in ("quality", "source", "indicators")},
            "quality": {**{"components": [], "not_applicable": [], "disclaimer": DISCLAIMER}, **(d.quality or {"score": None, "grade": None})},
            "source": d.source, "indicators": d.indicators}


@router.get("/datasets/{dataset_id}/records", response_model=Page[RecordOut], summary="Paginated records")
def dataset_records(
    dataset_id: str, indicator: str | None = None, region: str | None = None, start: datetime | None = None, end: datetime | None = None,
    sort: str = Query("-period", pattern="^-?(period|value|region)$"), paging: Paging = Depends(), db: Session = Depends(get_db),
):
    _get(db, dataset_id)
    where = ["d.dataset_id = :ds"]
    params: dict = {"ds": dataset_id, "lim": paging.page_size, "off": paging.offset}
    if indicator:
        where.append("d.indicator_id = :ind")
        params["ind"] = indicator
    if region:
        where.append("(d.region_id = :reg OR s.district_id = :reg OR s.state_id = :reg OR g.state_id = :reg)")
        params["reg"] = region.lower()
    if start:
        where.append("d.period_start >= :start")
        params["start"] = start
    if end:
        where.append("d.period_start <= :end")
        params["end"] = end
    col = {"period": "d.period_start", "value": "d.value", "region": "g.name"}[sort.lstrip("-")]
    order = f"{col} {'DESC' if sort.startswith('-') else 'ASC'} NULLS LAST, d.id"
    base = f"""FROM dataset_records d JOIN indicators i ON i.id=d.indicator_id LEFT JOIN regions g ON g.id=d.region_id
               LEFT JOIN monitoring_stations s ON s.id=d.station_id WHERE {' AND '.join(where)}"""
    total = db.scalar(text(f"SELECT count(*) {base}"), params)
    rows = db.execute(text(
        f"""SELECT d.indicator_id, d.region_id, g.name region_name, s.name station, d.period_start, d.period_end, d.granularity,
                   d.value, i.unit, d.quality_flag, d.attributes {base} ORDER BY {order} LIMIT :lim OFFSET :off"""), params).mappings().all()
    return {"items": [dict(r) for r in rows], "total": total, "page": paging.page, "page_size": paging.page_size}


@router.get("/datasets/{dataset_id}/versions", response_model=list[VersionOut], summary="Version history")
def dataset_versions(dataset_id: str, limit: int = Query(50, le=500), db: Session = Depends(get_db)):
    _get(db, dataset_id)
    return db.scalars(select(DatasetVersion).where(DatasetVersion.dataset_id == dataset_id).order_by(DatasetVersion.version_number.desc()).limit(limit)).all()


@router.get("/datasets/{dataset_id}/quality", response_model=QualityOut, summary="Quality score with components")
def dataset_quality(dataset_id: str, db: Session = Depends(get_db)):
    d = _get(db, dataset_id)
    return {"components": [], "not_applicable": [], "disclaimer": DISCLAIMER, **(d.quality or {"score": None, "grade": None})}


@router.get("/sources", response_model=list[SourceOut], summary="Upstream data sources and their status")
def list_sources(db: Session = Depends(get_db)):
    return db.scalars(select(DatasetSource).order_by(DatasetSource.name)).all()


@router.get("/indicators", response_model=list[IndicatorOut], summary="All indicators")
def list_indicators(dataset: str | None = None, db: Session = Depends(get_db)):
    stmt = select(Indicator).order_by(Indicator.dataset_id, Indicator.sort_order)
    if dataset:
        stmt = stmt.where(Indicator.dataset_id == dataset)
    return db.scalars(stmt).all()
