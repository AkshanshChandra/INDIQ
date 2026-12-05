"""CPCB Continuous Ambient Air Quality Monitoring Stations (CAAQMS) — live feed.

Public XML feed, no credentials. Published by the Central Pollution Control Board;
the same data is republished on data.gov.in (resource 3b01bcb8-0b14-4abf-b6f2-c1bfd384ba69)
under the Government Open Data License – India. Each run stores the latest hourly
snapshot; history accumulates as the scheduler runs.
"""

from collections import Counter, defaultdict
from datetime import timedelta

import pandas as pd
from sqlalchemy import text

from ingestion.base import BaseAdapter, IngestionContext, RawArtefact
from ingestion.http import fetch_bytes
from ingestion.normalizers.air_quality import (
    POLLUTANT_INDICATORS,
    aqi_category,
    parse_feed,
)
from ingestion.regions import slugify, state_region_id
from ingestion.validators.geographic import in_india_bbox
from ingestion.validators.report import ValidationReport

FEED_URL = "https://airquality.cpcb.gov.in/caaqms/rss_feed"
DATASET_ID = "cpcb-aqi-realtime"

_IND_COMMON = {"dataset_id": DATASET_ID, "unit": "index", "comparability_key": "cpcb_naqi_scale", "granularity": "hour",
               "aggregation": "mean", "higher_is": "worse", "geographic_levels": ["station", "city", "district", "state"]}
INDICATORS = [
    {**_IND_COMMON, "id": "aqi", "name": "Air Quality Index (CPCB NAQI)", "short_name": "AQI",
     "description": "Station Air Quality Index on CPCB's National AQI scale (0-500), as published in the CAAQMS feed.",
     "methodology": "As published by CPCB. Regional values are CivicPulse means of station AQI values at the latest common hour; "
                    "they are not official CPCB city AQI bulletins."},
    *[
        {**_IND_COMMON, "id": ind, "name": f"{pid.replace('OZONE', 'O₃')} sub-index", "short_name": pid.replace("OZONE", "O₃"),
         "description": f"Hourly {pid} sub-index on the CPCB NAQI scale (0-500), as published.",
         "methodology": "Sub-index as published by CPCB; concentrations are not republished because the feed does not document their units."}
        for pid, ind in POLLUTANT_INDICATORS.items()
    ],
]


