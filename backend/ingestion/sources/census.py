"""Census of India 2011 — Table A-01 (villages, towns, households, population, area).

Downloaded from the Office of the Registrar General & Census Commissioner's NADA
catalogue (censusindia.gov.in). Values are mapped to today's regions only where the
boundary is unchanged since 2011, verified by an area check against the polygon.
"""

import io
import re
from datetime import UTC, datetime

import pandas as pd
from sqlalchemy import text

from ingestion.base import BaseAdapter, IngestionContext, RawArtefact
from ingestion.http import fetch_bytes
from ingestion.regions import canonical_state, norm_name, state_region_id
from ingestion.validators.report import ValidationReport

CATALOG_URL = "https://censusindia.gov.in/nada/index.php/catalog/42526"
DOWNLOAD_URL = "https://censusindia.gov.in/nada/index.php/catalog/42526/download/46152"
DATASET_ID = "census-2011-population"
REF_START = datetime(2011, 3, 1, tzinfo=UTC)  # census reference date: 00:00 hrs, 1 March 2011
REF_END = datetime(2011, 3, 2, tzinfo=UTC)
AREA_TOLERANCE = 0.20

# 2011 entities whose territory is now split across several current regions.
FORMER_STATES = {
    "jammu and kashmir": ("in-2011-jk", "Jammu and Kashmir (2011)", ["in-jk", "in-la"], "Reorganised into the UTs of Jammu and Kashmir and Ladakh on 31 October 2019."),
    "andhra pradesh": ("in-2011-ap", "Andhra Pradesh (2011)", ["in-ap", "in-tg"], "Telangana was formed from Andhra Pradesh on 2 June 2014."),
}
# 2011 entities merged into one current region (pure union, so counts add up).
MERGED = {"daman and diu": "in-dh", "dadra and nagar haveli": "in-dh"}

# Spelling differences between Census 2011 and the 2021 district boundaries.
DISTRICT_ALIASES = {
    "lehladakh": "leh", "ahmadabad": "ahmedabad", "gurgaon": "gurugram", "mahrajganj": "maharajganj",
    "sant ravidas nagar bhadohi": "bhadohi", "kanshiram nagar": "kasganj", "jyotiba phule nagar": "amroha",
    "mahamaya nagar": "hathras", "panch mahals": "panchmahal", "the dangs": "dang", "kaimur bhabua": "kaimur",
    "barddhaman": "bardhaman", "puducherry": "pondicherry", "y s r": "ysr", "sri potti sriramulu nellore": "nellore",
    "ri bhoi": "ribhoi", "north twenty four parganas": "north 24 parganas", "south twenty four parganas": "south 24 parganas",
}

# Districts whose boundary is unchanged since 2011 but whose published Census area
# differs from the polygon for documented reasons. Each entry must cite why.
AREA_CHECK_OVERRIDES = {
    "in-mh-mumbai": "Census area (157 km²) includes intertidal/harbour area; Mumbai City district boundary unchanged since 2011.",
}

_IND = {"dataset_id": DATASET_ID, "granularity": "census", "geographic_levels": ["country", "state", "district"]}
INDICATORS = [
    {**_IND, "id": "population_total", "name": "Population (Census 2011)", "short_name": "Population", "unit": "persons",
     "comparability_key": "population_persons", "aggregation": "sum", "higher_is": "neutral", "sort_order": 0,
     "description": "Total persons enumerated in Census 2011.", "methodology": "As published in Table A-01 (Total row)."},
    {**_IND, "id": "population_density", "name": "Population density (Census 2011)", "short_name": "Density", "unit": "persons/km²",
     "comparability_key": "density_persons_km2", "aggregation": "mean", "higher_is": "neutral", "sort_order": 1,
     "description": "Persons per square kilometre.", "methodology": "As published (A-01); recomputed as population ÷ area for merged regions."},
    {**_IND, "id": "households_total", "name": "Households (Census 2011)", "short_name": "Households", "unit": "households",
     "comparability_key": "households_count", "aggregation": "sum", "higher_is": "neutral", "sort_order": 2,
     "description": "Number of households.", "methodology": "As published in Table A-01 (Total row)."},
    {**_IND, "id": "sex_ratio", "name": "Sex ratio (Census 2011)", "short_name": "Sex ratio", "unit": "females/1000 males",
     "comparability_key": "sex_ratio", "aggregation": "mean", "higher_is": "neutral", "sort_order": 3,
     "description": "Females per 1,000 males.", "methodology": "Computed by CivicPulse as 1000 × females ÷ males from A-01."},
    {**_IND, "id": "urban_share", "name": "Urban population share (Census 2011)", "short_name": "Urban share", "unit": "%",
     "comparability_key": "urban_share_pct", "aggregation": "mean", "higher_is": "neutral", "sort_order": 4,
     "description": "Share of the population living in statutory and census towns.", "methodology": "Computed by CivicPulse as 100 × urban persons ÷ total persons from A-01."},
]


