"""Normalise CPCB CAAQMS data into station metadata and index records.

Two distributions of the same CPCB data are supported:

* the CAAQMS XML feed (airquality.cpcb.gov.in), which carries per-pollutant
  sub-indices ("Avg", with "Min"/"Max" over the averaging window) and the station AQI;
* the data.gov.in resource "Real time Air Quality Index from various locations",
  which carries the same per-pollutant min/max/avg sub-indices but no AQI.

In CPCB's feed the station AQI is always the highest per-pollutant "Avg" sub-index,
and a station has an AQI only when at least three pollutants (one of them PM2.5 or
PM10) report. Checked against a live feed (576 stations, no exceptions), this is
the National AQI definition, so `derive_aqi` applies it to data.gov.in rows.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from defusedxml import ElementTree

IST = timezone(timedelta(hours=5, minutes=30))

# CPCB pollutant ids -> INDIQ indicator ids (all on the CPCB NAQI 0-500 scale)
POLLUTANT_INDICATORS = {
    "PM2.5": "pm25_subindex", "PM10": "pm10_subindex", "NO2": "no2_subindex", "SO2": "so2_subindex",
    "CO": "co_subindex", "OZONE": "o3_subindex", "NH3": "nh3_subindex",
}

# CPCB National Air Quality Index categories (CPCB, 2014).
AQI_CATEGORIES = [
    (0, 50, "Good"), (51, 100, "Satisfactory"), (101, 200, "Moderate"),
    (201, 300, "Poor"), (301, 400, "Very Poor"), (401, 500, "Severe"),
]


def aqi_category(value: float | None) -> str | None:
    if value is None:
        return None
    v = round(value)
    for lo, hi, name in AQI_CATEGORIES:
        if lo <= v <= hi:
            return name
    return None


def _num(raw: str | None) -> float | None:
    if raw is None:
        return None
    raw = raw.strip()
    if raw in {"", "NA", "-", "None"}:
        return None
    try:
        return float(raw)
    except ValueError:
        return None


@dataclass
class StationObs:
    external_id: str
    state_name: str
    city_name: str
    lat: float | None
    lon: float | None
    observed_at: datetime | None
    aqi: float | None
    predominant: str | None
    subindices: dict[str, float | None] = field(default_factory=dict)
    published: dict[str, dict] = field(default_factory=dict)


def parse_feed(xml_bytes: bytes) -> list[StationObs]:
    root = ElementTree.fromstring(xml_bytes)
    out: list[StationObs] = []
    for state in root.iter("State"):
        for city in state.findall("City"):
            for st in city.findall("Station"):
                observed = _ist(st.get("lastupdate"))
                obs = StationObs(
                    external_id=st.get("id", "").strip(),
                    state_name=state.get("id", "").strip(),
                    city_name=city.get("id", "").strip(),
                    lat=_num(st.get("latitude")),
                    lon=_num(st.get("longitude")),
                    observed_at=observed,
                    aqi=None,
                    predominant=None,
                )
                for p in st.findall("Pollutant_Index"):
                    pid = p.get("id", "")
                    if pid in POLLUTANT_INDICATORS:
                        # "Avg" is the sub-index CPCB builds the AQI from (AQI == max Avg).
                        obs.subindices[pid] = _num(p.get("Avg"))
                        obs.published[pid] = {k.lower(): _num(p.get(k)) for k in ("Min", "Max", "Avg")} | {"hourly": _num(p.get("Hourly_sub_index"))}
                aq = st.find("Air_Quality_Index")
                if aq is not None:
                    obs.aqi = _num(aq.get("Value"))
                    obs.predominant = (aq.get("Predominant_Parameter") or "").strip() or None
                out.append(obs)
    return out


def _ist(ts: str | None) -> datetime | None:
    try:
        return datetime.strptime(ts.strip(), "%d-%m-%Y %H:%M:%S").replace(tzinfo=IST) if ts else None
    except ValueError:
        return None


PM = {"PM2.5", "PM10"}


def derive_aqi(subindices: dict[str, float | None]) -> tuple[float | None, str | None]:
    """CPCB National AQI from sub-indices: the maximum, if >= 3 pollutants report and one is PM."""
    have = {k: v for k, v in subindices.items() if v is not None}
    if len(have) < 3 or not (have.keys() & PM):
        return None, None
    pid = max(have, key=lambda k: have[k])
    return have[pid], pid


def parse_datagov(records: list[dict]) -> list[StationObs]:
    """Group data.gov.in rows (one per station and pollutant) into station observations."""
    by: dict[str, StationObs] = {}
    for r in records:
        name = (r.get("station") or "").strip()
        pid = (r.get("pollutant_id") or "").strip()
        if not name:
            continue
        o = by.get(name)
        if o is None:
            o = by[name] = StationObs(
                external_id=name, state_name=(r.get("state") or "").strip(), city_name=(r.get("city") or "").strip(),
                lat=_num(r.get("latitude")), lon=_num(r.get("longitude")), observed_at=_ist(r.get("last_update")), aqi=None, predominant=None,
            )
        if pid in POLLUTANT_INDICATORS:
            o.subindices[pid] = _num(r.get("avg_value"))
            o.published[pid] = {"min": _num(r.get("min_value")), "max": _num(r.get("max_value")), "avg": _num(r.get("avg_value"))}
    for o in by.values():
        o.aqi, o.predominant = derive_aqi(o.subindices)
    return list(by.values())
