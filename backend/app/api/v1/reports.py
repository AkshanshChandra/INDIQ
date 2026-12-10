"""Report Studio API: plan, generate (in the background), track, download and delete PDF reports.

All endpoints need the ``X-INDIQ-Client`` header; reports are only visible to the browser that created them.
"""

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.ai.conversation_service import enforce_limit, owner_key
from app.core.config import get_settings
from app.core.db import get_db
from app.reports import service
from app.reports.planner import ReportOptions, build_plan, options_from_plan

router = APIRouter(prefix="/reports", tags=["reports"])


class GenerateIn(BaseModel):
    """Either the options from a confirmed plan (``plan``), or options to plan from scratch. The server re-plans either way."""

    options: ReportOptions = Field(default_factory=ReportOptions)
    plan: dict | None = None


@router.get("/options", summary="Report types, depths, stages and retention")
def options() -> dict:
    return service.options_meta()


@router.post("/plan", summary="Interpret a request and show what the report will contain before generating it")
def plan(body: ReportOptions, request: Request, owner: str = Depends(owner_key), db: Session = Depends(get_db)) -> dict:
    enforce_limit("plan", owner, request, max(10, get_settings().ai_messages_per_hour), 3600)
    p = build_plan(db, body)
    return {"plan": p, "options": options_from_plan(p).model_dump()}


@router.post("", status_code=202, summary="Generate a report in the background")
def generate(body: GenerateIn, request: Request, owner: str = Depends(owner_key), db: Session = Depends(get_db)) -> dict:
    enforce_limit("report", owner, request, get_settings().reports_per_day, 86400)
    opts = options_from_plan(body.plan) if body.plan else body.options
    if body.plan:
        opts.request = (body.plan.get("request") or body.options.request or "")[:1500]
    p = build_plan(db, opts)  # never trust a client-side plan: re-resolve ids, levels and coverage
    r = service.create(db, owner, p, body.options.request or opts.request)
    return service.report_out(r)


@router.get("", summary="Your reports, newest first")
def list_reports(page: int = Query(1, ge=1, le=1000), page_size: int = Query(20, ge=1, le=100), owner: str = Depends(owner_key),
                 db: Session = Depends(get_db)) -> dict:
    return {**service.list_reports(db, owner, (page - 1) * page_size, page_size), "page": page, "page_size": page_size}


@router.get("/{report_id}", summary="A report with its plan")
def get_report(report_id: str, owner: str = Depends(owner_key), db: Session = Depends(get_db)) -> dict:
    r = service.get_owned(db, owner, report_id)
    return {**service.report_out(r), "plan": r.plan}


@router.get("/{report_id}/status", summary="Generation status and the stages completed so far")
def status(report_id: str, owner: str = Depends(owner_key), db: Session = Depends(get_db)) -> dict:
    r = service.get_owned(db, owner, report_id)
    return {"id": r.id, "status": r.status, "stage": r.stage, "stages": r.stages, "error": r.error, "downloadable": r.status == "succeeded" and bool(r.file_name)}


@router.post("/{report_id}/cancel", summary="Cancel a queued or running report")
def cancel(report_id: str, owner: str = Depends(owner_key), db: Session = Depends(get_db)) -> dict:
    return service.report_out(service.cancel(db, service.get_owned(db, owner, report_id)))


@router.get("/{report_id}/download", summary="Download the PDF")
def download(report_id: str, inline: bool = False, owner: str = Depends(owner_key), db: Session = Depends(get_db)) -> FileResponse:
    from fastapi import HTTPException

    r = service.get_owned(db, owner, report_id)
    if r.status == "expired":
        raise HTTPException(410, f"This report was deleted after {get_settings().report_retention_days} days. Generate it again for current data.")
    p = service.file_path(r)
    if r.status != "succeeded" or p is None:
        raise HTTPException(409, "The report is not ready yet.")
    safe = "".join(c if c.isalnum() or c in "-_ " else "-" for c in r.title)[:80].strip().replace(" ", "-") or "INDIQ-report"
    return FileResponse(p, media_type="application/pdf", filename=f"INDIQ-{safe}.pdf", content_disposition_type="inline" if inline else "attachment",
                        headers={"Cache-Control": "private, no-store"})


@router.delete("/{report_id}", status_code=204, summary="Delete a report and its PDF")
def delete(report_id: str, owner: str = Depends(owner_key), db: Session = Depends(get_db)) -> None:
    service.delete(db, service.get_owned(db, owner, report_id))