def _clean_name(raw: str) -> str:
    """Strip Census footnote markers (@, &, $, # suffixes) and spell out '&'."""
    name = re.sub(r"\s*[@#$&]+\s*$", "", str(raw).strip())
    name = re.sub(r"\s*[@#$]+", "", name).replace("&", " and ")
    return re.sub(r"\s+", " ", name).strip()


def district_keys(name: str) -> set[str]:
    """Normalised keys to try for a district name, including known aliases in both directions."""
    key = norm_name(name)
    keys = {key}
    for a, b in DISTRICT_ALIASES.items():
        if key in (norm_name(a), norm_name(b)):
            keys |= {norm_name(a), norm_name(b)}
    return keys


def parse_a01(content: bytes) -> pd.DataFrame:
    df = pd.read_excel(io.BytesIO(content), header=None, skiprows=4, dtype=str)
    df = df.iloc[:, :15]
    df.columns = ["state_code", "district_code", "subdistrict_code", "level", "name", "tru", "villages_inhabited",
                  "villages_uninhabited", "towns", "households", "persons", "males", "females", "area_km2", "density"]
    df = df[df["level"].isin(["INDIA", "STATE", "DISTRICT"])].copy()
    for col in ["households", "persons", "males", "females", "area_km2", "density"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df["name"] = df["name"].astype(str).map(_clean_name)
    wide = df.pivot_table(index=["state_code", "district_code", "level", "name"], columns="tru",
                          values=["households", "persons", "males", "females", "area_km2", "density"], aggfunc="first")
    wide.columns = [f"{a}_{b.lower()}" for a, b in wide.columns]
    return wide.reset_index()


class Census2011Adapter(BaseAdapter):
    id = "census-2011"
    source = {
        "id": "census-india-nada",
        "name": "Census of India — NADA data catalogue",
        "provider": "Office of the Registrar General & Census Commissioner, India (ORGI), Ministry of Home Affairs",
        "homepage_url": "https://censusindia.gov.in/nada/index.php/catalog",
        "access_method": "download",
        "requires_credentials": False,
        "terms_notes": "Published by ORGI for public use with attribution. Census 2011 tables are also on data.gov.in under GODL-India.",
    }
    datasets = [{
        "id": DATASET_ID,
        "title": "Population, households and area — Census of India 2011 (A-01)",
        "summary": "Population, density, households, sex ratio and urbanisation for India, every state/UT and district, from Census 2011.",
        "description": (
            "Table A-01 of the 2011 Census reports villages, towns, households, population (by sex, rural/urban) and area for India, "
            "each state/UT and each 2011 district. CivicPulse maps these figures to today's regions only where the boundary has not "
            "changed materially since 2011, which it checks by comparing published area with polygon area."
        ),
        "category": "demographics",
        "tags": ["population", "census", "demographics", "households", "sex ratio", "urbanisation"],
        "provider": "Office of the Registrar General & Census Commissioner, India",
        "source_url": CATALOG_URL,
        "license_name": "Government of India open data (attribution required)",
        "license_url": "https://data.gov.in/government-open-data-license-india",
        "attribution": "Source: Census of India 2011, Table A-01, Office of the Registrar General & Census Commissioner, India.",
        "citation": "Office of the Registrar General & Census Commissioner, India (2011). Census of India 2011, Table A-01.",
        "update_frequency": "decennial",
        "expected_update_days": None,
        "geographic_levels": ["country", "state", "district"],
        "source_format": "XLSX",
        "export_formats": ["csv", "json"],
        "methodology": (
            "Rows are read from the Total/Rural/Urban breakdown. Sex ratio and urban share are derived. 2011 entities are matched to current "
            f"regions by name, and a match is accepted only if the published area is within ±{int(AREA_TOLERANCE * 100)}% of the current polygon area. "
            "Jammu & Kashmir (2011) and Andhra Pradesh (2011) are kept as 'former state' regions because their territory is now split. "
            "Dadra & Nagar Haveli and Daman & Diu are summed into the merged UT."
        ),
        "caveats": [
            "Census 2011 is the most recent completed census; the 2021 round was postponed. These figures are 15 years old.",
            "Districts created or redrawn after 2011 have no Census 2011 value in CivicPulse.",
            "Area-check tolerance is ±20% because of polygon simplification and differences in how area is measured.",
        ],
        "schema_fields": [
            {"name": "region_id", "type": "string", "description": "Current CivicPulse region (or former 2011 state)"},
            {"name": "indicator", "type": "string", "description": "population_total, population_density, households_total, sex_ratio, urban_share"},
            {"name": "value", "type": "number", "description": "Indicator value"},
            {"name": "census_code", "type": "string", "description": "2011 state/district code"},
        ],
    }]
    indicators = INDICATORS

    def fetch(self, ctx: IngestionContext) -> list[RawArtefact]:
        res = fetch_bytes(DOWNLOAD_URL, max_bytes=30 * 1024 * 1024)
        if not res.content.startswith(b"PK"):
            raise RuntimeError("Census download did not return an XLSX file")
        return [RawArtefact("A-01_2011.xlsx", res.content, res.sha256, res.url)]

    def transform(self, ctx: IngestionContext, raw: list[RawArtefact], report: ValidationReport) -> dict[str, pd.DataFrame]:
        db = ctx.db
        wide = parse_a01(raw[0].content)
        areas = dict(db.execute(text("SELECT id, area_km2 FROM regions WHERE level IN ('state','district')")).all())
        districts_by_state: dict[str, dict[str, str]] = {}
        for rid, name, st in db.execute(text("SELECT id, name, state_id FROM regions WHERE level='district'")):
            districts_by_state.setdefault(st, {})[norm_name(name)] = rid

        rows: list[dict] = []
        merged_acc: dict[str, dict] = {}

        def emit(region_id: str, r: pd.Series, code: str, flag: str = "ok", density: float | None = None) -> None:
            tot, males, females = r.get("persons_total"), r.get("males_total"), r.get("females_total")
            values = {
                "population_total": tot,
                "households_total": r.get("households_total"),
                "population_density": density if density is not None else r.get("density_total"),
                "sex_ratio": round(1000 * females / males, 1) if males else None,
                "urban_share": round(100 * r.get("persons_urban", 0) / tot, 2) if tot else None,
            }
            for ind, v in values.items():
                rows.append({"indicator_id": ind, "region_id": region_id, "station_key": None, "period_start": REF_START, "period_end": REF_END,
                             "granularity": "census", "value": None if pd.isna(v) else float(v), "quality_flag": flag,
                             "attributes": {"census_code": code, "area_km2_published": None if pd.isna(r.get("area_km2_total")) else float(r.get("area_km2_total"))}})

        def area_ok(region_id: str, published: float) -> bool:
            poly = areas.get(region_id)
            return bool(poly and published and abs(poly - published) / published <= AREA_TOLERANCE)

        state_of_code: dict[str, list[str]] = {}
        for _, r in wide[wide.level == "INDIA"].iterrows():
            emit("in", r, "00")
        for _, r in wide[wide.level == "STATE"].iterrows():
            raw_key = r["name"].lower()
            if raw_key in MERGED:
                canon = raw_key
            else:
                canon = canonical_state(r["name"])
            if canon in FORMER_STATES:
                rid, label, successors, note = FORMER_STATES[canon]
                db.execute(text(
                    """
                    INSERT INTO regions (id, name, level, parent_id, census_2011_code, name_variants, attributes, created_at, updated_at)
                    VALUES (:id, CAST(:name AS varchar), 'former_state', 'in', :code, ARRAY[CAST(:name AS text)],
                            jsonb_build_object('successors', CAST(:succ AS jsonb), 'note', CAST(:note AS text), 'valid_until_census', 2011), now(), now())
                    ON CONFLICT (id) DO UPDATE SET census_2011_code=EXCLUDED.census_2011_code, attributes=EXCLUDED.attributes
                    """
                ), {"id": rid, "name": label, "code": r["state_code"], "succ": __import__("json").dumps(successors), "note": note})
                emit(rid, r, r["state_code"])
                state_of_code[r["state_code"]] = successors
                report.add_issue("state_boundary_changed_since_2011", example=label)
                continue
            if canon in MERGED:
                acc = merged_acc.setdefault(MERGED[canon], {"codes": []})
                acc["codes"].append(r["state_code"])
                for k, v in r.items():
                    if isinstance(v, int | float) and not pd.isna(v):
                        acc[k] = acc.get(k, 0) + v
                state_of_code[r["state_code"]] = [MERGED[canon]]
                continue
            rid = state_region_id(canon) if canon else None
            if rid is None:
                report.add_issue("unmatched_state", example=r["name"])
                report.unmatched_regions += 1
                continue
            if not area_ok(rid, r["area_km2_total"]):
                report.add_issue("state_area_mismatch", example=f"{r['name']}: published {r['area_km2_total']:.0f} km² vs polygon {areas.get(rid, 0):.0f} km²")
            db.execute(text("UPDATE regions SET census_2011_code=:c WHERE id=:id"), {"c": r["state_code"], "id": rid})
            emit(rid, r, r["state_code"])
            state_of_code[r["state_code"]] = [rid]
        for rid, acc in merged_acc.items():
            series = pd.Series(acc)
            density = acc["persons_total"] / acc["area_km2_total"] if acc.get("area_km2_total") else None
            emit(rid, series, "+".join(acc["codes"]), flag="derived", density=round(density, 1) if density else None)
            report.add_issue("merged_ut_summed", example=f"{rid} = codes {'+'.join(acc['codes'])}")

        matched = 0
        districts = wide[wide.level == "DISTRICT"]
        for _, r in districts.iterrows():
            keys = district_keys(r["name"])
            candidates = [districts_by_state.get(s, {}).get(k) for s in state_of_code.get(r["state_code"], []) for k in keys]
            rid = next((c for c in candidates if c), None)
            if rid is None:
                report.add_issue("district_not_in_current_boundaries", example=r["name"])
                report.unmatched_regions += 1
                continue
            if rid in AREA_CHECK_OVERRIDES:
                report.add_issue("area_check_override", example=f"{rid}: {AREA_CHECK_OVERRIDES[rid]}")
            elif not area_ok(rid, r["area_km2_total"]):
                report.add_issue("district_boundary_changed", example=f"{r['name']}: {r['area_km2_total']:.0f} vs {areas.get(rid, 0):.0f} km²")
                report.unmatched_regions += 1
                continue
            db.execute(text("UPDATE regions SET census_2011_code=:c WHERE id=:id"), {"c": r["district_code"], "id": rid})
            emit(rid, r, r["district_code"])
            matched += 1
        report.check("census.district_mapping", matched > 450, f"{matched} of {len(districts)} Census 2011 districts mapped to current polygons")
        ctx.log("info", "census.mapped", districts=matched, of=len(districts))
        report.unmatched_regions *= 5  # each unmatched entity drops five indicator rows
        return {DATASET_ID: pd.DataFrame(rows)}
