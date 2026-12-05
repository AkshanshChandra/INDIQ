"""Aggregate IMD 0.25° daily gridded rainfall to regions.

Region value = unweighted mean, over the grid cells whose centres fall inside the
region polygon, of each cell's rainfall total for the period. Regions too small
to contain a cell centre use the nearest valid cell (flagged 'estimated').
"""

from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import numpy as np
from scipy import sparse
from scipy.io import netcdf_file

MISSING = -999.0


@dataclass
class RainGrid:
    year: int
    lats: np.ndarray  # (ny,)
    lons: np.ndarray  # (nx,)
    days: list[date]
    rain: np.ndarray  # (nt, ny, nx) float32, NaN = missing

    @property
    def n_cells(self) -> int:
        return self.lats.size * self.lons.size


def read_imd_netcdf(path: Path, year: int) -> RainGrid:
    with netcdf_file(str(path), "r", mmap=False) as nc:
        lats = np.array(nc.variables["LATITUDE"][:], dtype=float)
        lons = np.array(nc.variables["LONGITUDE"][:], dtype=float)
        time = np.array(nc.variables["TIME"][:], dtype=float)
        rain = np.array(nc.variables["RAINFALL"][:], dtype=np.float32)
    rain[rain <= MISSING + 1] = np.nan
    origin = date(1900, 12, 31)  # "days since 1900-12-31"
    days = [origin + timedelta(days=int(t)) for t in time]
    if days and days[0].year != year:
        raise ValueError(f"File for {year} starts on {days[0]}")
    return RainGrid(year, lats, lons, days, rain)


def cell_index(grid: RainGrid, iy: int, ix: int) -> int:
    return iy * grid.lons.size + ix


def valid_cell_mask(grid: RainGrid) -> np.ndarray:
    """Cells that carry data (inside India's land mask) on at least one day."""
    return (~np.isnan(grid.rain)).any(axis=0).ravel()


def period_totals(grid: RainGrid) -> dict[tuple[str, int], np.ndarray]:
    """Per-cell totals keyed by ('month', m), ('year', 0), ('jjas', 0).

    A cell-period with any missing day is NaN. Months are only produced when
    the file covers the whole month.
    """
    months = np.array([d.month for d in grid.days])
    flat = grid.rain.reshape(len(grid.days), -1)
    out: dict[tuple[str, int], np.ndarray] = {}
    for m in range(1, 13):
        sel = months == m
        if not sel.any():
            continue
        days_in_month = (date(grid.year + (m == 12), m % 12 + 1, 1) - date(grid.year, m, 1)).days
        if sel.sum() < days_in_month:
            continue  # incomplete month
        block = flat[sel]
        tot = block.sum(axis=0)  # NaN propagates
        out[("month", m)] = tot
    if all(("month", m) in out for m in range(1, 13)):
        out[("year", 0)] = sum(out[("month", m)] for m in range(1, 13))
    if all(("month", m) in out for m in (6, 7, 8, 9)):
        out[("jjas", 0)] = sum(out[("month", m)] for m in (6, 7, 8, 9))
    return out


def membership_matrix(memberships: dict[str, list[int]], n_cells: int) -> tuple[list[str], sparse.csr_matrix]:
    region_ids = sorted(memberships)
    rows, cols = [], []
    for r, rid in enumerate(region_ids):
        for c in memberships[rid]:
            rows.append(r)
            cols.append(c)
    mat = sparse.csr_matrix((np.ones(len(rows), dtype=np.float64), (rows, cols)), shape=(len(region_ids), n_cells))
    return region_ids, mat


def regional_means(mat: sparse.csr_matrix, values: np.ndarray, min_share: float = 0.5) -> tuple[np.ndarray, np.ndarray]:
    """Return (mean, n_valid_cells) per region, NaN where < min_share of cells have data."""
    present = ~np.isnan(values)
    sums = mat @ np.where(present, values, 0.0)
    counts = mat @ present.astype(np.float64)
    totals = np.asarray(mat.sum(axis=1)).ravel()
    with np.errstate(invalid="ignore", divide="ignore"):
        means = sums / counts
    means[(counts == 0) | (counts < min_share * totals)] = np.nan
    return means, counts
