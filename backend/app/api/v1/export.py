"""CSV/JSON export. CSV cells are protected against spreadsheet formula injection."""

import csv
import io
import json
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.models import Dataset

router = APIRouter(prefix="/export", tags=["export"])
MAX_EXPORT_ROWS = 250_000
COLUMNS = ["dataset_id", "indicator_id", "indicator_name", "unit", "region_id", "region_name", "region_level", "station",
           "period_start", "period_end", "granularity", "value", "quality_flag"]


def safe_cell(v: object) -> object:
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + v
    return v


def _query(db: Session, dataset: str, indicator: str | None, region: str | None, start: datetime | None, end: datetime | None):  # noqa: ANN202
    ds = db.get(Dataset, dataset)
    if ds is None:
        raise HTTPException(404, f"Dataset '{dataset}' not found")
    if "csv" not in ds.export_formats and "json" not in ds.export_formats:
        raise HTTPException(422, "This dataset does not support record export")
    where, params = ["d.dataset_id = :ds"], {"ds": dataset, "lim": MAX_EXPORT_ROWS}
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
    sql = f"""
        SELECT d.dataset_id, d.indicator_id, i.name indicator_name, i.unit, d.region_id, g.name region_name, g.level region_level, s.name station,
               d.period_start, d.period_end, d.granularity, d.value, d.quality_flag
        FROM dataset_records d JOIN indicators i ON i.id=d.indicator_id LEFT JOIN regions g ON g.id=d.region_id
        LEFT JOIN monitoring_stations s ON s.id=d.station_id WHERE {' AND '.join(where)}
        ORDER BY d.indicator_id, d.region_id, d.period_start LIMIT :lim"""
    return ds, db.execute(text(sql), params)


@router.get("/csv", summary="Download records as CSV")
def export_csv(dataset: str, indicator: str | None = None, region: str | None = None, start: datetime | None = None, end: datetime | None = None,
               db: Session = Depends(get_db)):
    ds, result = _query(db, dataset, indicator, region, start, end)

    def rows():  # noqa: ANN202
        buf = io.StringIO()
        writer = csv.writer(buf)
        buf.write(f"# {ds.title}\n# {ds.attribution}\n# Licence: {ds.license_name}. Exported from CivicPulse {datetime.now().date()}\n")
        writer.writerow(COLUMNS)
        for r in result:
            writer.writerow([safe_cell(v.isoformat() if isinstance(v, datetime) else v) for v in r])
            if buf.tell() > 64_000:
                yield buf.getvalue()
                buf.seek(0)
                buf.truncate()
        yield buf.getvalue()

    name = f"civicpulse_{dataset}{'_' + indicator if indicator else ''}{'_' + region if region else ''}.csv"
    return StreamingResponse(rows(), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.get("/json", summary="Download records as JSON")
def export_json(dataset: str, indicator: str | None = None, region: str | None = None, start: datetime | None = None, end: datetime | None = None,
                db: Session = Depends(get_db)):
    ds, result = _query(db, dataset, indicator, region, start, end)

    def body():  # noqa: ANN202
        meta = {"dataset": ds.id, "title": ds.title, "attribution": ds.attribution, "license": ds.license_name, "source_url": ds.source_url,
                "exported_at": datetime.now().astimezone().isoformat()}
        yield '{"meta": ' + json.dumps(meta) + ', "records": ['
        first = True
        for r in result:
            yield ("" if first else ",") + json.dumps(dict(zip(COLUMNS, r, strict=True)), default=str)
            first = False
        yield "]}"

    name = f"civicpulse_{dataset}{'_' + indicator if indicator else ''}{'_' + region if region else ''}.json"
    return StreamingResponse(body(), media_type="application/json", headers={"Content-Disposition": f'attachment; filename="{name}"'})
