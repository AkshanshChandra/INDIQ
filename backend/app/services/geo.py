"""Geospatial queries for the map: boundaries, vector tiles, choropleths and point observations.

Everything here is a PostGIS query over the stored boundaries and observations. Spatial filters use
`geom && envelope` first so the GiST index on `geographic_boundaries.geom` (and `monitoring_stations.geom`)
does the pruning, then an exact `ST_Intersects` where the result must be exact.

Value semantics are explicit. Every choropleth carries a `value_type` that says what a region's number is:

* ``station_mean``: mean of the CPCB station readings located in the region at one hour. It describes the
  stations, not every location in the region. Regions without a station stay blank (nothing is interpolated).
* ``gridded_area_mean``: mean of the IMD 0.25° gridded rainfall cells whose centres fall inside the region.
  IMD builds the grid from rain-gauge records; INDIQ only aggregates it.
* ``census_enumeration``: Census 2011 totals and ratios for the region (a complete count, not a sample).
* ``official_estimate`` / ``survey_estimate``: economic statistics published for the region itself (MoSPI, NITI Aayog).
"""

from datetime import datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models import Indicator
from app.services.series import is_station_indicator, map_values

BBox = tuple[float, float, float, float]

# Map layer groups. A group is offered only when at least one of its indicators has stored observations.
LAYER_GROUPS: dict[str, dict[str, Any]] = {
    "air_quality": {"label": "Air quality", "datasets": ["cpcb-aqi-realtime"]},
    "rainfall": {"label": "Rainfall", "datasets": ["imd-rainfall-gridded"]},
    "population": {"label": "Population", "datasets": ["census-2011-population"]},
    "economy": {"label": "Economy", "datasets": ["mospi-state-accounts", "mospi-asi-state"]},
    "employment": {"label": "Employment", "datasets": ["mospi-plfs-state"]},
    "living": {"label": "Living standards & poverty", "datasets": ["niti-mpi-2023"]},
    "infrastructure": {"label": "Household infrastructure", "datasets": ["mospi-nfhs-state"]},
}

VALUE_TYPES: dict[str, dict[str, str]] = {
    "cpcb-aqi-realtime": {
        "value_type": "station_mean",
        "measurement": "Measured at CPCB continuous monitoring stations. Regional values are the mean of the stations inside the region "
                       "at the selected hour; they describe those stations, not every location in the region.",
    },
    "imd-rainfall-gridded": {
        "value_type": "gridded_area_mean",
        "measurement": "Mean of IMD 0.25° gridded rainfall cells whose centres fall inside the region. IMD interpolates the grid from "
                       "rain-gauge records; local rainfall within a region varies.",
    },
    "census-2011-population": {
        "value_type": "census_enumeration",
        "measurement": "Census of India 2011 count for the region. Regions redrawn since 2011 have no value.",
    },
    "mospi-state-accounts": {
        "value_type": "official_estimate",
        "measurement": "State estimate compiled by the State DES and MoSPI (National Accounts, base 2011-12). It is published for the state as a whole; "
                       "there is no district breakdown.",
    },
    "mospi-asi-state": {
        "value_type": "survey_estimate",
        "measurement": "Annual Survey of Industries estimate for registered factories in the state (organised manufacturing only).",
    },
    "mospi-plfs-state": {
        "value_type": "survey_estimate",
        "measurement": "Periodic Labour Force Survey estimate for the state (persons 15+, usual status). Sample survey: small states have wide error margins.",
    },
    "niti-mpi-2023": {
        "value_type": "official_estimate",
        "measurement": "NITI Aayog estimate from NFHS unit data, published for states and districts. District names are matched to current boundaries.",
    },
    "mospi-nfhs-state": {
        "value_type": "survey_estimate",
        "measurement": "National Family Health Survey estimate for the state (rural + urban).",
    },
}

UNAVAILABLE_REASON = {"infrastructure": "No verified household-infrastructure dataset has been ingested in this deployment."}


def group_of(dataset_id: str) -> str | None:
    return next((g for g, spec in LAYER_GROUPS.items() if dataset_id in spec["datasets"]), None)


