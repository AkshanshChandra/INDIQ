"""Optional AI-assisted drafting (Gemini), for editors in the admin area.

The flow keeps the model away from anything it could invent:

1. INDIQ chooses data blocks from the editor's selection (indicators, regions) and resolves them with the controlled
   tools. Only these resolved values are shown to the model.
2. Gemini writes structured JSON: headline, SEO fields, key findings, sections (each pointing at block ids),
   limitations. It is told to use only the evidence, give the period and source of every figure and label analysis.
3. INDIQ assembles the Markdown, keeps only internal links it offered, and runs the figure check: figures not found in
   the evidence are listed for the editor.
4. The result is saved as a **draft** marked AI-assisted. It cannot be published until an editor confirms the review.

Without GEMINI_API_KEY these endpoints answer 503 ``ai_not_configured``; the rest of article management is unaffected.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.ai import grounding
from app.ai.gemini_client import get_provider
from app.ai.readonly import ai_session
from app.articles import blocks, render, service
from app.articles.catalogue import BY_SLUG
from app.core.config import get_settings
from app.models import Article, Indicator, Region

SYSTEM = """You are a data journalist writing for INDIQ, a public platform for India's official statistics.
Write in clear, neutral Indian English for curious general readers. Rules:
- Use ONLY figures that appear in the EVIDENCE. Never estimate, extrapolate or recall figures from memory. If something
  the topic needs is not in the evidence, say plainly that INDIQ does not have that data.
- Every figure you state must carry its period (for example 2023-24 or NFHS-5 (2019-21)) and, at least once per section,
  its source (publisher or dataset name as given in the evidence).
- Keep figures exactly as in the evidence (you may round to one decimal). Do not compute new ratios, multiples or totals.
- Separate observation from interpretation: write observations as facts with figures; write interpretation as
  "This suggests ..." or "One reading is ...", never as established cause and effect.
