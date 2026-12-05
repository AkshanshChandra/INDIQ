import json
import secrets
from pathlib import Path

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    UploadFile,
)
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_db
from app.core.security import require_admin
from app.models import IngestionJob, IngestionLog
from app.schemas import JobCreate, JobDetail, JobOut, UploadMeta
from ingestion.jobs.runner import create_job, run_job
from ingestion.registry import all_adapters

router = APIRouter(prefix="/ingestion", tags=["ingestion"])
ALLOWED_UPLOAD_TYPES = {"text/csv", "application/csv", "application/vnd.ms-excel", "text/plain"}


@router.get("/adapters", summary="Registered source adapters and their availability")
def adapters():
    settings = get_settings()
    out = []
    for a in all_adapters():
        status, detail = a.availability(settings)
        out.append({"id": a.id, "source": a.source["name"], "status": status, "detail": detail, "schedule": a.schedule,
                    "datasets": [d["id"] for d in a.datasets]})
    return out


@router.get("/jobs", response_model=list[JobOut], summary="Recent ingestion jobs (public, for transparency)")
def list_jobs(adapter: str | None = None, status: str | None = None, limit: int = Query(30, le=200), db: Session = Depends(get_db)):
    stmt = select(IngestionJob).order_by(IngestionJob.created_at.desc()).limit(limit)
    if adapter:
        stmt = stmt.where(IngestionJob.adapter == adapter)
    if status:
        stmt = stmt.where(IngestionJob.status == status)
    return [_public(j) for j in db.scalars(stmt)]


@router.get("/jobs/{job_id}", response_model=JobDetail, summary="Job detail with logs")
def get_job(job_id: int, db: Session = Depends(get_db)):
    job = db.get(IngestionJob, job_id)
    if job is None:
        raise HTTPException(404, "Job not found")
    logs = db.scalars(select(IngestionLog).where(IngestionLog.job_id == job_id).order_by(IngestionLog.id)).all()
    return {**_public(job), "logs": logs}


@router.post("/jobs", response_model=JobOut, status_code=202, summary="Queue an ingestion run (admin)")
def queue_job(body: JobCreate, background: BackgroundTasks, run_inline: bool = False, _: str = Depends(require_admin), db: Session = Depends(get_db)):
    if body.adapter == "csv-import":
        raise HTTPException(422, "Use POST /ingestion/uploads for CSV imports")
    try:
        job_id = create_job(body.adapter, "api", body.params)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    if run_inline:
        background.add_task(run_job, job_id)
    return _public(db.get(IngestionJob, job_id))


@router.post("/uploads", response_model=JobOut, status_code=202, summary="Upload a CSV dataset (admin)")
async def upload_csv(background: BackgroundTasks, file: UploadFile = File(...), metadata: str = Form(..., description="JSON matching UploadMeta"),
                     _: str = Depends(require_admin), db: Session = Depends(get_db)):
    settings = get_settings()
    try:
        meta = UploadMeta.model_validate(json.loads(metadata))
    except (json.JSONDecodeError, ValidationError) as exc:
        raise HTTPException(422, f"Invalid metadata: {exc}") from exc
    name = (file.filename or "").lower()
    if not name.endswith(".csv") or (file.content_type and file.content_type not in ALLOWED_UPLOAD_TYPES):
        raise HTTPException(415, "Only .csv files are accepted")
    content = await file.read(settings.upload_max_bytes + 1)
    if len(content) > settings.upload_max_bytes:
        raise HTTPException(413, f"File exceeds {settings.upload_max_bytes // (1024 * 1024)} MB")
    if b"\x00" in content[:4096]:
        raise HTTPException(415, "File is not a text CSV")
    folder = settings.data_cache_dir / "uploads"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{secrets.token_hex(8)}.csv"  # never trust the client filename
    path.write_bytes(content)
    job_id = create_job("csv-import", "api", {"upload_path": str(path), "dataset": meta.model_dump(mode="json")})
    background.add_task(run_job, job_id)
    return _public(db.get(IngestionJob, job_id))


def _public(job: IngestionJob) -> dict:
    data = JobOut.model_validate(job).model_dump()
    params = dict(data["params"])
    if "upload_path" in params:
        params["upload_path"] = Path(params["upload_path"]).name
    data["params"] = params
    return data
