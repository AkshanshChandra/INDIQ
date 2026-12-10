"""Report planning: understand the request, then resolve it against what INDIQ actually stores.

1. Interpretation. With Gemini configured, the request is parsed into a fixed JSON schema (title, regions, report
   type, depth, period, topics). Without it, simple rules are used (region names found in the text, keywords, years).
   User-supplied options (regions, type, depth, years, sections) always take precedence.
2. Resolution (deterministic, no AI). Region names become region ids through the same search the analyst uses;
   template indicators are kept only where INDIQ has data at the needed level; everything else is listed as missing.

The plan is shown to the user before generation and is re-resolved on the server when they confirm it.
"""

from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, Field, field_validator
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.ai.gemini_client import get_provider
from app.ai.llm import AIError
from app.ai.tools import _levels_with_data, value_kind
from app.core.logging import get_logger
from app.models import Indicator, Region
from app.reports.catalogue import DEFAULT_SECTIONS, DEPTH_INDICATORS, KEYWORDS, REPORT_TYPES, SECTION_LABEL, SECTIONS, TEMPLATES
from app.services.search import search as search_service

log = get_logger("reports.planner")
MAX_REGIONS = 6


class ReportOptions(BaseModel):
    """What the user asked for. Free text plus optional explicit choices (which win over interpretation)."""

    request: str = Field(default="", max_length=1500)
    title: str | None = Field(default=None, max_length=160)
    report_type: str | None = None
    depth: str | None = None
    region_ids: list[str] = Field(default_factory=list, max_length=MAX_REGIONS)
    district_breakdown: bool | None = None
    indicator_ids: list[str] = Field(default_factory=list, max_length=12)
    start_year: int | None = Field(default=None, ge=1990, le=2100)
    end_year: int | None = Field(default=None, ge=1990, le=2100)
    sections: list[str] = Field(default_factory=list, max_length=len(SECTIONS))

    @field_validator("report_type")
    @classmethod
    def _type(cls, v: str | None) -> str | None:
        if v and v not in REPORT_TYPES:
            raise ValueError(f"report_type must be one of {', '.join(REPORT_TYPES)}")
        return v

    @field_validator("depth")
    @classmethod
    def _depth(cls, v: str | None) -> str | None:
        if v and v not in DEPTH_INDICATORS:
            raise ValueError("depth must be summary, standard or detailed")
        return v

    @field_validator("sections")
    @classmethod
    def _sections(cls, v: list[str]) -> list[str]:
        bad = [s for s in v if s not in SECTIONS]
        if bad:
            raise ValueError(f"unknown sections: {', '.join(bad)}")
        return v


INTERPRET_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "regions": {"type": "array", "items": {"type": "string"}, "description": "Place names as written: 'India', state or district names"},
        "district_breakdown": {"type": "boolean", "description": "True if the user wants district-wise analysis within a state"},
        "report_type": {"type": "string", "enum": list(REPORT_TYPES)},
        "depth": {"type": "string", "enum": list(DEPTH_INDICATORS)},
        "start_year": {"type": "integer"}, "end_year": {"type": "integer"},
        "topics": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["title", "regions", "report_type", "depth"],
}
INTERPRET_SYSTEM = ("You turn a request for a report on India's public data into structured fields. Extract only what the request says; "
                    "do not add regions or years that are not mentioned. Return JSON only.")


def _rules(db: Session, req: str) -> dict:
    low = req.lower()
    names = []
    if re.search(r"\b(india|national|all.india|country)\b", low):
        names.append("India")
    for (name,) in db.execute(text("SELECT name FROM regions WHERE level = 'state' ORDER BY length(name) DESC")):
        if re.search(r"\b" + re.escape(name.lower()) + r"\b", low) and name not in names:
            names.append(name)
    rtype = next((t for t, words in KEYWORDS if any(w in low for w in words)), "standard")
    if re.search(r"\b(compare|comparison|versus|vs\.?)\b", low) and len(names) > 1:
        rtype = "comparison" if rtype == "standard" else rtype
    depth = "detailed" if re.search(r"detailed|comprehensive|in-depth|research", low) else "summary" if re.search(r"brief|summary|short|executive", low) else None
    years = [int(y) for y in re.findall(r"\b(20\d{2}|19\d{2})\b", low)]
    last_n = re.search(r"last (\d{1,2}) years", low)
    months = re.search(r"last (\d{1,2}) months|past (\d{1,2}) months|last year", low)
    return {"title": None, "regions": names, "district_breakdown": bool(re.search(r"district", low)), "report_type": rtype, "depth": depth,
            "start_year": min(years) if years else None, "end_year": max(years) if len(years) > 1 else None,
            "last_n_years": int(last_n.group(1)) if last_n else None, "last_n_months": _months(months), "interpreter": "rules"}


