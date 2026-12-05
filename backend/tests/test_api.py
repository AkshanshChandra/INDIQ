"""HTTP API tests against the seeded test database."""

import json

import pytest

pytestmark = pytest.mark.usefixtures("cpcb_ingested", "rainfall_seeded")
from tests.test_pipeline import cpcb_ingested, rainfall_seeded  # noqa: E402,F401  (fixtures)


def test_health(client):
    r = client.get("/api/v1/health")
    assert r.status_code == 200 and r.json()["database"] == "ok"
    assert r.headers["x-content-type-options"] == "nosniff"


def test_regions_list_and_filters(client):
    r = client.get("/api/v1/regions", params={"level": "district", "state": "in-ka"})
    body = r.json()
    assert body["total"] == 2 and {x["id"] for x in body["items"]} == {"in-ka-northtest", "in-ka-southtest"}
    assert client.get("/api/v1/regions", params={"level": "planet"}).status_code == 422


def test_geojson(client):
    r = client.get("/api/v1/regions/geojson", params={"level": "state"})
    assert r.headers["content-type"].startswith("application/geo+json")
    fc = r.json()
    assert fc["type"] == "FeatureCollection" and len(fc["features"]) == 2


def test_region_detail_and_404(client):
    r = client.get("/api/v1/regions/in-ka").json()
    assert r["level"] == "state" and r["has_boundary"] and r["station_count"] == 2
    missing = client.get("/api/v1/regions/in-zz")
    assert missing.status_code == 404 and missing.json()["error"]["code"] == "not_found"


def test_station_series_aggregates_by_state(client):
    r = client.get("/api/v1/regions/in-ka/series", params={"indicator": "aqi"}).json()
    assert r["points"][-1]["value"] == 200.0 and r["points"][-1]["n"] == 2


def test_region_indicators(client):
    ids = {x["indicator"]["id"] for x in client.get("/api/v1/regions/in-ka/indicators").json()}
    assert {"aqi", "rainfall_jjas"} <= ids


def test_city_resolves_region_indicators_to_parent_with_note(client):
    r = client.get("/api/v1/compare", params={"regions": "in-ka-city-testpur,in-kl", "indicators": "rainfall_jjas,aqi"}).json()
    rain = next(i for i in r["indicators"] if i["indicator"]["id"] == "rainfall_jjas")
    city = rain["series"][0]
    assert city["resolved_region_id"] in {"in-ka-northtest", "in-ka-southtest"}
    assert "contains most of its monitoring stations" in city["note"] and "not included" in city["note"]


def test_compare_flags_missing_data(client):
    r = client.get("/api/v1/compare", params={"regions": "in-kl-coasttest,in-ka", "indicators": "rainfall_jjas"}).json()
    item = r["indicators"][0]
    assert not item["comparable"] and any("No Monsoon rainfall data for Coasttest" in i for i in item["issues"])


def test_compare_validation(client):
    assert client.get("/api/v1/compare", params={"regions": "", "indicators": "aqi"}).status_code == 422
    assert client.get("/api/v1/compare", params={"regions": "in-ka", "indicators": "nope"}).status_code == 404


def test_datasets_catalogue(client):
    body = client.get("/api/v1/datasets", params={"category": "air-quality"}).json()
    assert [d["id"] for d in body["items"]] == ["cpcb-aqi-realtime"]
    assert client.get("/api/v1/datasets", params={"state": "in-kl"}).json()["total"] >= 1
    detail = client.get("/api/v1/datasets/cpcb-aqi-realtime").json()
    assert detail["source"]["id"] == "cpcb-caaqms" and detail["indicators"] and detail["quality"]["disclaimer"]


def test_records_pagination_and_sorting(client):
    r = client.get("/api/v1/datasets/imd-rainfall-gridded/records", params={"indicator": "rainfall_jjas", "region": "in-ka", "page_size": 3, "sort": "-value"}).json()
    assert r["total"] >= 8 and len(r["items"]) == 3
    vals = [x["value"] for x in r["items"]]
    assert vals == sorted(vals, reverse=True)


def test_versions_and_quality(client):
    v = client.get("/api/v1/datasets/cpcb-aqi-realtime/versions").json()
    assert v[0]["version_number"] == 1 and v[0]["validation"]["checks"]
    q = client.get("/api/v1/datasets/cpcb-aqi-realtime/quality").json()
    assert 0 <= q["score"] <= 100


def test_explore_map_and_stations(client):
    m = client.get("/api/v1/explore/map", params={"indicator": "aqi", "level": "district"}).json()
    assert m["values"]["in-ka-northtest"] == 180 and m["legend_kind"] == "categorical"
    s = client.get("/api/v1/explore/stations").json()
    assert len(s["features"]) == 3
    assert client.get("/api/v1/explore/stations", params={"indicator": "rainfall_jjas"}).status_code == 422


