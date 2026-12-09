"""CPCB air quality through data.gov.in: parsing, CPCB's AQI rule, paging, key hygiene."""

import hashlib
import json
from types import SimpleNamespace

import pytest

import ingestion.sources.cpcb as cpcb
from ingestion.http import Fetched, FetchError
from ingestion.normalizers.air_quality import derive_aqi, parse_datagov, parse_feed

KEY = "test-key-not-real"


def rec(station, pid, avg, state="Delhi", city="Delhi", t="09-12-2026 17:00:00"):
    return {"country": "India", "state": state, "city": city, "station": station, "last_update": t,
            "latitude": "28.6", "longitude": "77.2", "pollutant_id": pid, "min_value": "1", "max_value": "400", "avg_value": avg}


def test_derive_aqi_follows_cpcb_rule():
    assert derive_aqi({"PM2.5": 180, "NO2": 40, "SO2": 10}) == (180, "PM2.5")
    assert derive_aqi({"PM10": 90, "OZONE": 120, "CO": 30}) == (120, "OZONE")
    assert derive_aqi({"PM2.5": 180, "NO2": 40}) == (None, None)            # fewer than three pollutants
    assert derive_aqi({"NO2": 40, "SO2": 10, "CO": 30}) == (None, None)     # no particulate matter
    assert derive_aqi({"PM2.5": None, "PM10": 70, "NO2": 4, "SO2": 3}) == (70, "PM10")


def test_parse_datagov_groups_rows_and_trims_names():
    rows = [rec(" Anand Vihar, Delhi - DPCC ", "PM2.5", "310"), rec("Anand Vihar, Delhi - DPCC", "NO2", "80"),
            rec("Anand Vihar, Delhi - DPCC", "CO", "NA"), rec("Anand Vihar, Delhi - DPCC", "SO2", "12"),
            rec("Sparse, Delhi - DPCC", "PM10", "90")]
    obs = {o.external_id: o for o in parse_datagov(rows)}
    a = obs["Anand Vihar, Delhi - DPCC"]
    assert a.aqi == 310 and a.predominant == "PM2.5" and a.subindices["CO"] is None
    assert a.observed_at.isoformat() == "2026-12-09T17:00:00+05:30" and a.published["NO2"]["max"] == 400
    assert obs["Sparse, Delhi - DPCC"].aqi is None


def test_feed_subindex_is_the_avg_cpcb_builds_aqi_from():
    xml = (b"<AqIndex><Country id='India'><State id='Delhi'><City id='Delhi'>"
           b"<Station id='X - DPCC' lastupdate='09-12-2026 18:00:00' latitude='28.6' longitude='77.2'>"
           b"<Pollutant_Index id='PM10' Min='80' Max='225' Avg='143' Hourly_sub_index='113'/>"
           b"<Air_Quality_Index Value='143' Predominant_Parameter='PM10'/></Station></City></State></Country></AqIndex>")
    o = parse_feed(xml)[0]
    assert o.subindices["PM10"] == 143 == o.aqi and o.published["PM10"]["hourly"] == 113


def _ctx(key):
    logs = []
    return SimpleNamespace(settings=SimpleNamespace(data_gov_in_api_key=key), log=lambda *a, **k: logs.append((a, k)), logs=logs)


def test_fetch_pages_through_datagov_and_never_stores_the_key(monkeypatch):
    rows = [rec(f"S{i}", "PM2.5", str(i)) for i in range(5)]
    calls = []

    def fake(url, params=None, **kw):
        calls.append(params)
        page = rows[params["offset"]: params["offset"] + 2]
        body = json.dumps({"total": len(rows), "records": page}).encode()
        return Fetched(f"{url}?api-key={params['api-key']}", body, 200, "application/json", hashlib.sha256(body).hexdigest())

    monkeypatch.setattr(cpcb, "fetch_bytes", fake)
    monkeypatch.setattr(cpcb, "DATAGOV_PAGE", 2)
    art = cpcb.CpcbRealtimeAdapter().fetch(_ctx(KEY))[0]
    assert [c["offset"] for c in calls] == [0, 2, 4]
    assert art.name == "datagov_aqi.json" and len(json.loads(art.content)) == 5
    assert KEY not in art.url and KEY.encode() not in art.content
    # Same data -> same bytes -> same hash (no new version for an unchanged hour)
    assert cpcb.CpcbRealtimeAdapter().fetch(_ctx(KEY))[0].sha256 == art.sha256


def test_fetch_falls_back_to_feed_without_key_or_on_datagov_failure(monkeypatch):
    seen = []

    def fake(url, params=None, **kw):
        seen.append(url)
        if "data.gov.in" in url:
            raise FetchError("HTTP 503 from api.data.gov.in")
        return Fetched(url, b"<AqIndex/>", 200, "text/xml", "x")

    monkeypatch.setattr(cpcb, "fetch_bytes", fake)
    assert cpcb.CpcbRealtimeAdapter().fetch(_ctx(None))[0].name == "caaqms.xml"
    assert seen == [cpcb.FEED_URL]
    seen.clear()
    ctx = _ctx(KEY)
    assert cpcb.CpcbRealtimeAdapter().fetch(ctx)[0].name == "caaqms.xml"
    assert seen == [cpcb.DATAGOV_URL, cpcb.FEED_URL] and ctx.logs


@pytest.mark.parametrize("body", [b"not json", json.dumps({"total": 0, "records": []}).encode()])
def test_bad_datagov_responses_raise(monkeypatch, body):
    monkeypatch.setattr(cpcb, "fetch_bytes", lambda url, params=None, **kw: Fetched(url, body, 200, "application/json", "x"))
    with pytest.raises(FetchError):
        cpcb.CpcbRealtimeAdapter._fetch_datagov(_ctx(KEY))
