"""Schedules recurring ingestion by enqueuing jobs according to each adapter's `schedule`."""

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from app.core.logging import get_logger
from ingestion.jobs.runner import create_job
from ingestion.registry import all_adapters

log = get_logger("ingestion.scheduler")


def build_scheduler() -> BackgroundScheduler:
    scheduler = BackgroundScheduler(timezone="Asia/Kolkata", job_defaults={"coalesce": True, "max_instances": 1, "misfire_grace_time": 900})
    for adapter in all_adapters():
        if not adapter.schedule:
            continue
        scheduler.add_job(create_job, CronTrigger(**adapter.schedule), args=[adapter.id, "schedule"], id=f"enqueue:{adapter.id}", replace_existing=True)
        log.info("schedule.registered", adapter=adapter.id, schedule=adapter.schedule)
    return scheduler