class CpcbRealtimeAdapter(BaseAdapter):
    id = "cpcb-caaqms"
    schedule = {"minute": 25}  # hourly; CPCB updates stations on the hour
    source = {
        "id": "cpcb-caaqms",
        "name": "CPCB CAAQMS live feed",
        "provider": "Central Pollution Control Board (CPCB), Ministry of Environment, Forest and Climate Change",
        "homepage_url": "https://airquality.cpcb.gov.in/",
        "access_method": "feed",
        "requires_credentials": False,
        "terms_notes": "Government of India data. Republished on data.gov.in under the Government Open Data License – India (GODL).",
    }
    datasets = [{
        "id": DATASET_ID,
        "title": "Real-time air quality index — CPCB monitoring stations",
        "summary": "Hourly AQI and pollutant sub-indices from CPCB's continuous ambient air quality monitoring network.",
        "description": (
            "Station-level National Air Quality Index (NAQI) values and pollutant sub-indices (PM2.5, PM10, NO₂, SO₂, CO, O₃, NH₃) "
            "from the Continuous Ambient Air Quality Monitoring Stations operated by CPCB and State Pollution Control Boards. "
            "CivicPulse polls the public feed hourly, links each station to its district and state with a point-in-polygon join, "
            "and keeps every snapshot so that history builds up over time."
        ),
        "category": "air-quality",
        "tags": ["air quality", "aqi", "pollution", "pm2.5", "pm10", "cpcb", "real-time"],
        "provider": "Central Pollution Control Board (CPCB)",
        "source_url": FEED_URL,
        "license_name": "Government Open Data License – India",
        "license_url": "https://data.gov.in/government-open-data-license-india",
        "attribution": "Source: Central Pollution Control Board, CAAQMS network (airquality.cpcb.gov.in).",
        "citation": "Central Pollution Control Board. Continuous Ambient Air Quality Monitoring — real-time AQI feed.",
        "update_frequency": "hourly",
        "expected_update_days": 1 / 24,
        "geographic_levels": ["station", "city", "district", "state"],
        "source_format": "XML",
        "export_formats": ["csv", "json"],
        "methodology": (
            "Each poll parses the feed with a hardened XML parser. Stations are matched to districts and states using PostGIS "
            "ST_Contains, falling back to the nearest polygon within ~10 km for coastal stations. 'NA' values are stored as missing. "
            "Observations older than 24 hours at poll time are flagged as stale. City, district and state figures in CivicPulse are "
            "arithmetic means of station AQI values and are labelled as such."
        ),
        "caveats": [
            "The live feed only exposes the latest hour. History begins when CivicPulse starts polling.",
            "Sub-indices are published values on the 0-500 NAQI scale. Raw concentrations are not republished because their units are undocumented in the feed.",
            "Averages of station AQIs are CivicPulse calculations, not official CPCB city AQI bulletins.",
        ],
        "schema_fields": [
            {"name": "station", "type": "string", "description": "CPCB station name (operator suffix included)"},
            {"name": "city", "type": "string", "description": "City as named by CPCB"},
            {"name": "observed_at", "type": "datetime", "description": "Observation hour (IST, from 'lastupdate')"},
            {"name": "indicator", "type": "string", "description": "aqi or <pollutant>_subindex"},
            {"name": "value", "type": "number", "description": "Index value on the 0-500 NAQI scale"},
            {"name": "predominant", "type": "string", "description": "Predominant pollutant (AQI rows only)"},
        ],
    }]
    indicators = INDICATORS

    def stale_after(self, dataset_id: str) -> timedelta:
        return timedelta(hours=24)

    def fetch(self, ctx: IngestionContext) -> list[RawArtefact]:
        res = fetch_bytes(FEED_URL, max_bytes=20 * 1024 * 1024)
        return [RawArtefact("caaqms.xml", res.content, res.sha256, res.url)]

    def transform(self, ctx: IngestionContext, raw: list[RawArtefact], report: ValidationReport) -> dict[str, pd.DataFrame]:
        db = ctx.db
        obs = parse_feed(raw[0].content)
        ctx.log("info", "cpcb.parsed", stations=len(obs))
        counts = Counter(o.external_id for o in obs)
        report.add_issue("duplicate_station_in_feed", sum(c - 1 for c in counts.values() if c > 1))

        # 1. upsert stations and attach districts/states spatially
        bad_coords = 0
        for o in obs:
            ok = in_india_bbox(o.lon, o.lat)
            bad_coords += not ok
            db.execute(text(
                """
                INSERT INTO monitoring_stations (source_id, external_id, name, city_name, state_name, operator, geom, attributes, created_at, updated_at)
                VALUES ('cpcb-caaqms', :ext, :name, :city, :state, :op,
                        CASE WHEN :ok THEN ST_SetSRID(ST_MakePoint(:lon, :lat), 4326) END, '{}'::jsonb, now(), now())
                ON CONFLICT ON CONSTRAINT uq_monitoring_stations_source_external DO UPDATE SET
                    city_name=EXCLUDED.city_name, state_name=EXCLUDED.state_name, geom=EXCLUDED.geom, updated_at=now()
                """
            ), {"ext": o.external_id, "name": o.external_id.rsplit(" - ", 1)[0], "op": o.external_id.rsplit(" - ", 1)[-1] if " - " in o.external_id else None,
                "city": o.city_name, "state": o.state_name, "ok": ok, "lon": o.lon, "lat": o.lat})
        report.add_issue("coordinates_outside_india", bad_coords)
        report.check("geo.station_coordinates", bad_coords == 0, f"{bad_coords} stations with missing/out-of-bounds coordinates")
        db.execute(text(
            """
            UPDATE monitoring_stations s SET (district_id, state_id) = (
                SELECT r.id, r.state_id FROM geographic_boundaries b JOIN regions r ON r.id=b.region_id AND r.level='district'
                WHERE ST_DWithin(b.geom, s.geom, 0.1) ORDER BY ST_Distance(b.geom, s.geom) LIMIT 1
            )
            WHERE s.source_id='cpcb-caaqms' AND s.geom IS NOT NULL
            """
        ))
        stations = {r.external_id: r for r in db.execute(text(
            "SELECT id, external_id, district_id, state_id, state_name, city_name, ST_X(geom) lon, ST_Y(geom) lat FROM monitoring_stations WHERE source_id='cpcb-caaqms'"
        ))}

        # 2. city regions (monitoring-network cities, no polygon)
        # Group by CPCB's own (state, city) labels; the city's state is the majority
        # spatial state of its stations (falls back to the CPCB state name).
        groups: dict[tuple[str, str], list] = defaultdict(list)
        unmatched = 0
        for o in obs:
            st = stations[o.external_id]
            unmatched += st.district_id is None
            groups[(o.state_name, o.city_name)].append((st, st.state_id or state_region_id(o.state_name), o.city_name))
        by_city: dict[str, list] = defaultdict(list)
        for (state_name, city_name), members in groups.items():
            votes = Counter(m[1] for m in members if m[1])
            state_id = votes.most_common(1)[0][0] if votes else None
            if state_id is None:
                report.add_issue("unknown_state", example=state_name)
                continue
            by_city[f"{state_id}-city-{slugify(city_name)}"].extend((m[0], state_id, m[2]) for m in members)
        report.unmatched_regions += unmatched
        report.check("geo.stations_in_districts", unmatched == 0, f"{unmatched} stations not inside any district polygon")
        station_city: dict[str, str] = {}
        for city_id, members in by_city.items():
            name = members[0][2]
            state_id = Counter(m[1] for m in members).most_common(1)[0][0]
            districts = Counter(m[0].district_id for m in members if m[0].district_id)
            parent = districts.most_common(1)[0][0] if districts else state_id
            pts = [(m[0].lon, m[0].lat) for m in members if m[0].lon is not None]
            lon = sum(p[0] for p in pts) / len(pts) if pts else None
            lat = sum(p[1] for p in pts) / len(pts) if pts else None
            db.execute(text(
                """
                INSERT INTO regions (id, name, level, parent_id, state_id, name_variants, centroid, attributes, created_at, updated_at)
                VALUES (:id, CAST(:name AS varchar), 'city', :parent, :state, ARRAY[CAST(:name AS text)],
                        CASE WHEN CAST(:lon AS float8) IS NOT NULL THEN ST_SetSRID(ST_MakePoint(:lon, :lat), 4326) END,
                        jsonb_build_object('source','cpcb-caaqms','station_count', CAST(:n AS int), 'districts', CAST(:districts AS jsonb)), now(), now())
                ON CONFLICT (id) DO UPDATE SET parent_id=EXCLUDED.parent_id, state_id=EXCLUDED.state_id, centroid=EXCLUDED.centroid,
                    attributes=EXCLUDED.attributes, updated_at=now()
                """
            ), {"id": city_id, "name": name, "parent": parent, "state": state_id, "lon": lon, "lat": lat, "n": len(members),
                "districts": __import__("json").dumps(sorted(districts))})
            for m in members:
                station_city[m[0].external_id] = city_id
        db.execute(text("UPDATE monitoring_stations SET city_region_id = :c WHERE source_id='cpcb-caaqms' AND external_id = :e"),
                   [{"c": c, "e": e} for e, c in station_city.items()])

        # 3. records
        rows = []
        for o in obs:
            if o.observed_at is None:
                report.add_issue("missing_timestamp", example=o.external_id)
            sid = stations[o.external_id].id
            base = {"region_id": station_city.get(o.external_id), "station_key": o.external_id, "station_id": sid,
                    "period_start": o.observed_at, "period_end": o.observed_at + timedelta(hours=1) if o.observed_at else None,
                    "granularity": "hour", "quality_flag": "ok" if o.aqi is not None else "missing"}
            rows.append({**base, "indicator_id": "aqi", "value": o.aqi,
                         "attributes": {"predominant": o.predominant, "category": aqi_category(o.aqi)}})
            for pid, ind in POLLUTANT_INDICATORS.items():
                if pid in o.subindices:
                    v = o.subindices[pid]
                    rows.append({**base, "indicator_id": ind, "value": v, "quality_flag": "ok" if v is not None else "missing",
                                 "attributes": {"published": o.published.get(pid, {})}})
        return {DATASET_ID: pd.DataFrame(rows)}
