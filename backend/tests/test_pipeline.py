"""End-to-end ingestion against PostGIS, with the network replaced by fixtures."""

from datetime import UTC, datetime

import pandas as pd
import pytest
from sqlalchemy import select, text

from app.core.db import session_scope
from app.models import Dataset, DatasetVersion, IngestionJob, IngestionLog, Insight, MonitoringStation, Region
from ingestion.base import write_records
from ingestion.http import Fetched
from ingestion.jobs.runner import create_job, run_job
from tests.conftest import cpcb_xml


@pytest.fixture(scope="module")
def cpcb_ingested():
    import hashlib

    import ingestion.sources.cpcb as cpcb

    body = cpcb_xml()
    original = cpcb.fetch_bytes
    cpcb.fetch_bytes = lambda url, **kw: Fetched(url, body, 200, "text/xml", hashlib.sha256(body).hexdigest())
    try:
        first = run_job(create_job("cpcb-caaqms", "cli"))
        second = run_job(create_job("cpcb-caaqms", "cli"))  # same payload -> no new version
    finally:
        cpcb.fetch_bytes = original
    return first, second


def test_cpcb_pipeline_succeeds_and_dedupes(cpcb_ingested, db):
    assert cpcb_ingested == ("succeeded", "succeeded")
    versions = db.scalars(select(DatasetVersion).where(DatasetVersion.dataset_id == "cpcb-aqi-realtime")).all()
    assert len(versions) == 1, "an unchanged source must not create a second version"
    v = versions[0].validation
    assert v["issues"]["coordinates_outside_india"] == 1
    assert v["missing_values"] >= 2  # Kerala AQI 'NA' + NO2 'NA' rows
    assert versions[0].raw_archive_path and versions[0].source_checksum


def test_stations_are_joined_to_districts_spatially(cpcb_ingested, db):
    st = {s.external_id: s for s in db.scalars(select(MonitoringStation))}
    assert st["North Park, Testpur - KSPCB"].district_id == "in-ka-northtest"
    assert st["South Gate, Testpur - KSPCB"].district_id == "in-ka-southtest"
    assert st["Harbour, Coastville - KSPCB"].state_id == "in-kl"
    assert st["Offshore, Nowhere - X"].geom is None  # out-of-bounds coordinates are not stored


def test_city_region_created_with_parent_district(cpcb_ingested, db):
    city = db.get(Region, "in-ka-city-testpur")
    assert city is not None and city.level == "city" and city.state_id == "in-ka"
    assert city.attributes["station_count"] == 2 and set(city.attributes["districts"]) == {"in-ka-northtest", "in-ka-southtest"}


def test_dataset_stats_and_logs(cpcb_ingested, db):
    ds = db.get(Dataset, "cpcb-aqi-realtime")
    assert ds.record_count > 0 and "in-ka" in ds.state_coverage
    assert ds.quality["score"] is not None and "disclaimer" in ds.quality
    job = db.scalars(select(IngestionJob).where(IngestionJob.adapter == "cpcb-caaqms").order_by(IngestionJob.id)).first()
    msgs = [entry.message for entry in db.scalars(select(IngestionLog).where(IngestionLog.job_id == job.id))]
    assert "fetch.start" in msgs and "load.done" in msgs


def test_unavailable_source_is_skipped_and_listed(db):
    status = run_job(create_job("data-gov-in", "cli"))
    assert status == "skipped"
    src = db.execute(text("SELECT status FROM dataset_sources WHERE id='data-gov-in'")).scalar()
    assert src == "needs_credentials"


@pytest.fixture(scope="module")
def rainfall_seeded():
    """Synthetic JJAS series: Karnataka's last year is +60% above its baseline, Kerala is flat."""
    from ingestion.sources.imd import ImdGriddedRainfallAdapter

    with session_scope() as db:
        ImdGriddedRainfallAdapter().ensure_catalogue(db)
        rows = []
        for year in range(2015, 2023):
            for rid, base in (("in-ka", 800.0), ("in-kl", 2000.0), ("in-ka-northtest", 700.0)):
                value = base * (1.6 if (rid == "in-ka" and year == 2022) else 1.0) + (year % 3)
                rows.append({"indicator_id": "rainfall_jjas", "region_id": rid, "station_id": None,
                             "period_start": pd.Timestamp(datetime(year, 6, 1, tzinfo=UTC)), "period_end": pd.Timestamp(datetime(year, 10, 1, tzinfo=UTC)),
                             "granularity": "season", "value": value, "quality_flag": "ok", "attributes": {}})
        write_records(db, "imd-rainfall-gridded", None, pd.DataFrame(rows))
        from app.services.insights import regenerate_insights

        regenerate_insights(db)


def test_monsoon_anomaly_insight_only_where_warranted(rainfall_seeded, db):
    rows = db.scalars(select(Insight).where(Insight.rule == "monsoon-anomaly-state")).all()
    assert [i.region_id for i in rows] == ["in-ka"]
    ev = rows[0].evidence
    assert ev["category"] == "large excess" and ev["latest_year"] == 2022 and len(ev["baseline_years"]) == 7
    assert "baseline" in rows[0].method.lower()


def test_write_records_upsert_counts(db):
    df = pd.DataFrame([{"indicator_id": "rainfall_jjas", "region_id": "in-kl", "station_id": None,
                        "period_start": pd.Timestamp(datetime(2015, 6, 1, tzinfo=UTC)), "period_end": pd.Timestamp(datetime(2015, 10, 1, tzinfo=UTC)),
                        "granularity": "season", "value": 1.0, "quality_flag": "ok", "attributes": {}}])
    ins, upd = write_records(db, "imd-rainfall-gridded", None, df)
    assert (ins, upd) == (0, 1)
    ins, upd = write_records(db, "imd-rainfall-gridded", None, df)
    assert (ins, upd) == (0, 0), "identical values must not count as updates"
    db.rollback()
