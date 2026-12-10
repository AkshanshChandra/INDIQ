"""Report narrative.

With Gemini, the narrative is requested as structured output (a fixed JSON schema) from the computed facts only, then
every sentence is put through the figure check: sentences with figures that cannot be traced to the retrieved data are
removed and the count is disclosed in the report. Without Gemini (or if it fails), a data-only writer produces plain,
factual sentences directly from the same facts, and the report says so.
"""

from __future__ import annotations

import json
from typing import Any

from app.ai import grounding
from app.ai.llm import AIError, LLMProvider
from app.core.logging import get_logger

log = get_logger("reports.writer")

NARRATIVE_SCHEMA = {
    "type": "object",
    "properties": {
        "executive_summary": {"type": "string"},
        "introduction": {"type": "string"},
        "regional_overview": {"type": "string"},
        "indicator_analysis": {"type": "array", "items": {"type": "object", "properties": {"indicator_id": {"type": "string"}, "text": {"type": "string"}},
                                                          "required": ["indicator_id", "text"]}},
        "comparison": {"type": "string"},
        "distribution": {"type": "string"},
        "key_findings": {"type": "array", "items": {"type": "string"}},
        "conclusions": {"type": "string"},
        "limitations": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["executive_summary", "key_findings", "conclusions", "limitations", "indicator_analysis"],
}
SYSTEM = """You write sections of a professional research report on India's public data for INDIQ (India, Decoded.).
Rules: use ONLY the facts provided (JSON). Do not add figures, years, rankings or claims that are not in the facts; do not use
outside knowledge. State each figure with its period and its nature (official estimate, survey estimate, census count,
observed measurement, or calculated by INDIQ). Correlation is not causation. Where facts are missing or a comparison is
'blocked', say so plainly. Tone: neutral, precise, British English spelling, Indian number grouping (₹3,47,903; ₹51.01 lakh crore).
Paragraphs of 2-5 sentences. No Markdown, no bullet characters inside strings. Return JSON only."""
DEPTH_WORDS = {"summary": "short (executive summary about 100 words; each indicator 1-2 sentences; 4 key findings)",
               "standard": "standard (executive summary about 160 words; each indicator 2-4 sentences; 5-6 key findings)",
               "detailed": "detailed (executive summary about 220 words; each indicator 3-6 sentences; 6-8 key findings)"}


def fmt_num(v: float | None, unit: str = "") -> str:
    if v is None:
        return "n/a"
    a = abs(v)
    if unit == "₹ crore" and a >= 1e5:
        return f"₹{v / 1e5:,.2f} lakh crore"
    if unit in ("₹", "₹ crore"):
        return f"₹{indian(v)}" + (" crore" if unit == "₹ crore" else "")
    if unit == "%":
        return f"{v:.1f}%" if a < 100 else f"{v:,.0f}%"
    text = indian(v) if a >= 1000 else (f"{v:.3f}".rstrip("0").rstrip(".") if a < 1 else f"{v:.2f}".rstrip("0").rstrip(".") if a < 100 else f"{v:,.0f}")
    return f"{text} {unit}".strip() if unit not in ("index",) else text


def indian(v: float) -> str:
    """Indian digit grouping: 1,23,45,678."""
    neg = v < 0
    n = round(abs(v)) if abs(v) >= 100 else round(abs(v), 2)
    s = f"{n:.0f}" if isinstance(n, int) or float(n).is_integer() else f"{n}"
    whole, _, frac = s.partition(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        whole = ",".join(parts + [tail])
    return ("-" if neg else "") + whole + (f".{frac}" if frac else "")


def _rank_phrase(r: dict) -> str:
    rk = r.get("rank")
    if not rk:
        return ""
    return f" {_at(rk['period']).capitalize()} it ranked {ordinal(rk['position_highest_first'])} highest of {rk['of']} {rk['scope']} with data."


def _at(period: str) -> str:
    return ("at " if ":" in period and " to " not in period else "for " if " to " in period else "in ") + period


def _kind(k: str) -> str:
    return k[:1].lower() + k[1:] if not k.startswith(("Derived by INDIQ", "INDIQ")) else k


def ordinal(n: int) -> str:
    return f"{n}{'th' if 11 <= n % 100 <= 13 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def data_only(facts: dict, depth: str) -> dict:
    """Factual sentences built directly from the facts (no AI)."""
    analysis, findings = [], []
    for ind in facts["indicators"]:
        sentences = []
        for r in ind["regions"]:
            if r["status"] != "ok":
                sentences.append(f"{ind['name']} is not available for {r['region']}: {r.get('note') or 'no stored observations'}.")
                continue
            latest = r["latest"]
            s = f"{ind['name']} for {r['region']} was {fmt_num(latest['value'], ind['unit'])} {_at(latest['period'])} ({_kind(ind['value_kind'])})."
            if r.get("change_pct") is not None and r.get("first") and r["first"]["period"] != latest["period"]:
                s += (f" That is {r['change_pct']:+.1f}% compared with {fmt_num(r['first']['value'], ind['unit'])} {_at(r['first']['period'])}"
                      + (f"; compound annual growth {r['cagr_pct']:.1f}% (calculated by INDIQ)" if r.get("cagr_pct") is not None else " (calculated by INDIQ)") + ".")
            s += _rank_phrase(r)
            sentences.append(s)
            if len(findings) < {"summary": 4, "standard": 6, "detailed": 8}[depth]:
                findings.append(s)
        d = ind.get("distribution")
        if d and depth != "summary":
            sm = d["summary"]
            sentences.append(f"Across {d['coverage']['with_data']} {d['level']}s" + (f" of {d['within']}" if d.get("within") else "")
                             + f" in {d['period']}, values range from {fmt_num(sm['min'], ind['unit'])} to {fmt_num(sm['max'], ind['unit'])} "
                             f"(median {fmt_num(sm['median'], ind['unit'])}).")
        analysis.append({"indicator_id": ind["id"], "text": " ".join(sentences)})
    comp = []
    for c in facts.get("comparisons", []):
        if c["status"] == "blocked":
            comp.append(f"{c['indicator']}: not compared ({'; '.join(c['reasons'])}).")
        elif c.get("latest"):
            vals = "; ".join(f"{x['region']} {fmt_num(x['value'], c.get('unit', ''))}" for x in c["latest"])
            comp.append(f"{c['indicator']} ({c.get('latest_common_period') or 'latest'}): {vals}." + (f" Caution: {c['cautions'][0]}" if c.get("cautions") else ""))
    lim = [f"{m['indicator']}: {m['reason']}" for m in facts.get("unavailable", [])][:8]
    regions = ", ".join(facts["regions"])
    return {
        "executive_summary": f"This report summarises official statistics stored in INDIQ for {regions} ({facts['period']}). "
                             + " ".join(findings[:3]),
        "introduction": f"The report covers {len(facts['indicators'])} indicators for {regions}. Values are reproduced as published; changes, growth rates, "
                        "ranks and distributions are calculated by INDIQ from the stored observations.",
        "regional_overview": _overview(facts),
        "indicator_analysis": analysis,
        "comparison": " ".join(comp),
        "distribution": "",
        "key_findings": findings,
        "conclusions": "The figures above are descriptive. Differences between regions reflect the published statistics for the stated periods and "
                       "should be read with the limitations below.",
        "limitations": lim,
    }


def _overview(facts: dict) -> str:
    """One sentence per region listing its latest values (the analysis section has the detail)."""
    by_region: dict[str, list[str]] = {}
    for ind in facts["indicators"]:
        for r in ind["regions"]:
            if r["status"] == "ok":
                by_region.setdefault(r["region"], []).append(f"{ind['name'].split(',')[0].split(' (')[0]} {fmt_num(r['latest']['value'], ind['unit'])} "
                                                             f"({r['latest']['period']})")
    return " ".join(f"Latest figures for {reg}: {'; '.join(items[:8])}." for reg, items in by_region.items())


def _facts_for_prompt(facts: dict) -> str:
    slim = json.loads(json.dumps(facts, default=str))
    for ind in slim["indicators"]:
        d = ind.get("distribution")
        if d:
            d["top"] = [{"name": x["name"], "value": x["value"]} for x in d["top"]]
            d["bottom"] = [{"name": x["name"], "value": x["value"]} for x in d["bottom"]]
    return json.dumps(slim, ensure_ascii=False)[:60000]


def write(provider: LLMProvider | None, facts: dict, depth: str, known: set[float]) -> tuple[dict, str, int, str | None]:
    """Return (narrative, source 'gemini'|'data_only', sentences removed by the figure check, fallback reason)."""
    if provider is None:
        return data_only(facts, depth), "data_only", 0, "Gemini is not configured on this server."
    prompt = (f"Report: {facts['title']}\nScope: {facts['scope']}\nPeriod: {facts['period']}\nLength: {DEPTH_WORDS[depth]}\n\n"
              f"Facts (the only permitted source):\n{_facts_for_prompt(facts)}")
    try:
        data = provider.generate_json(system=SYSTEM, prompt=prompt, schema=NARRATIVE_SCHEMA, temperature=0.2)
    except AIError as exc:
        log.warning("reports.narrative_fallback", code=exc.code)
        return data_only(facts, depth), "data_only", 0, f"The AI narrative could not be generated ({exc.message})"
    if not isinstance(data, dict) or not isinstance(data.get("executive_summary"), str):
        return data_only(facts, depth), "data_only", 0, "The AI returned an unusable narrative."
    removed = 0

    def clean(text: Any) -> str:
        nonlocal removed
        if not isinstance(text, str):
            return ""
        out, n = grounding.strip_unverified_sentences(text.strip()[:4000], known)
        removed += n
        return out

    valid_ids = {i["id"] for i in facts["indicators"]}
    narrative = {k: clean(data.get(k)) for k in ("executive_summary", "introduction", "regional_overview", "comparison", "distribution", "conclusions")}
    narrative["indicator_analysis"] = [{"indicator_id": x["indicator_id"], "text": clean(x.get("text"))} for x in data.get("indicator_analysis", [])
                                       if isinstance(x, dict) and x.get("indicator_id") in valid_ids][:20]
    narrative["key_findings"] = [t for t in (clean(x) for x in data.get("key_findings", [])[:10]) if t]
    narrative["limitations"] = [t for t in (clean(x) for x in data.get("limitations", [])[:10]) if t]
    if not narrative["executive_summary"]:
        fallback = data_only(facts, depth)
        narrative["executive_summary"] = fallback["executive_summary"]
    return narrative, "gemini", removed, None
