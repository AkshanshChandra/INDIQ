"""Geographic API: boundaries, vector tiles, choropleth, point observations."""

import pytest

pytestmark = pytest.mark.usefixtures("cpcb_ingested", "rainfall_seeded")
from tests.test_pipeline import cpcb_ingested, rainfall_seeded  # noqa: E402,F401  (fixtures)

G = "/api/v1/geo"


def test_states_and_districts_geojson(client):
    r = client.get(f"{G}/states")
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/geo+json")
    fc = r.json()
    assert fc["total"] == 2 and {f["id"] for f in fc["features"]} == {"in-ka", "in-kl"}
    ka = next(f for f in fc["features"] if f["id"] == "in-ka")
    assert ka["bbox"] == [74, 12, 78, 16] and ka["geometry"]["type"] == "MultiPolygon"

    d = client.get(f"{G}/districts", params={"state": "in-ka"}).json()
    assert {f["id"] for f in d["features"]} == {"in-ka-northtest", "in-ka-southtest"}
    assert d["features"][0]["properties"]["state_name"] == "Karnataka"


def test_bbox_filter_uses_intersection(client):
    # Box entirely inside the eastern Karnataka district only.
    fc = client.get(f"{G}/districts", params={"bbox": "76.5,13,77.5,14", "geometry": "none"}).json()
    assert [f["id"] for f in fc["features"]] == ["in-ka-southtest"] and fc["features"][0]["geometry"] is None
    # Box in the sea west of the squares: nothing.
    assert client.get(f"{G}/districts", params={"bbox": "60,10,61,11"}).json()["total"] == 0


@pytest.mark.parametrize("bbox", ["1,2,3", "10,10,5,20", "a,b,c,d", "0,0,200,10"])
def test_bbox_validation(client, bbox):
    r = client.get(f"{G}/states", params={"bbox": bbox})
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_request"


def test_pagination_and_point_geometry(client):
    p1 = client.get(f"{G}/districts", params={"page_size": 2, "page": 1, "geometry": "point"}).json()
    p2 = client.get(f"{G}/districts", params={"page_size": 2, "page": 2, "geometry": "point"}).json()
    assert p1["total"] == 3 and p1["returned"] == 2 and p2["returned"] == 1
    assert {f["id"] for f in p1["features"]} | {f["id"] for f in p2["features"]} == {"in-ka-northtest", "in-ka-southtest", "in-kl-coasttest"}
    assert p1["features"][0]["geometry"]["type"] == "Point"


def test_boundary_full_resolution_with_provenance(client):
    b = client.get(f"{G}/boundaries/in-ka-northtest").json()
    assert b["bbox"] == [74, 12, 76, 16] and b["geometry"]["type"] == "MultiPolygon"
    props = b["properties"]
    assert props["level"] == "district" and props["state_id"] == "in-ka" and "provenance" in props
    x, y = props["label_point"]
    assert 74 <= x <= 76 and 12 <= y <= 16
    assert client.get(f"{G}/boundaries/nowhere").status_code == 404
    assert client.get(f"{G}/boundaries/in").status_code == 404  # the country row has no polygon


def test_vector_tiles(client):
    # z4 tile 11/7 covers roughly 67.5-90E, 0-21N: both test states.
    r = client.get(f"{G}/tiles/state/4/11/7.pbf")
    assert r.status_code == 200 and r.headers["content-type"] == "application/vnd.mapbox-vector-tile" and len(r.content) > 50
    assert b"regions" in r.content and b"in-ka" in r.content
    assert client.get(f"{G}/tiles/district/4/0/0.pbf").status_code == 204  # empty tile
    assert client.get(f"{G}/tiles/district/2/9/0.pbf").status_code == 404  # out of range
    assert client.get(f"{G}/tiles/country/4/11/7.pbf").status_code == 422