def _months(m: re.Match | None) -> int | None:
    if m is None:
        return None
    return 12 if m.group(0) == "last year" else int(m.group(1) or m.group(2))


def interpret(db: Session, req: str) -> dict:
    if not req.strip():
        return {"interpreter": "form", "regions": []}
    provider = get_provider(required=False)
    if provider is not None:
        try:
            data = provider.generate_json(system=INTERPRET_SYSTEM, prompt=f"Request: {req.strip()[:1500]}", schema=INTERPRET_SCHEMA, temperature=0.0)
            data["interpreter"] = "gemini"
            last_n = re.search(r"last (\d{1,2}) years", req.lower())
            data["last_n_years"] = int(last_n.group(1)) if last_n else None
            data["last_n_months"] = _months(re.search(r"last (\d{1,2}) months|past (\d{1,2}) months|last year", req.lower()))
            return data
        except AIError as exc:
            log.info("reports.interpret_fallback", code=exc.code)
    return _rules(db, req)


def _resolve_region(db: Session, name: str) -> Region | None:
    if not isinstance(name, str) or not name.strip():
        return None
    if name.strip().lower() in ("india", "all india", "all-india", "national", "country"):
        return db.get(Region, "in")
    for hit in search_service(db, name, limit=5)["regions"]:
        r = db.get(Region, hit["id"])
        if r is not None and r.level in ("state", "district", "country"):
            return r
    return None


