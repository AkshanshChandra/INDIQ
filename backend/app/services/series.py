"""Time series and map values, with explicit geographic resolution rules.

Station-based indicators (CPCB) are aggregated to any level by averaging the
stations located there. Region-based indicators (rainfall, census) for a city
resolve to the district that contains most of its stations, and say so.
"""

from datetime import datetime

import numpy as np
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models import Indicator, Region

STATION_DATASETS = {"cpcb-aqi-realtime"}
AQI_BINS = [(0, 50, "Good"), (51, 100, "Satisfactory"), (101, 200, "Moderate"), (201, 300, "Poor"), (301, 400, "Very poor"), (401, 500, "Severe")]


def is_station_indicator(ind: Indicator) -> bool:
    return ind.dataset_id in STATION_DATASETS


def resolve_region(db: Session, region: Region, ind: Indicator) -> tuple[str | None, str | None]:
    """Return (region id to query, explanatory note)."""
    if is_station_indicator(ind):
        if region.level == "former_state":
            return None, f"{ind.short_name} is not available for former (2011) state boundaries."
        return region.id, None
    if region.level == "city":
        parent = db.get(Region, region.parent_id) if region.parent_id else None
        if parent is None or parent.level not in ("district", "state"):
            return None, f"{region.name} is a monitoring-network city with no polygon; no containing district found for {ind.short_name}."
        note = f"{ind.short_name} for {region.name} uses {parent.name} {parent.level}, which contains most of its monitoring stations."
        others = [d for d in (region.attributes or {}).get("districts", []) if d != parent.id]
        if others:
            names = [r.name for r in db.query(Region).filter(Region.id.in_(others)).limit(12)]
            verb = "is" if len(names) == 1 else "are"
            note += f" Some of its stations lie in {', '.join(names)}, which {verb} not included."
        return parent.id, note
    return region.id, None


def _station_filter(level: str) -> str:
    return {"city": "d.region_id = :rid", "district": "s.district_id = :rid", "state": "s.state_id = :rid", "country": "TRUE"}.get(level, "FALSE")


def series(db: Session, region: Region, ind: Indicator, start: datetime | None = None, end: datetime | None = None,
           limit: int = 5000) -> tuple[str | None, str | None, list[dict]]:
    rid, note = resolve_region(db, region, ind)
    if rid is None:
        return None, note, []
    params = {"ind": ind.id, "rid": rid, "start": start, "end": end, "limit": limit}
    window = "AND (CAST(:start AS timestamptz) IS NULL OR d.period_start >= :start) AND (CAST(:end AS timestamptz) IS NULL OR d.period_start <= :end)"
    if is_station_indicator(ind):
        level = db.get(Region, rid).level
        rows = db.execute(text(
            f"""
            SELECT * FROM (
              SELECT d.period_start AS ts, avg(d.value) AS value, count(d.value) AS n
              FROM dataset_records d JOIN monitoring_stations s ON s.id = d.station_id
              WHERE d.indicator_id = :ind AND {_station_filter(level)} {window}
              GROUP BY d.period_start ORDER BY d.period_start DESC LIMIT :limit
            ) x ORDER BY ts
            """
        ), params).all()
        return rid, note, [{"t": r.ts, "value": None if r.value is None else round(float(r.value), 1), "n": int(r.n)} for r in rows]
    rows = db.execute(text(
        f"""
        SELECT * FROM (
          SELECT d.period_start AS ts, d.value, d.quality_flag AS flag FROM dataset_records d
          WHERE d.indicator_id = :ind AND d.region_id = :rid {window} ORDER BY d.period_start DESC LIMIT :limit
        ) x ORDER BY ts
        """
    ), params).all()
    return rid, note, [{"t": r.ts, "value": r.value, "flag": r.flag} for r in rows]


def summarise(points: list[dict]) -> dict[str, float | None]:
    vals = np.array([p["value"] for p in points if p["value"] is not None], dtype=float)
    if not vals.size:
        return {"latest": None, "mean": None, "min": None, "max": None, "count": 0}
    return {"latest": float(vals[-1]), "mean": round(float(vals.mean()), 2), "min": float(vals.min()), "max": float(vals.max()), "count": int(vals.size)}


# ---------------------------------------------------------------- map
def _quantile_legend(values: list[float], k: int = 6) -> list[dict]:
    if not values:
        return []
    arr = np.array(values)
    edges = np.unique(np.quantile(arr, np.linspace(0, 1, k + 1)))
    if edges.size < 2:
        return [{"min": float(arr.min()), "max": float(arr.max()), "label": f"{arr.min():,.0f}", "color_index": 0}]
    bins = []
    for i in range(edges.size - 1):
        lo, hi = float(edges[i]), float(edges[i + 1])
        bins.append({"min": lo, "max": hi, "label": f"{lo:,.0f}–{hi:,.0f}", "color_index": i})
    return bins


