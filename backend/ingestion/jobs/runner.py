"""Executes one ingestion job with retries, logging and failure reporting."""

import time
import traceback
from datetime import UTC, datetime

from sqlalchemy import select, text

from app.core.cache import get_cache
from app.core.db import SessionLocal
from app.core.logging import get_logger
from app.models import IngestionJob, IngestionLog
from ingestion.base import IngestionContext, SourceUnavailable
from ingestion.registry import get_adapter

log = get_logger("ingestion.runner")
MAX_ATTEMPTS = 3


def create_job(adapter_id: str, trigger: str, params: dict | None = None) -> int:
    get_adapter(adapter_id)  # validate id
    with SessionLocal() as db:
        job = IngestionJob(adapter=adapter_id, trigger=trigger, params=params or {}, status="queued")
        db.add(job)
        db.commit()
        return job.id


def claim_next_job() -> int | None:
    """Claim the oldest queued job (safe with several workers)."""
    with SessionLocal() as db:
        job_id = db.scalar(text(
            "UPDATE ingestion_jobs SET status='running', started_at=now() WHERE id = ("
            " SELECT id FROM ingestion_jobs WHERE status='queued' ORDER BY created_at LIMIT 1 FOR UPDATE SKIP LOCKED) RETURNING id"
        ))
        db.commit()
        return job_id


def run_job(job_id: int) -> str:
    for attempt in range(1, MAX_ATTEMPTS + 1):
        db = SessionLocal()
        job = db.get(IngestionJob, job_id)
        job.status, job.attempts = "running", attempt
        job.started_at = job.started_at or datetime.now(UTC)
        db.commit()
        ctx = IngestionContext(db, job)
        try:
            adapter = get_adapter(job.adapter)
            results = adapter.run(ctx)
            job.stats = {
                "datasets": [
                    {"dataset_id": r.dataset_id, "inserted": r.inserted, "updated": r.updated, "unchanged": r.unchanged,
                     "rejected": r.report.rows_rejected, "missing": r.report.missing_values, "duplicates": r.report.duplicates}
                    for r in results
                ]
            }
            job.status, job.finished_at, job.error = "succeeded", datetime.now(UTC), None
            db.commit()
            _post_success(job.adapter)
            return "succeeded"
        except SourceUnavailable as exc:
            db.rollback()
            get_adapter(job.adapter).ensure_catalogue(db)  # keep the source listed with its status
            db.commit()
            return _finish_failed(db, job_id, f"Source unavailable: {exc}", status="skipped")
        except Exception as exc:  # noqa: BLE001 - every failure must be recorded
            db.rollback()
            err = f"{type(exc).__name__}: {exc}"
            _log(job_id, "ERROR", "job.attempt_failed", attempt=attempt, error=err, trace=traceback.format_exc(limit=6))
            if attempt == MAX_ATTEMPTS:
                return _finish_failed(db, job_id, err)
            time.sleep(min(30, 2**attempt))
        finally:
            db.close()
    return "failed"


def _finish_failed(db, job_id: int, error: str, status: str = "failed") -> str:  # noqa: ANN001
    job = db.get(IngestionJob, job_id)
    job.status, job.error, job.finished_at = status, error[:4000], datetime.now(UTC)
    db.commit()
    log.warning("job.finished", job_id=job_id, status=status, error=error[:300])
    return status


def _log(job_id: int, level: str, message: str, **context) -> None:  # noqa: ANN003
    with SessionLocal() as db:
        db.add(IngestionLog(job_id=job_id, level=level, message=message, context=context))
        db.commit()


def _post_success(adapter_id: str) -> None:
    get_cache().invalidate_prefix("cp:")
    if adapter_id in {"geoboundaries", "census-2011", "imd-gridded-rainfall", "cpcb-caaqms", "csv-import"}:
        from app.services.insights import regenerate_insights

        with SessionLocal() as db:
            n = regenerate_insights(db)
            db.commit()
            log.info("insights.regenerated", count=n)


def latest_jobs(limit: int = 20) -> list[IngestionJob]:
    with SessionLocal() as db:
        return list(db.scalars(select(IngestionJob).order_by(IngestionJob.created_at.desc()).limit(limit)))