def build_plan(db: Session, opts: ReportOptions) -> dict:
    """Interpret (unless the user specified everything) and resolve into a concrete, checkable plan."""
    parsed = interpret(db, opts.request) if (opts.request and not opts.region_ids) or (opts.request and not opts.report_type) else {"interpreter": "form"}
    rtype = opts.report_type or parsed.get("report_type") or "standard"
    if rtype not in REPORT_TYPES:
        rtype = "standard"
    template, default_depth = REPORT_TYPES[rtype]
    depth = opts.depth or (parsed.get("depth") if parsed.get("depth") in DEPTH_INDICATORS else None) or default_depth
    warnings: list[str] = []

    regions: list[Region] = []
    if opts.region_ids:
        for rid in opts.region_ids:
            r = db.get(Region, str(rid).lower()[:80])
            if r is None or r.level not in ("country", "state", "district"):
                warnings.append(f"Region '{rid}' is not a country, state or district in INDIQ and was left out.")
            elif r not in regions:
                regions.append(r)
    else:
        for name in (parsed.get("regions") or [])[:MAX_REGIONS + 2]:
            r = _resolve_region(db, name)
            if r is None:
                warnings.append(f"'{name}' was not recognised as an Indian state, district or 'India'.")
            elif r not in regions:
                regions.append(r)
    regions = regions[:MAX_REGIONS]
    if not regions:
        regions = [db.get(Region, "in")]
        warnings.append("No region was recognised in the request, so the report covers India as a whole.")

    breakdown = opts.district_breakdown if opts.district_breakdown is not None else bool(parsed.get("district_breakdown"))
    breakdown = breakdown and len(regions) == 1 and regions[0].level == "state"
    comparison = len(regions) > 1 or rtype == "comparison"
    if rtype == "comparison" and len(regions) < 2:
        warnings.append("A comparison needs at least two regions; this report covers one region.")
        comparison = False

    end_year = opts.end_year or parsed.get("end_year")
    start_year = opts.start_year or parsed.get("start_year")
    if parsed.get("last_n_years") and not opts.start_year:
        from datetime import UTC, datetime

        end_year = end_year or datetime.now(UTC).year
        start_year = end_year - int(parsed["last_n_years"])
    if parsed.get("last_n_months") and not opts.start_year:
        from datetime import UTC, datetime, timedelta

        since = datetime.now(UTC) - timedelta(days=int(parsed["last_n_months"]) * 30.44)
        start_year, end_year = since.year, end_year or datetime.now(UTC).year
        warnings.append(f"Requested window: the last {parsed['last_n_months']} months (from {since:%b %Y}). Annual statistics in this window are shown by year.")
    if start_year and end_year and start_year > end_year:
        start_year, end_year = end_year, start_year

    # indicators: explicit list, else the template for the regions' level(s)
    levels = sorted({"district" if breakdown else r.level for r in regions}, key=["country", "state", "district"].index)
    wanted: list[str] = list(dict.fromkeys(opts.indicator_ids)) if opts.indicator_ids else []
    if not wanted:
        for lv in levels:
            wanted += [i for i in TEMPLATES[template][lv] if i not in wanted]
        if breakdown:  # district-wise reports also describe the state itself
            wanted = [i for i in TEMPLATES[template]["state"] if i not in wanted][:3] + wanted
    limit = DEPTH_INDICATORS[depth]
    indicators, missing = [], []
    for iid in wanted:
        ind = db.get(Indicator, iid)
        if ind is None:
            missing.append({"indicator": iid, "reason": "Not stored in INDIQ."})
            continue
        have = _levels_with_data(db, ind)
        need = [r.level for r in regions] + (["district"] if breakdown else [])
        ok = [lv for lv in dict.fromkeys(need) if lv in have]
        if not ok:
            missing.append({"indicator": ind.name, "reason": f"Not published for {', '.join(dict.fromkeys(need))} (available for: {', '.join(have) or 'none'})."})
            continue
        status = "available" if len(ok) == len(set(need)) else "partial"
        indicators.append({"id": ind.id, "name": ind.name, "unit": ind.unit, "dataset_id": ind.dataset_id, "publisher": ind.dataset.provider,
                           "value_kind": value_kind(ind), "levels": ok, "status": status,
                           "note": None if status == "available" else f"Available for {', '.join(ok)} only."})
    if len(indicators) > limit:
        indicators = indicators[:limit]
    if not indicators:
        warnings.append("None of the requested indicators are stored for these regions; the report cannot be generated.")
    if any(i["dataset_id"] == "cpcb-aqi-realtime" for i in indicators):
        first = db.scalar(text("SELECT min(period_start) FROM dataset_records WHERE indicator_id = 'aqi'"))
        if first is not None:
            warnings.append(f"Air-quality history in INDIQ starts on {first:%d %b %Y} (when polling began); earlier periods cannot be covered.")
    sections = [s for s in (opts.sections or DEFAULT_SECTIONS[depth]) if s in SECTIONS]
    if not comparison and "comparison" in sections:
        sections.remove("comparison")
    if (breakdown or depth == "detailed") and "distribution" not in sections:
        sections.insert(sections.index("key_findings") if "key_findings" in sections else len(sections), "distribution")
    for must in ("executive_summary", "limitations", "sources"):
        if must not in sections:
            sections.append(must) if must != "executive_summary" else sections.insert(0, must)

    scope = ", ".join(r.name for r in regions) + (" (district-wise)" if breakdown else "")
    period = f"{start_year}–{end_year}" if start_year and end_year else f"from {start_year}" if start_year else f"to {end_year}" if end_year else "All stored periods"
    title = (opts.title or parsed.get("title") or "").strip() or f"{TEMPLATES[template]['label']}: {scope}"
    datasets = {}
    for i in indicators:
        datasets.setdefault(i["dataset_id"], {"id": i["dataset_id"], "publisher": i["publisher"]})
    return {
        "title": title[:160], "report_type": rtype, "template": template, "depth": depth, "category": "comparison" if comparison else TEMPLATES[template]["category"],
        "regions": [{"id": r.id, "name": r.name, "level": r.level} for r in regions], "district_breakdown": breakdown, "comparison": comparison,
        "start_year": start_year, "end_year": end_year, "period_label": period, "scope_label": scope[:240],
        "indicators": indicators, "missing": missing, "datasets": list(datasets.values()),
        "sections": [{"id": s, "label": SECTION_LABEL[s]} for s in sections], "warnings": warnings,
        "interpreter": parsed.get("interpreter", "form"), "narrative": "gemini" if get_provider(required=False) is not None else "data_only",
        "ready": bool(indicators),
    }


def options_from_plan(plan: dict[str, Any]) -> ReportOptions:
    """The explicit options that reproduce a plan (sent back by the client to confirm)."""
    return ReportOptions(title=plan.get("title"), report_type=plan.get("report_type"), depth=plan.get("depth"),
                         region_ids=[r["id"] for r in plan.get("regions", [])], district_breakdown=plan.get("district_breakdown"),
                         indicator_ids=[i["id"] for i in plan.get("indicators", [])], start_year=plan.get("start_year"), end_year=plan.get("end_year"),
                         sections=[s["id"] for s in plan.get("sections", [])])
