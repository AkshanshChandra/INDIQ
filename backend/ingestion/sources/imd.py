"""IMD high-resolution (0.25° x 0.25°) daily gridded rainfall, 1901 onward.

Freely downloadable from IMD Pune without registration. Gauge-based observational
product (Pai et al., 2014). CivicPulse aggregates it to districts, states and India.
"""

import hashlib
from datetime import UTC, datetime

import numpy as np
import pandas as pd
from sqlalchemy import text

from ingestion.base import BaseAdapter, IngestionContext, RawArtefact, month_bounds
from ingestion.http import fetch_bytes
from ingestion.normalizers.rainfall import (
    cell_index,
    membership_matrix,
    period_totals,
    read_imd_netcdf,
    regional_means,
    valid_cell_mask,
)
from ingestion.validators.report import ValidationReport

DOWNLOAD_URL = "https://www.imdpune.gov.in/cmpg/Griddata/RF25.php"
PAGE_URL = "https://www.imdpune.gov.in/cmpg/Griddata/Rainfall_25_NetCDF.html"
DATASET_ID = "imd-rainfall-gridded"

_COMMON = {"dataset_id": DATASET_ID, "unit": "mm", "aggregation": "sum", "higher_is": "neutral",
           "geographic_levels": ["country", "state", "district"]}
INDICATORS = [
    {**_COMMON, "id": "rainfall_annual", "name": "Annual rainfall", "short_name": "Annual rainfall", "granularity": "year",
     "comparability_key": "rainfall_annual_mm", "sort_order": 0,
     "description": "Total rainfall for the calendar year, averaged over the region's 0.25° grid cells.",
     "methodology": "Sum of daily IMD gridded rainfall per cell for the year, then the unweighted mean across cells whose centres lie in the region."},
    {**_COMMON, "id": "rainfall_jjas", "name": "Southwest monsoon rainfall (Jun–Sep)", "short_name": "Monsoon rainfall", "granularity": "season",
     "comparability_key": "rainfall_jjas_mm", "sort_order": 1,
     "description": "Total rainfall from 1 June to 30 September, the southwest monsoon season.",
     "methodology": "Sum of daily IMD gridded rainfall per cell for June–September, then the unweighted mean across the region's cells."},
    {**_COMMON, "id": "rainfall_monthly", "name": "Monthly rainfall", "short_name": "Monthly rainfall", "granularity": "month",
     "comparability_key": "rainfall_monthly_mm", "sort_order": 2,
     "description": "Total rainfall in the calendar month, averaged over the region's grid cells.",
     "methodology": "Sum of daily IMD gridded rainfall per cell for the month, then the unweighted mean across the region's cells."},
]


