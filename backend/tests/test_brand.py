"""INDIQ branding on the API surface."""

import pytest

from app import __version__

pytestmark = pytest.mark.usefixtures("cpcb_ingested")
from tests.test_pipeline import cpcb_ingested  # noqa: E402,F401  (fixture)


def test_openapi_metadata(client):
    info = client.get("/api/v1/openapi.json").json()["info"]
    assert info["title"] == "INDIQ API" and info["version"] == __version__
    assert "India, Decoded." in info["summary"]


@pytest.mark.parametrize("path,title", [("/api/docs", "INDIQ API · Interactive docs"), ("/api/redoc", "INDIQ API · Reference")])
def test_docs_pages_are_branded(client, path, title):
    r = client.get(path)
    assert r.status_code == 200 and f"<title>{title}</title>" in r.text and "/favicon.png" in r.text


def test_exports_are_branded(client):
    r = client.get("/api/v1/export/csv", params={"dataset": "cpcb-aqi-realtime", "indicator": "aqi"})
    assert r.status_code == 200
    assert 'filename="indiq_cpcb-aqi-realtime_aqi.csv"' in r.headers["content-disposition"]
    assert "Exported from INDIQ" in r.text
