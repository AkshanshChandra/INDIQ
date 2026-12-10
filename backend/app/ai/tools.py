"""Controlled data tools for INDIQ Intelligence and Report Studio.

The model never sees SQL or tables. It may only call the functions below, each of which:

* validates its arguments (JSON schema shared with the model, then re-checked here: ids exist, levels are supported,
  dates parse and are ordered, lists are bounded);
* reads through existing INDIQ services or fixed parameterised queries, inside a read-only transaction;
* caps result sizes;
* returns structured data with the dataset, publisher, period, coverage, value kind and stored version, so every
  number the model sees has a source;
* builds charts, tables and maps (``artifacts``) from the returned rows only.

Only data that INDIQ actually stores is offered: indicators are listed from the database with the geographic levels
that have values, and anything else is reported as unavailable.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import numpy as np
from scipy import stats as sstats
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.models import Dataset, DatasetVersion, Indicator, Region
from app.services import economy as econ
from app.services import series as ser
from app.services.economy_catalogue import VALUE_KIND_LABEL
from app.services.search import search as search_service

log = get_logger("ai.tools")

LEVELS = ("country", "state", "district", "city")
MAX_SERIES_POINTS = 400
TOPICS = {
    "economy": ["econ-performance"], "employment": ["econ-employment"], "industry": ["econ-industry"], "agriculture": ["econ-agriculture"],
    "infrastructure": ["econ-infrastructure"], "living_standards": ["econ-living"],
    "air_quality": ["@cpcb-aqi-realtime"], "rainfall": ["@imd-rainfall-gridded"], "demographics": ["@census-2011-population"],
}
LEVEL_WORD = {"country": "India", "state": "states and union territories", "district": "districts", "city": "monitoring-network cities"}


class ToolError(Exception):
    """Invalid arguments or an impossible request. Sent back to the model as an error it can act on."""


@dataclass
class ToolContext:
    db: Session
    sources: dict[str, dict] = field(default_factory=dict)
    artifacts: list[dict] = field(default_factory=list)
    numbers: set[float] = field(default_factory=set)  # every value returned to the model, for the figure check
    entities: dict[str, dict] = field(default_factory=dict)  # regions and indicators touched (conversation memory)

    # ------------------------------------------------------------ bookkeeping
    def cite(self, ind: Indicator, *, regions: list[str] = (), periods: list[str] = (), coverage: str | None = None) -> str:
        ds: Dataset = ind.dataset
        src = self.sources.get(ds.id)
        if src is None:
            ver = self.db.query(DatasetVersion).filter(DatasetVersion.dataset_id == ds.id).order_by(DatasetVersion.version_number.desc()).first()
            src = self.sources[ds.id] = {
                "dataset_id": ds.id, "dataset_title": ds.title, "publisher": ds.provider, "source_url": ds.source_url,
                "license_name": ds.license_name, "indicator_ids": [], "region_ids": [], "periods": [], "value_kinds": [], "coverage": None,
                "last_updated": ds.last_ingested_at.isoformat() if ds.last_ingested_at else None,
                "version_number": ver.version_number if ver else None, "update_frequency": ds.update_frequency,
            }
        kind = value_kind(ind)
        for key, vals in (("indicator_ids", [ind.id]), ("region_ids", list(regions)), ("periods", list(periods)), ("value_kinds", [kind])):
            for v in vals:
                if v and v not in src[key] and len(src[key]) < 40:
                    src[key].append(v)
        if coverage:
            src["coverage"] = coverage
        self.entities.setdefault("indicators", {})[ind.id] = ind.short_name
        return ds.id

    def remember_regions(self, regions: list[Region]) -> None:
        for r in regions:
            self.entities.setdefault("regions", {})[r.id] = r.name

    def track(self, payload: Any) -> None:
        """Record every number sent to the model (raw and common roundings) for the figure check."""
        if isinstance(payload, bool) or payload is None:
            return
        if isinstance(payload, int | float):
            if math.isfinite(payload):
                self.numbers.add(float(payload))
            return
        if isinstance(payload, dict):
            for k, v in payload.items():
                if k not in ("t", "id", "region_id"):
                    self.track(v)
        elif isinstance(payload, list | tuple):
            for v in payload:
                self.track(v)
        elif isinstance(payload, str):
            for m in re.findall(r"-?\d[\d,]*\.?\d*", payload):
                try:
                    self.numbers.add(float(m.replace(",", "")))
                except ValueError:
                    pass


def value_kind(ind: Indicator) -> str:
    if ind.dataset_id.startswith("census"):
        return VALUE_KIND_LABEL["census_count"]
    if ind.dataset_id == "cpcb-aqi-realtime":
        return "Observed (station measurements)"
    if ind.dataset_id.startswith("imd-"):
        return "Observed (IMD gridded analysis of rain-gauge data)"
    return VALUE_KIND_LABEL.get(ind.value_kind, ind.value_kind)


def r6(v: float | None) -> float | None:
    if v is None or not math.isfinite(v):
        return None
    a = abs(v)
    return round(v, 0 if a >= 10000 else 1 if a >= 100 else 2 if a >= 1 else 4)


# ------------------------------------------------------------------ argument helpers
def _str(args: dict, key: str, *, required: bool = True, max_len: int = 120) -> str | None:
    v = args.get(key)
    if v is None or v == "":
        if required:
            raise ToolError(f"'{key}' is required.")
        return None
    if not isinstance(v, str) or len(v) > max_len:
        raise ToolError(f"'{key}' must be a string of at most {max_len} characters.")
    return v.strip()


def _region(db: Session, rid: str | None) -> Region:
    if not rid or not re.fullmatch(r"[a-z0-9-]{2,80}", rid.lower()):
        raise ToolError(f"Invalid region id '{rid}'. Use search_regions to find ids (e.g. 'in-mh' for Maharashtra).")
    r = db.get(Region, rid.lower())
    if r is None or r.level not in LEVELS:
        raise ToolError(f"Unknown region id '{rid}'. Use search_regions to find the right id.")
    return r


def _indicator(db: Session, iid: str | None) -> Indicator:
    if not iid or not re.fullmatch(r"[a-z0-9_]{2,64}", iid):
        raise ToolError(f"Invalid indicator id '{iid}'. Use list_indicators to find ids.")
    ind = db.get(Indicator, iid)
    if ind is None:
        raise ToolError(f"Unknown indicator '{iid}'. Use list_indicators to see what INDIQ stores.")
    return ind


def _date(v: Any, key: str) -> datetime | None:
    if v in (None, ""):
        return None
    if not isinstance(v, str) or not re.fullmatch(r"\d{4}(-\d{2}(-\d{2})?)?", v.strip()):
        raise ToolError(f"'{key}' must look like 2019, 2019-04 or 2019-04-01.")
    parts = [int(p) for p in v.strip().split("-")]
    try:
        d = datetime(parts[0], parts[1] if len(parts) > 1 else 1, parts[2] if len(parts) > 2 else 1, tzinfo=UTC)
    except ValueError as exc:
        raise ToolError(f"'{key}' is not a valid date.") from exc
    if not 1900 <= d.year <= datetime.now(UTC).year + 1:
        raise ToolError(f"'{key}' is outside the supported range (1900 to next year).")
    return d


def _window(args: dict) -> tuple[datetime | None, datetime | None]:
    start, end = _date(args.get("start"), "start"), _date(args.get("end"), "end")
    if end is not None and isinstance(args.get("end"), str) and len(args["end"].strip()) == 4:
        end = end.replace(month=12, day=31)
    if start and end and start > end:
        raise ToolError("'start' must be before 'end'.")
    return start, end


def _int(args: dict, key: str, default: int, lo: int, hi: int) -> int:
    v = args.get(key, default)
    try:
        v = int(v)
    except (TypeError, ValueError) as exc:
        raise ToolError(f"'{key}' must be a whole number.") from exc
    return max(lo, min(hi, v))


def _levels_with_data(db: Session, ind: Indicator) -> list[str]:
    if ser.is_station_indicator(ind):
        return ["country", "state", "district", "city"]  # station means can be formed for any area with stations
    rows = db.execute(text(
        "SELECT DISTINCT r.level FROM dataset_records d JOIN regions r ON r.id = d.region_id WHERE d.indicator_id = :i AND d.value IS NOT NULL"),
        {"i": ind.id}).scalars().all()
    return [lv for lv in ("country", "state", "district") if lv in rows]


def _plabel(ind: Indicator, t: datetime) -> str:
    if ind.granularity == "hour":
        return t.astimezone(ser_ist()).strftime("%d %b %Y, %H:00 IST")
    if ind.granularity == "season":
        return f"Jun–Sep {t.year}"
    return econ.period_label(t, ind.granularity)


def ser_ist():  # noqa: ANN201
    from datetime import timezone

    return timezone(timedelta(hours=5, minutes=30))


def _ind_brief(ind: Indicator) -> dict:
    return {"id": ind.id, "name": ind.name, "unit": ind.unit, "value_kind": value_kind(ind), "higher_is": ind.higher_is,
            "price_basis": ind.price_basis, "base_year": ind.base_year}


# ------------------------------------------------------------------ tools
def search_regions(ctx: ToolContext, args: dict) -> dict:
    q = _str(args, "query", max_len=80)
    level = args.get("level")
    if level and level not in LEVELS:
        raise ToolError(f"'level' must be one of {', '.join(LEVELS)}.")
    hits = search_service(ctx.db, q, limit=10)["regions"]
    out = []
    for h in hits:
        r = ctx.db.get(Region, h["id"])
        if r is None or r.level not in LEVELS or (level and r.level != level):
            continue
        state = ctx.db.get(Region, r.state_id) if r.state_id and r.state_id != r.id else None
        out.append({"id": r.id, "name": r.name, "level": r.level, "state": state.name if state else None})
    ctx.remember_regions([ctx.db.get(Region, o["id"]) for o in out[:3]])
    return {"query": q, "regions": out[:8], "note": None if out else "No matching region. Check spelling or try the state name."}


def list_indicators(ctx: ToolContext, args: dict) -> dict:
    topic = args.get("topic")
    level = args.get("level")
    query = (_str(args, "query", required=False, max_len=60) or "").lower()
    if topic and topic not in TOPICS:
        raise ToolError(f"'topic' must be one of {', '.join(TOPICS)}.")
    if level and level not in ("country", "state", "district"):
        raise ToolError("'level' must be country, state or district.")
    inds = ctx.db.query(Indicator).all()
    out = []
    for ind in inds:
        cat = econ.category_of(ind)
        if topic:
            keys = TOPICS[topic]
            if not any((k.startswith("@") and ind.dataset_id == k[1:]) or k == cat for k in keys):
                continue
        if query and query not in (ind.name + " " + ind.short_name + " " + ind.description).lower():
            continue
        levels = _levels_with_data(ctx.db, ind)
        if not levels or (level and level not in levels):
            continue
        cov = ctx.db.execute(text("SELECT min(period_start), max(period_start) FROM dataset_records WHERE indicator_id=:i AND value IS NOT NULL"), {"i": ind.id}).first()
        out.append({**_ind_brief(ind), "levels": levels, "dataset": ind.dataset.title, "publisher": ind.dataset.provider,
                    "first_period": _plabel(ind, cov[0]) if cov and cov[0] else None, "latest_period": _plabel(ind, cov[1]) if cov and cov[1] else None})
    out.sort(key=lambda x: (x["dataset"], x["id"]))
    return {"indicators": out[:60], "count": len(out),
            "not_stored": ["District domestic product (no machine-readable national series)", "Crop production volumes and yields",
                           "Air quality before INDIQ began polling CPCB (history starts at the first poll)"]}


def get_dataset_metadata(ctx: ToolContext, args: dict) -> dict:
    did = _str(args, "dataset_id", max_len=80)
    ds = ctx.db.get(Dataset, did)
    if ds is None:
        ids = [d for (d,) in ctx.db.execute(text("SELECT id FROM datasets ORDER BY id"))]
        raise ToolError(f"Unknown dataset '{did}'. Known datasets: {', '.join(ids)}.")
    ver = ctx.db.query(DatasetVersion).filter(DatasetVersion.dataset_id == ds.id).order_by(DatasetVersion.version_number.desc()).first()
    inds = ctx.db.query(Indicator).filter(Indicator.dataset_id == ds.id).order_by(Indicator.sort_order).all()
    if inds:
        ctx.cite(inds[0])
    return {"id": ds.id, "title": ds.title, "publisher": ds.provider, "source_url": ds.source_url, "license": ds.license_name,
            "attribution": ds.attribution, "update_frequency": ds.update_frequency, "geographic_levels": ds.geographic_levels,
            "temporal_coverage": [str(ds.temporal_start) if ds.temporal_start else None, str(ds.temporal_end) if ds.temporal_end else None],
            "last_ingested": ds.last_ingested_at.isoformat() if ds.last_ingested_at else None, "records": ds.record_count,
            "methodology": (ds.methodology or "")[:1200], "caveats": ds.caveats[:8],
            "latest_version": None if ver is None else {"number": ver.version_number, "created_at": ver.created_at.isoformat(), "checksum": ver.source_checksum},
            "indicators": [{"id": i.id, "name": i.name, "unit": i.unit} for i in inds[:40]]}


def get_region_profile(ctx: ToolContext, args: dict) -> dict:
    region = _region(ctx.db, _str(args, "region_id", max_len=80))
    if region.level == "city":
        raise ToolError("Cities are monitoring-network areas without economic data; use get_time_series with an air-quality indicator, or the containing district.")
    prof = econ.region_profile(ctx.db, region)
    ctx.remember_regions([region])
    cards, unavailable, rows = [], [], []
    for cat in prof["categories"]:
        for c in cat["cards"]:
            ind = ctx.db.get(Indicator, c["indicator"]["id"])
            if c["status"] != "available":
                unavailable.append({"indicator": c["indicator"]["id"], "reason": c.get("reason")})
                continue
            item = {"indicator": c["indicator"]["id"], "name": c["indicator"]["short_name"], "unit": c["indicator"]["unit"], "value": r6(c["value"]),
                    "period": c["period_label"], "value_kind": value_kind(ind), "revision": c.get("revision"),
                    "rank": c.get("rank"), "state_rank": c.get("state_rank"),
                    "national_same_period": (c.get("national") or {}).get("value"), "previous": c.get("previous")}
            cards.append(item)
            ctx.cite(ind, regions=[region.id], periods=[c["period_label"]])
            rows.append([c["indicator"]["short_name"], r6(c["value"]), c["indicator"]["unit"], c["period_label"],
                         f"{c['rank']['rank']} of {c['rank']['of']}" if c.get("rank") else "", value_kind(ind)])
    if rows:
        ctx.artifacts.append({"type": "table", "title": f"{region.name}: latest values", "columns": ["Indicator", "Value", "Unit", "Period", "Rank", "Nature"],
                              "rows": rows[:30], "source_ids": list(ctx.sources)})
    out = {"region": prof["region"], "indicators": cards[:40], "unavailable": unavailable[:20],
           "district_note": prof.get("district_note"), "districts_in_state": len(prof.get("children") or [])}
    ctx.track(out["indicators"])
    return out


def _points(ctx: ToolContext, region: Region, ind: Indicator, start: datetime | None, end: datetime | None) -> tuple[list[dict], str | None, bool]:
    rid, note, pts = ser.series(ctx.db, region, ind, start, end, limit=5000)
    if rid is None:
        raise ToolError(note or f"{ind.short_name} is not available for {region.name}.")
    vals = [p for p in pts if p["value"] is not None]
    aggregated = False
    if ind.granularity == "hour" and len(vals) > 168:  # more than a week of hours -> daily means
        by_day: dict[str, list[float]] = {}
        for p in vals:
            by_day.setdefault(p["t"].astimezone(ser_ist()).strftime("%Y-%m-%d"), []).append(float(p["value"]))
        vals = [{"t": datetime.fromisoformat(d).replace(tzinfo=ser_ist()), "value": round(sum(v) / len(v), 1), "n": len(v)} for d, v in sorted(by_day.items())]
        aggregated = True
    return vals[-MAX_SERIES_POINTS:], note, aggregated


def trend_stats(ind: Indicator, pts: list[dict]) -> dict:
    """Change, growth and trend computed by INDIQ from the stored series (labelled as calculated)."""
    vals = [float(p["value"]) for p in pts]
    if not vals:
        return {}
    first, last = pts[0], pts[-1]
    out: dict[str, Any] = {"first": {"period": first["label"], "value": r6(vals[0])}, "latest": {"period": last["label"], "value": r6(vals[-1])},
                           "min": r6(min(vals)), "max": r6(max(vals)), "mean": r6(float(np.mean(vals))), "observations": len(vals)}
    if len(vals) >= 2:
        out["change"] = r6(vals[-1] - vals[0])
        if vals[0]:
            out["change_pct"] = r6(100 * (vals[-1] - vals[0]) / abs(vals[0]))
        annual = ind.granularity in ("fiscal_year", "year", "agri_year", "season")
        years = (last["t"].year - first["t"].year) if annual else (last["t"] - first["t"]).days / 365.25
        if annual and years >= 1 and vals[0] > 0 and vals[-1] > 0 and ind.unit != "%":
            out["cagr_pct"] = r6(100 * ((vals[-1] / vals[0]) ** (1 / years) - 1))
        if len(vals) >= 3:
            x = np.array([(p["t"] - first["t"]).days / 365.25 for p in pts])
            fit = sstats.linregress(x, np.array(vals))
            out["trend_per_year"] = r6(float(fit.slope))
            out["trend_r2"] = r6(float(fit.rvalue ** 2))
        out["method"] = ("Change = latest minus first value; CAGR = (latest/first)^(1/years) - 1; trend = least-squares slope per year. Calculated by INDIQ "
                         "from the stored observations.")
    return out


def get_time_series(ctx: ToolContext, args: dict) -> dict:
    region = _region(ctx.db, _str(args, "region_id", max_len=80))
    ind = _indicator(ctx.db, _str(args, "indicator_id", max_len=64))
    start, end = _window(args)
    if not ser.is_station_indicator(ind) and region.level not in _levels_with_data(ctx.db, ind):
        lv = _levels_with_data(ctx.db, ind)
        raise ToolError(f"{ind.name} is not published for {LEVEL_WORD.get(region.level, region.level)}; it exists for {', '.join(LEVEL_WORD[x] for x in lv) or 'no level'}.")
    pts, note, aggregated = _points(ctx, region, ind, start, end)
    for p in pts:
        p["label"] = _plabel(ind, p["t"]) if not aggregated else p["t"].strftime("%d %b %Y")
    ctx.remember_regions([region])
    if not pts:
        avail = ctx.db.execute(text("SELECT min(period_start), max(period_start) FROM dataset_records WHERE indicator_id=:i AND value IS NOT NULL"), {"i": ind.id}).first()
        return {"region": region.name, "indicator": _ind_brief(ind), "points": [], "status": "no_data",
                "note": (note or "") + (f" Stored data for this indicator spans {_plabel(ind, avail[0])} to {_plabel(ind, avail[1])}." if avail and avail[0] else
                                        " INDIQ stores no observations for this indicator.")}
    stats = trend_stats(ind, pts)
    periods = [pts[0]["label"], pts[-1]["label"]]
    ctx.cite(ind, regions=[region.id], periods=periods)
    ctx.artifacts.append({"type": "line", "title": f"{ind.name}, {region.name}", "unit": ind.unit, "granularity": ind.granularity,
                          "series": [{"key": region.id, "label": region.name, "points": [{"t": p["t"].isoformat(), "label": p["label"], "value": r6(p["value"])} for p in pts]}],
                          "caption": f"{value_kind(ind)} · {ind.dataset.provider}" + (" · daily means of hourly station readings (calculated)" if aggregated else ""),
                          "source_ids": [ind.dataset_id]})
    out = {"region": {"id": region.id, "name": region.name, "level": region.level}, "indicator": _ind_brief(ind),
           "points": [{"period": p["label"], "value": r6(p["value"]), **({"stations": p["n"]} if "n" in p else {})} for p in pts[-60:]],
           "points_returned": len(pts), "aggregation": "daily mean of hourly station readings (calculated by INDIQ)" if aggregated else None,
           "stats": stats, "note": note,
           "station_note": "Values are means of the CPCB stations located in this area, not a measurement for every place in it." if ser.is_station_indicator(ind) else None}
    ctx.track(out["points"])
    ctx.track(stats)
    return out


def _station_window_means(ctx: ToolContext, ind: Indicator, level: str, state: Region | None, hours: int) -> tuple[list[dict], datetime | None, datetime | None]:
    col = {"state": "s.state_id", "district": "s.district_id", "city": "d.region_id"}[level]
    latest = ctx.db.scalar(text("SELECT max(period_start) FROM dataset_records WHERE indicator_id = :i"), {"i": ind.id})
    if latest is None:
        return [], None, None
    since = latest - timedelta(hours=hours - 1)
    rows = ctx.db.execute(text(
        f"""
        SELECT {col} AS rid, r.name, r.state_id, avg(d.value) AS v, count(d.value) AS readings, count(DISTINCT d.station_id) AS stations,
               max(d.value) AS peak
        FROM dataset_records d JOIN monitoring_stations s ON s.id = d.station_id JOIN regions r ON r.id = {col}
        WHERE d.indicator_id = :i AND d.value IS NOT NULL AND d.period_start BETWEEN :since AND :latest
          AND (CAST(:st AS text) IS NULL OR s.state_id = :st)
        GROUP BY 1, 2, 3
        """), {"i": ind.id, "since": since, "latest": latest, "st": state.id if state else None}).all()
    return [{"region_id": r.rid, "name": r.name, "state_id": r.state_id, "value": round(float(r.v), 1), "stations": int(r.stations),
             "readings": int(r.readings), "peak": round(float(r.peak), 1)} for r in rows], since, latest


def rank_regions(ctx: ToolContext, args: dict) -> dict:
    ind = _indicator(ctx.db, _str(args, "indicator_id", max_len=64))
    level = _str(args, "level", max_len=10)
    if level not in ("state", "district", "city"):
        raise ToolError("'level' must be state, district or city.")
    state = _region(ctx.db, args["within_state"]) if args.get("within_state") else None
    if state is not None and state.level != "state":
        raise ToolError("'within_state' must be a state id such as 'in-up'.")
    order = args.get("order", "highest")
    if order not in ("highest", "lowest"):
        raise ToolError("'order' must be 'highest' or 'lowest'.")
    limit = _int(args, "limit", 10, 3, 40)
    period_label = None
    note = None
    national = None
    if ser.is_station_indicator(ind):
        hours = _int(args, "window_hours", 24, 1, 24 * 31)
        items, since, latest = _station_window_means(ctx, ind, level, state, hours)
        if latest is None:
            raise ToolError(f"No {ind.short_name} observations are stored.")
        period_label = f"{_plabel(ind, since)} to {_plabel(ind, latest)}"
        total = ctx.db.scalar(text("SELECT count(*) FROM regions WHERE level = :l AND (CAST(:st AS text) IS NULL OR state_id = :st)"),
                              {"l": level, "st": state.id if state else None})
        note = (f"Mean of hourly CPCB station readings over the window (calculated by INDIQ). Only {len(items)} of {total} {LEVEL_WORD[level]}"
                f"{' in ' + state.name if state else ''} have a monitoring station; the rest have no measurement and are not ranked.")
        coverage = {"with_data": len(items), "total": int(total or 0)}
        stats_vals = [i["value"] for i in items]
    else:
        if level == "city":
            raise ToolError("Only air-quality indicators are available for cities.")
        if level not in _levels_with_data(ctx.db, ind):
            raise ToolError(f"{ind.name} is not published for {LEVEL_WORD[level]}.")
        period = args.get("period")
        dist = econ.distribution(ctx.db, ind, level, str(period) if period else None, state.id if state else None)
        if dist["status"] != "ok":
            avail = [p["label"] for p in dist.get("periods", [])][-12:]
            raise ToolError(f"No {ind.short_name} values for {LEVEL_WORD[level]} in period '{period}'. Available periods: {', '.join(avail) or 'none'}.")
        period_label = _plabel(ind, dist["period"])
        items = [{"region_id": i["region_id"], "name": i["name"], "state_id": i["state_id"], "value": i["value"], "revision": i.get("revision")} for i in dist["items"]]
        coverage = dist["coverage"]
        stats_vals = [i["value"] for i in items]
        national = None
        if dist.get("national"):  # exact value as a field (the model must not work from a rounded note)
            national = {"region": "India", "value": r6(dist["national"]["value"]), "period": period_label, "revision": dist["national"].get("revision")}
    if not items:
        raise ToolError(f"No values to rank for {ind.short_name} at {level} level" + (f" in {state.name}" if state else "") + ".")
    desc = order == "highest"
    ranked = sorted(items, key=lambda i: i["value"], reverse=desc)
    for k, it in enumerate(sorted(items, key=lambda i: i["value"], reverse=True), start=1):
        it["rank_highest_first"] = k
    arr = np.array(stats_vals, dtype=float)
    summary = {"count": int(arr.size), "mean": r6(float(arr.mean())), "median": r6(float(np.median(arr))), "min": r6(float(arr.min())), "max": r6(float(arr.max())),
               "std": r6(float(arr.std(ddof=1))) if arr.size > 1 else None,
               "coefficient_of_variation_pct": r6(float(100 * arr.std(ddof=1) / arr.mean())) if arr.size > 1 and arr.mean() else None}
    scope = f"{LEVEL_WORD[level]}" + (f" of {state.name}" if state else "")
    ctx.cite(ind, regions=[i["region_id"] for i in ranked[:limit]], periods=[period_label], coverage=f"{coverage['with_data']} of {coverage['total']} {scope}")
    regions = [ctx.db.get(Region, i["region_id"]) for i in ranked[:3]]
    ctx.remember_regions([r for r in regions if r])
    title = f"{ind.name} by {level}" + (f", {state.name}" if state else "")
    ctx.artifacts.append({"type": "bar", "title": f"{'Highest' if desc else 'Lowest'} {min(limit, len(ranked))}: {ind.short_name}" + (f", {state.name}" if state else ""),
                          "unit": ind.unit, "period": period_label,
                          "items": [{"id": i["region_id"], "label": i["name"], "value": r6(i["value"])} for i in ranked[:limit]],
                          "caption": f"{period_label} · {coverage['with_data']} of {coverage['total']} {scope} with data", "source_ids": [ind.dataset_id]})
    if level in ("state", "district"):
        ctx.artifacts.append({"type": "map", "title": title, "level": level, "state_id": state.id if state else None, "unit": ind.unit,
                              "higher_is": ind.higher_is, "period": period_label,
                              "values": {i["region_id"]: r6(i["value"]) for i in items},
                              "caption": f"{period_label} · blank areas have no value" + (" (no monitoring station)" if ser.is_station_indicator(ind) else ""),
                              "source_ids": [ind.dataset_id]})
    out = {"indicator": _ind_brief(ind), "level": level, "within_state": state.name if state else None, "period": period_label, "order": order,
           "results": [{k: (r6(v) if isinstance(v, float) else v) for k, v in i.items() if k != "state_id"} for i in ranked[:limit]],
           "summary": summary, "coverage": coverage, "india_same_period": national, "note": note}
    ctx.track(out["results"])
    ctx.track(summary)
    ctx.track(national)
    ctx.track(note)
    return out


def compare_regions(ctx: ToolContext, args: dict) -> dict:
    ids = args.get("region_ids")
    inds_ids = args.get("indicator_ids")
    if not isinstance(ids, list) or not 2 <= len(ids) <= 8:
        raise ToolError("'region_ids' must list 2 to 8 region ids.")
    if not isinstance(inds_ids, list) or not 1 <= len(inds_ids) <= 4:
        raise ToolError("'indicator_ids' must list 1 to 4 indicator ids.")
    regions = [_region(ctx.db, r) for r in dict.fromkeys(ids)]
    inds = [_indicator(ctx.db, i) for i in dict.fromkeys(inds_ids)]
    start, end = _window(args)
    ctx.remember_regions(regions)
    panels = []
    station = [i for i in inds if ser.is_station_indicator(i)]
    other = [i for i in inds if not ser.is_station_indicator(i)]
    if other:
        res = econ.compare(ctx.db, regions, other)
        for p in res["panels"]:
            ind = ctx.db.get(Indicator, p["indicator"]["id"])
            series_out = []
            for s in p["series"]:
                pts = [x for x in s["points"] if (start is None or x["t"] >= start) and (end is None or x["t"] <= end)]
                series_out.append({"region_id": s["region_id"], "name": s["name"],
                                   "points": [{"period": x["period_label"], "value": r6(x["value"])} for x in pts][-25:],
                                   "stats": trend_stats(ind, [{"t": x["t"], "label": x["period_label"], "value": x["value"]} for x in pts])})
            panel = {"indicator": _ind_brief(ind), "status": p["status"], "reasons": p["reasons"], "cautions": p["cautions"][:5],
                     "excluded": p["excluded"], "latest_common_period": p["latest_common_period"],
                     "latest": [{"region": x["name"], "value": r6(x["value"]), "revision": x.get("revision")} for x in p["latest"]], "series": series_out}
            panels.append(panel)
            if p["status"] != "blocked":
                ctx.cite(ind, regions=[r.id for r in regions], periods=[p["latest_common_period"]] if p["latest_common_period"] else [])
                ctx.artifacts.append({"type": "line", "title": f"{ind.name}", "unit": ind.unit, "granularity": ind.granularity,
                                      "series": [{"key": s["region_id"], "label": s["name"],
                                                  "points": [{"t": x["t"].isoformat(), "label": x["period_label"], "value": r6(x["value"])}
                                                             for x in s["points"] if (start is None or x["t"] >= start) and (end is None or x["t"] <= end)]}
                                                 for s in p["series"] if s["points"]],
                                      "caption": f"{value_kind(ind)} · {ind.dataset.provider}" + (f" · {p['status']}: {'; '.join(p['cautions'][:2])}" if p["cautions"] else ""),
                                      "source_ids": [ind.dataset_id]})
    for ind in station:
        series_out, latest_rows = [], []
        for r in regions:
            try:
                pts, note, agg = _points(ctx, r, ind, start, end)
            except ToolError as exc:
                series_out.append({"region_id": r.id, "name": r.name, "points": [], "note": str(exc)})
                continue
            for p in pts:
                p["label"] = p["t"].strftime("%d %b %Y") if agg else _plabel(ind, p["t"])
            series_out.append({"region_id": r.id, "name": r.name, "points": [{"period": p["label"], "value": r6(p["value"])} for p in pts][-48:],
                               "stats": trend_stats(ind, pts), "note": note})
            if pts:
                latest_rows.append({"region": r.name, "value": r6(pts[-1]["value"]), "period": pts[-1]["label"]})
        panels.append({"indicator": _ind_brief(ind), "status": "ok" if sum(bool(s["points"]) for s in series_out) >= 2 else "blocked",
                       "cautions": ["Area values are means of the CPCB stations located there; station counts differ between areas."],
                       "latest": latest_rows, "series": series_out})
        ctx.cite(ind, regions=[r.id for r in regions])
        ctx.artifacts.append({"type": "line", "title": f"{ind.name}", "unit": ind.unit, "granularity": ind.granularity,
                              "series": [{"key": s["region_id"], "label": s["name"], "points": [{"label": p["period"], "value": p["value"]} for p in s["points"]]}
                                         for s in series_out if s["points"]],
                              "caption": "Means of CPCB station readings in each area (calculated by INDIQ)", "source_ids": [ind.dataset_id]})
    rows = []
    for p in panels:
        for x in p.get("latest", []):
            rows.append([p["indicator"]["name"], x["region"], x["value"], p["indicator"]["unit"], p.get("latest_common_period") or x.get("period", ""), p["status"]])
    if rows:
        ctx.artifacts.append({"type": "table", "title": "Latest comparable values", "columns": ["Indicator", "Region", "Value", "Unit", "Period", "Comparison"],
                              "rows": rows[:40], "source_ids": [i.dataset_id for i in inds]})
    out = {"regions": [{"id": r.id, "name": r.name, "level": r.level} for r in regions], "panels": panels,
           "rule": "Status 'blocked' means INDIQ refuses this comparison (levels not covered, totals across different-sized areas, or no common period); "
                   "'caution' lists differences to disclose."}
    ctx.track([p.get("latest") for p in panels])
    ctx.track([s.get("stats") for p in panels for s in p.get("series", [])])
    ctx.track([s.get("points") for p in panels for s in p.get("series", [])])
    return out


def find_outliers(ctx: ToolContext, args: dict) -> dict:
    before = len(ctx.artifacts)
    res = rank_regions(ctx, {**args, "order": "highest", "limit": 40})
    ctx.artifacts[before:] = [a for a in ctx.artifacts[before:] if a["type"] != "bar"]  # keep the map, not the top-40 bar
    vals = np.array([r["value"] for r in res["results"]], dtype=float)
    if vals.size < 5:
        raise ToolError("Too few regions with data to look for outliers (need at least 5).")
    q1, q3 = np.percentile(vals, [25, 75])
    iqr = q3 - q1
    lo, hi = q1 - 1.5 * iqr, q3 + 1.5 * iqr
    mean, sd = vals.mean(), vals.std(ddof=1)
    flagged = [{"name": r["name"], "region_id": r["region_id"], "value": r["value"], "z_score": r6(float((r["value"] - mean) / sd)) if sd else None,
                "side": "high" if r["value"] > hi else "low"} for r in res["results"] if r["value"] > hi or r["value"] < lo]
    out = {"indicator": res["indicator"], "level": res["level"], "period": res["period"], "within_state": res["within_state"],
           "method": "Tukey fences: below Q1 - 1.5 IQR or above Q3 + 1.5 IQR (calculated by INDIQ). Unusual is not the same as wrong.",
           "q1": r6(float(q1)), "q3": r6(float(q3)), "lower_fence": r6(float(lo)), "upper_fence": r6(float(hi)), "outliers": flagged,
           "regions_considered": int(vals.size), "coverage": res["coverage"], "note": res["note"]}
    ctx.track(out)
    return out


def analyse_relationship(ctx: ToolContext, args: dict) -> dict:
    ix = _indicator(ctx.db, _str(args, "indicator_x", max_len=64))
    iy = _indicator(ctx.db, _str(args, "indicator_y", max_len=64))
    level = _str(args, "level", max_len=10)
    if level not in ("state", "district"):
        raise ToolError("'level' must be state or district.")
    state = _region(ctx.db, args["within_state"]) if args.get("within_state") else None
    vals = {}
    for key, ind, per in (("x", ix, args.get("period_x")), ("y", iy, args.get("period_y"))):
        if ser.is_station_indicator(ind):
            items, _, _ = _station_window_means(ctx, ind, level, state, 24 * 7)
            vals[key] = ({i["region_id"]: i["value"] for i in items}, "last 7 days (station means)")
        else:
            if level not in _levels_with_data(ctx.db, ind):
                raise ToolError(f"{ind.name} is not published for {LEVEL_WORD[level]}.")
            d = econ.distribution(ctx.db, ind, level, str(per) if per else None, state.id if state else None)
            if d["status"] != "ok":
                raise ToolError(f"No {ind.short_name} values for period '{per}'.")
            vals[key] = ({i["region_id"]: i["value"] for i in d["items"]}, d["period_label"])
    common = sorted(set(vals["x"][0]) & set(vals["y"][0]))
    if len(common) < 6:
        raise ToolError(f"Only {len(common)} regions have both indicators; at least 6 are needed for a meaningful correlation.")
    x = np.array([vals["x"][0][c] for c in common])
    y = np.array([vals["y"][0][c] for c in common])
    pr = sstats.pearsonr(x, y)
    sr = sstats.spearmanr(x, y)
    names = {r.id: r.name for r in ctx.db.query(Region).filter(Region.id.in_(common))}
    strength = abs(float(sr.statistic))
    label = "very weak" if strength < 0.2 else "weak" if strength < 0.4 else "moderate" if strength < 0.6 else "strong" if strength < 0.8 else "very strong"
    ctx.cite(ix, periods=[vals["x"][1]], coverage=f"{len(common)} {LEVEL_WORD[level]}")
    ctx.cite(iy, periods=[vals["y"][1]], coverage=f"{len(common)} {LEVEL_WORD[level]}")
    ctx.artifacts.append({"type": "scatter", "title": f"{ix.short_name} vs {iy.short_name}" + (f", {state.name}" if state else ""),
                          "x_label": f"{ix.short_name} ({ix.unit}, {vals['x'][1]})", "y_label": f"{iy.short_name} ({iy.unit}, {vals['y'][1]})",
                          "points": [{"label": names.get(c, c), "x": r6(float(a)), "y": r6(float(b))} for c, a, b in zip(common, x, y, strict=True)],
                          "caption": f"Spearman ρ = {sr.statistic:.2f}, n = {len(common)}. Association only; it does not show cause.", "source_ids": [ix.dataset_id, iy.dataset_id]})
    out = {"x": _ind_brief(ix), "y": _ind_brief(iy), "x_period": vals["x"][1], "y_period": vals["y"][1], "level": level, "regions": len(common),
           "pearson_r": r6(float(pr.statistic)), "pearson_p": r6(float(pr.pvalue)), "spearman_rho": r6(float(sr.statistic)), "spearman_p": r6(float(sr.pvalue)),
           "strength": label, "direction": "positive" if sr.statistic > 0 else "negative",
           "caveat": "Correlation across regions describes association, not causation; both may reflect other factors (income, urbanisation, geography). "
                     "Periods may differ between the two indicators."}
    ctx.track(out)
    return out


# ------------------------------------------------------------------ registry
@dataclass
class Tool:
    name: str
    description: str
    parameters: dict
    run: Callable[[ToolContext, dict], dict]
    label: str  # shown to the user while it runs


def _schema(props: dict, required: list[str]) -> dict:
    return {"type": "object", "properties": props, "required": required}


S = {"type": "string"}
TOOLS: list[Tool] = [
    Tool("search_regions", "Find INDIQ region ids (India, states/UTs, districts, monitoring cities) by name. Call this before using a region you have no id for.",
         _schema({"query": {**S, "description": "Region name, e.g. 'Maharashtra' or 'Pune'"},
                  "level": {**S, "enum": list(LEVELS), "description": "Optional level filter"}}, ["query"]), search_regions, "Finding regions"),
    Tool("list_indicators", "List indicators INDIQ actually stores, with the geographic levels that have data and the covered periods. Use it to discover indicator ids.",
         _schema({"topic": {**S, "enum": list(TOPICS)}, "level": {**S, "enum": ["country", "state", "district"]},
                  "query": {**S, "description": "Optional words to match, e.g. 'unemployment'"}}, []), list_indicators, "Checking available indicators"),
    Tool("get_dataset_metadata", "Provenance of a dataset: publisher, source URL, licence, update frequency, last ingestion, stored version, methodology and caveats.",
         _schema({"dataset_id": {**S, "description": "e.g. 'mospi-state-accounts', 'cpcb-aqi-realtime'"}}, ["dataset_id"]), get_dataset_metadata, "Reading dataset provenance"),
    Tool("get_region_profile", "Latest value of every stored economic, labour, living-standard and census indicator for India, a state or a district, with period, rank and nature of each value, and what is unavailable at that level.",
         _schema({"region_id": {**S, "description": "e.g. 'in', 'in-mh', 'in-up-lucknow'"}}, ["region_id"]), get_region_profile, "Reading region profile"),
    Tool("get_time_series", "Stored history of one indicator for one region, with change, percentage change, CAGR (annual series) and linear trend calculated by INDIQ. Air-quality series are means of stations in the area.",
         _schema({"region_id": S, "indicator_id": S, "start": {**S, "description": "Optional, e.g. '2015' or '2025-12-01'"}, "end": {**S, "description": "Optional"}},
                 ["region_id", "indicator_id"]), get_time_series, "Retrieving history"),
    Tool("rank_regions", "Rank states, districts or cities on one indicator for one period (default: latest well-covered period), optionally within one state. Returns ranked values, mean/median/spread and coverage; draws a bar chart and a map. For air quality it ranks the mean of station readings over the last window_hours.",
         _schema({"indicator_id": S, "level": {**S, "enum": ["state", "district", "city"]}, "period": {**S, "description": "Optional period label as published, e.g. '2023-24', '2025', 'NFHS-5 (2019-21)'"},
                  "within_state": {**S, "description": "Optional state id, e.g. 'in-up'"}, "order": {**S, "enum": ["highest", "lowest"]},
                  "limit": {"type": "integer", "description": "3 to 40, default 10"}, "window_hours": {"type": "integer", "description": "Air quality only: 1 to 744, default 24"}},
                 ["indicator_id", "level"]), rank_regions, "Ranking regions"),
    Tool("compare_regions", "Compare 2 to 8 regions on 1 to 4 indicators. INDIQ checks levels, units, base years and common periods; a 'blocked' comparison must not be presented as valid. Returns histories, latest common values and growth statistics.",
         _schema({"region_ids": {"type": "array", "items": S, "description": "2 to 8 region ids"}, "indicator_ids": {"type": "array", "items": S, "description": "1 to 4 indicator ids"},
                  "start": S, "end": S}, ["region_ids", "indicator_ids"]), compare_regions, "Comparing regions"),
    Tool("find_outliers", "Find regions whose value is unusually high or low (Tukey fences) for one indicator and period, optionally within one state.",
         _schema({"indicator_id": S, "level": {**S, "enum": ["state", "district", "city"]}, "period": S, "within_state": S}, ["indicator_id", "level"]),
         find_outliers, "Looking for unusual values"),
    Tool("analyse_relationship", "Correlation (Pearson and Spearman) between two indicators across states or districts, with a scatter plot. Describes association only, never causation.",
         _schema({"indicator_x": S, "indicator_y": S, "level": {**S, "enum": ["state", "district"]}, "period_x": S, "period_y": S, "within_state": S},
                 ["indicator_x", "indicator_y", "level"]), analyse_relationship, "Measuring the relationship"),
]
BY_NAME = {t.name: t for t in TOOLS}


def execute(ctx: ToolContext, name: str, args: Any) -> dict:
    """Run one tool call from the model. Returns {'ok': True, 'result': ...} or {'ok': False, 'error': ...}; never raises for bad input."""
    tool = BY_NAME.get(name)
    if tool is None:
        return {"ok": False, "error": f"Unknown tool '{name}'. Available tools: {', '.join(BY_NAME)}."}
    if not isinstance(args, dict):
        return {"ok": False, "error": "Arguments must be an object."}
    allowed = set(tool.parameters["properties"])
    unknown = set(args) - allowed
    if unknown:
        return {"ok": False, "error": f"Unknown argument(s) {', '.join(sorted(unknown))}. Allowed: {', '.join(sorted(allowed))}."}
    try:
        return {"ok": True, "result": tool.run(ctx, args)}
    except ToolError as exc:
        return {"ok": False, "error": str(exc)}
    except DBAPIError as exc:
        ctx.db.rollback()  # the next query starts a fresh read-only transaction
        timed_out = "statement timeout" in str(exc.orig).lower() or "canceling statement" in str(exc.orig).lower()
        log.warning("ai.tool_db_error", tool=name, timed_out=timed_out, error_type=type(exc.orig).__name__)
        return {"ok": False, "error": "The query took too long; narrow the request (fewer regions or a shorter period)." if timed_out
                else "The data query failed. Try a different request."}
