"""Report data: retrieved through the analyst's tools, analysed in Python.

Nothing here queries tables directly: every value comes from ``app.ai.tools`` (the same validated, read-only,
source-tracked functions the chat uses), so reports and answers share one analytical engine and one citation trail.
"""

from __future__ import annotations

from typing import Any

from app.ai.tools import ToolContext, execute
from app.models import Region


def _peer_scope(ctx: ToolContext, plan: dict, regions: list[dict], spec: dict) -> dict | None:
    """Ranking scope: districts of the state (district-wise reports or a district), else all states."""
    station = spec["dataset_id"] == "cpcb-aqi-realtime"
    if plan.get("district_breakdown"):
        level, within = "district", regions[0]["id"]
    elif any(r["level"] == "district" for r in regions):
        d = ctx.db.get(Region, next(r["id"] for r in regions if r["level"] == "district"))
        level, within = "district", d.state_id if d else None
    else:
        level, within = "state", None
    if not station and level not in spec["levels"] and not (level == "state" and "state" in spec["levels"]):
        return None
    args = {"indicator_id": spec["id"], "level": level, "order": "highest", "limit": 40}
    if within:
        args["within_state"] = within
    return args


def _fmt_period_window(plan: dict) -> dict:
    args: dict[str, Any] = {}
    if plan.get("start_year"):
        args["start"] = str(plan["start_year"])
    if plan.get("end_year"):
        args["end"] = str(plan["end_year"])
    return args


def gather(ctx: ToolContext, plan: dict, check_cancel) -> dict:  # noqa: ANN001
    """Return facts for the writer and the PDF: per indicator, per region values, trends, ranks and distributions."""
    regions = plan["regions"]
    window = _fmt_period_window(plan)
    facts: dict[str, Any] = {"title": plan["title"], "scope": plan["scope_label"], "period": plan["period_label"],
                             "regions": [r["name"] for r in regions], "indicators": [], "comparisons": [], "unavailable": list(plan.get("missing", []))}
    charts: list[dict] = []
    for spec in plan["indicators"]:
        check_cancel()
        iid = spec["id"]
        item: dict[str, Any] = {"id": iid, "name": spec["name"], "unit": spec["unit"], "value_kind": spec["value_kind"], "publisher": spec["publisher"],
                                "regions": [], "distribution": None, "notes": []}
        line_series = []
        granularity = None
        for r in regions:
            if r["level"] not in spec["levels"] and not (iid in ("aqi",) or spec["dataset_id"] == "cpcb-aqi-realtime"):
                item["regions"].append({"region": r["name"], "status": "unavailable", "note": f"Not published for this region's level ({r['level']})."})
                continue
            before = len(ctx.artifacts)
            res = execute(ctx, "get_time_series", {"region_id": r["id"], "indicator_id": iid, **window})
            if not res["ok"]:
                item["regions"].append({"region": r["name"], "status": "unavailable", "note": res["error"]})
                continue
            out = res["result"]
            if not out.get("points"):
                item["regions"].append({"region": r["name"], "status": "no_data", "note": out.get("note")})
                continue
            st = out["stats"]
            item["regions"].append({"region": r["name"], "region_id": r["id"], "status": "ok", "latest": st.get("latest"), "first": st.get("first"),
                                    "change": st.get("change"), "change_pct": st.get("change_pct"), "cagr_pct": st.get("cagr_pct"),
                                    "trend_per_year": st.get("trend_per_year"), "observations": st.get("observations"), "min": st.get("min"), "max": st.get("max"),
                                    "note": out.get("note") or out.get("station_note"), "aggregation": out.get("aggregation")})
            for a in ctx.artifacts[before:]:
                if a["type"] == "line":
                    line_series += a["series"]
                    granularity = a.get("granularity")
            del ctx.artifacts[before:]
        if line_series and any(len(s["points"]) > 1 for s in line_series):
            charts.append({"kind": "line", "indicator": iid, "title": spec["name"], "unit": spec["unit"], "series": line_series, "granularity": granularity,
                           "caption": f"{spec['value_kind']}. Source: {spec['publisher']}."})
        # where do these regions stand among their peers?
        args = _peer_scope(ctx, plan, regions, spec)
        if args is not None:
            before = len(ctx.artifacts)
            res = execute(ctx, "rank_regions", args)
            if res["ok"]:
                rr = res["result"]
                ranks = {x["region_id"]: x["rank_highest_first"] for x in rr["results"]}
                for reg in item["regions"]:
                    if reg.get("region_id") in ranks:  # the rank is for the distribution's period, which may differ from the region's latest
                        reg["rank"] = {"position_highest_first": ranks[reg["region_id"]], "of": rr["coverage"]["with_data"], "period": rr["period"],
                                       "scope": f"{rr['level']}s" + (f" of {rr['within_state']}" if rr["within_state"] else "")}
                item["distribution"] = {"level": rr["level"], "within": rr["within_state"], "period": rr["period"], "summary": rr["summary"],
                                        "coverage": rr["coverage"], "top": rr["results"][:5], "bottom": rr["results"][-5:][::-1], "note": rr.get("note"),
                                        "india": rr.get("india_same_period"), "higher_is": rr["indicator"]["higher_is"]}
                highlight = [r["id"] for r in regions]
                charts.append({"kind": "bar", "indicator": iid, "title": f"{spec['name']}: ranking of {rr['level']}s" + (f" in {rr['within_state']}" if rr["within_state"] else "") + f", {rr['period']}",
                               "unit": spec["unit"], "period": rr["period"], "items": [{"id": x["region_id"], "label": x["name"], "value": x["value"]} for x in rr["results"][:15]],
                               "highlight": highlight, "caption": f"{rr['period']}. {rr['coverage']['with_data']} of {rr['coverage']['total']} with data. Source: {spec['publisher']}."})
                maps = [a for a in ctx.artifacts[before:] if a["type"] == "map"]
                if maps:
                    charts.append({"kind": "map", "indicator": iid, **maps[0], "highlight": highlight,
                                   "title": f"{spec['name']}: map of {rr['level']}s" + (f" in {rr['within_state']}" if rr["within_state"] else "") + f", {rr['period']}"})
            del ctx.artifacts[before:]
        facts["indicators"].append(item)
    if plan.get("comparison") and len(regions) > 1:
        ids = [r["id"] for r in regions]
        groups = [plan["indicators"][k:k + 4] for k in range(0, len(plan["indicators"]), 4)]
        for g in groups:
            check_cancel()
            res = execute(ctx, "compare_regions", {"region_ids": ids, "indicator_ids": [i["id"] for i in g], **window})
            if res["ok"]:
                for p in res["result"]["panels"]:
                    facts["comparisons"].append({"indicator": p["indicator"]["name"], "unit": p["indicator"]["unit"], "status": p["status"], "reasons": p.get("reasons", []),
                                                 "cautions": p.get("cautions", []), "latest_common_period": p.get("latest_common_period"), "latest": p.get("latest", [])})
            ctx.artifacts.clear()
    return {"facts": facts, "charts": charts}