def map_periods(db: Session, ind: Indicator, level: str) -> list[datetime]:
    if is_station_indicator(ind):
        return list(db.scalars(text(
            "SELECT DISTINCT period_start FROM dataset_records WHERE indicator_id=:i ORDER BY 1 DESC LIMIT 72"), {"i": ind.id}))
    return list(db.scalars(text(
        """
        SELECT DISTINCT d.period_start FROM dataset_records d JOIN regions r ON r.id=d.region_id
        WHERE d.indicator_id=:i AND r.level=:lvl ORDER BY 1 DESC LIMIT 400
        """), {"i": ind.id, "lvl": level}))


def map_values(db: Session, ind: Indicator, level: str, period: datetime | None, latest_if_none: bool = True) -> dict:
    """Values per region for one period. With latest_if_none=False a missing period yields an empty map, never another period."""
    periods = map_periods(db, ind, level)
    if period is None and periods and latest_if_none:
        period = periods[0]
    values: dict[str, float] = {}
    counts: dict[str, int] = {}
    note = None
    if period is not None:
        if is_station_indicator(ind):
            col = {"state": "s.state_id", "district": "s.district_id"}.get(level, "s.state_id")
            rows = db.execute(text(
                f"""
                SELECT {col} AS rid, avg(d.value) v, count(d.value) n FROM dataset_records d JOIN monitoring_stations s ON s.id=d.station_id
                WHERE d.indicator_id=:i AND d.value IS NOT NULL AND d.period_start = :p AND {col} IS NOT NULL GROUP BY 1
                """), {"i": ind.id, "p": period}).all()
            note = "Mean of station values in each region at the selected hour. Regions without stations are left blank."
        else:
            rows = db.execute(text(
                """
                SELECT d.region_id AS rid, d.value v, 1 n FROM dataset_records d JOIN regions r ON r.id=d.region_id
                WHERE d.indicator_id=:i AND r.level=:lvl AND d.period_start=:p AND d.value IS NOT NULL
                """), {"i": ind.id, "lvl": level, "p": period}).all()
        for r in rows:
            values[r.rid] = round(float(r.v), 2)
            counts[r.rid] = int(r.n)
    total = db.scalar(text("SELECT count(*) FROM regions WHERE level=:l"), {"l": level}) or 0
    if ind.id == "aqi" or ind.id.endswith("_subindex"):
        legend = [{"min": lo, "max": hi, "label": label, "color_index": i} for i, (lo, hi, label) in enumerate(AQI_BINS)]
        kind = "categorical"
    else:
        legend, kind = _quantile_legend(list(values.values())), "sequential"
    return {"period": period, "periods": periods, "values": values, "counts": counts, "legend": legend, "legend_kind": kind,
            "coverage": {"with_data": len(values), "total": int(total)}, "note": note}


def station_points(db: Session, indicator_id: str = "aqi") -> dict:
    latest = db.scalar(text("SELECT max(period_start) FROM dataset_records WHERE indicator_id=:i"), {"i": indicator_id})
    rows = db.execute(text(
        """
        SELECT DISTINCT ON (s.id) s.id, s.name, s.city_name, s.operator, ST_X(s.geom) lon, ST_Y(s.geom) lat, s.city_region_id, s.district_id,
               d.value, d.period_start, d.quality_flag, d.attributes
        FROM monitoring_stations s JOIN dataset_records d ON d.station_id = s.id AND d.indicator_id = :i
        WHERE s.geom IS NOT NULL AND d.period_start > CAST(:t AS timestamptz) - interval '6 hours'
        ORDER BY s.id, d.period_start DESC
        """
    ), {"i": indicator_id, "t": latest}).all() if latest else []
    return {
        "type": "FeatureCollection",
        "latest": latest.isoformat() if latest else None,
        "features": [{
            "type": "Feature", "id": r.id,
            "geometry": {"type": "Point", "coordinates": [round(r.lon, 5), round(r.lat, 5)]},
            "properties": {"id": r.id, "name": r.name, "city": r.city_name, "operator": r.operator, "city_region_id": r.city_region_id,
                           "district_id": r.district_id, "value": r.value, "observed_at": r.period_start.isoformat(), "flag": r.quality_flag,
                           "category": (r.attributes or {}).get("category"), "predominant": (r.attributes or {}).get("predominant")},
        } for r in rows],
    }
