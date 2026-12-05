"""Administrative boundaries for India from geoBoundaries (gbOpen release).

ADM1 (states/UTs): DataMeet India community, CC BY 2.5 IN.
ADM2 (districts):  Pathways Data Pvt. Ltd. / Local Government Directory, ODbL 1.0.
Both are redistributed by the geoBoundaries project (William & Mary geoLab).
"""

import json
from collections import Counter

import pandas as pd
from sqlalchemy import text

from app.models import Region
from ingestion.base import (
    BaseAdapter,
    IngestionContext,
    RawArtefact,
    RunResult,
    combined_checksum,
)
from ingestion.http import fetch_bytes
from ingestion.regions import STATE_ISO, canonical_state, slugify
from ingestion.validators.report import ValidationReport

GB_API = "https://www.geoboundaries.org/api/current/gbOpen/IND/{level}/"
WEB_TOLERANCE = {"state": 0.004, "district": 0.006}  # degrees (~400-600 m)


class BoundariesAdapter(BaseAdapter):
    id = "geoboundaries"
    source = {
        "id": "geoboundaries",
        "name": "geoBoundaries — India (gbOpen)",
        "provider": "geoBoundaries / William & Mary geoLab (redistributing DataMeet and LGD-derived data)",
        "homepage_url": "https://www.geoboundaries.org/countryDownloads.html",
        "access_method": "api",
        "requires_credentials": False,
        "terms_notes": "ADM1 CC BY 2.5 IN (DataMeet India community); ADM2 ODbL 1.0 (Pathways Data Pvt. Ltd., lgdirectory.gov.in).",
    }
    datasets = [{
        "id": "india-admin-boundaries",
        "title": "India administrative boundaries (states and districts)",
        "summary": "State/UT and district polygons used for every map, spatial join and aggregation in CivicPulse.",
        "description": (
            "36 state and union-territory polygons (DataMeet India community, reflecting the 2019-2020 reorganisations into Ladakh "
            "and Dadra and Nagar Haveli and Daman and Diu) and district polygons (Pathways Data / Local Government Directory, 2021). "
            "Retrieved from the geoBoundaries gbOpen API. Districts are assigned to states by largest-overlap spatial join."
        ),
        "category": "boundaries",
        "tags": ["geography", "boundaries", "districts", "states", "gis"],
        "provider": "DataMeet India community; Pathways Data Pvt. Ltd. (via geoBoundaries)",
        "source_url": "https://www.geoboundaries.org/api/current/gbOpen/IND/",
        "license_name": "CC BY 2.5 IN (states) · ODbL 1.0 (districts)",
        "license_url": "https://opendatacommons.org/licenses/odbl/1-0/",
        "attribution": "State boundaries © DataMeet India community (CC BY 2.5 IN); district boundaries © Pathways Data Pvt. Ltd. (ODbL), via geoBoundaries.",
        "citation": "Runfola, D. et al. (2020) geoBoundaries: A global database of political administrative boundaries. PLoS ONE 15(4): e0231866.",
        "update_frequency": "static",
        "expected_update_days": None,
        "geographic_levels": ["state", "district"],
        "source_format": "GeoJSON",
        "export_formats": ["geojson"],
        "methodology": (
            "The simplified geoBoundaries release is stored as-is (geom) and further simplified with "
            "ST_SimplifyPreserveTopology for web display (geom_web: 0.004° for states, 0.006° for districts). Area is computed "
            "on the WGS84 spheroid. ISO 3166-2 codes are resolved by state name because two source codes are outdated "
            "(Mizoram, Dadra and Nagar Haveli and Daman and Diu)."
        ),
        "caveats": [
            "Boundaries are for visualisation and statistical aggregation, not legal or survey use. Consult the Survey of India for authoritative boundaries.",
            "District boundaries represent 2021; districts created since then are not shown separately.",
        ],
        "schema_fields": [
            {"name": "region_id", "type": "string", "description": "CivicPulse region id"},
            {"name": "name", "type": "string", "description": "Region name as published"},
            {"name": "level", "type": "string", "description": "state or district"},
            {"name": "geometry", "type": "MultiPolygon", "description": "WGS84 polygon"},
        ],
    }]

    def fetch(self, ctx: IngestionContext) -> list[RawArtefact]:
        out = []
        for level in ("ADM1", "ADM2"):
            meta = json.loads(fetch_bytes(GB_API.format(level=level)).content)
            data = fetch_bytes(meta["simplifiedGeometryGeoJSON"], max_bytes=80 * 1024 * 1024)
            ctx.log("info", "boundaries.fetched", level=level, source=meta.get("boundarySource"), license=meta.get("boundaryLicense"),
                    units=meta.get("admUnitCount"), year=meta.get("boundaryYearRepresented"))
            out.append(RawArtefact(f"{level}.geojson", data.content, data.sha256, data.url))
            self._source_dates = [*getattr(self, "_source_dates", []), meta.get("sourceDataUpdateDate")]
        return out

    def transform(self, ctx: IngestionContext, raw: list[RawArtefact], report: ValidationReport) -> dict[str, pd.DataFrame]:
        db = ctx.db
        adm1 = json.loads(raw[0].content)["features"]
        adm2 = json.loads(raw[1].content)["features"]
        report.rows_in = len(adm1) + len(adm2)

        db.merge(Region(id="in", name="India", level="country", name_variants=["Bharat", "India"], attributes={}))
        db.flush()

        # --- states -------------------------------------------------------------
        for f in adm1:
            name = f["properties"]["shapeName"]
            canon = canonical_state(name)
            if canon is None:
                report.add_issue("unknown_state_name", example=name)
                continue
            iso = STATE_ISO[canon]
            if f["properties"].get("shapeISO") != iso:
                report.add_issue("iso_code_corrected", example=f"{name}: {f['properties'].get('shapeISO')} -> {iso}")
            rid = iso.lower()
            display = canon.title().replace(" And ", " and ")
            self._upsert_region(db, rid, display, "state", "in", iso, [name, canon.title()], f)
        db.flush()

        # --- districts: stage, then assign to states spatially -------------------
        db.execute(text("CREATE TEMP TABLE _adm2 (idx int, name text, feature_id text, geom geometry(MultiPolygon,4326)) ON COMMIT DROP"))
        for i, f in enumerate(adm2):
            db.execute(text("INSERT INTO _adm2 VALUES (:i, :n, :fid, ST_Multi(ST_MakeValid(ST_SetSRID(ST_GeomFromGeoJSON(:g),4326))))"),
                       {"i": i, "n": f["properties"]["shapeName"], "fid": f["properties"].get("shapeID"), "g": json.dumps(f["geometry"])})
        assigned = db.execute(text(
            """
            SELECT DISTINCT ON (a.idx) a.idx, a.name, a.feature_id, r.id AS state_id,
                   ST_Area(ST_Intersection(a.geom, b.geom)::geography) / NULLIF(ST_Area(a.geom::geography),0) AS share
            FROM _adm2 a JOIN geographic_boundaries b ON ST_Intersects(a.geom, b.geom)
            JOIN regions r ON r.id = b.region_id AND r.level='state'
            ORDER BY a.idx, share DESC
            """
        )).all()
        seen: Counter[str] = Counter()
        for row in assigned:
            base = f"{row.state_id}-{slugify(row.name)}"
            seen[base] += 1
            rid = base if seen[base] == 1 else f"{base}-{seen[base]}"
            if seen[base] > 1:
                report.add_issue("duplicate_district_name_in_state", example=rid)
            if row.share is not None and row.share < 0.6:
                report.add_issue("district_spans_states", example=f"{row.name} ({row.share:.0%} in {row.state_id})")
            db.execute(text(
                """
                INSERT INTO regions (id, name, level, parent_id, state_id, name_variants, attributes, created_at, updated_at)
                VALUES (:id, CAST(:name AS varchar), 'district', :st, :st, ARRAY[CAST(:name AS text)], '{}'::jsonb, now(), now())
                ON CONFLICT (id) DO UPDATE SET name=EXCLUDED.name, parent_id=EXCLUDED.parent_id, state_id=EXCLUDED.state_id, updated_at=now()
                """
            ), {"id": rid, "name": row.name, "st": row.state_id})
            db.execute(text(
                """
                INSERT INTO geographic_boundaries (region_id, source_feature_id, geom, geom_web, created_at, updated_at)
                SELECT :id, feature_id, geom, ST_Multi(ST_MakeValid(ST_SimplifyPreserveTopology(geom, :tol))), now(), now() FROM _adm2 WHERE idx=:idx
                ON CONFLICT ON CONSTRAINT uq_geographic_boundaries_region DO UPDATE SET geom=EXCLUDED.geom, geom_web=EXCLUDED.geom_web,
                    source_feature_id=EXCLUDED.source_feature_id, updated_at=now()
                """
            ), {"id": rid, "idx": row.idx, "tol": WEB_TOLERANCE["district"]})
        report.add_issue("district_without_state", len(adm2) - len(assigned))

        # --- derived attributes ---------------------------------------------------
        db.execute(text(
            """
            UPDATE regions r SET area_km2 = ST_Area(b.geom::geography)/1e6, centroid = ST_PointOnSurface(b.geom)
            FROM geographic_boundaries b WHERE b.region_id = r.id
            """
        ))
        db.execute(text(
            """
            UPDATE regions SET area_km2 = (SELECT sum(area_km2) FROM regions WHERE level='state'),
                   centroid = ST_SetSRID(ST_MakePoint(78.9629, 22.5937), 4326) WHERE id='in'
            """
        ))
        counts = dict(db.execute(text("SELECT level, count(*) FROM regions GROUP BY level")).all())
        report.rows_valid = counts.get("state", 0) + counts.get("district", 0)
        report.check("boundaries.state_count", counts.get("state") == 36, f"{counts.get('state')} states/UTs loaded (expected 36)")
        report.check("boundaries.districts_assigned", len(assigned) == len(adm2), f"{len(assigned)}/{len(adm2)} districts assigned to a state")
        ctx.log("info", "boundaries.loaded", **counts)
        self._report = report
        return {}

    def _upsert_region(self, db, rid, name, level, parent, iso, variants, feature) -> None:  # noqa: ANN001
        db.execute(text(
            """
            INSERT INTO regions (id, name, level, parent_id, iso_code, name_variants, attributes, created_at, updated_at)
            VALUES (:id, :name, :level, :parent, :iso, :variants, '{}'::jsonb, now(), now())
            ON CONFLICT (id) DO UPDATE SET name=EXCLUDED.name, iso_code=EXCLUDED.iso_code, name_variants=EXCLUDED.name_variants, updated_at=now()
            """
        ), {"id": rid, "name": name, "level": level, "parent": parent, "iso": iso, "variants": sorted(set(variants))})
        db.execute(text(
            """
            INSERT INTO geographic_boundaries (region_id, source_feature_id, geom, geom_web, created_at, updated_at)
            SELECT :id, :fid, g, ST_Multi(ST_MakeValid(ST_SimplifyPreserveTopology(g, :tol))), now(), now()
            FROM (SELECT ST_Multi(ST_MakeValid(ST_SetSRID(ST_GeomFromGeoJSON(:geom),4326))) AS g) s
            ON CONFLICT ON CONSTRAINT uq_geographic_boundaries_region DO UPDATE SET geom=EXCLUDED.geom, geom_web=EXCLUDED.geom_web, updated_at=now()
            """
        ), {"id": rid, "fid": feature["properties"].get("shapeID"), "geom": json.dumps(feature["geometry"]), "tol": WEB_TOLERANCE["state"]})

    def after_write(self, ctx: IngestionContext, results: list[RunResult]) -> None:
        # Boundaries are not observation records; record a version for provenance.
        from datetime import UTC, datetime

        from sqlalchemy import func, select

        from app.models import Dataset, DatasetVersion
        from ingestion.base import refresh_dataset_stats

        db = ctx.db
        ds_id = self.datasets[0]["id"]
        n = (db.scalar(select(func.max(DatasetVersion.version_number)).where(DatasetVersion.dataset_id == ds_id)) or 0) + 1
        raw = getattr(self, "_raw", None)
        db.add(DatasetVersion(dataset_id=ds_id, version_number=n, ingestion_job_id=ctx.job.id, validation=self._report.as_dict(),
                              records_total=self._report.rows_valid, records_inserted=self._report.rows_valid,
                              source_checksum=raw, notes="Boundary polygons (re)loaded"))
        refresh_dataset_stats(db, ds_id)
        ds = db.get(Dataset, ds_id)
        regions = db.execute(text("SELECT count(*) FILTER (WHERE level='district'), array_agg(id) FILTER (WHERE level='state') FROM regions")).one()
        ds.record_count = self._report.rows_valid
        ds.region_count = self._report.rows_valid
        ds.state_coverage = sorted(regions[1] or [])
        dates = [datetime.strptime(d, "%a %b %d %H:%M:%S %Y").replace(tzinfo=UTC) for d in getattr(self, "_source_dates", []) if d]
        ds.last_source_update_at = max(dates) if dates else None
        from app.services.quality import compute_quality

        ds.quality = compute_quality(db, ds)

    def run(self, ctx: IngestionContext) -> list[RunResult]:
        self.ensure_catalogue(ctx.db)
        raw = self.fetch(ctx)
        for art in raw:
            ctx.archive(self.datasets[0]["id"], art)
        self._raw = combined_checksum(raw)
        report = ValidationReport()
        self.transform(ctx, raw, report)
        self.after_write(ctx, [])
        return [RunResult(self.datasets[0]["id"], report, inserted=report.rows_valid)]
