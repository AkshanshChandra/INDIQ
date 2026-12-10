"""Test configuration.

Tests run against a real PostGIS database (TEST_DATABASE_URL, default: a
`civicpulse_test` database on the dev container). Geography is seeded with small
synthetic squares: TEST FIXTURES ONLY, never shipped as data.
"""

import os
from datetime import UTC, datetime, timedelta, timezone

import psycopg
import pytest

TEST_URL = os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://civicpulse:civicpulse@localhost:5433/civicpulse_test")
os.environ["DATABASE_URL"] = TEST_URL
os.environ["REDIS_URL"] = ""
os.environ["RATE_LIMIT_PER_MINUTE"] = "0"
os.environ["ADMIN_TOKEN"] = "test-admin-token"
os.environ["SCHEDULER_ENABLED"] = "false"
os.environ.setdefault("DATA_CACHE_DIR", "/tmp/indiq-test-cache")
os.environ.setdefault("REPORTS_DIR", "/tmp/indiq-test-reports")
os.environ["GEMINI_API_KEY"] = ""  # tests never call the real Gemini API (see test_ai_live.py)
os.environ["AI_MESSAGES_PER_HOUR"] = "0"
os.environ["REPORTS_PER_DAY"] = "0"

IST = timezone(timedelta(hours=5, minutes=30))


def _ensure_database() -> None:
    raw = TEST_URL.replace("postgresql+psycopg://", "postgresql://")
    base, _, dbname = raw.rpartition("/")
    with psycopg.connect(f"{base}/postgres", autocommit=True) as conn:
        exists = conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (dbname,)).fetchone()
        if exists:
            conn.execute(f'DROP DATABASE "{dbname}" WITH (FORCE)')
        conn.execute(f'CREATE DATABASE "{dbname}"')


def _square(x0: float, y0: float, x1: float, y1: float) -> str:
    return f"SRID=4326;MULTIPOLYGON((({x0} {y0},{x1} {y0},{x1} {y1},{x0} {y1},{x0} {y0})))"


@pytest.fixture(scope="session", autouse=True)
def database():
    _ensure_database()
    from alembic import command
    from alembic.config import Config

    cfg = Config(os.path.join(os.path.dirname(__file__), "..", "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(os.path.dirname(__file__), "..", "alembic"))
    command.upgrade(cfg, "head")
    seed_geography()
    yield


def seed_geography() -> None:
    from sqlalchemy import text

    from app.core.db import session_scope

    regions = [
        ("in", "India", "country", None, None, None, None),
        ("in-ka", "Karnataka", "state", "in", None, "IN-KA", _square(74, 12, 78, 16)),
        ("in-kl", "Kerala", "state", "in", None, "IN-KL", _square(74, 8, 78, 12)),
        ("in-ka-northtest", "Northtest", "district", "in-ka", "in-ka", None, _square(74, 12, 76, 16)),
        ("in-ka-southtest", "Southtest", "district", "in-ka", "in-ka", None, _square(76, 12, 78, 16)),
        ("in-kl-coasttest", "Coasttest", "district", "in-kl", "in-kl", None, _square(74, 8, 78, 12)),
    ]
    with session_scope() as db:
        for rid, name, level, parent, state, iso, geom in regions:
            db.execute(text(
                "INSERT INTO regions (id, name, level, parent_id, state_id, iso_code, name_variants, attributes, created_at, updated_at) "
                "VALUES (:id, CAST(:n AS varchar), :l, :p, :s, :iso, ARRAY[CAST(:n AS text)], '{}'::jsonb, now(), now())"),
                {"id": rid, "n": name, "l": level, "p": parent, "s": state, "iso": iso})
            if geom:
                db.execute(text(
                    "INSERT INTO geographic_boundaries (region_id, geom, geom_web, created_at, updated_at) "
                    "VALUES (:id, ST_GeomFromEWKT(:g), ST_GeomFromEWKT(:g), now(), now())"), {"id": rid, "g": geom})
        db.execute(text("UPDATE regions r SET area_km2 = ST_Area(b.geom::geography)/1e6, centroid = ST_PointOnSurface(b.geom) "
                        "FROM geographic_boundaries b WHERE b.region_id = r.id"))


@pytest.fixture()
def db():
    from app.core.db import SessionLocal

    session = SessionLocal()
    yield session
    session.rollback()
    session.close()


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as c:
        yield c


def cpcb_xml(observed: datetime | None = None) -> bytes:
    """A feed in CPCB's published structure, with synthetic stations for the test squares."""
    t = (observed or datetime.now(UTC)).astimezone(IST).strftime("%d-%m-%Y %H:00:00")

    def station(name: str, lat: float, lon: float, aqi: str, pm25: str) -> str:
        return (f'<Station id="{name}" lastupdate="{t}" latitude="{lat}" longitude="{lon}">'
                f'<Pollutant_Index id="PM2.5" Min="10" Max="{pm25}" Avg="{pm25}" Hourly_sub_index="{pm25}"/>'
                f'<Pollutant_Index id="NO2" Min="NA" Max="NA" Avg="NA" Hourly_sub_index="NA"/>'
                f'<Air_Quality_Index Value="{aqi}" Predominant_Parameter="PM2.5"/></Station>')

    return (
        "<?xml version='1.0' encoding='UTF-8'?><AqIndex><Country id=\"India\">"
        '<State id="Karnataka"><City id="Testpur">'
        + station("North Park, Testpur - KSPCB", 13.0, 75.0, "180", "180")
        + station("South Gate, Testpur - KSPCB", 14.0, 77.0, "220", "220")
        + "</City></State>"
        '<State id="Kerala"><City id="Coastville">' + station("Harbour, Coastville - KSPCB", 10.0, 75.0, "NA", "40") + "</City></State>"
        '<State id="Kerala"><City id="Nowhere">' + station("Offshore, Nowhere - X", 10.0, 60.0, "50", "50") + "</City></State>"
        "</Country></AqIndex>"
    ).encode()
