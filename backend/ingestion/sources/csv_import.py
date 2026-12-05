"""Manual CSV import for datasets without an API (admin-only).

Expected columns (header row, UTF-8):
  region_id      CivicPulse region id (e.g. in-mh-pune)   — or —
  region_name    + optional state (name or id) for name matching
  period         YYYY, YYYY-MM or YYYY-MM-DD
  value          number (blank = missing)

The uploader declares provenance (title, provider, licence, source URL); CivicPulse
labels the dataset as user-imported and validates every row.
"""

import io
import re
from datetime import UTC, datetime

import pandas as pd
from sqlalchemy import text

from app.models import Dataset, Indicator
from ingestion.base import BaseAdapter, IngestionContext, RawArtefact
from ingestion.regions import norm_name, slugify, state_region_id
from ingestion.validators.report import ValidationReport

PERIOD_RE = re.compile(r"^(\d{4})(?:-(\d{2}))?(?:-(\d{2}))?$")
MAX_ROWS = 200_000


def parse_period(raw: str) -> tuple[datetime, datetime, str] | None:
    m = PERIOD_RE.match(str(raw).strip())
    if not m:
        return None
    y, mo, d = int(m.group(1)), m.group(2), m.group(3)
    try:
        if d:
            start = datetime(y, int(mo), int(d), tzinfo=UTC)
            return start, start + pd.Timedelta(days=1), "day"
        if mo:
            start = datetime(y, int(mo), 1, tzinfo=UTC)
            return start, datetime(y + (int(mo) == 12), int(mo) % 12 + 1, 1, tzinfo=UTC), "month"
        return datetime(y, 1, 1, tzinfo=UTC), datetime(y + 1, 1, 1, tzinfo=UTC), "year"
    except ValueError:
        return None


def read_csv_safely(content: bytes) -> pd.DataFrame:
    if b"\x00" in content[:4096]:
        raise ValueError("File looks binary, not CSV")
    try:
        txt = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("CSV must be UTF-8 encoded") from exc
    df = pd.read_csv(io.StringIO(txt), dtype=str, keep_default_na=False, nrows=MAX_ROWS + 1)
    if len(df) > MAX_ROWS:
        raise ValueError(f"CSV has more than {MAX_ROWS:,} rows")
    df.columns = [c.strip().lower() for c in df.columns]
    return df


class CsvImportAdapter(BaseAdapter):
    id = "csv-import"
    source = {
        "id": "manual-import",
        "name": "Manual CSV imports",
        "provider": "Uploaded by CivicPulse administrators",
        "homepage_url": "https://github.com/civicpulse/civicpulse/blob/main/docs/data.md#manual-csv-import",
        "access_method": "manual",
        "requires_credentials": False,
        "terms_notes": "Provenance and licence are declared by the uploader and shown on the dataset page.",
    }
    datasets: list[dict] = []

    def ensure_catalogue(self, db) -> None:  # noqa: ANN001
        super().ensure_catalogue(db)

    def run(self, ctx: IngestionContext):  # noqa: ANN201
        meta = ctx.params["dataset"]
        ds_id = "import-" + slugify(meta["title"])[:60]
        ind_id = f"{ds_id[:40]}-{slugify(meta['indicator_name'])[:20]}"
        self.datasets = [{
            "id": ds_id, "title": meta["title"], "summary": meta.get("summary") or meta["title"],
            "description": meta.get("description") or meta.get("summary") or meta["title"],
            "category": meta.get("category", "other"), "tags": meta.get("tags", []), "provider": meta["provider"],
            "source_url": meta["source_url"], "license_name": meta["license_name"], "license_url": meta.get("license_url"),
            "attribution": meta.get("attribution") or f"Source: {meta['provider']}", "citation": meta.get("citation"),
            "update_frequency": meta.get("update_frequency", "static"), "expected_update_days": None,
            "geographic_levels": [], "source_format": "CSV", "export_formats": ["csv", "json"],
            "methodology": meta.get("methodology") or "Imported from a CSV file supplied by an administrator.",
            "caveats": ["User-imported dataset: provenance is as declared by the uploader."],
            "schema_fields": [{"name": "region", "type": "string", "description": "Region"}, {"name": "period", "type": "string", "description": "Period"},
                              {"name": "value", "type": "number", "description": meta["indicator_name"]}],
            "integration_status": "integrated",
        }]
        self.indicators = [{
            "id": ind_id, "dataset_id": ds_id, "name": meta["indicator_name"], "short_name": meta["indicator_name"][:48],
            "description": meta.get("indicator_description") or meta["indicator_name"], "unit": meta.get("unit", ""),
            "comparability_key": f"import:{ind_id}", "granularity": "year", "aggregation": "mean", "higher_is": "neutral",
            "geographic_levels": [], "methodology": meta.get("methodology"),
        }]
        self._indicator = ind_id
        self._dataset = ds_id
        return super().run(ctx)

    def fetch(self, ctx: IngestionContext) -> list[RawArtefact]:
        import hashlib
        from pathlib import Path

        path = Path(ctx.params["upload_path"])
        content = path.read_bytes()
        return [RawArtefact(path.name, content, hashlib.sha256(content).hexdigest(), f"upload:{path.name}")]

    def transform(self, ctx: IngestionContext, raw: list[RawArtefact], report: ValidationReport) -> dict[str, pd.DataFrame]:
        df = read_csv_safely(raw[0].content)
        if "value" not in df.columns or "period" not in df.columns or not ({"region_id", "region_name"} & set(df.columns)):
            raise ValueError("CSV needs columns: period, value and region_id or region_name")
        regions = ctx.db.execute(text("SELECT id, name, state_id, level FROM regions WHERE level IN ('country','state','district','city')")).all()
        by_id = {r.id for r in regions}
        by_name: dict[tuple[str, str | None], str] = {}
        for r in regions:
            by_name.setdefault((norm_name(r.name), r.state_id), r.id)
            by_name.setdefault((norm_name(r.name), None), r.id)
        rows = []
        levels = set()
        for _, r in df.iterrows():
            rid = r.get("region_id", "").strip().lower() or None
            if rid and rid not in by_id:
                rid = None
            if rid is None and r.get("region_name"):
                st = r.get("state", "").strip()
                st_id = st.lower() if st.lower() in by_id else state_region_id(st) if st else None
                rid = by_name.get((norm_name(r["region_name"]), st_id)) or (by_name.get((norm_name(r["region_name"]), None)) if not st else None)
            period = parse_period(r["period"])
            raw_val = r["value"].strip().replace(",", "")
            try:
                value = float(raw_val) if raw_val else None
            except ValueError:
                report.add_issue("non_numeric_value", example=raw_val)
                report.rows_rejected += 1
                continue
            if rid is None:
                report.unmatched_regions += 1
                report.add_issue("unmatched_region", example=r.get("region_id") or r.get("region_name"))
                continue
            if period is None:
                report.add_issue("invalid_period", example=r["period"])
                report.rows_rejected += 1
                continue
            levels.add(next(x.level for x in regions if x.id == rid))
            rows.append({"indicator_id": self._indicator, "region_id": rid, "station_key": None, "period_start": period[0],
                         "period_end": period[1], "granularity": period[2], "value": value,
                         "quality_flag": "ok" if value is not None else "missing", "attributes": {}})
        ds = ctx.db.get(Dataset, self._dataset)
        ds.geographic_levels = sorted(levels)
        ind = ctx.db.get(Indicator, self._indicator)
        ind.geographic_levels = sorted(levels)
        if rows:
            ind.granularity = rows[0]["granularity"]
        return {self._dataset: pd.DataFrame(rows)}
