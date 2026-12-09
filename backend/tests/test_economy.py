"""Economic Intelligence: ingestion rules, PDF table parsing, geographic mapping and the /economy API.

All economic numbers below are TEST FIXTURES for the synthetic test regions (Karnataka/Kerala squares and their
"...test" districts). They are not real statistics.
"""

from datetime import UTC, datetime

import pytest
from sqlalchemy import select, text

from app.models import DatasetVersion
from ingestion.jobs.runner import create_job, run_job
from ingestion.sources import mospi, niti_mpi
from ingestion.sources.economy_common import FORMER_JK, agricultural_year, apply_territory_rule, calendar_year, econ_region_id, fiscal_year
from ingestion.validators.report import ValidationReport

E = "/api/v1/economy"
LAKH = 100  # the state GSVA API reports ₹ lakh


# ------------------------------------------------------------------ unit: mapping and periods
@pytest.mark.parametrize("name,expected", [
    ("Karnataka", "in-ka"), ("Andaman & Nicobar Islands", "in-an"), ("Jammu & Kashmir", "in-jk"), ("Chattisgarh", "in-cg"),
    ("Dadra & Nagar Haveli & Daman & Diu", "in-dh"), ("Dadra & Nagar Havelli and Daman & Diu", "in-dh"), ("All India", "in"), ("India", "in"),
    ("Dadra & Nagar Haveli", None), ("Daman & Diu", None), ("Atlantis", None), ("", None),
])
def test_state_names_map_to_current_regions_and_refuse_pre_merger_units(name, expected):
    assert econ_region_id(name) == expected


def test_reference_periods():
    assert fiscal_year("2023-24") == (datetime(2023, 4, 1, tzinfo=UTC), datetime(2024, 4, 1, tzinfo=UTC))
    assert agricultural_year("2023-24") == (datetime(2023, 7, 1, tzinfo=UTC), datetime(2024, 7, 1, tzinfo=UTC))
    assert calendar_year("PLFS 2025") == calendar_year("2025") == (datetime(2025, 1, 1, tzinfo=UTC), datetime(2026, 1, 1, tzinfo=UTC))
    assert fiscal_year("2023") is None and calendar_year("n/a") is None


def test_jammu_kashmir_territory_rule():
    before, after = datetime(2018, 4, 1, tzinfo=UTC), datetime(2023, 4, 1, tzinfo=UTC)
    assert apply_territory_rule("in-jk", after, ladakh_reported=True) == ("in-jk", None)
    assert apply_territory_rule("in-jk", before, ladakh_reported=True) == ("in-jk", None)  # source recomputed on today's boundaries
    rid, note = apply_territory_rule("in-jk", before, ladakh_reported=False)
    assert rid == FORMER_JK and "including Ladakh" in note
    rid, note = apply_territory_rule("in-jk", after, ladakh_reported=False)
    assert rid == FORMER_JK and "may include Ladakh" in note
    assert apply_territory_rule("in-ka", before, ladakh_reported=False) == ("in-ka", None)


def test_industry_labels_are_matched_exactly_and_aggregates_skipped():
    assert mospi.industry_slug("Financial Services") == "financial"
    assert mospi.industry_slug("Financial, Real Estate & Professional Services") is None  # national aggregate
    assert mospi.industry_slug("Public Administration and Defence") == "public_admin"
    assert mospi.industry_slug("Public Administration, Defence & Other Services") is None
    assert mospi.industry_slug("Total Gross State Value Added") == mospi.industry_slug("Total Gross Value Added") == "total"


# ------------------------------------------------------------------ synthetic MoSPI API
IND_NAMES = {1: "Agriculture, Livestock, Forestry and Fishing", 2: "Mining and Quarrying", 3: "Manufacturing",
             4: "Electricity, Gas, Water Supply & Other Utility Services", 5: "Construction", 7: "Trade, Repair, Hotels and Restaurants",
             8: "Transport, Storage, Communication & Services Related to Broadcasting", 10: "Financial Services",
             11: "Real Estate, Ownership of Dwelling & Professional Services", 14: "Other Services", 18: "Public Administration"}
# Industry values in ₹ crore; KA adds up to 1000, so shares are easy to check: primary 20+10, secondary 150+20+50, tertiary the rest.
KA_GVA = {1: 200, 2: 100, 3: 150, 4: 20, 5: 50, 7: 120, 8: 80, 10: 60, 11: 140, 14: 50, 18: 30}


