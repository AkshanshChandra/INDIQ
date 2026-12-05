"""The adapter contract every data source implements, and the shared pipeline.

Pipeline (BaseAdapter.run):
  1. ensure catalogue entries (source, datasets, indicators) are up to date
  2. fetch()        -> raw artefacts, archived with a SHA-256 checksum
  3. transform()    -> normalised record frame (adapter-specific normalisers)
  4. validate       -> schema, temporal and geographic validators
  5. de-duplicate   -> within-batch duplicates counted and dropped
  6. write          -> bulk upsert; inserted/updated counts tracked
  7. provenance     -> dataset_versions row, dataset coverage + quality refreshed
Every step logs to ingestion_logs.
"""

from __future__ import annotations

import gzip
import json
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any, ClassVar

import pandas as pd
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.models import (
    Dataset,
    DatasetSource,
    DatasetVersion,
    Indicator,
    IngestionJob,
    IngestionLog,
)
from ingestion.validators.report import ValidationReport
from ingestion.validators.schema import validate_records
from ingestion.validators.temporal import validate_periods

log = get_logger("ingestion")


class SourceUnavailable(RuntimeError):
    """Raised when a source cannot be used (e.g. missing credentials)."""


@dataclass
class RawArtefact:
    name: str
    content: bytes
    sha256: str
    url: str
    fetched_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    archive_path: str | None = None


@dataclass
class RunResult:
    dataset_id: str
    report: ValidationReport
    inserted: int = 0
    updated: int = 0
    unchanged: bool = False
    version_id: int | None = None


class IngestionContext:
    def __init__(self, db: Session, job: IngestionJob, settings: Settings | None = None) -> None:
        self.db = db
        self.job = job
        self.settings = settings or get_settings()
        self.params: dict[str, Any] = dict(job.params or {})

    def log(self, _level: str, _message: str, /, **context: Any) -> None:
        getattr(log, _level.lower(), log.info)(_message, job_id=self.job.id, adapter=self.job.adapter, **context)
        self.db.add(IngestionLog(job_id=self.job.id, level=_level.upper(), message=_message, context=json.loads(json.dumps(context, default=str))))
        self.db.flush()

    def archive(self, dataset_id: str, artefact: RawArtefact) -> RawArtefact:
        """Keep a gzip copy of every distinct raw payload so past versions can be re-processed."""
        if artefact.archive_path:  # adapter keeps its own durable cache (e.g. large NetCDF files)
            return artefact
        folder = self.settings.data_cache_dir / "raw" / dataset_id
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{artefact.sha256[:16]}-{artefact.name}.gz"
        if not path.exists():
            with gzip.open(path, "wb") as fh:
                fh.write(artefact.content)
        artefact.archive_path = str(path)
        return artefact


