"""Background worker: runs the scheduler, executes queued ingestion jobs and generates Report Studio PDFs.

Postgres is the queue (FOR UPDATE SKIP LOCKED), so several workers can run safely.

  python -m ingestion.jobs.ingestion_worker
"""

import signal
import time

from sqlalchemy import text

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.core.logging import configure_logging, get_logger
from ingestion.jobs.runner import claim_next_job, create_job, run_job
from ingestion.jobs.scheduler import build_scheduler
from ingestion.registry import BOOTSTRAP_ORDER

log = get_logger("ingestion.worker")
_running = True


def _stop(*_: object) -> None:
    global _running
    _running = False


def bootstrap_if_empty() -> None:
    """On a fresh database, queue every public source in dependency order."""
    with SessionLocal() as db:
        has_regions = db.scalar(text("SELECT EXISTS (SELECT 1 FROM regions)"))
        pending = db.scalar(text("SELECT count(*) FROM ingestion_jobs WHERE status IN ('queued','running')"))
    if not has_regions and not pending:
        log.info("bootstrap.queueing", adapters=BOOTSTRAP_ORDER)
        for adapter in BOOTSTRAP_ORDER:
            create_job(adapter, "schedule", {})


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level, json=settings.environment != "development")
    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    scheduler = build_scheduler() if settings.scheduler_enabled else None
    if scheduler:
        scheduler.start()
    if settings.bootstrap_on_start:
        bootstrap_if_empty()
    from app.reports.runner import start_thread

    report_thread, report_stop = start_thread()  # reports run alongside ingestion, so a long ingestion never blocks them
    log.info("worker.started", scheduler=bool(scheduler), reports=True)
    # Jobs left 'running' by a crashed worker are re-queued once at start-up.
    with SessionLocal() as db:
        db.execute(text("UPDATE ingestion_jobs SET status='queued' WHERE status='running' AND started_at < now() - interval '2 hours'"))
        db.commit()
    while _running:
        try:
            job_id = claim_next_job()
        except Exception as exc:  # noqa: BLE001 - keep the worker alive through transient DB outages
            log.error("worker.claim_failed", error=f"{type(exc).__name__}: {str(exc)[:200]}")
            time.sleep(30)
            continue
        if job_id is None:
            time.sleep(5)
            continue
        log.info("job.claimed", job_id=job_id)
        run_job(job_id)
    report_stop.set()
    report_thread.join(timeout=30)
    if scheduler:
        scheduler.shutdown(wait=False)
    log.info("worker.stopped")


if __name__ == "__main__":
    main()