def _nas_state(code: int) -> list[dict]:
    base = {"base_year": "2011-12", "series": "Current", "frequency": "Annual"}
    if code == 29:
        rows = []
        for state, year, gva, total in (("Karnataka", "2023-24", KA_GVA, 1000), ("Karnataka", "2022-23", KA_GVA, 1500),  # 2022-23 total inconsistent
                                        ("Kerala", "2023-24", {k: v for k, v in KA_GVA.items() if k != 18}, 970)):  # Kerala lacks one industry
            for k, v in gva.items():
                rows.append({**base, "year": year, "indicator": "Gross State Value Added", "state": state, "industry": IND_NAMES[k], "subindustry": None,
                             "current_price": str(v * LAKH), "constant_price": None, "unit": "₹ Lakh"})
            rows.append({**base, "year": year, "indicator": "Gross State Value Added", "state": state, "industry": "Total Gross State Value Added",
                         "subindustry": None, "current_price": str(total * LAKH), "constant_price": None, "unit": "₹ Lakh"})
            rows.append({**base, "year": year, "indicator": "Gross State Value Added", "state": state, "industry": IND_NAMES[1], "subindustry": "Crops",
                         "current_price": str(120 * LAKH), "constant_price": None, "unit": "₹ Lakh"})
        return rows
    values = {23: {"Karnataka": (2000, 1100), "Kerala": (1200, 700)}, 24: {"Karnataka": (1800, 1000), "Kerala": (1100, 650)},
              25: {"Karnataka": (300000, 170000), "Kerala": (250000, 150000)}, 26: {"Karnataka": (11.0, 7.5), "Kerala": (9.0, 5.5)}}[code]
    rows = []
    for state, (cur, const) in values.items():
        for year, f in (("2022-23", 0.9), ("2023-24", 1.0)):
            rows.append({**base, "year": year, "state": state, "indicator": str(code), "current_price": str(round(cur * f, 1)), "constant_price": str(round(const * f, 1)), "unit": "x"})
        rows.append({**base, "year": "2024-25", "state": state, "indicator": str(code), "current_price": None, "constant_price": None, "unit": "x"})  # not released
    rows.append({**base, "year": "2023-24", "state": "Dadra & Nagar Haveli", "indicator": str(code), "current_price": "1", "constant_price": "1", "unit": "x"})
    return rows


def _nas_national(code: int, base_year: str) -> list[dict]:
    b = {"base_year": base_year, "series": "Current", "frequency": "Annual", "quarter": None, "institutional_sector": None}
    if code == 5:
        return [{**b, "year": "2023-24", "revision": "First Advance Estimates", "indicator": "GDP", "current_price": "9000", "constant_price": "5000"},
                {**b, "year": "2023-24", "revision": "Provisional Estimates", "indicator": "GDP", "current_price": "9500", "constant_price": "5200"},
                {**b, "year": "2022-23", "revision": "Final Estimates", "indicator": "GDP", "current_price": "8500", "constant_price": "4800"}]
    if code == 22:
        return [{**b, "year": "2023-24", "revision": "Provisional Estimates", "indicator": "GDP Growth Rate", "current_price": "11.0", "constant_price": "8.0"}]
    rows = [{**b, "year": "2023-24", "revision": "Provisional Estimates", "indicator": "GVA", "industry": IND_NAMES[k], "subindustry": None,
             "current_price": str(v * 10), "constant_price": None} for k, v in KA_GVA.items()]
    rows.append({**b, "year": "2023-24", "revision": "Provisional Estimates", "indicator": "GVA", "industry": "Total Gross Value Added", "subindustry": None,
                 "current_price": "10000", "constant_price": None})
    rows.append({**b, "year": "2023-24", "revision": "Provisional Estimates", "indicator": "GVA", "industry": "Financial, Real Estate & Professional Services",
                 "subindustry": None, "current_price": "2000", "constant_price": None})
    return rows


def fake_fetch_mospi(path: str, params: dict) -> list[dict]:
    if path == "nas/getNASData":
        code = int(params["indicator_code"])
        if "state_code" in params:
            return _nas_state(code)
        return _nas_national(code, params["base_year"])
    if path == "plfs/getData":
        return PLFS_ROWS if params.get("year") == "PLFS 2025" and params.get("indicator_code") == 3 and params.get("year_type_code") == 2 else []
    raise AssertionError(f"unexpected MoSPI call {path}")


