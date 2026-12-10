"""Economic Intelligence: profiles, distributions, sector breakdowns, comparisons and data availability.

All numbers come from stored observations (``dataset_records``). Rules that keep the module honest:

* A region only ever shows values recorded for that region. A district without district data gets an explicit
  "unavailable at this level" status that names the supported levels, the latest period and the source; the
  parent state's figure is never shown in its place.
* Comparisons are refused (``blocked``) when regions are at levels an indicator does not cover, when totals are
  compared across regions of different size class, or when periods do not overlap. Differences that do not prevent
  a comparison (revision stages, territory or boundary notes, survey estimates) are disclosed as cautions.
* Periods are labelled as published (fiscal year "2023-24", July–June "2023-24", calendar "2025", "NFHS-5 (2019-21)").
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models import Dataset, DatasetVersion, Indicator, IndicatorCategory, Region
from app.services.economy_catalogue import (
    AVAILABILITY,
    CATEGORIES,
    INDUSTRIES,
    SECTOR_GROUPS,
    VALUE_KIND_LABEL,
)

# Indicators from other modules that belong in economic sections (Census 2011, already integrated).
CROSS_LISTED = {"urban_share": "econ-living", "population_density": "econ-living", "population_total": "econ-living"}
LEVEL_PLURAL = {"country": "India", "state": "states and UTs", "district": "districts"}
SURVEY_LABEL = {2015: "NFHS-4 (2015-16)", 2019: "NFHS-5 (2019-21)"}
HEADLINE = {  # profile headline indicators, by level, in display order
    "country": ["gdp_current_b2022", "gdp_growth_real_b2022", "plfs_ur", "plfs_lfpr", "mpi_headcount", "share_tertiary"],
    "state": ["gdp_current", "pc_nsdp_current", "gdp_growth_real", "plfs_ur", "mpi_headcount", "share_secondary"],
    "district": ["mpi_headcount", "mpi_intensity", "mpi_index", "urban_share", "population_density"],
}


# ------------------------------------------------------------------ helpers
def period_label(start: datetime, granularity: str) -> str:
    if granularity in ("fiscal_year", "agri_year"):
        return f"{start.year}-{(start.year + 1) % 100:02d}"
    if granularity == "year":
        return str(start.year)
    if granularity == "survey":
        return SURVEY_LABEL.get(start.year, str(start.year))
    if granularity == "census":
        return "Census 2011"
    if granularity == "month":
        return start.strftime("%b %Y")
    if granularity == "season":  # IMD south-west monsoon season
        return f"Jun–Sep {start.year}"
    return start.date().isoformat()


def econ_indicators(db: Session) -> list[Indicator]:
    q = db.query(Indicator).filter((Indicator.category_id.isnot(None)) | (Indicator.id.in_(list(CROSS_LISTED))))
    return sorted(q.all(), key=lambda i: (category_order(category_of(i)), i.sort_order, i.id))


def category_of(ind: Indicator) -> str | None:
    return ind.category_id or CROSS_LISTED.get(ind.id)


def category_order(cid: str | None) -> int:
    return next((k for k, c in enumerate(CATEGORIES) if c["id"] == cid), 99)


def indicator_meta(ind: Indicator) -> dict:
    ds = ind.dataset
    return {
        "id": ind.id, "name": ind.name, "short_name": ind.short_name, "description": ind.description, "unit": ind.unit,
        "category_id": category_of(ind), "granularity": ind.granularity, "aggregation": ind.aggregation, "higher_is": ind.higher_is,
        "value_kind": ind.value_kind if ind.category_id else "census_count" if ind.dataset_id.startswith("census") else ind.value_kind,
        "value_kind_label": VALUE_KIND_LABEL.get(ind.value_kind if ind.category_id else "census_count", ind.value_kind),
        "price_basis": ind.price_basis, "base_year": ind.base_year, "reference_period": ind.reference_period or ("census" if ind.granularity == "census" else None),
        "breakdown": ind.breakdown or {}, "comparability_key": ind.comparability_key, "dataset_id": ind.dataset_id, "dataset_title": ds.title if ds else None,
        "provider": ds.provider if ds else None, "source_url": ds.source_url if ds else None, "license_name": ds.license_name if ds else None,
        "geographic_levels": ind.geographic_levels,
    }


def _coverage(db: Session, ids: list[str]) -> dict[str, dict[str, dict]]:
    """indicator -> level -> {regions, records, first, last}; only levels that actually have values."""
    rows = db.execute(text(
        """
        SELECT d.indicator_id, r.level, count(*) AS n, count(DISTINCT d.region_id) AS regions, min(d.period_start) AS first, max(d.period_start) AS last
        FROM dataset_records d JOIN regions r ON r.id = d.region_id
        WHERE d.indicator_id = ANY(:ids) AND d.value IS NOT NULL AND r.level IN ('country', 'state', 'district')
        GROUP BY 1, 2
        """), {"ids": ids}).all()
    out: dict[str, dict[str, dict]] = defaultdict(dict)
    for r in rows:
        out[r.indicator_id][r.level] = {"regions": int(r.regions), "records": int(r.n), "first": r.first, "last": r.last}
    return out


def _with_labels(cov: dict, gran: str) -> dict:
    return {lvl: {**c, "first_label": period_label(c["first"], gran), "last_label": period_label(c["last"], gran)} for lvl, c in cov.items()}


# ------------------------------------------------------------------ catalogue endpoints
def categories(db: Session) -> list[dict]:
    inds = econ_indicators(db)
    cov = _coverage(db, [i.id for i in inds])
    stored = {c.id: c for c in db.query(IndicatorCategory).all()}
    out = []
    for c in CATEGORIES:
        mine = [i for i in inds if category_of(i) == c["id"]]
        with_data = [i for i in mine if cov.get(i.id)]
        levels = sorted({lvl for i in with_data for lvl in cov[i.id]}, key=["country", "state", "district"].index)
        fams = [a for a in AVAILABILITY if a["category"] == c["id"]]
        out.append({**c, "name": stored[c["id"]].name if c["id"] in stored else c["name"], "indicator_count": len(with_data), "levels_with_data": levels,
                    "families": {"integrated": sum(a["status"] == "integrated" for a in fams), "partial": sum(a["status"] == "partial" for a in fams),
                                 "not_integrated": sum(a["status"] == "not_integrated" for a in fams)}})
    return out


def indicators(db: Session, category: str | None = None, level: str | None = None) -> list[dict]:
    inds = [i for i in econ_indicators(db) if category is None or category_of(i) == category]
    cov = _coverage(db, [i.id for i in inds])
    out = []
    for i in inds:
        c = cov.get(i.id, {})
        if not c or (level and level not in c):
            continue
        out.append({**indicator_meta(i), "coverage": _with_labels(c, i.granularity), "levels": [lvl for lvl in ("country", "state", "district") if lvl in c]})
    return out


def provenance(db: Session, ind: Indicator) -> dict:
    """The indicator passport: everything needed to verify a number."""
    ds: Dataset = ind.dataset
    cov = _with_labels(_coverage(db, [ind.id]).get(ind.id, {}), ind.granularity)
    version = db.query(DatasetVersion).filter(DatasetVersion.dataset_id == ds.id).order_by(DatasetVersion.version_number.desc()).first()
    periods = db.execute(text("SELECT DISTINCT period_start FROM dataset_records WHERE indicator_id = :i AND value IS NOT NULL ORDER BY 1"), {"i": ind.id}).scalars().all()
    expected = {lvl: db.scalar(text("SELECT count(*) FROM regions WHERE level = :l"), {"l": lvl}) for lvl in cov}
    revisions = db.execute(text(
        "SELECT attributes->>'revision' AS rev, count(*) FROM dataset_records WHERE indicator_id = :i AND attributes ? 'revision' GROUP BY 1"), {"i": ind.id}).all()
    notes = db.scalar(text(
        "SELECT count(*) FROM dataset_records WHERE indicator_id = :i AND (attributes ? 'territory_note' OR attributes ? 'boundary_note')"), {"i": ind.id})
    missing_levels = [lvl for lvl in ("country", "state", "district") if lvl not in cov]
    return {
        "indicator": indicator_meta(ind),
        "dataset": {"id": ds.id, "title": ds.title, "provider": ds.provider, "source_url": ds.source_url, "license_name": ds.license_name,
                    "license_url": ds.license_url, "attribution": ds.attribution, "citation": ds.citation, "methodology": ds.methodology, "caveats": ds.caveats,
                    "update_frequency": ds.update_frequency, "source_format": ds.source_format},
        "source": {"id": ds.source.id, "name": ds.source.name, "provider": ds.source.provider, "homepage_url": ds.source.homepage_url,
                   "access_method": ds.source.access_method},
        "methodology": ind.methodology, "source_table": ind.source_table,
        "reporting_periods": [period_label(p, ind.granularity) for p in periods],
        "latest_source_period": period_label(periods[-1], ind.granularity) if periods else None,
        "last_updated": ds.last_ingested_at, "first_collected": ds.first_collected_at,
        "version": None if version is None else {"number": version.version_number, "created_at": version.created_at, "checksum": version.source_checksum,
                                                 "records": version.records_total, "issues": (version.validation or {}).get("issues", {}),
                                                 "checks": (version.validation or {}).get("checks", [])},
        "coverage": {lvl: {**c, "expected_regions": expected.get(lvl), "missing_regions": max(0, (expected.get(lvl) or 0) - c["regions"])} for lvl, c in cov.items()},
        "geographic_resolution": [lvl for lvl in ("country", "state", "district") if lvl in cov],
        "unavailable_levels": missing_levels,
        "revision_stages": {r.rev: int(r.count) for r in revisions if r.rev},
        "records_with_territory_or_boundary_notes": int(notes or 0),
        "unit": ind.unit, "price_basis": ind.price_basis, "base_year": ind.base_year,
        "value_kind": ind.value_kind, "value_kind_label": VALUE_KIND_LABEL.get(ind.value_kind, ind.value_kind),
    }


# ------------------------------------------------------------------ distribution (map + ranking)
def resolve_period(db: Session, ind: Indicator, level: str, period: str | None) -> datetime | None:
    """The requested period, or by default the latest period with near-complete coverage.

    Late-reporting states make the newest year sparse (e.g. 14 of 36 states), so the default is the latest
    period whose coverage is at least 80% of the best-covered period. Sparse newer periods stay selectable.
    """
    rows = db.execute(text(
        """
        SELECT d.period_start, count(*) AS n FROM dataset_records d JOIN regions r ON r.id = d.region_id
        WHERE d.indicator_id = :i AND r.level = :l AND d.value IS NOT NULL GROUP BY 1 ORDER BY 1 DESC
        """), {"i": ind.id, "l": level}).all()
    if not rows:
        return None
    if period is None:
        best = max(r.n for r in rows)
        return next(r.period_start for r in rows if r.n >= 0.8 * best)
    return next((r.period_start for r in rows if period_label(r.period_start, ind.granularity) == period or r.period_start.date().isoformat() == period), None)


def _rank(values: dict[str, float], higher_is: str) -> dict[str, int]:
    desc = higher_is != "worse"
    ordered = sorted(values.items(), key=lambda kv: kv[1], reverse=desc)
    ranks, prev, rank = {}, None, 0
    for k, (rid, v) in enumerate(ordered, start=1):
        if v != prev:
            rank, prev = k, v
        ranks[rid] = rank
    return ranks


def distribution(db: Session, ind: Indicator, level: str, period: str | None, state: str | None = None) -> dict:
    start = resolve_period(db, ind, level, period)
    periods = db.execute(text(
        """
        SELECT DISTINCT d.period_start FROM dataset_records d JOIN regions r ON r.id = d.region_id
        WHERE d.indicator_id = :i AND r.level = :l AND d.value IS NOT NULL ORDER BY 1
        """), {"i": ind.id, "l": level}).scalars().all()
    if start is None:
        return {"indicator": indicator_meta(ind), "level": level, "period": None, "period_label": None, "periods": [], "items": [], "stats": {},
                "national": None, "coverage": {"with_data": 0, "total": 0}, "status": "unavailable_at_level" if period is None else "period_not_found"}
    rows = db.execute(text(
        """
        SELECT d.region_id, r.name, r.state_id, s.name AS state_name, d.value, d.attributes
        FROM dataset_records d JOIN regions r ON r.id = d.region_id LEFT JOIN regions s ON s.id = r.state_id
        WHERE d.indicator_id = :i AND r.level = :l AND d.period_start = :p AND d.value IS NOT NULL
          AND (CAST(:st AS text) IS NULL OR r.state_id = :st)
        """), {"i": ind.id, "l": level, "p": start, "st": state}).all()
    values = {r.region_id: float(r.value) for r in rows}
    ranks = _rank(values, ind.higher_is)
    national = db.execute(text("SELECT value, attributes FROM dataset_records WHERE indicator_id = :i AND region_id = 'in' AND period_start = :p"),
                          {"i": ind.id, "p": start}).first()
    total = db.scalar(text("SELECT count(*) FROM regions WHERE level = :l AND (CAST(:st AS text) IS NULL OR state_id = :st)"), {"l": level, "st": state})
    vals = sorted(values.values())
    items = sorted(({"region_id": r.region_id, "name": r.name, "state_id": r.state_id, "state_name": r.state_name, "value": float(r.value),
                     "rank": ranks[r.region_id], "revision": (r.attributes or {}).get("revision"),
                     "notes": [n for n in ((r.attributes or {}).get("territory_note"), (r.attributes or {}).get("boundary_note")) if n]} for r in rows),
                   key=lambda x: x["rank"])
    return {
        "indicator": indicator_meta(ind), "level": level, "state": state, "period": start, "period_label": period_label(start, ind.granularity),
        "periods": [{"period": p, "label": period_label(p, ind.granularity)} for p in periods], "items": items,
        "stats": {"count": len(vals), "min": vals[0] if vals else None, "max": vals[-1] if vals else None,
                  "median": vals[len(vals) // 2] if vals else None, "mean": round(sum(vals) / len(vals), 3) if vals else None},
        "national": None if national is None else {"value": float(national.value), "revision": (national.attributes or {}).get("revision")},
        "coverage": {"with_data": len(values), "total": int(total or 0)}, "status": "ok",
    }


# ------------------------------------------------------------------ profiles
def _series_by_indicator(db: Session, region_id: str, ids: list[str]) -> dict[str, list]:
    rows = db.execute(text(
        "SELECT indicator_id, period_start, value, attributes FROM dataset_records WHERE region_id = :r AND indicator_id = ANY(:ids) AND value IS NOT NULL ORDER BY 1, 2"),
        {"r": region_id, "ids": ids}).all()
    out: dict[str, list] = defaultdict(list)
    for r in rows:
        out[r.indicator_id].append(r)
    return out


def _ranks_at(db: Session, level: str, pairs: list[tuple[str, datetime]], state: str | None = None) -> dict[tuple[str, datetime], dict[str, float]]:
    if not pairs:
        return {}
    rows = db.execute(text(
        """
        SELECT d.indicator_id, d.period_start, d.region_id, d.value FROM dataset_records d JOIN regions r ON r.id = d.region_id
        JOIN unnest(CAST(:inds AS text[]), CAST(:periods AS timestamptz[])) AS q(i, p) ON q.i = d.indicator_id AND q.p = d.period_start
        WHERE r.level = :lvl AND d.value IS NOT NULL AND (CAST(:st AS text) IS NULL OR r.state_id = :st)
        """), {"inds": [p[0] for p in pairs], "periods": [p[1] for p in pairs], "lvl": level, "st": state}).all()
    out: dict[tuple[str, datetime], dict[str, float]] = defaultdict(dict)
    for r in rows:
        out[(r.indicator_id, r.period_start)][r.region_id] = float(r.value)
    return out


def _unavailable(ind: Indicator, level: str, cov: dict) -> dict:
    supported = [lvl for lvl in ("country", "state", "district") if lvl in cov]
    finest = supported[-1] if supported else None
    return {
        "reason": (f"{ind.short_name} is not published for {LEVEL_PLURAL.get(level, level)}. "
                   f"It is available for {', '.join(LEVEL_PLURAL[s] for s in supported) if supported else 'no level yet'}."),
        "supported_levels": supported,
        "latest_period_label": period_label(cov[finest]["last"], ind.granularity) if finest else None,
        "source_url": ind.dataset.source_url if ind.dataset else None, "dataset_title": ind.dataset.title if ind.dataset else None,
    }


def region_profile(db: Session, region: Region) -> dict:
    level = region.level
    if level not in ("country", "state", "district"):
        level = "state" if level == "former_state" else level
    inds = econ_indicators(db)
    ids = [i.id for i in inds]
    cov = _coverage(db, ids)
    own = _series_by_indicator(db, region.id, ids)
    national = _series_by_indicator(db, "in", ids) if region.id != "in" else {}
    parent_id = region.state_id if region.level == "district" else None
    parent = _series_by_indicator(db, parent_id, ids) if parent_id else {}
    latest_pairs = [(iid, pts[-1].period_start) for iid, pts in own.items()]
    peers_all = _ranks_at(db, level, latest_pairs) if level != "country" else {}
    peers_state = _ranks_at(db, "district", latest_pairs, state=region.state_id) if region.level == "district" else {}

    cards: list[dict] = []
    for ind in inds:
        meta = indicator_meta(ind)
        icov = cov.get(ind.id, {})
        pts = own.get(ind.id, [])
        card: dict = {"indicator": meta}
        if not pts:
            if level in icov:
                card["status"] = "no_data_for_region"
                card["reason"] = (f"{ind.short_name} is published for {LEVEL_PLURAL.get(level, level)}, but {ind.dataset.provider if ind.dataset else 'the source'} "
                                  f"reports no value for {region.name}" + (" (this district may have been created or renamed after the survey)." if level == "district" else "."))
                card["latest_period_label"] = period_label(icov[level]["last"], ind.granularity)
            elif not icov:
                continue
            else:
                card["status"] = "unavailable_at_level"
                card.update(_unavailable(ind, level, icov))
            cards.append(card)
            continue
        last = pts[-1]
        prev = pts[-2] if len(pts) > 1 else None
        attrs = last.attributes or {}
        card.update({
            "status": "available", "value": float(last.value), "period": last.period_start, "period_label": period_label(last.period_start, ind.granularity),
            "revision": attrs.get("revision"), "notes": [n for n in (attrs.get("territory_note"), attrs.get("boundary_note")) if n],
            "previous": None if prev is None else {"value": float(prev.value), "period_label": period_label(prev.period_start, ind.granularity),
                                                   "change": round(float(last.value) - float(prev.value), 4),
                                                   "change_pct": round(100 * (float(last.value) - float(prev.value)) / abs(float(prev.value)), 2) if prev.value else None},
            "series": [{"t": p.period_start, "label": period_label(p.period_start, ind.granularity), "value": float(p.value),
                        "revision": (p.attributes or {}).get("revision")} for p in pts],
        })
        peers = peers_all.get((ind.id, last.period_start), {})
        if region.id in peers and len(peers) > 1:
            card["rank"] = {"rank": _rank(peers, ind.higher_is)[region.id], "of": len(peers), "scope": LEVEL_PLURAL.get(level, level), "direction": ind.higher_is}
        sp = peers_state.get((ind.id, last.period_start), {})
        if region.id in sp and len(sp) > 1:
            card["state_rank"] = {"rank": _rank(sp, ind.higher_is)[region.id], "of": len(sp), "scope": "districts in the state", "direction": ind.higher_is}
        for key, src in (("national", national), ("parent", parent)):
            same = next((p for p in src.get(ind.id, []) if p.period_start == last.period_start), None)
            if same is not None:
                card[key] = {"value": float(same.value), "period_label": period_label(same.period_start, ind.granularity)}
        cards.append(card)

    by_cat: dict[str, list] = defaultdict(list)
    for c in cards:
        by_cat[c["indicator"]["category_id"]].append(c)
    state = db.get(Region, region.state_id) if region.state_id else None
    headline_ids = HEADLINE.get(level, [])
    headline = sorted([c for c in cards if c["indicator"]["id"] in headline_ids and c["status"] == "available"],
                      key=lambda c: headline_ids.index(c["indicator"]["id"]))
    district_note = None
    if level == "district":
        ddp = next(a for a in AVAILABILITY if a["key"] == "ddp")
        district_note = {"title": "District Domestic Product is not available", "detail": ddp["limitations"], "source": ddp["source"], "source_url": ddp["source_url"]}
    return {
        "region": {"id": region.id, "name": region.name, "level": region.level, "state_id": region.state_id, "state_name": state.name if state else None,
                   "area_km2": round(region.area_km2, 1) if region.area_km2 else None},
        "breadcrumbs": [{"id": "in", "name": "India", "level": "country"}] + ([{"id": state.id, "name": state.name, "level": "state"}] if state and state.id != region.id else [])
        + ([{"id": region.id, "name": region.name, "level": region.level}] if region.id != "in" else []),
        "headline": headline,
        "categories": [{"id": c["id"], "name": c["name"], "description": c["description"],
                        "available": sum(x["status"] == "available" for x in by_cat.get(c["id"], [])),
                        "cards": by_cat.get(c["id"], [])} for c in CATEGORIES],
        "district_note": district_note,
        "children": [{"id": r.id, "name": r.name} for r in db.query(Region).filter(Region.state_id == region.id, Region.level == "district").order_by(Region.name)]
        if region.level == "state" else [],
    }


# ------------------------------------------------------------------ sectors
def sectors(db: Session, region: Region, period: str | None = None) -> dict:
    ids = ["gva_total_current"] + [f"gva_{s}_current" for _, s, _, _ in INDUSTRIES] + ["share_primary", "share_secondary", "share_tertiary"]
    rows = db.execute(text(
        "SELECT indicator_id, period_start, value, attributes FROM dataset_records WHERE region_id = :r AND indicator_id = ANY(:ids) AND value IS NOT NULL"),
        {"r": region.id, "ids": ids}).all()
    by_period: dict[datetime, dict[str, tuple]] = defaultdict(dict)
    for r in rows:
        by_period[r.period_start][r.indicator_id] = (float(r.value), r.attributes or {})
    complete = sorted(p for p, v in by_period.items() if "share_primary" in v)
    if not complete:
        return {"region_id": region.id, "status": "unavailable", "periods": [],
                "reason": "Sector composition needs GSVA for every industry; MoSPI publishes it for India and states/UTs only, not districts."
                if region.level == "district" else "No complete industry breakdown is stored for this region."}
    start = complete[-1] if period is None else next((p for p in complete if period_label(p, "fiscal_year") == period), None)
    if start is None:
        return {"region_id": region.id, "status": "period_not_found", "periods": [period_label(p, "fiscal_year") for p in complete]}
    v = by_period[start]
    total = v["gva_total_current"][0]
    industries = [{"id": slug, "name": label, "sector": group, "value": v[f"gva_{slug}_current"][0], "share": round(100 * v[f"gva_{slug}_current"][0] / total, 2)}
                  for _, slug, label, group in INDUSTRIES if f"gva_{slug}_current" in v]
    nat = None
    if region.id != "in":
        nrows = db.execute(text("SELECT indicator_id, value FROM dataset_records WHERE region_id = 'in' AND period_start = :p AND indicator_id = ANY(:ids)"),
                           {"p": start, "ids": ["share_primary", "share_secondary", "share_tertiary"]}).all()
        nat = {r.indicator_id.removeprefix("share_"): float(r.value) for r in nrows} or None
    return {
        "region_id": region.id, "status": "ok", "period": start, "period_label": period_label(start, "fiscal_year"),
        "periods": [period_label(p, "fiscal_year") for p in complete], "unit": "₹ crore", "price_basis": "current", "base_year": "2011-12",
        "total_gva": total, "revision": v["gva_total_current"][1].get("revision"),
        "groups": [{"id": g, "label": SECTOR_GROUPS[g]["label"], "share": v[f"share_{g}"][0]} for g in ("primary", "secondary", "tertiary")],
        "industries": industries, "national_groups": nat,
        "history": [{"period_label": period_label(p, "fiscal_year"), **{g: by_period[p][f"share_{g}"][0] for g in ("primary", "secondary", "tertiary")}} for p in complete],
        "method": "Shares of total GSVA at current prices; primary = agriculture + mining, secondary = manufacturing + utilities + construction, tertiary = services.",
    }


# ------------------------------------------------------------------ observations
def observations(db: Session, ind: Indicator, *, region: str | None, level: str | None, state: str | None, start: datetime | None, end: datetime | None,
                 offset: int, limit: int) -> dict:
    where = """
        d.indicator_id = :i AND d.value IS NOT NULL AND (CAST(:rid AS text) IS NULL OR d.region_id = :rid)
        AND (CAST(:lvl AS text) IS NULL OR r.level = :lvl) AND (CAST(:st AS text) IS NULL OR r.state_id = :st OR r.id = :st)
        AND (CAST(:s AS timestamptz) IS NULL OR d.period_start >= :s) AND (CAST(:e AS timestamptz) IS NULL OR d.period_start <= :e)
    """
    params = {"i": ind.id, "rid": region, "lvl": level, "st": state, "s": start, "e": end, "off": offset, "lim": limit}
    total = db.scalar(text(f"SELECT count(*) FROM dataset_records d JOIN regions r ON r.id = d.region_id WHERE {where}"), params)
    rows = db.execute(text(
        f"""
        SELECT d.region_id, r.name, r.level, d.period_start, d.period_end, d.value, d.quality_flag, d.attributes, d.version_id
        FROM dataset_records d JOIN regions r ON r.id = d.region_id WHERE {where}
        ORDER BY r.level, r.name, d.period_start LIMIT :lim OFFSET :off
        """), params).all()
    return {"indicator": indicator_meta(ind), "total": int(total or 0), "items": [
        {"region_id": r.region_id, "region_name": r.name, "level": r.level, "period_start": r.period_start, "period_end": r.period_end,
         "period_label": period_label(r.period_start, ind.granularity), "value": float(r.value), "unit": ind.unit, "quality_flag": r.quality_flag,
         "status": ind.value_kind, "revision": (r.attributes or {}).get("revision"), "dataset_version_id": r.version_id,
         "notes": [n for n in ((r.attributes or {}).get("territory_note"), (r.attributes or {}).get("boundary_note")) if n]} for r in rows]}


# ------------------------------------------------------------------ comparison
def compare(db: Session, regions: list[Region], inds: list[Indicator], mode: str = "history") -> dict:
    """Align regions on each indicator and decide whether the comparison is valid.

    status ``ok``: comparable; ``caution``: comparable with disclosed differences; ``blocked``: not shown as a comparison.
    """
    cov = _coverage(db, [i.id for i in inds])
    panels = []
    for ind in inds:
        icov = cov.get(ind.id, {})
        reasons: list[str] = []
        cautions: list[str] = []
        info: list[str] = []  # reassurances about method; they do not change the status
        included, excluded = [], []
        for reg in regions:
            lvl = reg.level if reg.level in ("country", "state", "district") else "state"
            if lvl not in icov:
                excluded.append({"region_id": reg.id, "name": reg.name,
                                 "reason": f"{ind.short_name} is not published for {LEVEL_PLURAL.get(lvl, lvl)}; INDIQ does not substitute another level's figure."})
            else:
                included.append(reg)
        levels = {r.level for r in included}
        if ind.aggregation == "sum" and len(levels) > 1:
            reasons.append(f"{ind.short_name} is a total. Totals for {' and '.join(sorted(LEVEL_PLURAL.get(lv, lv) for lv in levels))} differ mainly because of "
                           "size; compare a per-capita, rate or share indicator instead.")
        series = _series_for(db, ind, included)
        with_data = [s for s in series if s["points"]]
        if len(with_data) < 2:
            reasons.append("Fewer than two of the selected regions have data for this indicator.")
        common = set.intersection(*[{p["period_label"] for p in s["points"]} for s in with_data]) if with_data else set()
        if len(with_data) >= 2 and not common:
            reasons.append("The selected regions have no reporting period in common.")
        latest_common = max(common, key=lambda lbl: next(p["t"] for p in with_data[0]["points"] if p["period_label"] == lbl)) if common else None
        if latest_common:
            revs = {next((p.get("revision") for p in s["points"] if p["period_label"] == latest_common), None) for s in with_data}
            revs.discard(None)
            if len(revs) > 1:
                cautions.append(f"In {latest_common} the figures are at different revision stages ({', '.join(sorted(revs))}); later revisions may change the gap.")
        notes = sorted({n for s in with_data for p in s["points"] for n in p.get("notes", [])})
        cautions += notes[:4]
        if ind.value_kind == "survey_estimate":
            cautions.append("Survey estimates carry sampling error; small differences between regions may not be statistically meaningful.")
        if ind.dataset_id == "niti-mpi-2023" and "district" in levels and len(levels) > 1:
            info.append("District and state MPI come from the same NITI Aayog report and method (NFHS unit data), so they are comparable.")
        if excluded and not reasons:
            cautions.append(f"{len(excluded)} region(s) left out: no figure at their level.")
        status = "blocked" if reasons else "caution" if cautions else "ok"
        latest = []
        if latest_common and status != "blocked":
            for s in with_data:
                p = next(p for p in s["points"] if p["period_label"] == latest_common)
                latest.append({"region_id": s["region_id"], "name": s["name"], "value": p["value"], "revision": p.get("revision")})
        panels.append({
            "indicator": indicator_meta(ind), "status": status, "reasons": reasons, "cautions": cautions, "notes": info, "excluded": excluded,
            "series": series if status != "blocked" else [], "latest_common_period": latest_common, "latest": latest,
            "disclosure": {"unit": ind.unit, "price_basis": ind.price_basis, "base_year": ind.base_year, "reference_period": ind.reference_period,
                           "value_kind": VALUE_KIND_LABEL.get(ind.value_kind, ind.value_kind), "methodology": ind.methodology, "source": ind.dataset.provider,
                           "source_url": ind.dataset.source_url},
        })
    cross = []
    families = defaultdict(list)
    for i in inds:
        families[i.comparability_key.split("_b20")[0]].append(i)
    for members in families.values():
        bases = {m.base_year for m in members if m.base_year}
        if len(bases) > 1:
            cross.append(f"{', '.join(m.short_name for m in members)} use different base years ({', '.join(sorted(bases))}); they are shown in separate panels and never on one axis.")
    result = {"regions": [{"id": r.id, "name": r.name, "level": r.level, "state_id": r.state_id} for r in regions], "mode": mode, "panels": panels, "cross_indicator_notes": cross}
    if mode == "sectors":
        result["sectors"] = _sector_compare(db, regions)
    return result


def _series_for(db: Session, ind: Indicator, regions: list[Region]) -> list[dict]:
    if not regions:
        return []
    rows = db.execute(text(
        "SELECT region_id, period_start, value, attributes FROM dataset_records WHERE indicator_id = :i AND region_id = ANY(:r) AND value IS NOT NULL ORDER BY period_start"),
        {"i": ind.id, "r": [r.id for r in regions]}).all()
    pts: dict[str, list] = defaultdict(list)
    for r in rows:
        a = r.attributes or {}
        pts[r.region_id].append({"t": r.period_start, "period_label": period_label(r.period_start, ind.granularity), "value": float(r.value),
                                 "revision": a.get("revision"), "notes": [n for n in (a.get("territory_note"), a.get("boundary_note")) if n]})
    return [{"region_id": r.id, "name": r.name, "level": r.level, "points": pts.get(r.id, [])} for r in regions]


def _sector_compare(db: Session, regions: list[Region]) -> dict:
    data = {r.id: sectors(db, r) for r in regions}
    ok = {rid: d for rid, d in data.items() if d.get("status") == "ok"}
    common = set.intersection(*[set(d["periods"]) for d in ok.values()]) if len(ok) >= 2 else set()
    if not common:
        return {"status": "blocked", "reason": "Sector composition is published for India and states/UTs only; at least two of the selected regions need a common year.",
                "excluded": [{"region_id": rid, "reason": d.get("reason") or "No complete industry breakdown."} for rid, d in data.items() if d.get("status") != "ok"]}
    latest = max(common, key=lambda lbl: int(lbl[:4]))
    rows = []
    for r in regions:
        if r.id in ok:
            d = sectors(db, r, latest)
            rows.append({"region_id": r.id, "name": r.name, "groups": d["groups"], "industries": d["industries"], "revision": d.get("revision")})
    return {"status": "ok", "period_label": latest, "rows": rows, "unit": "% of GSVA, current prices",
            "excluded": [{"region_id": rid, "reason": d.get("reason") or "No complete industry breakdown."} for rid, d in data.items() if d.get("status") != "ok"]}


# ------------------------------------------------------------------ availability matrix
def availability(db: Session) -> list[dict]:
    ids = sorted({i for a in AVAILABILITY for i in a["indicators"]})
    cov = _coverage(db, ids)
    grans = dict(db.execute(text("SELECT id, granularity FROM indicators WHERE id = ANY(:ids)"), {"ids": ids}).all())
    out = []
    for a in AVAILABILITY:
        live = {i: cov[i] for i in a["indicators"] if i in cov}
        levels: dict[str, int] = {}
        first = last = None
        records = 0
        for i, c in live.items():
            for lvl, s in c.items():
                levels[lvl] = max(levels.get(lvl, 0), s["regions"])
                records += s["records"]
                if first is None or s["first"] < first[1]:
                    first = (period_label(s["first"], grans[i]), s["first"])
                if last is None or s["last"] > last[1]:
                    last = (period_label(s["last"], grans[i]), s["last"])
        status = a["status"]
        if status in ("integrated", "partial") and not live:
            status = "not_ingested"  # integrated code path, but the source has not been ingested in this deployment
        out.append({**{k: v for k, v in a.items() if k != "status"}, "status": status,
                    "available_years": f"{first[0]} – {last[0]}" if first and last and first[0] != last[0] else (first[0] if first else None),
                    "regions_with_data": levels, "records": records,
                    "indicators_with_data": [i for i in a["indicators"] if i in live]})
    return out


# ------------------------------------------------------------------ national overview
def overview(db: Session) -> dict:
    inds = {i.id: i for i in econ_indicators(db)}

    def latest(iid: str, region: str = "in") -> dict | None:
        if iid not in inds:
            return None
        rows = db.execute(text(
            "SELECT period_start, value, attributes FROM dataset_records WHERE indicator_id = :i AND region_id = :r AND value IS NOT NULL ORDER BY period_start DESC LIMIT 2"),
            {"i": iid, "r": region}).all()
        if not rows:
            return None
        ind = inds[iid]
        cur, prev = rows[0], rows[1] if len(rows) > 1 else None
        return {"indicator": indicator_meta(ind), "value": float(cur.value), "period_label": period_label(cur.period_start, ind.granularity),
                "revision": (cur.attributes or {}).get("revision"),
                "previous": None if prev is None else {"value": float(prev.value), "period_label": period_label(prev.period_start, ind.granularity)}}

    kpis = [k for k in (latest("gdp_current_b2022"), latest("gdp_growth_real_b2022"), latest("gdp_current"), latest("gva_total_current"),
                        latest("plfs_ur"), latest("plfs_lfpr"), latest("plfs_lfpr_female"), latest("mpi_headcount"), latest("nfhs_hh_electricity"),
                        latest("nfhs_internet_women")) if k]

    def widest(iid: str) -> str | None:
        """Latest period with the widest state coverage (late reporters would otherwise shrink the 'latest' list)."""
        row = db.execute(text(
            """
            SELECT period_start, count(*) n FROM dataset_records d JOIN regions r ON r.id = d.region_id
            WHERE indicator_id = :i AND r.level = 'state' AND d.value IS NOT NULL GROUP BY 1 ORDER BY n DESC, period_start DESC LIMIT 1
            """), {"i": iid}).first()
        return period_label(row.period_start, inds[iid].granularity) if row else None

    def leaders(iid: str, n: int = 5) -> dict | None:
        if iid not in inds:
            return None
        d = distribution(db, inds[iid], "state", widest(iid))
        if d["status"] != "ok":
            return None
        return {"indicator": d["indicator"], "period_label": d["period_label"], "national": d["national"], "count": d["stats"]["count"],
                "top": d["items"][:n], "bottom": d["items"][-n:][::-1]}

    pc = None
    if "pc_nsdp_current" in inds and widest("pc_nsdp_current"):
        d = distribution(db, inds["pc_nsdp_current"], "state", widest("pc_nsdp_current"))
        pc = {"indicator": d["indicator"], "period_label": d["period_label"], "count": d["stats"]["count"], "items": d["items"], "stats": d["stats"]}
    nat_sectors = sectors(db, db.get(Region, "in")) if db.get(Region, "in") else None
    freshness = db.execute(text(
        """
        SELECT d.id, d.title, d.provider, d.last_ingested_at, d.temporal_end, d.record_count, d.source_url
        FROM datasets d WHERE d.id IN (SELECT DISTINCT dataset_id FROM indicators WHERE category_id IS NOT NULL) ORDER BY d.title
        """)).mappings().all()
    counts = db.execute(text(
        """
        SELECT r.level, count(DISTINCT d.region_id) FROM dataset_records d JOIN regions r ON r.id = d.region_id
        JOIN indicators i ON i.id = d.indicator_id WHERE i.category_id IS NOT NULL AND r.level IN ('state', 'district') GROUP BY 1
        """)).all()
    return {
        "kpis": kpis, "per_capita": pc, "growth": leaders("gdp_growth_real"), "unemployment": leaders("plfs_ur"), "poverty": leaders("mpi_headcount"),
        "sectors": nat_sectors, "datasets": [dict(r) for r in freshness], "coverage": {lvl: int(n) for lvl, n in counts},
        "indicator_count": len([i for i in inds.values() if i.category_id]),
        "notes": ["State estimates use base year 2011-12; India's headline GDP uses the new 2022-23 base. They are shown separately and never mixed.",
                  "District Domestic Product is not published in a machine-readable national series; district economics rely on NITI Aayog's MPI and Census 2011."],
    }