class BaseAdapter(ABC):
    """Subclass, set the class attributes, implement fetch() and transform()."""

    id: ClassVar[str]
    source: ClassVar[dict]
    datasets: ClassVar[list[dict]]
    indicators: ClassVar[list[dict]] = []
    schedule: ClassVar[dict | None] = None  # APScheduler cron kwargs
    requires: ClassVar[tuple[str, ...]] = ()  # adapter ids that must have run first

    # --- hooks -----------------------------------------------------------------
    def availability(self, settings: Settings) -> tuple[str, str | None]:
        return "active", None

    @abstractmethod
    def fetch(self, ctx: IngestionContext) -> list[RawArtefact]: ...

    @abstractmethod
    def transform(self, ctx: IngestionContext, raw: list[RawArtefact], report: ValidationReport) -> dict[str, pd.DataFrame]:
        """Return normalised record frames keyed by dataset id."""

    def stale_after(self, dataset_id: str):  # noqa: ANN201 - optional timedelta
        return None

    def after_write(self, ctx: IngestionContext, results: list[RunResult]) -> None:  # noqa: B027 - optional hook
        """Hook for derived tables (e.g. station metadata)."""

    # --- pipeline ----------------------------------------------------------------
    def ensure_catalogue(self, db: Session) -> None:
        settings = get_settings()
        status, detail = self.availability(settings)
        src = db.get(DatasetSource, self.source["id"]) or DatasetSource(id=self.source["id"])
        for k, v in self.source.items():
            setattr(src, k, v)
        src.status, src.status_detail = status, detail
        db.merge(src)
        for spec in self.datasets:
            ds = db.get(Dataset, spec["id"]) or Dataset(id=spec["id"])
            for k, v in spec.items():
                setattr(ds, k, v)
            ds.source_id = self.source["id"]
            if status == "needs_credentials":
                ds.integration_status = "needs_credentials"
            db.merge(ds)
        db.flush()
        for i, spec in enumerate(self.indicators):
            ind = db.get(Indicator, spec["id"]) or Indicator(id=spec["id"])
            for k, v in spec.items():
                setattr(ind, k, v)
            ind.sort_order = spec.get("sort_order", i)
            db.merge(ind)
        db.flush()

    def run(self, ctx: IngestionContext) -> list[RunResult]:
        self.ensure_catalogue(ctx.db)
        status, detail = self.availability(ctx.settings)
        if status != "active":
            raise SourceUnavailable(detail or status)
        ctx.log("info", "fetch.start")
        raw = self.fetch(ctx)
        ctx.log("info", "fetch.done", artefacts=[{"name": r.name, "bytes": len(r.content), "sha256": r.sha256[:16]} for r in raw])

        results: list[RunResult] = []
        checksum = combined_checksum(raw)
        report = ValidationReport()
        frames = self.transform(ctx, raw, report)
        for dataset_id, frame in frames.items():
            results.append(self._load_dataset(ctx, dataset_id, frame, raw, checksum, report))
        self.after_write(ctx, results)
        return results

    def _load_dataset(self, ctx: IngestionContext, dataset_id: str, frame: pd.DataFrame, raw: list[RawArtefact], checksum: str, base_report: ValidationReport) -> RunResult:
        db = ctx.db
        report = ValidationReport(issues=dict(base_report.issues), examples=dict(base_report.examples), checks=list(base_report.checks),
                                  unmatched_regions=base_report.unmatched_regions)
        last = db.scalar(select(DatasetVersion).where(DatasetVersion.dataset_id == dataset_id).order_by(DatasetVersion.version_number.desc()).limit(1))
        if last is not None and last.source_checksum == checksum and not ctx.params.get("force"):
            ctx.log("info", "load.unchanged", dataset=dataset_id, checksum=checksum[:16])
            refresh_dataset_stats(db, dataset_id)
            return RunResult(dataset_id, report, unchanged=True, version_id=last.id)

        known = set(db.scalars(select(Indicator.id).where(Indicator.dataset_id == dataset_id)))
        valid = validate_records(frame, report, known)
        valid = validate_periods(valid, report, stale_after=self.stale_after(dataset_id))
        from ingestion.validators.geographic import check_region_refs

        valid = check_region_refs(db, valid, report)
        key = ["indicator_id", "region_id", "station_key", "period_start", "granularity"]
        dupes = valid.duplicated(subset=key, keep="last")
        report.duplicates += int(dupes.sum())
        report.add_issue("duplicate_in_batch", int(dupes.sum()))
        valid = valid[~dupes]
        report.rows_valid = len(valid)
        report.check("dedupe.batch", True, f"{int(dupes.sum())} duplicate rows dropped")

        archive_path = None
        for art in raw:
            ctx.archive(dataset_id, art)
            archive_path = art.archive_path
        number = (last.version_number + 1) if last else 1
        version = DatasetVersion(dataset_id=dataset_id, version_number=number, ingestion_job_id=ctx.job.id, source_checksum=checksum,
                                 raw_archive_path=archive_path if len(raw) == 1 else str(Path(archive_path).parent) if archive_path else None)
        db.add(version)
        db.flush()

        inserted, updated = write_records(db, dataset_id, version.id, valid)
        version.records_total = len(valid)
        version.records_inserted, version.records_updated = inserted, updated
        if len(valid):
            version.temporal_start = valid["period_start"].min().date()
            version.temporal_end = (valid["period_end"].max() - pd.Timedelta(seconds=1)).date()  # period ends are exclusive
        version.validation = report.as_dict()
        version.notes = f"{inserted} inserted, {updated} updated, {report.rows_rejected} rejected"
        db.flush()
        ctx.log("info", "load.done", dataset=dataset_id, version=number, inserted=inserted, updated=updated, rejected=report.rows_rejected)
        refresh_dataset_stats(db, dataset_id)
        return RunResult(dataset_id, report, inserted, updated, version_id=version.id)