- Mention comparability limits given in the evidence (different periods, survey vs census, current vs constant prices).
- No sensational or clickbait headlines; the headline answers or poses the reader's real question.
- Do not write citations, URLs or references yourself. You may link to INDIQ pages only from ALLOWED_LINKS, in Markdown.
- Place charts by listing block ids in a section's "blocks"; each block id at most once.
"""

SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string", "description": "Headline, at most 90 characters"},
        "seo_title": {"type": "string", "description": "Search title, 30-60 characters, no site name"},
        "description": {"type": "string", "description": "Meta description, 120-155 characters"},
        "excerpt": {"type": "string", "description": "Standfirst: 1-2 sentences on what the reader will learn"},
        "tags": {"type": "array", "items": {"type": "string"}, "description": "3-6 short lowercase tags"},
        "keywords": {"type": "array", "items": {"type": "string"}, "description": "3-8 search phrases"},
        "key_findings": {"type": "array", "items": {"type": "string"}, "description": "3-5 factual observations with figures and periods"},
        "sections": {"type": "array", "items": {"type": "object", "properties": {
            "heading": {"type": "string"}, "paragraphs": {"type": "array", "items": {"type": "string"}},
            "blocks": {"type": "array", "items": {"type": "string"}}}, "required": ["heading", "paragraphs"]}},
        "limitations": {"type": "array", "items": {"type": "string"}, "description": "What the data cannot show"},
    },
    "required": ["title", "seo_title", "description", "excerpt", "tags", "key_findings", "sections", "limitations"],
}

SEO_SCHEMA = {
    "type": "object",
    "properties": {
        "seo_title": {"type": "string"}, "description": {"type": "string"}, "excerpt": {"type": "string"},
        "tags": {"type": "array", "items": {"type": "string"}}, "keywords": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["seo_title", "description", "tags", "keywords"],
}


class DraftError(ValueError):
    pass


def _levels(db: Session, iid: str) -> set[str]:
    from app.ai.tools import _levels_with_data  # noqa: PLC0415

    ind = db.get(Indicator, iid)
    return set(_levels_with_data(db, ind)) if ind else set()


def plan_blocks(db: Session, indicator_ids: list[str], region_ids: list[str], level: str = "state") -> list[dict]:
    regions = [db.get(Region, r) for r in region_ids]
    if any(r is None for r in regions):
        raise DraftError("Unknown region id.")
    inds = [db.get(Indicator, i) for i in indicator_ids]
    if any(i is None for i in inds) or not inds:
        raise DraftError("Choose 1 to 4 indicators that INDIQ stores.")
    sub = [r for r in regions if r.level != "country"]
    specs: list[dict] = []
    if len(sub) == 1:
        specs.append({"kind": "stats", "region": sub[0].id, "indicators": indicator_ids[:6]})
    if len(sub) >= 2:
        specs.append({"kind": "table", "regions": [r.id for r in sub[:8]], "indicators": indicator_ids[:4]})
    for ind in inds[:4]:
        lv = _levels(db, ind.id)
        if sub:
            specs.append({"kind": "line", "indicator": ind.id, "regions": [r.id for r in sub[:8]]})
        if len(sub) == 1 and sub[0].level == "state" and "district" in lv:
            specs.append({"kind": "map", "indicator": ind.id, "level": "district", "within": sub[0].id})
            specs.append({"kind": "bar", "indicator": ind.id, "level": "district", "within": sub[0].id, "limit": 10})
        elif not sub or len(sub) >= 2:
            use = level if level in lv else ("state" if "state" in lv else None)
            if use:
                specs.append({"kind": "bar", "indicator": ind.id, "level": use, "limit": 10})
                specs.append({"kind": "map", "indicator": ind.id, "level": use})
    return specs[:10]


def _allowed_links(db: Session, snaps: list[dict], region_ids: list[str]) -> dict[str, str]:
    links: dict[str, str] = {}
    for rid in list(dict.fromkeys([*region_ids, *(r["id"] for s in snaps for r in s.get("regions", []))]))[:12]:
        x = service._region_link(db, rid)  # noqa: SLF001
        if x:
            links[x["path"]] = f"{x['name']} profile"
    for s in snaps:
        for src in s.get("sources", []):
            links[f"/datasets/{src['dataset_id']}"] = src["dataset_title"]
    links.update({"/economy/states": "State economy", "/economy/compare": "Comparison studio", "/explore": "Interactive map", "/datasets": "All datasets"})
    return links


def _keep_links(text: str, allowed: dict[str, str]) -> str:
    return re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", lambda m: m.group(0) if m.group(2) in allowed else m.group(1), text)


def draft(db: Session, *, topic: str, category: str, brief: str, indicator_ids: list[str], region_ids: list[str], level: str, author: str) -> Article:
    if category not in BY_SLUG:
        raise DraftError(f"Unknown category '{category}'.")
    provider = get_provider(required=True)
    specs = plan_blocks(db, indicator_ids, region_ids, level)
    snaps: dict[str, tuple[dict, dict]] = {}
    skipped = []
    with ai_session() as rdb:
        for spec in specs:
            snap = blocks.resolve(rdb, spec)
            pts = [p for s in (snap.get("artifact") or {}).get("series", []) for p in s.get("points", [])]
            if not snap["ok"]:
                skipped.append({"block": spec["kind"], "error": snap["error"]})
            elif spec["kind"] == "line" and len(pts) < 3:
                skipped.append({"block": "line", "error": "Fewer than three observations: no trend to show."})
            else:
                snaps[f"B{len(snaps) + 1}"] = (spec, snap)
    if not snaps:
        raise DraftError("None of the selected data could be loaded: " + "; ".join(s["error"] for s in skipped[:3]))
    allowed = _allowed_links(db, [s for _, s in snaps.values()], region_ids)
    evidence = "\n".join(f"[{bid}] {blocks.KINDS[spec['kind']].label}: {blocks.evidence(snap)}" for bid, (spec, snap) in snaps.items())
    prompt = (f"TOPIC: {topic}\nCATEGORY: {BY_SLUG[category]['name']}\nEDITOR'S BRIEF: {brief or '(none)'}\n\n"
              f"ALLOWED_LINKS (path: page):\n" + "\n".join(f"{p}: {n}" for p, n in allowed.items())
              + f"\n\nEVIDENCE (data blocks you can place, by id):\n{evidence}\n\n"
              "Write the article as JSON. 3 to 6 sections, 2 to 4 paragraphs each, about 800 to 1200 words in total.")
    out = provider.generate_json(system=SYSTEM, prompt=prompt[:60000], schema=SCHEMA, temperature=0.3)
    known = {n for _, s in snaps.values() for n in s.get("numbers", [])}
    used: set[str] = set()
    parts = []
    findings = [f.strip() for f in out.get("key_findings") or [] if f.strip()][:6]
    if findings:
        parts.append(blocks.to_markdown({"kind": "findings", "title": "Key findings", "markdown": "\n".join(f"- {f}" for f in findings)}))
    for sec in out.get("sections") or []:
        parts.append(f"## {sec.get('heading', '').strip()}")
        parts += [_keep_links(p.strip(), allowed) for p in sec.get("paragraphs") or [] if p.strip()]
        for bid in sec.get("blocks") or []:
            if bid in snaps and bid not in used:
                used.add(bid)
                parts.append(blocks.to_markdown(snaps[bid][0]))
    rest = [bid for bid in snaps if bid not in used]
    if rest:
        parts.append("## The data")
        parts += [blocks.to_markdown(snaps[b][0]) for b in rest]
    lims = [x.strip() for x in out.get("limitations") or [] if x.strip()]
    if lims:
        parts.append("## Limitations of the data")
        parts.append("\n".join(f"- {_keep_links(x, allowed)}" for x in lims))
    body = "\n\n".join(parts) + "\n"
    check = grounding.check(" ".join([render.plain_text(body), out.get("excerpt", ""), out.get("description", "")]), known)
    a = service.create(db, {
        "title": (out.get("title") or topic).strip()[:200], "seo_title": (out.get("seo_title") or "").strip()[:120] or None,
        "description": (out.get("description") or "").strip()[:320], "excerpt": (out.get("excerpt") or "").strip(), "body": body,
        "category": category, "tags": [t[:48] for t in out.get("tags") or []][:6], "keywords": [k[:80] for k in out.get("keywords") or []][:8],
        "region_ids": region_ids, "author_name": author,
    }, author_default=author, snapshots={blocks.key_of(spec): snap for spec, snap in snaps.values()})
    a.ai_assisted = True
    a.ai_notes = {"model": get_settings().gemini_model, "generated_at": datetime.now(UTC).isoformat(), "topic": topic, "brief": brief,
                  "indicators": indicator_ids, "regions": region_ids, "unverified_figures": check["unmatched"], "figures_checked": check["checked"],
                  "skipped_blocks": skipped}
    return a


def suggest_seo(db: Session, a: Article) -> dict:
    """SEO title, meta description, standfirst and tags for an existing article (suggestions only; nothing is saved)."""
    provider = get_provider(required=True)
    text = render.plain_text(a.body)[:12000]
    prompt = (f"HEADLINE: {a.title}\nCATEGORY: {BY_SLUG.get(a.category, {}).get('name', a.category)}\nSTANDFIRST: {a.excerpt}\n\nARTICLE:\n{text}\n\n"
              "Suggest: seo_title (30-60 characters, no site name, no clickbait), description (120-155 characters, says what the reader learns; "
              "use only figures that appear in the article), excerpt (1-2 sentences), 3-6 lowercase tags and 3-8 search keywords people in India would type.")
    out = provider.generate_json(system="You are an SEO editor for a public-data publication. Be accurate and plain; never add facts.", prompt=prompt,
                                 schema=SEO_SCHEMA, temperature=0.2)
    known = {float(m.replace(",", "")) for m in re.findall(r"\d[\d,]*\.?\d*", text) if m.replace(",", "").replace(".", "", 1).isdigit()}
    known |= {n for s in a.data_snapshots.values() for n in s.get("numbers", [])}
    chk = grounding.check(f"{out.get('description', '')} {out.get('excerpt', '')} {out.get('seo_title', '')}", known)
    return {"seo_title": (out.get("seo_title") or "")[:120], "description": (out.get("description") or "")[:320], "excerpt": out.get("excerpt") or "",
            "tags": [t.lower()[:48] for t in out.get("tags") or []][:6], "keywords": [k[:80] for k in out.get("keywords") or []][:8],
            "unverified_figures": chk["unmatched"]}
