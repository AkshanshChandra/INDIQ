"""Normalise the CPCB CAAQMS XML feed into station metadata and index records."""

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from defusedxml import ElementTree

IST = timezone(timedelta(hours=5, minutes=30))

# CPCB pollutant ids -> CivicPulse indicator ids (all on the CPCB NAQI 0-500 scale)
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
                ts = st.get("lastupdate")
                try:
                    observed = datetime.strptime(ts, "%d-%m-%Y %H:%M:%S").replace(tzinfo=IST) if ts else None
                except ValueError:
                    observed = None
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
                        obs.subindices[pid] = _num(p.get("Hourly_sub_index"))
                        obs.published[pid] = {k.lower(): _num(p.get(k)) for k in ("Min", "Max", "Avg")}
                aq = st.find("Air_Quality_Index")
                if aq is not None:
                    obs.aqi = _num(aq.get("Value"))
                    obs.predominant = (aq.get("Predominant_Parameter") or "").strip() or None
                out.append(obs)
    return out
