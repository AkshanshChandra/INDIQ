"""Background report generation (runs in the worker process, never in an HTTP request).

Jobs are claimed from ``report_jobs`` with FOR UPDATE SKIP LOCKED, so several workers can run safely. Each stage is
recorded on the report as it starts, which is what the UI shows; there is no simulated progress. Cancellation is
checked between stages. Transient failures are retried once; Gemini failures do not fail a report (the data-only
narrative is used and the report says so).
"""

from __future__ import annotations

import os
import threading
import time
from datetime import UTC, datetime, timedelta

from sqlalchemy import text

from app.ai.gemini_client import get_provider
from app.ai.llm import AIError
from app.ai.readonly import ai_session
from app.ai.tools import ToolContext
from app.core.config import get_settings
from app.core.db import SessionLocal
from app.core.logging import get_logger
from app.models import Report, ReportGenerationJob
from app.reports import analysis, charts, writer
from app.reports.catalogue import TEMPLATES
from app.reports.pdf import build_pdf, generated_stamp
from app.reports.service import STAGES, TYPE_LABEL, purge_expired, reports_dir, save_dataset_refs

log = get_logger("reports.runner")
LABEL = dict(STAGES)
MAX_ATTEMPTS = 2


class Cancelled(Exception):
    pass


def _stage(report_id: str, stage: str, detail: str | None = None) -> None:
    with SessionLocal() as db:
        r = db.get(Report, report_id)
        if r is None:
            raise Cancelled()
        if r.cancel_requested:
            raise Cancelled()
        r.stage = stage
        r.stages = [*r.stages, {"stage": stage, "label": LABEL.get(stage, stage), "at": datetime.now(UTC).isoformat(), **({"detail": detail} if detail else {})}]
        db.commit()


def _check_cancel(report_id: str) -> None:
    with SessionLocal() as db:
        if db.scalar(text("SELECT cancel_requested FROM reports WHERE id = :i"), {"i": report_id}) in (True, None):
            raise Cancelled()


def generate(report_id: str) -> None:
    with SessionLocal() as db:
        r = db.get(Report, report_id)
        plan = dict(r.plan)
    _stage(report_id, "understanding", f"{plan['title']} · {plan['scope_label']} · {plan['period_label']}")
    _stage(report_id, "identifying_datasets", ", ".join(d["id"] for d in plan["datasets"]))
    with ai_session() as rdb:
        ctx = ToolContext(rdb)
        _stage(report_id, "retrieving", f"{len(plan['indicators'])} indicators × {len(plan['regions'])} region(s)")
        data = analysis.gather(ctx, plan, lambda: _check_cancel(report_id))
        facts = data["facts"]
        _stage(report_id, "analysing", "changes, growth rates, ranks and distributions")
        ok_series = sum(1 for i in facts["indicators"] for r in i["regions"] if r["status"] == "ok")
        if ok_series == 0:
            raise ValueError("None of the planned indicators returned data for these regions and period.")
        ctx.track(facts)
        known = set(ctx.numbers)
        sources = list(ctx.sources.values())
        _stage(report_id, "writing")
        provider = get_provider(required=False)
        narrative, source, removed, fallback_reason = writer.write(provider, facts, plan["depth"], known)
        _stage(report_id, "charts", f"{len(data['charts'])} charts and maps")
        figures = []
        for spec in data["charts"]:
            if plan["depth"] == "summary" and spec["kind"] != "line":
                continue
            png = charts.render(rdb, spec)
            if png:
                figures.append({"indicator": spec["indicator"], "kind": spec["kind"], "png": png, "title": spec["title"], "caption": spec.get("caption", "")})
    _check_cancel(report_id)
    _stage(report_id, "pdf")
    limitations = list(narrative.get("limitations") or [])
    limitations += [f"{m['indicator']}: {m['reason']}" for m in plan.get("missing", [])]
    limitations += plan.get("warnings", [])
    if removed:
        limitations.append(f"{removed} generated sentence(s) were removed because their figures could not be traced to the retrieved data.")
    if fallback_reason:
        limitations.append(f"Narrative written without AI: {fallback_reason}")
    model = provider.model if (provider is not None and source == "gemini") else None
    now = datetime.now(UTC)
    doc = {
        "title": plan["title"], "scope": plan["scope_label"], "period": plan["period_label"], "generated": generated_stamp(now), "depth": plan["depth"],
        "category_label": TEMPLATES[plan["template"]]["label"] if not plan.get("comparison") else "Regional comparison",
        "type_label": TYPE_LABEL.get(plan["report_type"], plan["report_type"]),
        "narrative_label": f"AI-assisted (Gemini {model})" if model else "Data-only (no AI)", "sections": plan["sections"], "narrative": narrative,
        "facts": facts, "figures": figures, "sources": sources, "limitations": list(dict.fromkeys(limitations))[:20],
        "methodology": {
            "points": [f"Regions: {plan['scope_label']}. Period: {plan['period_label']}. Indicators: {len(plan['indicators'])}.",
                       "Data were retrieved from INDIQ's database through the same validated, read-only tools used by INDIQ Intelligence.",
                       "Values are reproduced as published with their periods; changes, compound annual growth (CAGR), linear trends, ranks and "
                       "distribution statistics are calculated by INDIQ.",
                       "Air-quality values for an area are means of the CPCB monitoring stations located there; areas without stations have no value."],
            "notes": ["CAGR = (latest / first)^(1 / years) − 1, for annual series of positive values. Trend = least-squares slope per year.",
                      "Ranks are among regions with data for the stated period; regions without data are not ranked.",
                      ("The narrative was drafted by Gemini from the computed facts only; every sentence with a figure was checked against the retrieved "
                       "data and untraceable sentences were removed.") if model else "The narrative was generated from the data by rules, without AI.",
                      "Comparisons follow INDIQ's comparability rules: different geographic levels, base years or reporting periods are disclosed or refused.",
                      f"Generated by INDIQ Report Studio on {generated_stamp(now)}. Data freshness: see 'Version / updated' in the sources table."],
        },
    }
    pdf, pages = build_pdf(doc)
    name = f"{report_id}.pdf"
    tmp = reports_dir() / f"tmp-{report_id}.pdf"
    tmp.write_bytes(pdf)
    os.replace(tmp, reports_dir() / name)  # atomic: a download never sees a half-written file
    with SessionLocal() as db:
        r = db.get(Report, report_id)
        if r is None:
            (reports_dir() / name).unlink(missing_ok=True)
            return
        save_dataset_refs(db, report_id, sources)
        r.file_name, r.file_bytes, r.page_count, r.narrative = name, len(pdf), pages, source
        r.status, r.finished_at = "succeeded", datetime.now(UTC)
        r.expires_at = r.finished_at + timedelta(days=get_settings().report_retention_days)
        r.stage = "ready"
        r.stages = [*r.stages, {"stage": "ready", "label": LABEL["ready"], "at": datetime.now(UTC).isoformat(), "detail": f"{pages} pages"}]
        db.commit()


