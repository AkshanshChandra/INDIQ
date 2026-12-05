from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import Paging
from app.core.db import get_db
from app.models import Insight, Region
from app.schemas import InsightOut, Page

router = APIRouter(prefix="/insights", tags=["insights"])


def _out(i: Insight, names: dict[str, str]) -> dict:
    data = InsightOut.model_validate(i).model_dump()
    data["region_name"] = names.get(i.region_id or "")
    return data


@router.get("", response_model=Page[InsightOut], summary="Rule-based insights")
def list_insights(kind: str | None = Query(None, pattern="^(anomaly|trend|ranking|contrast)$"), region: str | None = None,
                  dataset: str | None = None, indicator: str | None = None, paging: Paging = Depends(), db: Session = Depends(get_db)):
    stmt = select(Insight)
    if kind:
        stmt = stmt.where(Insight.kind == kind)
    if region:
        r = region.lower()
        stmt = stmt.where((Insight.region_id == r) | Insight.related_region_ids.any(r) | Insight.region_id.like(f"{r}-%"))
    if dataset:
        stmt = stmt.where(Insight.dataset_id == dataset)
    if indicator:
        stmt = stmt.where(Insight.indicator_id == indicator)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(Insight.kind, Insight.magnitude.desc()).offset(paging.offset).limit(paging.page_size)).all()
    names = dict(db.execute(select(Region.id, Region.name).where(Region.id.in_({i.region_id for i in rows if i.region_id}))).all())
    return {"items": [_out(i, names) for i in rows], "total": total, "page": paging.page, "page_size": paging.page_size}


@router.get("/{insight_id}", response_model=InsightOut, summary="One insight with evidence")
def get_insight(insight_id: str, db: Session = Depends(get_db)):
    i = db.scalar(select(Insight).where(Insight.fingerprint == insight_id))
    if i is None:
        raise HTTPException(404, "Insight not found (insights are regenerated after each ingestion)")
    names = dict(db.execute(select(Region.id, Region.name).where(Region.id == i.region_id)).all())
    return _out(i, names)
