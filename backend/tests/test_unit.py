"""Pure-function tests: quality score, normalisers, validators, helpers."""

import io
from datetime import UTC, date, datetime, timedelta

import numpy as np
import pandas as pd
import pytest

from app.api.v1.export import safe_cell
from app.services.insights import imd_category
from app.services.quality import grade, score_components, timeliness_score
from ingestion.normalizers.air_quality import aqi_category, parse_feed
from ingestion.normalizers.rainfall import RainGrid, membership_matrix, period_totals, regional_means
from ingestion.regions import canonical_state, norm_name, slugify, state_region_id
from ingestion.sources.census import _clean_name, district_keys
from ingestion.sources.csv_import import parse_period, read_csv_safely
from ingestion.validators.report import ValidationReport
from ingestion.validators.schema import validate_records
from ingestion.validators.temporal import validate_periods
from tests.conftest import cpcb_xml


class TestQuality:
    def test_timeliness_curve(self):
        assert timeliness_score(1, 1) == 1.0
        assert timeliness_score(1.5, 1) == 1.0
        assert timeliness_score(10, 1) == 0.0
        assert 0.4 < timeliness_score(5.75, 1) < 0.6

    def test_score_renormalises_without_timeliness(self):
        q = score_components({"rows_in": 100, "rows_valid": 100, "rows_rejected": 0, "missing_values": 0, "duplicates": 0, "unmatched_regions": 0}, None, None)
        assert q["score"] == 100.0 and q["grade"] == "A"
        assert "Timeliness" in q["not_applicable"]
        assert abs(sum(c["weight"] for c in q["components"]) - 1) < 1e-6

    def test_score_penalises_missing_and_stale(self):
        now = datetime(2026, 1, 10, tzinfo=UTC)
        q = score_components({"rows_in": 100, "rows_valid": 100, "rows_rejected": 0, "missing_values": 50, "duplicates": 0, "unmatched_regions": 0},
                             1.0, now - timedelta(days=30), now=now)
        comps = {c["key"]: c["value"] for c in q["components"]}
        assert comps["completeness"] == 50.0 and comps["timeliness"] == 0.0
        assert q["score"] < 75

    def test_empty_report_has_no_score(self):
        assert score_components({}, None, None)["score"] is None

    @pytest.mark.parametrize(("s", "g"), [(95, "A"), (80, "B"), (61, "C"), (10, "D")])
    def test_grades(self, s, g):
        assert grade(s) == g


class TestAirQualityNormaliser:
    def test_parse_feed_structure(self):
        obs = parse_feed(cpcb_xml())
        assert len(obs) == 4
        first = obs[0]
        assert first.state_name == "Karnataka" and first.city_name == "Testpur"
        assert first.aqi == 180 and first.subindices["PM2.5"] == 180
        assert first.subindices["NO2"] is None  # "NA" -> missing, not zero
        assert first.observed_at.utcoffset() == timedelta(hours=5, minutes=30)
        assert obs[2].aqi is None

    def test_rejects_xml_entity_attacks(self):
        evil = b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><AqIndex>&a;</AqIndex>'
        from defusedxml import EntitiesForbidden

        with pytest.raises(EntitiesForbidden):
            parse_feed(evil)

    @pytest.mark.parametrize(("v", "cat"), [(0, "Good"), (50, "Good"), (51, "Satisfactory"), (150, "Moderate"), (300, "Poor"), (350, "Very Poor"), (480, "Severe"), (None, None)])
    def test_aqi_categories(self, v, cat):
        assert aqi_category(v) == cat


class TestRainfallNormaliser:
    def _grid(self, year=2023, value=2.0):
        days = [date(year, 1, 1) + timedelta(d) for d in range(365)]
        rain = np.full((365, 2, 2), value, dtype=np.float32)
        rain[:, 1, 1] = np.nan  # an ocean cell
        return RainGrid(year, np.array([10.0, 10.25]), np.array([75.0, 75.25]), days, rain)

    def test_period_totals(self):
        totals = period_totals(self._grid())
        assert totals[("month", 1)][0] == pytest.approx(62.0)
        assert totals[("year", 0)][0] == pytest.approx(730.0)
        assert totals[("jjas", 0)][0] == pytest.approx(2.0 * 122)
        assert np.isnan(totals[("year", 0)][3])

    def test_incomplete_months_are_skipped(self):
        g = self._grid()
        g.days, g.rain = g.days[:40], g.rain[:40]
        totals = period_totals(g)
        assert ("month", 1) in totals and ("month", 2) not in totals and ("year", 0) not in totals

    def test_regional_means_ignore_missing_and_require_coverage(self):
        regions, mat = membership_matrix({"a": [0, 1], "b": [3], "c": [0, 3, 3]}, 4)
        means, counts = regional_means(mat, np.array([10.0, 20.0, 0.0, np.nan]))
        out = dict(zip(regions, means, strict=True))
        assert out["a"] == 15.0
        assert np.isnan(out["b"])  # only cell is missing
        assert np.isnan(out["c"])  # 1 of 3 cells has data (< 50%)