def claim() -> tuple[int, str, int] | None:
    with SessionLocal() as db:
        row = db.execute(text(
            """
            UPDATE report_jobs SET status = 'running', started_at = now() WHERE id = (
              SELECT j.id FROM report_jobs j JOIN reports r ON r.id = j.report_id
              WHERE j.status = 'queued' AND r.status IN ('queued') ORDER BY j.id FOR UPDATE OF j SKIP LOCKED LIMIT 1)
            RETURNING id, report_id, attempt
            """)).first()
        if row is None:
            db.commit()
            return None
        db.execute(text("UPDATE reports SET status = 'running', started_at = coalesce(started_at, now()) WHERE id = :r"), {"r": row.report_id})
        db.commit()
        return row.id, row.report_id, row.attempt


def run_job(job_id: int, report_id: str, attempt: int) -> str:
    started = time.monotonic()
    status, error, retry = "succeeded", None, False
    try:
        generate(report_id)
    except Cancelled:
        status = "cancelled"
    except AIError as exc:
        status, error, retry = "failed", exc.message, exc.retryable
    except Exception as exc:  # noqa: BLE001 - recorded on the report, worker keeps running
        status, error = "failed", str(exc)[:300] if isinstance(exc, ValueError) else f"Unexpected error ({type(exc).__name__})."
        retry = not isinstance(exc, ValueError)
        log.error("reports.failed", report_id=report_id, error_type=type(exc).__name__, error=str(exc)[:300])
    with SessionLocal() as db:
        job = db.get(ReportGenerationJob, job_id)
        if job:
            job.status, job.finished_at, job.error = status, datetime.now(UTC), error
        r = db.get(Report, report_id)
        if r is not None and status != "succeeded":
            if status == "failed" and retry and attempt < MAX_ATTEMPTS:
                db.add(ReportGenerationJob(report_id=report_id, attempt=attempt + 1))
                r.status = "queued"
                r.stages = [*r.stages, {"stage": "retry", "label": "Retrying after an error", "at": datetime.now(UTC).isoformat()}]
            else:
                r.status, r.error, r.finished_at = status, error, datetime.now(UTC)
                r.stage = status
        db.commit()
    log.info("reports.job_done", report_id=report_id, status=status, seconds=round(time.monotonic() - started, 1))
    return status


def loop(stop: threading.Event, idle_seconds: float = 3.0) -> None:
    """Worker loop: run queued reports and purge expired files about once an hour."""
    with SessionLocal() as db:  # jobs left running by a crashed worker
        db.execute(text("UPDATE report_jobs SET status = 'failed', error = 'Worker restarted' WHERE status = 'running' AND started_at < now() - interval '30 minutes'"))
        db.execute(text("UPDATE reports SET status = 'failed', error = 'Interrupted (worker restarted). Please generate it again.' "
                        "WHERE status = 'running' AND started_at < now() - interval '30 minutes'"))
        db.commit()
    last_purge = 0.0
    while not stop.is_set():
        try:
            if time.monotonic() - last_purge > 3600:
                with SessionLocal() as db:
                    purge_expired(db)
                last_purge = time.monotonic()
            job = claim()
        except Exception as exc:  # noqa: BLE001
            log.error("reports.claim_failed", error_type=type(exc).__name__)
            stop.wait(20)
            continue
        if job is None:
            stop.wait(idle_seconds)
            continue
        run_job(*job)


def start_thread() -> tuple[threading.Thread, threading.Event]:
    stop = threading.Event()
    t = threading.Thread(target=loop, args=(stop,), name="report-worker", daemon=True)
    t.start()
    return t, stop