PLFS_ROWS = [
    {"year": "PLFS 2025", "state": s, "gender": "person", "sector": sec, "AgeGroup": age, "weekly_status": ws, "religion": rel, "socialGroup": None,
     "General_Education": None, "value": v, "unit": "%"}
    for s, sec, age, ws, rel, v in (
        ("Karnataka", "rural + urban", "15 years and above", "PS+SS", None, "2.5"),
        ("Karnataka", "rural", "15 years and above", "PS+SS", None, "1.5"),
        ("Karnataka", "urban", "15 years and above", "PS+SS", None, "4.5"),
        ("Karnataka", "rural + urban", "15 years and above", "PS+SS", "Islam", "9.9"),  # religion breakdown: excluded
        ("Karnataka", "rural + urban", "15-29 years", "PS+SS", None, "9.9"),  # other age group: excluded
        ("Karnataka", "rural + urban", "15 years and above", "CWS", None, "9.9"),  # weekly status: excluded
        ("Kerala", "rural + urban", "15 years and above", "PS+SS", "all", "4.4"),
        ("All India", "rural + urban", "15 years and above", "PS+SS", None, "3.1"),
        ("Daman & Diu", "rural + urban", "15 years and above", "PS+SS", None, "1.0"),  # pre-merger: refused
    )
]


@pytest.fixture(scope="module")
def nas_ingested():
    original = mospi.fetch_mospi
    mospi.fetch_mospi = fake_fetch_mospi
    try:
        status = run_job(create_job("mospi-nas", "cli"))
    finally:
        mospi.fetch_mospi = original
    return status


def test_nas_ingestion_stores_values_and_skips_unreleased_years(nas_ingested, db):
    assert nas_ingested == "succeeded"
    rows = dict(db.execute(text("SELECT period_start, value FROM dataset_records WHERE indicator_id = 'gdp_current' AND region_id = 'in-ka'")).all())
    assert {p.year for p in rows} == {2022, 2023} and max(rows.values()) == 2000  # 2024-25 had no value: no row, not a zero
    v = db.scalars(select(DatasetVersion).where(DatasetVersion.dataset_id == "mospi-state-accounts")).one()
    assert v.validation["issues"]["unmapped_state"] >= 4  # pre-merger Dadra & Nagar Haveli rows refused


def test_gsva_converted_from_lakh_and_shares_derived_only_when_consistent(nas_ingested, db):
    q = "SELECT value FROM dataset_records WHERE indicator_id = :i AND region_id = :r AND period_start = '2023-04-01'"
    assert db.scalar(text(q), {"i": "gva_manufacturing_current", "r": "in-ka"}) == 150  # ₹ lakh -> ₹ crore
    assert db.scalar(text(q), {"i": "gva_agri_crops_current", "r": "in-ka"}) == 120
    assert db.scalar(text(q), {"i": "share_primary", "r": "in-ka"}) == 30.0
    assert db.scalar(text(q), {"i": "share_secondary", "r": "in-ka"}) == 22.0
    assert db.scalar(text(q), {"i": "share_tertiary", "r": "in-ka"}) == 48.0
    assert db.scalar(text(q), {"i": "share_primary", "r": "in-kl"}) is None  # an industry is missing
    assert db.scalar(text("SELECT count(*) FROM dataset_records WHERE indicator_id = 'share_primary' AND region_id = 'in-ka' AND period_start = '2022-04-01'")) == 0
    issues = db.scalars(select(DatasetVersion).where(DatasetVersion.dataset_id == "mospi-state-accounts")).one().validation["issues"]
    assert issues["sector_sum_mismatch"] == 1 and issues["sector_share_incomplete"] >= 1


def test_national_rows_keep_latest_revision_and_skip_aggregates(nas_ingested, db):
    row = db.execute(text("SELECT value, attributes FROM dataset_records WHERE indicator_id = 'gdp_current' AND region_id = 'in' AND period_start = '2023-04-01'")).one()
    assert row.value == 9500 and row.attributes["revision"] == "Provisional Estimates"
    assert db.scalar(text("SELECT value FROM dataset_records WHERE indicator_id = 'gva_financial_current' AND region_id = 'in'")) == 600  # not the 2000 aggregate
    assert db.scalar(text("SELECT value FROM dataset_records WHERE indicator_id = 'gdp_current_b2022' AND region_id = 'in' AND period_start = '2023-04-01'")) == 9500