def test_indicators_groups_hide_unavailable(client):
    groups = {g["id"]: g for g in client.get(f"{G}/indicators").json()["groups"]}
    assert groups["air_quality"]["available"] and groups["rainfall"]["available"]
    assert not groups["infrastructure"]["available"] and groups["infrastructure"]["reason"]
    aqi = next(i for i in groups["air_quality"]["indicators"] if i["id"] == "aqi")
    assert aqi["has_points"] and aqi["value_type"] == "station_mean" and aqi["periods"] >= 1
    jjas = next(i for i in groups["rainfall"]["indicators"] if i["id"] == "rainfall_jjas")
    assert jjas["value_type"] == "gridded_area_mean" and jjas["levels"] == ["state", "district"] and jjas["periods"] == 8
    assert jjas["first_period"].startswith("2015-06-01")


def test_choropleth_date_snaps_to_stored_period(client):
    c = client.get(f"{G}/choropleth", params={"indicator": "rainfall_jjas", "level": "state", "date": "2019-03-15T00:00:00Z"}).json()
    # 2019 monsoon has not started on 15 March, so the latest stored period at or before is 2018.
    assert c["period"].startswith("2018-06-01") and c["requested_date"].startswith("2019-03-15")
    assert set(c["values"]) == {"in-ka", "in-kl"} and c["classification"] == "quantile" and c["value_type"] == "gridded_area_mean"
    assert c["stats"]["count"] == 2 and c["stats"]["min"] <= c["stats"]["max"]
    assert all(b["min"] <= b["max"] for b in c["legend"])
    # Before the first stored period there is nothing to show, and nothing is invented.
    early = client.get(f"{G}/choropleth", params={"indicator": "rainfall_jjas", "level": "state", "date": "2001-01-01T00:00:00Z"}).json()
    assert early["period"] is None and early["values"] == {} and early["legend"] == []


def test_choropleth_range_and_filters(client):
    c = client.get(f"{G}/choropleth", params={"indicator": "rainfall_jjas", "level": "state", "start": "2017-01-01T00:00:00Z", "end": "2019-12-31T00:00:00Z"}).json()
    assert [p[:4] for p in c["periods"]] == ["2017", "2018", "2019"]
    d = client.get(f"{G}/choropleth", params={"indicator": "rainfall_jjas", "level": "district", "state": "in-ka"}).json()
    assert set(d["values"]) == {"in-ka-northtest"} and d["coverage"] == {"with_data": 1, "total": 2}
    v = client.get(f"{G}/choropleth", params={"indicator": "rainfall_jjas", "level": "state", "bbox": "74.5,8.5,75,9"}).json()
    assert set(v["values"]) == {"in-kl"}
    bad = client.get(f"{G}/choropleth", params={"indicator": "rainfall_jjas", "start": "2020-01-01T00:00:00Z", "end": "2019-01-01T00:00:00Z"})
    assert bad.status_code == 422


def test_choropleth_station_mean_is_labelled(client):
    c = client.get(f"{G}/choropleth", params={"indicator": "aqi", "level": "state"}).json()
    assert c["value_type"] == "station_mean" and c["classification"] == "cpcb_categories"
    assert c["values"]["in-ka"] == 200 and c["counts"]["in-ka"] == 2  # mean of two stations, with the station count
    assert "in-kl" not in c["values"]  # the Kerala station reported no AQI: left blank, not interpolated
    assert "not every location" in c["measurement"]


def test_observations(client):
    o = client.get(f"{G}/observations", params={"indicator": "aqi"}).json()
    assert o["value_type"] == "station_measurement" and o["snapshot"] and o["total"] == 3
    names = {f["properties"]["name"] for f in o["features"]}
    assert "North Park, Testpur" in names
    box = client.get(f"{G}/observations", params={"bbox": "74.5,12.5,75.5,13.5"}).json()
    assert [f["properties"]["name"] for f in box["features"]] == ["North Park, Testpur"]
    st = client.get(f"{G}/observations", params={"state": "in-ka", "page_size": 1}).json()
    assert st["total"] == 2 and st["returned"] == 1
    past = client.get(f"{G}/observations", params={"date": "2000-01-01T00:00:00Z"}).json()
    assert past["snapshot"] is None and past["features"] == []
    assert client.get(f"{G}/observations", params={"indicator": "rainfall_jjas"}).status_code == 422