class ImdGriddedRainfallAdapter(BaseAdapter):
    id = "imd-gridded-rainfall"
    schedule = {"day": 1, "hour": 3, "minute": 10}  # monthly check for a newly published year
    source = {
        "id": "imd-pune-gridded",
        "name": "IMD Pune gridded rainfall archive",
        "provider": "India Meteorological Department (IMD), Climate Research and Services, Pune",
        "homepage_url": PAGE_URL,
        "access_method": "download",
        "requires_credentials": False,
        "terms_notes": "Published openly by IMD Pune for download. Cite Pai et al. (2014). Check IMD's data policy before commercial redistribution.",
    }
    datasets = [{
        "id": DATASET_ID,
        "title": "Rainfall — IMD 0.25° gridded daily rainfall, aggregated to districts",
        "summary": "Monthly, monsoon-season and annual rainfall for every district and state, derived from IMD's gauge-based gridded data.",
        "description": (
            "IMD's high-resolution daily gridded rainfall dataset interpolates observations from about 6,955 rain gauges onto a 0.25° grid "
            "(Pai et al., 2014). CivicPulse downloads the yearly NetCDF files and aggregates them to calendar months, the June–September "
            "southwest monsoon season and calendar years, for India, each state/UT and each district."
        ),
        "category": "climate",
        "tags": ["rainfall", "monsoon", "precipitation", "imd", "climate", "weather"],
        "provider": "India Meteorological Department (IMD)",
        "source_url": PAGE_URL,
        "license_name": "IMD open download (attribution required)",
        "license_url": "https://mausam.imd.gov.in/",
        "attribution": "Rainfall data: India Meteorological Department, Pune (0.25° gridded rainfall, Pai et al. 2014).",
        "citation": "Pai D.S., Sridhar L., Rajeevan M., Sreejith O.P., Satbhai N.S., Mukhopadhyay B. (2014). Development of a new high spatial "
                    "resolution (0.25° × 0.25°) long period (1901-2010) daily gridded rainfall data set over India. MAUSAM 65(1): 1-18.",
        "update_frequency": "annual",
        "expected_update_days": 400,
        "geographic_levels": ["country", "state", "district"],
        "source_format": "NetCDF",
        "export_formats": ["csv", "json"],
        "methodology": (
            "For each year, daily grids (mm, IMD rainfall day ending 08:30 IST) are summed per cell into monthly, June–September and annual "
            "totals. A cell-period with any missing day is excluded. The region value is the unweighted mean of the totals of cells whose centres "
            "fall inside the region polygon (PostGIS ST_Contains). A value is published only when at least 50% of the region's cells have data. "
            "Districts too small to contain a cell centre use the nearest valid cell and are flagged 'estimated'."
        ),
        "caveats": [
            "Gridded values are interpolated from gauges, so small districts (e.g. Mumbai City) are represented by one or a few 27 km cells.",
            "Region means are unweighted by cell area; cell area varies by under 4% within a typical state.",
            "These are CivicPulse aggregations of IMD data, not IMD's official district rainfall statistics.",
        ],
        "schema_fields": [
            {"name": "region_id", "type": "string", "description": "District, state or country id"},
            {"name": "indicator", "type": "string", "description": "rainfall_monthly | rainfall_jjas | rainfall_annual"},
            {"name": "period_start", "type": "date", "description": "First day of the period"},
            {"name": "value", "type": "number", "description": "Rainfall total in millimetres"},
            {"name": "cells", "type": "integer", "description": "Grid cells contributing to the mean"},
        ],
    }]
    indicators = INDICATORS

    def _years(self, ctx: IngestionContext) -> list[int]:
        if "years" in ctx.params:
            start, _, end = str(ctx.params["years"]).partition("-")
            return list(range(int(start), int(end or start) + 1))
        return ctx.settings.rainfall_year_range

    def fetch(self, ctx: IngestionContext) -> list[RawArtefact]:
        folder = ctx.settings.data_cache_dir / "imd"
        folder.mkdir(parents=True, exist_ok=True)
        out = []
        for year in self._years(ctx):
            path = folder / f"RF25_ind{year}_rfp25.nc"
            if not path.exists() or path.stat().st_size < 1_000_000:
                res = fetch_bytes(DOWNLOAD_URL, method="POST", data={"RF25": str(year)}, max_bytes=60 * 1024 * 1024)
                if not res.content.startswith(b"CDF"):
                    ctx.log("warning", "imd.year_unavailable", year=year, content_type=res.content_type)
                    continue
                path.write_bytes(res.content)
                ctx.log("info", "imd.downloaded", year=year, bytes=len(res.content))
            sha = hashlib.sha256(path.read_bytes()).hexdigest()
            out.append(RawArtefact(path.name, b"", sha, f"{DOWNLOAD_URL} (RF25={year})", archive_path=str(path)))
        if not out:
            raise RuntimeError("No IMD rainfall years could be downloaded")
        return out

    def transform(self, ctx: IngestionContext, raw: list[RawArtefact], report: ValidationReport) -> dict[str, pd.DataFrame]:
        db = ctx.db
        grids = [read_imd_netcdf(__import__("pathlib").Path(a.archive_path), int(a.name[8:12])) for a in raw]
        g0 = grids[0]
        valid = valid_cell_mask(g0)
        memberships, estimated = self._memberships(db, g0, valid)
        report.check("rainfall.grid_cells", int(valid.sum()) > 4000, f"{int(valid.sum())} valid 0.25° land cells in the grid")
        report.add_issue("nearest_cell_estimate", len(estimated))
        regions, mat = membership_matrix(memberships, g0.n_cells)
        missing_regions = db.scalars(text("SELECT id FROM regions WHERE level IN ('state','district','country') AND NOT (id = ANY(:ids))"),
                                     {"ids": regions}).all()
        report.unmatched_regions += len(missing_regions)
        report.add_issue("region_without_cells", len(missing_regions), next(iter(missing_regions), None))

        rows = []
        for grid in grids:
            totals = period_totals(grid)
            for (kind, m), cells in totals.items():
                means, counts = regional_means(mat, cells.astype(np.float64))
                if kind == "month":
                    start, end = month_bounds(grid.year, m)
                    ind, gran = "rainfall_monthly", "month"
                elif kind == "jjas":
                    start, end = datetime(grid.year, 6, 1, tzinfo=UTC), datetime(grid.year, 10, 1, tzinfo=UTC)
                    ind, gran = "rainfall_jjas", "season"
                else:
                    start, end = datetime(grid.year, 1, 1, tzinfo=UTC), datetime(grid.year + 1, 1, 1, tzinfo=UTC)
                    ind, gran = "rainfall_annual", "year"
                for rid, v, n in zip(regions, means, counts, strict=True):
                    est = rid in estimated
                    rows.append({
                        "indicator_id": ind, "region_id": rid, "station_key": None, "period_start": start, "period_end": end,
                        "granularity": gran, "value": None if np.isnan(v) else round(float(v), 2),
                        "quality_flag": "missing" if np.isnan(v) else ("estimated" if est else "ok"),
                        "attributes": {"cells": int(n), "method": "nearest-cell" if est else "cell-centre-in-polygon"},
                    })
            ctx.log("info", "imd.aggregated", year=grid.year, periods=len(totals))
        return {DATASET_ID: pd.DataFrame(rows)}

    def _memberships(self, db, grid, valid) -> tuple[dict[str, list[int]], set[str]]:  # noqa: ANN001
        db.execute(text("CREATE TEMP TABLE IF NOT EXISTS _cells (idx int primary key, geom geometry(Point,4326)) ON COMMIT DROP"))
        db.execute(text("TRUNCATE _cells"))
        params = [{"i": cell_index(grid, iy, ix), "x": float(lon), "y": float(lat)}
                  for iy, lat in enumerate(grid.lats) for ix, lon in enumerate(grid.lons) if valid[cell_index(grid, iy, ix)]]
        db.execute(text("INSERT INTO _cells VALUES (:i, ST_SetSRID(ST_MakePoint(:x, :y), 4326))"), params)
        db.execute(text("CREATE INDEX IF NOT EXISTS _cells_gix ON _cells USING gist (geom)"))
        db.execute(text("ANALYZE _cells"))
        pairs = db.execute(text(
            """
            SELECT b.region_id, c.idx FROM geographic_boundaries b JOIN regions r ON r.id=b.region_id AND r.level IN ('state','district')
            JOIN _cells c ON ST_Contains(b.geom, c.geom)
            """
        )).all()
        memberships: dict[str, list[int]] = {"in": [p["i"] for p in params]}
        for rid, idx in pairs:
            memberships.setdefault(rid, []).append(idx)
        nearest = db.execute(text(
            """
            SELECT r.id, (SELECT c.idx FROM _cells c ORDER BY c.geom <-> r.centroid LIMIT 1) AS idx
            FROM regions r WHERE r.level IN ('state','district') AND r.centroid IS NOT NULL AND NOT (r.id = ANY(:ids))
            """
        ), {"ids": list(memberships)}).all()
        estimated = set()
        for rid, idx in nearest:
            if idx is not None:
                memberships[rid] = [idx]
                estimated.add(rid)
        return memberships, estimated