def test_plfs_filters_to_headline_rows():
    rep = ValidationReport()
    recs = mospi.plfs_records(PLFS_ROWS, "ur", rep, mode="cy")
    got = {(r["indicator_id"], r["region_id"]): r["value"] for r in recs}
    assert got == {("plfs_ur", "in-ka"): 2.5, ("plfs_ur_rural", "in-ka"): 1.5, ("plfs_ur_urban", "in-ka"): 4.5, ("plfs_ur", "in-kl"): 4.4, ("plfs_ur", "in"): 3.1}
    assert rep.issues["unmapped_state"] == 1
    assert {r["granularity"] for r in recs} == {"year"} and recs[0]["attributes"]["period_label"] == "2025"


def test_nfhs_keeps_combined_sector_and_maps_rounds():
    rows = [{"state": "Kerala", "sub_indicator": "Population living in households with electricity (%)", "sector": "Rural + Urban (Combined)", "survey": "nfhs-5", "value": "99.6"},
            {"state": "Kerala", "sub_indicator": "Population living in households with electricity (%)", "sector": "Rural", "survey": "nfhs-5", "value": "99.0"},
            {"state": "Jammu & Kashmir", "sub_indicator": "Households using clean fuel for cooking3 (%)", "sector": "Rural + Urban (Combined)", "survey": "nfhs-4", "value": "50"}]
    recs = mospi.nfhs_records(rows, ValidationReport())
    assert [(r["indicator_id"], r["region_id"], r["value"]) for r in recs] == [("nfhs_hh_electricity", "in-kl", 99.6), ("nfhs_clean_fuel", FORMER_JK, 50.0)]
    assert recs[0]["granularity"] == "survey" and recs[0]["attributes"]["period_label"] == "NFHS-5 (2019-21)"


# ------------------------------------------------------------------ NITI MPI: table parsing
def test_mpi_consistency_check():
    assert niti_mpi.consistent(19.64, 45.87, 0.090)
    assert not niti_mpi.consistent(19.64, 45.87, 0.120)
    assert niti_mpi.consistent(0.0, None, 0.000) and not niti_mpi.consistent(1.0, None, 0.0)


def test_state_table_lines():
    rows = niti_mpi.parse_state_table(["State/UT Headcount Ratio (H)", "Karnataka 12.77% 7.58% -5.20% 42.76% 41.21% -1.55% 0.055 0.031 -0.023",
                                       "Dadra & Nagar Haveli & Daman & Diu 20.00% 10.00% -10.00% 45.00% 40.00% -5.00% 0.090 0.040 -0.050"])
    assert [r.name for r in rows] == ["Karnataka", "Dadra & Nagar Haveli & Daman & Diu"]
    assert rows[0].values["nfhs-5"] == (7.58, 41.21, 0.031)


def test_district_lines_with_missing_round_and_undefined_intensity():
    rows = niti_mpi.parse_district_lines(["Northtest 10.00% 40.00% 0.040 5.00% 40.00% 0.020", "Southtest ––– 2.50% 40.00% 0.010",
                                          "Coasttest 0.00% – 0.000 0.50% 40.00% 0.002", "Headcount Ratio Intensity MPI"])
    assert [r.name for r in rows] == ["Northtest", "Southtest", "Coasttest"]
    assert rows[1].values == {"nfhs-4": None, "nfhs-5": (2.5, 40.0, 0.01)}
    assert rows[2].values["nfhs-4"] == (0.0, None, 0.0)


def _frag(x, y, t, size=8.6):
    return (float(x), float(y), t, size)


def page_with_stray_table():
    """A page whose own table (names at size 8.0) shares lines with a stray copy of another state's table (names at 8.6)."""
    cols = [200, 265, 330, 390, 452, 518]
    frags = [_frag(70, 800, "Karnataka: Overview of Districts", 13.9)]
    own = [("Northtest", ["10.00%", "40.00%", "0.040", "5.00%", "40.00%", "0.020"], 700), ("Southtest", ["12.00%", "50.00%", "0.060", "6.00%", "50.00%", "0.030"], 650)]
    for name, vals, y in own:
        frags.append(_frag(78, y, name, 8.0))
        frags += [_frag(x, y, v) for x, v in zip(cols, vals, strict=True)]
    # Stray row printed on its own line, and a second stray row colliding with Southtest's line, with a value split in two fragments.
    frags.append(_frag(72, 675, "Faraway", 8.6))
    frags += [_frag(x + 1, 675, v) for x, v in zip(cols, ["30.00%", "40.00%", "0.120", "20.00%", "40.00%", "0.080"], strict=True)]
    frags.append(_frag(72, 650, "Elsewhere", 8.6))
    stray = ["31.00%", "40.00%", "0.124", "21.00%", "40.00%", "0.084"]
    frags += [_frag(201, 650, "3"), _frag(206, 650, "1.00%")] + [_frag(x + 1, 650, v) for x, v in zip(cols[1:], stray[1:], strict=True)]
    return frags