def test_insights_endpoints(client):
    items = client.get("/api/v1/insights", params={"region": "in-ka"}).json()["items"]
    assert items and items[0]["evidence"]
    one = client.get(f"/api/v1/insights/{items[0]['id']}")
    assert one.status_code == 200 and one.json()["method"]


def test_search_groups(client):
    g = client.get("/api/v1/search", params={"q": "kerala"}).json()["groups"]
    assert g["regions"][0]["id"] == "in-kl"
    assert client.get("/api/v1/search", params={"q": "air quality"}).json()["groups"]["datasets"]


def test_export_csv_and_json(client):
    r = client.get("/api/v1/export/csv", params={"dataset": "cpcb-aqi-realtime", "indicator": "aqi"})
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    lines = r.text.splitlines()
    assert lines[0].startswith("# ") and "Central Pollution Control Board" in r.text
    j = client.get("/api/v1/export/json", params={"dataset": "cpcb-aqi-realtime", "indicator": "aqi"}).json()
    assert j["meta"]["license"] and len(j["records"]) == 4
    assert client.get("/api/v1/export/csv", params={"dataset": "nope"}).status_code == 404


def test_saved_comparisons(client):
    r = client.post("/api/v1/comparisons", json={"title": "KA vs KL", "region_ids": ["in-ka", "in-kl"], "indicator_ids": ["rainfall_jjas"]})
    assert r.status_code == 201
    slug = r.json()["slug"]
    assert client.get(f"/api/v1/comparisons/{slug}").json()["region_ids"] == ["in-ka", "in-kl"]
    assert client.post("/api/v1/comparisons", json={"title": "x", "region_ids": ["in-ka"], "indicator_ids": ["bogus"]}).status_code == 422


def test_management_requires_api_key(client):
    assert client.post("/api/v1/ingestion/jobs", json={"adapter": "cpcb-caaqms"}).status_code == 401
    assert client.post("/api/v1/ingestion/jobs", json={"adapter": "cpcb-caaqms"}, headers={"X-API-Key": "wrong"}).status_code == 403
    ok = client.post("/api/v1/ingestion/jobs", json={"adapter": "data-gov-in"}, headers={"X-API-Key": "test-admin-token"})
    assert ok.status_code == 202 and ok.json()["status"] == "queued"
    assert client.post("/api/v1/ingestion/jobs", json={"adapter": "missing"}, headers={"X-API-Key": "test-admin-token"}).status_code == 404
    jobs = client.get("/api/v1/ingestion/jobs").json()
    assert jobs and "error" in jobs[0]


def test_hashed_api_keys(client, db):
    from app.core.security import generate_key
    from app.models import ApiKey

    raw, prefix, digest = generate_key()
    db.add(ApiKey(name="t", prefix=prefix, key_hash=digest, scopes=["admin"]))
    db.commit()
    assert raw not in digest
    r = client.post("/api/v1/ingestion/jobs", json={"adapter": "data-gov-in"}, headers={"X-API-Key": raw})
    assert r.status_code == 202


META = {"title": "Test literacy import", "provider": "Test provider", "source_url": "https://example.org/data",
        "license_name": "CC BY 4.0", "indicator_name": "Literacy rate", "unit": "%", "category": "demographics"}


def test_upload_validation(client):
    h = {"X-API-Key": "test-admin-token"}
    bad_type = client.post("/api/v1/ingestion/uploads", headers=h, data={"metadata": json.dumps(META)}, files={"file": ("x.exe", b"MZ", "application/octet-stream")})
    assert bad_type.status_code == 415
    bad_meta = client.post("/api/v1/ingestion/uploads", headers=h, data={"metadata": "{}"}, files={"file": ("x.csv", b"a,b", "text/csv")})
    assert bad_meta.status_code == 422
    noauth = client.post("/api/v1/ingestion/uploads", data={"metadata": json.dumps(META)}, files={"file": ("x.csv", b"a,b", "text/csv")})
    assert noauth.status_code == 401


def test_upload_end_to_end(client):
    csv = b"region_name,state,period,value\nNorthtest,Karnataka,2021,77.5\nKerala,,2021,94\nAtlantis,,2021,50\nCoasttest,Kerala,2021,=1+1\n"
    r = client.post("/api/v1/ingestion/uploads", headers={"X-API-Key": "test-admin-token"},
                    data={"metadata": json.dumps(META)}, files={"file": ("lit.csv", csv, "text/csv")})
    assert r.status_code == 202
    job = client.get(f"/api/v1/ingestion/jobs/{r.json()['id']}").json()
    assert job["status"] == "succeeded", job
    assert "/" not in job["params"]["upload_path"]  # server paths are not exposed
    ds = client.get("/api/v1/datasets/import-test-literacy-import").json()
    assert ds["record_count"] == 2 and ds["caveats"][0].startswith("User-imported")
    v = client.get("/api/v1/datasets/import-test-literacy-import/versions").json()[0]["validation"]
    assert v["unmatched_regions"] == 1 and v["issues"]["non_numeric_value"] == 1
