from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app import __version__
from app.core.cache import get_cache
from app.core.db import get_db
from app.schemas import OverviewOut, SearchOut
from app.services.search import search as run_search

router = APIRouter(tags=["system"])


@router.get("/health", summary="Liveness and dependency status")
def health(db: Session = Depends(get_db)):
    db_ok = True
    try:
        db.execute(text("SELECT 1"))
    except Exception:  # noqa: BLE001
        db_ok = False
    last = db.execute(text("SELECT adapter, status, finished_at FROM ingestion_jobs WHERE finished_at IS NOT NULL ORDER BY finished_at DESC LIMIT 1")).first() if db_ok else None
    return {"status": "ok" if db_ok else "degraded", "version": __version__, "database": "ok" if db_ok else "unreachable",
            "cache": get_cache().backend, "last_ingestion": dict(last._mapping) if last else None, "time": datetime.now(UTC)}


@router.get("/stats/overview", response_model=OverviewOut, summary="Application statistics computed from the database")
def overview(db: Session = Depends(get_db)):
    def build() -> dict:
        q = lambda sql: db.execute(text(sql)).all()  # noqa: E731
        regions = dict(q("SELECT level, count(*) FROM regions GROUP BY level"))
        ds = q("SELECT count(*) FILTER (WHERE integration_status='integrated'), count(*) FROM datasets")[0]
        src = q("SELECT count(*), count(*) FILTER (WHERE status='active') FROM dataset_sources")[0]
        records = db.scalar(text("SELECT reltuples::bigint FROM pg_class WHERE relname='dataset_records'"))
        if not records or records < 0:
            records = db.scalar(text("SELECT count(*) FROM dataset_records"))
        cats = q("SELECT category, count(*) n, sum(record_count) recs FROM datasets GROUP BY 1 ORDER BY 2 DESC, 1")
        coverage = q(
            """
            SELECT s.id, s.name, count(DISTINCT ds.id) AS datasets
            FROM regions s LEFT JOIN datasets ds ON s.id = ANY(ds.state_coverage) AND ds.integration_status='integrated'
            WHERE s.level='state' GROUP BY 1,2 ORDER BY 3 DESC, 2
            """
        )
        activity = q(
            """
            SELECT date_trunc('day', created_at)::date AS day, dataset_id, count(*) AS versions, sum(records_inserted) AS inserted, sum(records_updated) AS updated
            FROM dataset_versions WHERE created_at > now() - interval '30 days' GROUP BY 1,2 ORDER BY 1
            """
        )
        latest = q(
            """
            SELECT v.dataset_id, d.title, d.category, v.version_number, v.created_at, v.records_inserted, v.records_updated
            FROM dataset_versions v JOIN datasets d ON d.id=v.dataset_id ORDER BY v.created_at DESC LIMIT 8
            """
        )
        return {
            "datasets_integrated": ds[0], "datasets_total": ds[1], "sources": src[0], "sources_active": src[1], "regions": regions,
            "records": int(records or 0), "stations": db.scalar(text("SELECT count(*) FROM monitoring_stations")),
            "categories": [dict(r._mapping) for r in cats], "coverage": [dict(r._mapping) for r in coverage],
            "activity": [dict(r._mapping) for r in activity], "latest_versions": [dict(r._mapping) for r in latest],
            "insights": db.scalar(text("SELECT count(*) FROM insights")), "generated_at": datetime.now(UTC),
        }

    return get_cache().cached("cp:overview", 60, lambda: OverviewOut.model_validate(build()).model_dump(mode="json"))


@router.get("/search", response_model=SearchOut, summary="Grouped search across regions, datasets, indicators and insights")
def search(q: str = Query(..., min_length=1, max_length=80), db: Session = Depends(get_db)):
    return {"query": q, "groups": run_search(db, q)}
