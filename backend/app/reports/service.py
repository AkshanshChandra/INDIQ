"""Report Studio: owner-scoped records, files and retention."""

from __future__ import annotations

import re
import secrets
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Report, ReportDatasetReference, ReportGenerationJob
from app.reports.catalogue import REPORT_TYPES, TEMPLATES

STAGES = [("understanding", "Understanding request"), ("identifying_datasets", "Identifying datasets"), ("retrieving", "Retrieving data"),
          ("analysing", "Performing analysis"), ("writing", "Preparing report"), ("charts", "Generating charts"), ("pdf", "Creating PDF"),
          ("ready", "Ready for download")]
TYPE_LABEL = {"executive": "Executive summary report", "standard": "Standard analytical report", "detailed": "Detailed research report",
              "comparison": "Regional comparison report", "economic": "Economic report", "environmental": "Environmental report",
              "development": "Development report", "agriculture": "Agriculture report"}


def reports_dir() -> Path:
    d = Path(get_settings().reports_dir)
    d.mkdir(parents=True, exist_ok=True)
    return d


def file_path(report: Report) -> Path | None:
    if not report.file_name or not re.fullmatch(r"[A-Za-z0-9_-]{8,40}\.pdf", report.file_name):
        return None
    p = reports_dir() / report.file_name
    return p if p.exists() else None


def report_out(r: Report) -> dict:
    return {"id": r.id, "title": r.title, "request": r.request_text, "report_type": r.plan.get("report_type"), "type_label": TYPE_LABEL.get(r.plan.get("report_type"), r.template),
            "depth": r.depth, "category": r.category, "scope": r.scope_label, "period": r.plan.get("period_label"), "status": r.status, "stage": r.stage,
            "stages": r.stages, "narrative": r.narrative, "error": r.error, "file_bytes": r.file_bytes, "page_count": r.page_count,
            "created_at": r.created_at, "started_at": r.started_at, "finished_at": r.finished_at, "expires_at": r.expires_at,
            "downloadable": r.status == "succeeded" and bool(r.file_name)}


def get_owned(db: Session, owner: str, report_id: str) -> Report:
    r = db.get(Report, report_id) if re.fullmatch(r"[A-Za-z0-9_-]{8,32}", report_id or "") else None
    if r is None or r.owner_key != owner:
        raise HTTPException(404, "Report not found")
    return r


def list_reports(db: Session, owner: str, offset: int, limit: int) -> dict:
    stmt = select(Report).where(Report.owner_key == owner)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(Report.created_at.desc()).offset(offset).limit(limit)).all()
    return {"total": total, "items": [report_out(r) for r in rows]}


def create(db: Session, owner: str, plan: dict, request_text: str) -> Report:
    if not plan.get("ready"):
        raise HTTPException(422, "This plan has no indicators INDIQ can report on. Change the regions, report type or period.")
    active = db.scalar(select(func.count()).select_from(Report).where(Report.owner_key == owner, Report.status.in_(("queued", "running")))) or 0
    if active >= 3:
        raise HTTPException(429, "You already have 3 reports in progress. Wait for one to finish.")
    r = Report(id=secrets.token_urlsafe(12), owner_key=owner, title=plan["title"][:200], request_text=(request_text or "")[:1500],
               template=plan["template"], depth=plan["depth"], category=plan["category"], scope_label=plan["scope_label"][:240], plan=plan,
               status="queued", stage="queued", stages=[{"stage": "queued", "label": "Queued", "at": datetime.now(UTC).isoformat()}])
    db.add(r)
    db.flush()
    db.add(ReportGenerationJob(report_id=r.id))
    db.commit()
    return r


def cancel(db: Session, r: Report) -> Report:
    if r.status == "queued":
        r.status, r.stage, r.finished_at = "cancelled", "cancelled", datetime.now(UTC)
        db.execute(ReportGenerationJob.__table__.update().where(ReportGenerationJob.report_id == r.id, ReportGenerationJob.status == "queued")
                   .values(status="cancelled"))
    elif r.status == "running":
        r.cancel_requested = True  # the worker stops at the next stage boundary
    db.commit()
    return r


def delete(db: Session, r: Report) -> None:
    p = file_path(r)
    if r.status == "running":
        r.cancel_requested = True
    db.delete(r)
    db.commit()
    if p:
        p.unlink(missing_ok=True)


def save_dataset_refs(db: Session, report_id: str, sources: list[dict]) -> None:
    for s in sources:
        db.add(ReportDatasetReference(report_id=report_id, dataset_id=s["dataset_id"], dataset_title=s["dataset_title"][:240], publisher=s["publisher"][:200],
                                      source_url=s.get("source_url"), version_number=s.get("version_number"), indicator_ids=s["indicator_ids"][:40],
                                      periods=[p[:48] for p in s["periods"]][:40],
                                      last_updated=datetime.fromisoformat(s["last_updated"]) if s.get("last_updated") else None))


def purge_expired(db: Session) -> int:
    """Delete PDFs past their retention date (REPORT_RETENTION_DAYS) and stray temporary files. Records stay, marked expired."""
    now = datetime.now(UTC)
    n = 0
    for r in db.scalars(select(Report).where(Report.expires_at < now, Report.status == "succeeded")):
        p = file_path(r)
        if p:
            p.unlink(missing_ok=True)
        r.status, r.file_name = "expired", None
        n += 1
    db.commit()
    for tmp in reports_dir().glob("tmp-*.pdf"):
        if datetime.fromtimestamp(tmp.stat().st_mtime, UTC) < now - timedelta(hours=1):
            tmp.unlink(missing_ok=True)
    return n


def options_meta() -> dict:
    return {"report_types": [{"id": k, "label": TYPE_LABEL[k], "template": v[0], "default_depth": v[1]} for k, v in REPORT_TYPES.items()],
            "depths": [{"id": "summary", "label": "Summary"}, {"id": "standard", "label": "Standard"}, {"id": "detailed", "label": "Detailed"}],
            "templates": {k: v["label"] for k, v in TEMPLATES.items()}, "stages": [{"id": s, "label": label} for s, label in STAGES],
            "retention_days": get_settings().report_retention_days}