def write_records(db: Session, dataset_id: str, version_id: int, df: pd.DataFrame) -> tuple[int, int]:
    """Bulk upsert via COPY into a temp table. Returns (inserted, updated)."""
    if df.empty:
        return 0, 0
    conn = db.connection().connection.driver_connection  # psycopg connection
    with conn.cursor() as cur:
        cur.execute(
            "CREATE TEMP TABLE IF NOT EXISTS _stage (indicator_id text, region_id text, station_id int, period_start timestamptz,"
            " period_end timestamptz, granularity text, value double precision, quality_flag text, attributes jsonb) ON COMMIT DROP"
        )
        cur.execute("TRUNCATE _stage")
        with cur.copy("COPY _stage FROM STDIN") as copy:
            for row in df.itertuples(index=False):
                station = getattr(row, "station_id", None)
                copy.write_row((
                    row.indicator_id,
                    None if pd.isna(row.region_id) else row.region_id,
                    None if station is None or pd.isna(station) else int(station),
                    row.period_start.to_pydatetime(),
                    row.period_end.to_pydatetime(),
                    row.granularity,
                    None if pd.isna(row.value) else float(row.value),
                    row.quality_flag or "ok",
                    json.dumps(row.attributes or {}, default=str),
                ))
        cur.execute(
            """
            INSERT INTO dataset_records (dataset_id, indicator_id, region_id, station_id, period_start, period_end, granularity,
                                         value, quality_flag, version_id, attributes, ingested_at)
            SELECT %s, indicator_id, region_id, station_id, period_start, period_end, granularity, value, quality_flag, %s, attributes, now()
            FROM _stage
            ON CONFLICT ON CONSTRAINT uq_dataset_records_obs DO UPDATE SET
                value = EXCLUDED.value, quality_flag = EXCLUDED.quality_flag, period_end = EXCLUDED.period_end,
                attributes = EXCLUDED.attributes, version_id = EXCLUDED.version_id, ingested_at = now()
            WHERE dataset_records.value IS DISTINCT FROM EXCLUDED.value
               OR dataset_records.quality_flag IS DISTINCT FROM EXCLUDED.quality_flag
               OR dataset_records.attributes IS DISTINCT FROM EXCLUDED.attributes
            RETURNING (xmax = 0) AS inserted
            """,
            (dataset_id, version_id),
        )
        flags = [r[0] for r in cur.fetchall()]
    return sum(flags), len(flags) - sum(flags)


def refresh_dataset_stats(db: Session, dataset_id: str) -> None:
    """Recompute coverage columns and the quality score from stored data."""
    from app.services.quality import compute_quality

    ds = db.get(Dataset, dataset_id)
    if ds is None:
        return
    row = db.execute(text(
        """
        SELECT count(*) AS n, min(period_start)::date AS t0, (max(period_end) - interval '1 second')::date AS t1, max(period_start) AS latest,
               count(DISTINCT coalesce(r.region_id, s.district_id)) AS regions
        FROM dataset_records r LEFT JOIN monitoring_stations s ON s.id = r.station_id
        WHERE r.dataset_id = :d
        """
    ), {"d": dataset_id}).one()
    states = db.scalars(text(
        """
        SELECT DISTINCT coalesce(CASE WHEN g.level='state' THEN g.id END, g.state_id, s.state_id)
        FROM dataset_records r LEFT JOIN regions g ON g.id = r.region_id LEFT JOIN monitoring_stations s ON s.id = r.station_id
        WHERE r.dataset_id = :d
        """
    ), {"d": dataset_id}).all()
    ds.record_count = int(row.n)
    ds.temporal_start, ds.temporal_end = row.t0, row.t1
    ds.region_count = int(row.regions)
    ds.state_coverage = sorted(s for s in states if s)
    ds.last_source_update_at = row.latest
    first = db.scalar(select(func.min(DatasetVersion.created_at)).where(DatasetVersion.dataset_id == dataset_id))
    ds.first_collected_at = first
    ds.last_ingested_at = datetime.now(UTC)
    ds.quality = compute_quality(db, ds)
    db.flush()


def combined_checksum(raw: list[RawArtefact]) -> str:
    import hashlib

    if len(raw) == 1:
        return raw[0].sha256
    return hashlib.sha256("+".join(sorted(r.sha256 for r in raw)).encode()).hexdigest()


def month_bounds(year: int, month: int) -> tuple[datetime, datetime]:
    start = datetime(year, month, 1, tzinfo=UTC)
    end = datetime(year + (month == 12), month % 12 + 1, 1, tzinfo=UTC)
    return start, end


def as_date(d: datetime | date) -> date:
    return d.date() if isinstance(d, datetime) else d
