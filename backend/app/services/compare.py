"""Comparison Studio engine: aligns regions x indicators and flags incomparability."""

from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.models import Indicator, Region
from app.services.series import is_station_indicator, series, summarise


def compare(db: Session, regions: list[Region], indicators: list[Indicator], start: datetime | None, end: datetime | None) -> dict:
    out = []
    levels = {r.level for r in regions}
    for ind in indicators:
        issues: list[str] = []
        rows = []
        for reg in regions:
            rid, note, pts = series(db, reg, ind, start, end)
            if not pts:
                issues.append(f"No {ind.short_name} data for {reg.name}" + (f": {note}" if note and rid is None else "."))
            rows.append({"region": reg, "resolved_region_id": rid, "note": note, "points": pts, "summary": summarise(pts)})
        resolved_levels = {r["resolved_region_id"] and db.get(Region, r["resolved_region_id"]).level for r in rows if r["resolved_region_id"]}
        if ind.aggregation == "sum" and not is_station_indicator(ind) and len(resolved_levels) > 1 and ind.unit != "mm":
            issues.append(f"{ind.short_name} is a total; comparing a {' and a '.join(sorted(resolved_levels))} mixes very different population bases.")
        if len(levels) > 1 and is_station_indicator(ind):
            issues.append("Regions are at different levels; station averages cover different numbers of monitors (see n in tooltips).")
        with_data = [r for r in rows if r["points"]]
        if len(with_data) >= 2:
            spans = [(r["points"][0]["t"], r["points"][-1]["t"]) for r in with_data]
            if max(s[0] for s in spans) > min(s[1] for s in spans):
                issues.append("Time coverage does not overlap across all regions.")
        comparable = len(with_data) >= 2 and not any("total" in i for i in issues)
        out.append({"indicator": ind, "comparable": comparable, "issues": issues, "series": rows})
    return {"regions": regions, "indicators": out, "start": start, "end": end, "generated_at": datetime.now(UTC)}