def test_stray_table_rows_are_removed_by_text_size_and_known_values():
    lines = niti_mpi.build_lines(page_with_stray_table())
    home = {"northtest": "in-ka-northtest", "southtest": "in-ka-southtest"}

    def is_home(t: str) -> bool:
        return niti_mpi.match_district(t, home, "in-ka")[0] is not None

    rows, problems = niti_mpi.page_rows(lines, is_home, {})
    assert [r.name for r in rows] == ["Northtest"] and len(problems) == 1  # the collided line cannot be read without the stray row's values
    rows, problems = niti_mpi.page_rows(lines, is_home, {"Elsewhere": ["31.00%", "40.00%", "0.124", "21.00%", "40.00%", "0.084"]})
    assert not problems
    assert {r.name: r.values["nfhs-5"] for r in rows} == {"Northtest": (5.0, 40.0, 0.02), "Southtest": (6.0, 50.0, 0.03)}


def test_district_matching_uses_aliases_and_parentheses_never_fuzzy():
    cand = {"bellary": "in-ka-bellary", "belgaum": "in-ka-belgaum", "warangalr": "in-tg-warangal-r"}
    assert niti_mpi.match_district("Bellary (Ballari)", cand, "in-ka") == ("in-ka-bellary", "exact")
    assert niti_mpi.match_district("Belagavi", cand, "in-ka") == ("in-ka-belgaum", "exact")
    assert niti_mpi.match_district("Warangal Rural", cand, "in-tg") == ("in-tg-warangal-r", "exact")
    assert niti_mpi.match_district("Warangal", cand, "in-tg") == (None, "unmatched")  # the undivided district is not a successor
    assert niti_mpi.match_district("Bellaryy", cand, "in-ka") == (None, "unmatched")


@pytest.fixture(scope="module")
def mpi_ingested(tmp_path_factory):
    pdf = tmp_path_factory.mktemp("mpi") / "report.pdf"
    pdf.write_bytes(b"%PDF-1.6 synthetic test fixture")
    state_page = (1, "Table 1 - State/UT-Wise: Headcount Ratio, Intensity, MPI\n"
                     "Karnataka 12.00% 8.00% -4.00% 45.00% 40.00% -5.00% 0.054 0.032 -0.022\n"
                     "Kerala 1.00% 0.50% -0.50% 40.00% 40.00% 0.00% 0.004 0.002 -0.002\n"
                     "India 24.85% 14.96% -9.89% 47.14% 44.39% -2.75% 0.117 0.066 -0.051\n", [])
    district_page = (2, "Karnataka: Overview of Districts\nHeadcount Ratio Intensity MPI", page_with_stray_table())
    # The stray row's own page: its values are learned here and removed from the collided Karnataka line.
    # Coasttest has only a 2015-16 value (a district split before NFHS-5), so it must not be stored.
    kerala = [_frag(70, 800, "Kerala: Overview of Districts", 13.9), _frag(78, 700, "Coasttest", 8.0), _frag(200, 700, "10.00%"), _frag(265, 700, "40.00%"),
              _frag(330, 700, "0.040"), _frag(390, 700, "–––"), _frag(78, 650, "Elsewhere", 8.0)]
    kerala += [_frag(x, 650, v) for x, v in zip([200, 265, 330, 390, 452, 518], ["31.00%", "40.00%", "0.124", "21.00%", "40.00%", "0.084"], strict=True)]
    kerala_page = (3, "Kerala: Overview of Districts\nHeadcount Ratio Intensity MPI", kerala)
    original = niti_mpi.extract_pages
    niti_mpi.extract_pages = lambda content: [state_page, district_page, kerala_page]
    try:
        status = run_job(create_job("niti-mpi-2023", "cli", {"file": str(pdf)}))
    finally:
        niti_mpi.extract_pages = original
    return status