def parse_bbox(raw: str | None) -> BBox | None:
    """Parse ``minLon,minLat,maxLon,maxLat``. Raises ValueError on bad input."""
    if not raw:
        return None
    parts = [float(p) for p in raw.split(",")]
    if len(parts) != 4:
        raise ValueError("bbox must be minLon,minLat,maxLon,maxLat")
    x0, y0, x1, y1 = parts
    if not (-180 <= x0 < x1 <= 180 and -90 <= y0 < y1 <= 90):
        raise ValueError("bbox must satisfy -180 <= minLon < maxLon <= 180 and -90 <= minLat < maxLat <= 90")
    return x0, y0, x1, y1


def _bbox_params(bbox: BBox | None) -> dict:
    x0, y0, x1, y1 = bbox or (None, None, None, None)
    return {"x0": x0, "y0": y0, "x1": x1, "y1": y1, "has_bbox": bbox is not None}


BBOX_SQL = "(NOT :has_bbox OR (b.geom && ST_MakeEnvelope(:x0, :y0, :x1, :y1, 4326) AND ST_Intersects(b.geom, ST_MakeEnvelope(:x0, :y0, :x1, :y1, 4326))))"


# ------------------------------------------------------------------ regions
def region_features(db: Session, level: str, *, bbox: BBox | None, state: str | None, ids: list[str] | None, geometry: str,
                    simplify: float, offset: int, limit: int) -> dict:
    """States or districts as a GeoJSON FeatureCollection with paging metadata.

    geometry: ``simplified`` (pre-simplified web geometry, optionally simplified further), ``full``, ``point``
    (label point inside the polygon) or ``none``.
    """
    geom_sql = {
        "simplified": "ST_AsGeoJSON(CASE WHEN :tol > 0 THEN ST_SimplifyPreserveTopology(b.geom_web, :tol) ELSE b.geom_web END, 5)::json",
        "full": "ST_AsGeoJSON(b.geom, 6)::json",
        "point": "ST_AsGeoJSON(coalesce(r.centroid, ST_PointOnSurface(b.geom)), 5)::json",
        "none": "NULL::json",
    }[geometry]
    where = f"""
        r.level = :level AND (CAST(:state AS text) IS NULL OR r.state_id = :state)
        AND (CAST(:ids AS text[]) IS NULL OR r.id = ANY(CAST(:ids AS text[]))) AND {BBOX_SQL}
    """
    params = {"level": level, "state": state.lower() if state else None, "ids": ids, "tol": simplify, "offset": offset, "limit": limit,
              **_bbox_params(bbox)}
    total = db.scalar(text(f"SELECT count(*) FROM regions r JOIN geographic_boundaries b ON b.region_id = r.id WHERE {where}"), params)
    rows = db.execute(text(
        f"""
        SELECT r.id, r.name, r.level, r.state_id, s.name AS state_name, r.iso_code, r.census_2011_code, round(r.area_km2::numeric, 1) AS area_km2,
               ST_XMin(b.geom) AS bx0, ST_YMin(b.geom) AS by0, ST_XMax(b.geom) AS bx1, ST_YMax(b.geom) AS by1, {geom_sql} AS geometry
        FROM regions r JOIN geographic_boundaries b ON b.region_id = r.id LEFT JOIN regions s ON s.id = r.state_id
        WHERE {where} ORDER BY r.name LIMIT :limit OFFSET :offset
        """), params).mappings().all()
    features = [{
        "type": "Feature", "id": r["id"],
        "bbox": [round(r["bx0"], 4), round(r["by0"], 4), round(r["bx1"], 4), round(r["by1"], 4)],
        "properties": {"id": r["id"], "name": r["name"], "level": r["level"], "state_id": r["state_id"], "state_name": r["state_name"],
                       "iso_code": r["iso_code"], "census_2011_code": r["census_2011_code"],
                       "area_km2": float(r["area_km2"]) if r["area_km2"] is not None else None},
        "geometry": r["geometry"],
    } for r in rows]
    return {"type": "FeatureCollection", "features": features, "total": int(total or 0), "returned": len(features)}