class TestValidators:
    def _frame(self, **over):
        row = {"indicator_id": "aqi", "region_id": "in-ka", "station_key": None, "period_start": datetime(2025, 1, 1, tzinfo=UTC),
               "period_end": datetime(2025, 1, 1, 1, tzinfo=UTC), "granularity": "hour", "value": 100.0, "quality_flag": "ok", "attributes": {}}
        return pd.DataFrame([{**row, **over}])

    def test_rejects_out_of_range_and_unknown(self):
        df = pd.concat([self._frame(), self._frame(value=900.0), self._frame(indicator_id="nope"), self._frame(region_id=None)])
        rep = ValidationReport()
        out = validate_records(df, rep, {"aqi"})
        assert len(out) == 1
        assert rep.issues == {"unknown_indicator": 1, "no_geographic_reference": 1, "value_out_of_range": 1}

    def test_missing_values_are_counted_not_rejected(self):
        rep = ValidationReport()
        out = validate_records(self._frame(value=None), rep, {"aqi"})
        assert len(out) == 1 and rep.missing_values == 1

    def test_temporal_checks(self):
        future = datetime.now(UTC) + timedelta(days=3)
        df = pd.concat([self._frame(), self._frame(period_start=future, period_end=future + timedelta(hours=1)),
                        self._frame(period_end=datetime(2024, 1, 1, tzinfo=UTC))])
        rep = ValidationReport()
        out = validate_periods(df, rep, stale_after=timedelta(days=1))
        assert len(out) == 1
        assert rep.issues["period_in_future"] == 1 and rep.issues["period_end_before_start"] == 1
        assert out.iloc[0]["quality_flag"] == "stale"


class TestNamesAndHelpers:
    def test_state_resolution(self):
        assert state_region_id("NCT of Delhi") == "in-dl"
        assert state_region_id("Orissa") == "in-od"
        assert state_region_id("Mizoram") == "in-mz"  # source file uses outdated IN-MA
        assert canonical_state("Atlantis") is None

    def test_slug_and_norm(self):
        assert slugify("Andaman & Nicobar") == "andaman-and-nicobar"
        assert norm_name("Mumbai Suburban District") == norm_name("mumbai suburban")

    def test_census_cleaning(self):
        assert _clean_name("INDIA @&") == "INDIA"
        assert _clean_name("JAMMU & KASHMIR @&") == "JAMMU and KASHMIR"
        assert {"gurgaon", "gurugram"} <= district_keys("Gurgaon")

    @pytest.mark.parametrize(("raw", "gran"), [("2021", "year"), ("2021-07", "month"), ("2021-07-15", "day")])
    def test_csv_periods(self, raw, gran):
        assert parse_period(raw)[2] == gran

    def test_csv_rejects_bad_input(self):
        assert parse_period("July 2021") is None
        assert parse_period("2021-13") is None
        with pytest.raises(ValueError):
            read_csv_safely(b"\x00\x01binary")
        with pytest.raises(ValueError):
            read_csv_safely("region,period,value\nx,2020,1".encode("utf-16"))
        assert list(read_csv_safely(b"\xef\xbb\xbfRegion_ID,Period,Value\nin-ka,2020,1").columns) == ["region_id", "period", "value"]

    def test_formula_injection_guard(self):
        assert safe_cell("=HYPERLINK(1)") == "'=HYPERLINK(1)"
        assert safe_cell("Pune") == "Pune" and safe_cell(5) == 5

    @pytest.mark.parametrize(("d", "c"), [(65, "large excess"), (25, "excess"), (-10, "normal"), (-30, "deficient"), (-70, "large deficient")])
    def test_imd_categories(self, d, c):
        assert imd_category(d) == c


def test_census_a01_parser_on_minimal_sheet():
    from openpyxl import Workbook

    from ingestion.sources.census import parse_a01

    wb = Workbook()
    ws = wb.active
    for _ in range(4):
        ws.append(["header"])
    rows = [
        ["00", "000", "00000", "INDIA", "INDIA @&", "Total", 1, 0, 1, 10, 1000, 520, 480, 100, 10],
        ["00", "000", "00000", "INDIA", "INDIA $", "Urban", 0, 0, 1, 4, 400, 210, 190, 10, 40],
        ["29", "000", "00000", "STATE", "KARNATAKA", "Total", 1, 0, 1, 5, 500, 250, 250, 50, 10],
    ]
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    wide = parse_a01(buf.getvalue())
    india = wide[wide.level == "INDIA"].iloc[0]
    assert india["persons_total"] == 1000 and india["persons_urban"] == 400
    assert len(wide) == 2