def test_mpi_ingestion_states_districts_and_boundary_notes(mpi_ingested, db):
    assert mpi_ingested == "succeeded"
    vals = dict(db.execute(text(
        "SELECT region_id || '/' || (attributes->>'survey'), value FROM dataset_records WHERE indicator_id = 'mpi_headcount'")).all())
    assert vals["in/NFHS-5"] == 14.96 and vals["in-ka/NFHS-5"] == 8.0 and vals["in-ka-southtest/NFHS-5"] == 6.0
    assert "in-ka-northtest/NFHS-4" in vals and not any(k.startswith("in-kl-coasttest") for k in vals)
    v = db.scalars(select(DatasetVersion).where(DatasetVersion.dataset_id == "niti-mpi-2023")).one().validation
    assert v["issues"].get("district_row_unreadable") is None
    assert v["issues"]["district_split_before_nfhs5"] == 1 and v["examples"]["unmatched_district"] == ["Elsewhere (in-kl)"]


# ------------------------------------------------------------------ API
@pytest.fixture(scope="module")
def econ(nas_ingested, mpi_ingested):
    from app.core.cache import get_cache

    get_cache().invalidate_prefix("cp:")


def test_categories_and_indicators(client, econ):
    cats = client.get(f"{E}/categories").json()
    assert [c["id"] for c in cats][:2] == ["econ-performance", "econ-industry"]
    perf = next(c for c in cats if c["id"] == "econ-performance")
    assert perf["indicator_count"] > 0 and "state" in perf["levels_with_data"]
    inds = client.get(f"{E}/indicators", params={"level": "district"}).json()
    assert {i["id"] for i in inds} >= {"mpi_headcount"} and "gdp_current" not in {i["id"] for i in inds}
    assert client.get(f"{E}/indicators", params={"category": "nope"}).status_code == 422


def test_state_profile_has_values_ranks_and_national_reference(client, econ):
    p = client.get(f"{E}/regions/in-ka/profile").json()
    cards = {c["indicator"]["id"]: c for cat in p["categories"] for c in cat["cards"]}
    gdp = cards["gdp_current"]
    assert gdp["status"] == "available" and gdp["value"] == 2000 and gdp["period_label"] == "2023-24"
    assert gdp["previous"]["period_label"] == "2022-23" and gdp["rank"] == {"rank": 1, "of": 2, "scope": "states and UTs", "direction": "neutral"}
    assert gdp["national"] == {"value": 9500.0, "period_label": "2023-24"}
    assert [b["id"] for b in p["breadcrumbs"]] == ["in", "in-ka"] and {c["id"] for c in p["children"]} >= {"in-ka-northtest"}


def test_district_profile_never_substitutes_state_data(client, econ):
    p = client.get(f"{E}/regions/in-ka-northtest/profile").json()
    cards = {c["indicator"]["id"]: c for cat in p["categories"] for c in cat["cards"]}
    gdp = cards["gdp_current"]
    assert gdp["status"] == "unavailable_at_level" and "value" not in gdp
    assert gdp["supported_levels"] == ["country", "state"] and gdp["latest_period_label"] == "2023-24" and gdp["source_url"]
    mpi = cards["mpi_headcount"]
    assert mpi["status"] == "available" and mpi["value"] == 5.0 and mpi["parent"]["value"] == 8.0 and mpi["national"]["value"] == 14.96
    assert mpi["state_rank"]["of"] == 2
    assert p["district_note"]["title"].startswith("District Domestic Product")
    coast = {c["indicator"]["id"]: c for cat in client.get(f"{E}/regions/in-kl-coasttest/profile").json()["categories"] for c in cat["cards"]}
    assert coast["mpi_headcount"]["status"] == "no_data_for_region"