def boundary(db: Session, region_id: str, simplify: float) -> dict | None:
    """One region's boundary at full resolution (or simplified by `simplify` degrees) with provenance."""
    row = db.execute(text(
        """
        SELECT r.id, r.name, r.level, r.state_id, r.parent_id, r.iso_code, r.census_2011_code, r.area_km2, b.source_feature_id,
               ST_AsGeoJSON(CASE WHEN :tol > 0 THEN ST_SimplifyPreserveTopology(b.geom, :tol) ELSE b.geom END, 6)::json AS geometry,
               ST_XMin(b.geom) bx0, ST_YMin(b.geom) by0, ST_XMax(b.geom) bx1, ST_YMax(b.geom) by1,
               ST_X(ST_PointOnSurface(b.geom)) lx, ST_Y(ST_PointOnSurface(b.geom)) ly, ST_NPoints(b.geom) AS vertices,
               v.version_number, v.created_at AS version_created_at, d.id AS dataset_id, d.title AS dataset_title, d.provider, d.license_name,
               d.license_url, d.attribution, d.source_url
        FROM regions r JOIN geographic_boundaries b ON b.region_id = r.id
        LEFT JOIN dataset_versions v ON v.id = b.dataset_version_id LEFT JOIN datasets d ON d.id = v.dataset_id
        WHERE r.id = :id
        """), {"id": region_id, "tol": simplify}).mappings().first()
    if row is None:
        return None
    if row["dataset_id"] is None:  # boundaries loaded before versioning existed: fall back to the catalogue entry
        ds = db.execute(text("SELECT id, title, provider, license_name, license_url, attribution, source_url FROM datasets WHERE id = 'india-admin-boundaries'")).mappings().first()
        prov = dict(ds) if ds else {}
        prov = {"dataset_id": prov.get("id"), "dataset_title": prov.get("title"), **{k: prov.get(k) for k in ("provider", "license_name", "license_url", "attribution", "source_url")}}
    else:
        prov = {k: row[k] for k in ("dataset_id", "dataset_title", "provider", "license_name", "license_url", "attribution", "source_url")}
    prov.update({"version_number": row["version_number"], "version_created_at": row["version_created_at"], "source_feature_id": row["source_feature_id"]})
    return {
        "type": "Feature", "id": row["id"],
        "bbox": [round(row["bx0"], 5), round(row["by0"], 5), round(row["bx1"], 5), round(row["by1"], 5)],
        "properties": {"id": row["id"], "name": row["name"], "level": row["level"], "state_id": row["state_id"], "parent_id": row["parent_id"],
                       "iso_code": row["iso_code"], "census_2011_code": row["census_2011_code"],
                       "area_km2": round(row["area_km2"], 1) if row["area_km2"] is not None else None,
                       "label_point": [round(row["lx"], 5), round(row["ly"], 5)], "vertices": row["vertices"], "simplified_tolerance": simplify,
                       "provenance": prov},
        "geometry": row["geometry"],
    }


# ------------------------------------------------------------------ vector tiles
def tile_tolerance(z: int) -> float:
    """Simplification tolerance in degrees: about a quarter of a tile pixel (4096 extent) at this zoom."""
    return 360.0 / (4096 * 2**z) / 4


def region_tile(db: Session, level: str, z: int, x: int, y: int) -> bytes:
    """A Mapbox Vector Tile (layer ``regions``) of state or district polygons intersecting tile z/x/y.

    Low zooms use the pre-simplified web geometry; from z7 the full-resolution polygons are used, so detail is
    only ever fetched for the part of the country in view.
    """
    src = "b.geom" if z >= 7 else "b.geom_web"
    body = db.scalar(text(
        f"""
        WITH bounds AS (SELECT ST_TileEnvelope(:z, :x, :y) AS m, ST_Transform(ST_TileEnvelope(:z, :x, :y, margin => 0.015625), 4326) AS g),
        mvt AS (
          SELECT r.id, r.name, r.state_id, r.level,
                 ST_AsMVTGeom(ST_Transform(ST_SimplifyPreserveTopology({src}, :tol), 3857), bounds.m, 4096, 64, true) AS geom
          FROM regions r JOIN geographic_boundaries b ON b.region_id = r.id, bounds
          WHERE r.level = :level AND b.geom && bounds.g
        )
        SELECT ST_AsMVT(mvt.*, 'regions', 4096, 'geom') FROM mvt WHERE geom IS NOT NULL
        """), {"z": z, "x": x, "y": y, "level": level, "tol": tile_tolerance(z)})
    return bytes(body) if body else b""


# ------------------------------------------------------------------ indicators
def map_indicators(db: Session) -> dict:
    """Indicators that can be mapped, grouped into layers, with their real temporal coverage."""
    stats = {r.indicator_id: r for r in db.execute(text(
        """
        SELECT indicator_id, count(*) AS n, count(DISTINCT period_start) AS periods, min(period_start) AS first, max(period_start) AS last,
               bool_or(station_id IS NOT NULL) AS has_stations
        FROM dataset_records WHERE value IS NOT NULL GROUP BY indicator_id
        """)).all()}
    region_levels = {(r.indicator_id, r.level) for r in db.execute(text(
        "SELECT DISTINCT d.indicator_id, r.level FROM dataset_records d JOIN regions r ON r.id = d.region_id WHERE r.level IN ('state','district')")).all()}
    inds = db.scalars(text("SELECT i.id FROM indicators i JOIN datasets d ON d.id = i.dataset_id WHERE d.integration_status = 'integrated' ORDER BY i.sort_order")).all()
    groups: dict[str, dict] = {g: {"id": g, "label": spec["label"], "available": False, "indicators": []} for g, spec in LAYER_GROUPS.items()}
    for iid in inds:
        ind = db.get(Indicator, iid)
        st = stats.get(iid)
        g = group_of(ind.dataset_id)
        if g is None or st is None:
            continue
        station = is_station_indicator(ind)
        # Station indicators aggregate to any level with stations; region indicators need records at that level.
        levels = ["state", "district"] if station else [lvl for lvl in ("state", "district") if (iid, lvl) in region_levels]
        vt = VALUE_TYPES.get(ind.dataset_id, {"value_type": "reported", "measurement": ""})
        groups[g]["indicators"].append({
            "id": ind.id, "name": ind.name, "short_name": ind.short_name, "unit": ind.unit, "granularity": ind.granularity,
            "dataset_id": ind.dataset_id, "dataset_title": ind.dataset.title, "provider": ind.dataset.provider, "license_name": ind.dataset.license_name,
            "levels": levels, "has_points": station and bool(st.has_stations), "value_type": vt["value_type"], "measurement": vt["measurement"],
            "periods": st.periods, "first_period": st.first, "last_period": st.last, "observations": st.n, "higher_is": ind.higher_is,
        })
    for g in groups.values():
        g["available"] = bool(g["indicators"])
        if not g["available"]:
            g["reason"] = UNAVAILABLE_REASON.get(g["id"], "No stored observations.")
    return {"groups": list(groups.values())}


# ------------------------------------------------------------------ choropleth
def resolve_period(db: Session, ind: Indicator, level: str, date: datetime | None) -> datetime | None:
    """The latest stored period at or before `date` (latest overall when date is None). Never invents a period."""
    join = "" if is_station_indicator(ind) else "JOIN regions r ON r.id = d.region_id AND r.level = :lvl"
    return db.scalar(text(
        f"""
        SELECT max(d.period_start) FROM dataset_records d {join}
        WHERE d.indicator_id = :i AND d.value IS NOT NULL AND (CAST(:t AS timestamptz) IS NULL OR d.period_start <= :t)
        """), {"i": ind.id, "lvl": level, "t": date})