def test_distribution_ranks_by_direction(client, econ):
    d = client.get(f"{E}/distribution", params={"indicator": "pc_nsdp_current", "level": "state"}).json()
    assert d["period_label"] == "2023-24" and [i["region_id"] for i in d["items"]] == ["in-ka", "in-kl"]
    poor = client.get(f"{E}/distribution", params={"indicator": "mpi_headcount", "level": "district", "state": "in-ka"}).json()
    assert [i["region_id"] for i in poor["items"]] == ["in-ka-northtest", "in-ka-southtest"]  # higher is worse: lowest poverty ranks first
    assert poor["national"]["value"] == 14.96 and poor["coverage"] == {"with_data": 2, "total": 2}
    old = client.get(f"{E}/distribution", params={"indicator": "pc_nsdp_current", "level": "state", "period": "2022-23"}).json()
    assert old["items"][0]["value"] == 270000
    assert client.get(f"{E}/distribution", params={"indicator": "pc_nsdp_current", "period": "1999-00"}).status_code == 404
    assert client.get(f"{E}/distribution", params={"indicator": "aqi"}).status_code == 404  # not an economic indicator


def test_sectors_breakdown(client, econ):
    s = client.get(f"{E}/regions/in-ka/sectors").json()
    assert s["status"] == "ok" and s["period_label"] == "2023-24" and s["total_gva"] == 1000
    assert {g["id"]: g["share"] for g in s["groups"]} == {"primary": 30.0, "secondary": 22.0, "tertiary": 48.0}
    assert s["national_groups"] == {"primary": 30.0, "secondary": 22.0, "tertiary": 48.0}
    assert client.get(f"{E}/regions/in-ka-northtest/sectors").json()["status"] == "unavailable"


def test_compare_rules(client, econ):
    r = client.get(f"{E}/compare", params={"regions": "in-ka,in-kl", "indicators": "pc_nsdp_current"}).json()
    assert r["panels"][0]["status"] == "ok" and r["panels"][0]["latest_common_period"] == "2023-24"
    r = client.get(f"{E}/compare", params={"regions": "in-ka-northtest,in-ka,in", "indicators": "gdp_current,mpi_headcount"}).json()
    gdp, mpi = r["panels"]
    assert gdp["status"] == "blocked" and gdp["series"] == [] and gdp["excluded"][0]["region_id"] == "in-ka-northtest"
    assert any("total" in reason for reason in gdp["reasons"])
    assert mpi["status"] == "ok" and [x["value"] for x in mpi["latest"]] == [5.0, 8.0, 14.96] and mpi["notes"]
    r = client.get(f"{E}/compare", params={"regions": "in-ka,in", "indicators": "gdp_current,gdp_current_b2022"}).json()
    assert any("base years" in n for n in r["cross_indicator_notes"])
    s = client.get(f"{E}/compare", params={"regions": "in-ka,in-kl,in", "mode": "sectors"}).json()["sectors"]
    assert s["status"] == "ok" and {x["region_id"] for x in s["rows"]} == {"in-ka", "in"} and s["excluded"][0]["region_id"] == "in-kl"
    assert client.get(f"{E}/compare", params={"regions": "in-ka", "indicators": "gdp_current"}).status_code == 422
    assert client.get(f"{E}/compare", params={"regions": "in-ka,in-kl", "indicators": "aqi"}).status_code == 404


def test_provenance_observations_and_availability(client, econ):
    p = client.get(f"{E}/indicators/gdp_current").json()
    assert p["dataset"]["id"] == "mospi-state-accounts" and p["base_year"] == "2011-12" and p["price_basis"] == "current"
    assert p["value_kind_label"] == "Official estimate" and p["reporting_periods"] == ["2022-23", "2023-24"] and "district" in p["unavailable_levels"]
    assert p["version"]["number"] == 1 and p["revision_stages"].get("Provisional Estimates") == 1
    obs = client.get(f"{E}/observations", params={"indicator": "gdp_current", "level": "state", "page_size": 2}).json()
    assert obs["total"] == 4 and len(obs["items"]) == 2 and obs["items"][0]["period_label"] == "2022-23"
    rows = {r["key"]: r for r in client.get(f"{E}/availability").json()}
    assert rows["ddp"]["status"] == "not_integrated" and rows["gsdp"]["status"] == "integrated" and rows["plfs"]["status"] == "not_ingested"
    assert rows["mpi"]["regions_with_data"]["district"] == 2 and rows["gsdp"]["available_years"] == "2022-23 – 2023-24"


def test_overview(client, econ):
    o = client.get(f"{E}/overview").json()
    kpis = {k["indicator"]["id"]: k for k in o["kpis"]}
    assert kpis["gdp_current_b2022"]["value"] == 9500 and kpis["mpi_headcount"]["value"] == 14.96
    assert o["per_capita"]["items"][0]["region_id"] == "in-ka" and o["coverage"]["district"] == 2