def choropleth(db: Session, ind: Indicator, level: str, *, date: datetime | None, start: datetime | None, end: datetime | None,
               state: str | None, bbox: BBox | None) -> dict:
    period = resolve_period(db, ind, level, date)
    data = map_values(db, ind, level, period, latest_if_none=date is None)
    # Restrict to a state or a viewport. Region membership is decided in PostGIS, not on the client.
    if state or bbox:
        keep = set(db.scalars(text(
            f"""
            SELECT r.id FROM regions r JOIN geographic_boundaries b ON b.region_id = r.id
            WHERE r.level = :level AND (CAST(:state AS text) IS NULL OR r.state_id = :state OR r.id = :state) AND {BBOX_SQL}
            """), {"level": level, "state": state.lower() if state else None, **_bbox_params(bbox)}))
        data["values"] = {k: v for k, v in data["values"].items() if k in keep}
        data["counts"] = {k: v for k, v in data["counts"].items() if k in keep}
        data["coverage"] = {"with_data": len(data["values"]), "total": len(keep)}
    flags: dict[str, str] = {}
    if period is not None and not is_station_indicator(ind) and data["values"]:
        flags = {r.region_id: r.quality_flag for r in db.execute(text(
            "SELECT region_id, quality_flag FROM dataset_records WHERE indicator_id = :i AND period_start = :p AND quality_flag <> 'ok' AND region_id = ANY(:ids)"),
            {"i": ind.id, "p": period, "ids": list(data["values"])})}
    periods = sorted(p for p in data["periods"] if (start is None or p >= start) and (end is None or p <= end))
    vals = list(data["values"].values())
    vt = VALUE_TYPES.get(ind.dataset_id, {"value_type": "reported", "measurement": ""})
    return {
        **data, "periods": periods, "requested_date": date, "flags": flags,
        "stats": {"min": min(vals) if vals else None, "max": max(vals) if vals else None,
                  "mean": round(sum(vals) / len(vals), 2) if vals else None, "count": len(vals)},
        "classification": "cpcb_categories" if data["legend_kind"] == "categorical" else "quantile",
        "value_type": vt["value_type"], "measurement": vt["measurement"],
    }


# ------------------------------------------------------------------ point observations
def observations(db: Session, ind: Indicator, *, date: datetime | None, bbox: BBox | None, state: str | None, district: str | None,
                 offset: int, limit: int) -> dict:
    """Station observations at the snapshot nearest at-or-before `date` (a station's latest reading in the 6 h before it)."""
    snapshot = db.scalar(text(
        "SELECT max(period_start) FROM dataset_records WHERE indicator_id = :i AND station_id IS NOT NULL AND (CAST(:t AS timestamptz) IS NULL OR period_start <= :t)"),
        {"i": ind.id, "t": date})
    if snapshot is None:
        return {"type": "FeatureCollection", "snapshot": None, "requested_date": date, "total": 0, "returned": 0, "features": []}
    x0, y0, x1, y1 = bbox or (None, None, None, None)
    params = {"i": ind.id, "t": snapshot, "x0": x0, "y0": y0, "x1": x1, "y1": y1, "has_bbox": bbox is not None,
              "state": state.lower() if state else None, "district": district.lower() if district else None, "offset": offset, "limit": limit}
    base = """
        FROM monitoring_stations s JOIN dataset_records d ON d.station_id = s.id AND d.indicator_id = :i
        WHERE s.geom IS NOT NULL AND d.period_start > CAST(:t AS timestamptz) - interval '6 hours' AND d.period_start <= :t
          AND (NOT :has_bbox OR s.geom && ST_MakeEnvelope(:x0, :y0, :x1, :y1, 4326))
          AND (CAST(:state AS text) IS NULL OR s.state_id = :state) AND (CAST(:district AS text) IS NULL OR s.district_id = :district)
    """
    total = db.scalar(text(f"SELECT count(DISTINCT s.id) {base}"), params)
    rows = db.execute(text(
        f"""
        SELECT * FROM (
          SELECT DISTINCT ON (s.id) s.id, s.name, s.city_name, s.operator, ST_X(s.geom) lon, ST_Y(s.geom) lat, s.city_region_id, s.district_id,
                 s.state_id, d.value, d.period_start, d.quality_flag, d.attributes
          {base} ORDER BY s.id, d.period_start DESC
        ) x ORDER BY x.id LIMIT :limit OFFSET :offset
        """), params).all()
    return {
        "type": "FeatureCollection", "snapshot": snapshot.isoformat(), "requested_date": date.isoformat() if date else None, "total": int(total or 0), "returned": len(rows),
        "indicator": ind.id, "value_type": "station_measurement",
        "features": [{
            "type": "Feature", "id": r.id,
            "geometry": {"type": "Point", "coordinates": [round(r.lon, 5), round(r.lat, 5)]},
            "properties": {"id": r.id, "name": r.name, "city": r.city_name, "operator": r.operator, "city_region_id": r.city_region_id,
                           "district_id": r.district_id, "state_id": r.state_id, "value": r.value, "observed_at": r.period_start.isoformat(),
                           "flag": r.quality_flag, "category": (r.attributes or {}).get("category"),
                           "predominant": (r.attributes or {}).get("predominant")},
        } for r in rows],
    }
