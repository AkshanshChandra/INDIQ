"""Data blocks: charts, maps, tables, statistical highlights and dataset citations inside an article.

An editor writes a fenced block in the Markdown body, one ``key: value`` per line (lists are comma-separated)::

    ```indiq bar
    indicator: pc_nsdp_current
    level: state
    limit: 10
    ```

Each block is resolved by the controlled data tools that INDIQ Intelligence uses (``app/ai/tools.py``), in a read-only
transaction, so every value carries its dataset, publisher, period and stored version. The result is kept with the
article (``Article.data_snapshots``): published figures change only when an editor refreshes the data.

``findings`` and ``note`` blocks hold Markdown, shown as a highlighted box (key findings, methodology notes).
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.ai.tools import ToolContext, execute
from app.models import Indicator, Region

ID = re.compile(r"^[a-z0-9][a-z0-9_.@-]{0,79}$")


class BlockError(ValueError):
    pass


@dataclass(frozen=True)
class Kind:
    name: str
    label: str
    required: tuple[str, ...]
    optional: tuple[str, ...]
    lists: tuple[str, ...] = ()
    example: str = ""


KINDS: dict[str, Kind] = {k.name: k for k in (
    Kind("stats", "Statistical highlights", ("region", "indicators"), ("title",), ("indicators",),
         "region: in-mh\nindicators: gdp_current, pc_nsdp_current, gdp_growth_real"),
    Kind("bar", "Bar chart (ranking)", ("indicator", "level"), ("within", "period", "order", "limit", "title"), (),
         "indicator: pc_nsdp_current\nlevel: state\nlimit: 10"),
    Kind("map", "Map", ("indicator", "level"), ("within", "period", "title"), (),
         "indicator: mpi_headcount\nlevel: district\nwithin: in-up"),
    Kind("line", "Line chart (trend)", ("indicator", "regions"), ("start", "end", "title"), ("regions",),
         "indicator: gdp_growth_real\nregions: in-mh, in-gj"),
    Kind("table", "Comparison table", ("regions", "indicators"), ("title",), ("regions", "indicators"),
         "regions: in-mh, in-gj\nindicators: gdp_current, pc_nsdp_current"),
    Kind("scatter", "Scatter plot (relationship)", ("x", "y", "level"), ("within", "title"), (),
         "x: pc_nsdp_current\ny: mpi_headcount\nlevel: state"),
    Kind("dataset", "Dataset citation", ("id",), (), (), "id: mospi-state-accounts"),
    Kind("findings", "Key findings (Markdown list)", (), ("title",), (), "- First observation, with its period and source."),
    Kind("note", "Note or methodology box (Markdown)", (), ("title",), (), "How the figures were calculated."),
)}
TEXT_KINDS = {"findings", "note"}
DATA_KINDS = set(KINDS) - TEXT_KINDS


def parse(info: str, content: str) -> dict:
    """Turn a fenced block (info string ``indiq <kind>``, body) into a normalised spec. Raises BlockError."""
    parts = info.split()
    kind = parts[1].lower() if len(parts) > 1 else ""
    if kind not in KINDS:
        raise BlockError(f"Unknown data block '{kind or '(none)'}'. Use one of: {', '.join(KINDS)}.")
    k = KINDS[kind]
    if kind in TEXT_KINDS:
        title = None
        lines = content.splitlines()
        if lines and lines[0].lower().startswith("title:"):
            title, content = lines[0].split(":", 1)[1].strip(), "\n".join(lines[1:])
        return {"kind": kind, "title": title, "markdown": content.strip()}
    spec: dict[str, Any] = {"kind": kind}
    for n, line in enumerate(content.splitlines(), 1):
        if not line.strip() or line.strip().startswith("#"):
            continue
        key, sep, value = line.partition(":")
        key, value = key.strip().lower(), value.strip()
        if not sep or key not in k.required + k.optional:
            raise BlockError(f"{k.label}: line {n} should be 'key: value' with key one of {', '.join(k.required + k.optional)}.")
        if key in k.lists:
            items = [v.strip() for v in value.split(",") if v.strip()]
            for v in items:
                if not ID.match(v):
                    raise BlockError(f"{k.label}: '{v}' is not a valid id.")
            spec[key] = list(dict.fromkeys(items))
        elif key == "title":
            spec[key] = value[:160]
        elif key == "limit":
            if not value.isdigit() or not 3 <= int(value) <= 40:
                raise BlockError(f"{k.label}: limit must be a number from 3 to 40.")
            spec[key] = int(value)
        elif key == "order":
            if value not in ("highest", "lowest"):
                raise BlockError(f"{k.label}: order must be 'highest' or 'lowest'.")
            spec[key] = value
        elif key == "level":
            if value not in ("state", "district", "city"):
                raise BlockError(f"{k.label}: level must be state, district or city.")
            spec[key] = value
        elif key in ("period", "start", "end"):
            spec[key] = value[:40]
        else:
            if not ID.match(value):
                raise BlockError(f"{k.label}: '{value}' is not a valid id for '{key}'.")
            spec[key] = value
    missing = [r for r in k.required if not spec.get(r)]
    if missing:
        raise BlockError(f"{k.label}: missing {', '.join(missing)}.")
    if kind == "stats" and len(spec["indicators"]) > 6:
        raise BlockError("Statistical highlights: at most 6 indicators.")
    if kind == "line" and len(spec["regions"]) > 8:
        raise BlockError("Line chart: at most 8 regions.")
    if kind == "table" and not (2 <= len(spec["regions"]) <= 8 and len(spec["indicators"]) <= 4):
        raise BlockError("Comparison table: 2 to 8 regions and 1 to 4 indicators.")
    return spec


def key_of(spec: dict) -> str:
    return hashlib.sha1(json.dumps(spec, sort_keys=True).encode()).hexdigest()[:16]


def to_markdown(spec: dict) -> str:
    """The fenced block for a spec (used by the AI drafter and the editor's insert helper)."""
    lines = [f"{k}: {', '.join(v) if isinstance(v, list) else v}" for k, v in spec.items() if k not in ("kind", "markdown") and v not in (None, "")]
    if spec["kind"] in TEXT_KINDS:
        lines = ([f"title: {spec['title']}"] if spec.get("title") else []) + [spec.get("markdown", "")]
    return f"```indiq {spec['kind']}\n" + "\n".join(lines) + "\n```"


# ------------------------------------------------------------------ resolution
def _call(ctx: ToolContext, tool: str, args: dict) -> dict:
    res = execute(ctx, tool, {k: v for k, v in args.items() if v not in (None, "")})
    if not res["ok"]:
        raise BlockError(res["error"])
    return res["result"]


def _artifact(ctx: ToolContext, kind: str, before: int) -> dict:
    for a in ctx.artifacts[before:]:
        if a["type"] == kind:
            return a
    raise BlockError("The data tools returned nothing to draw for this block.")


def resolve(db: Session, spec: dict) -> dict:
    """Resolve one data block. Returns a snapshot: {ok, kind, title, artifact | items | dataset, sources, numbers, regions}."""
    ctx = ToolContext(db=db)
    kind = spec["kind"]
    out: dict[str, Any] = {"kind": kind, "ok": True, "resolved_at": datetime.now(UTC).isoformat()}
    try:
        if kind == "stats":
            res = _call(ctx, "get_region_profile", {"region_id": spec["region"]})
            by_id = {c["indicator"]: c for c in res["indicators"]}
            missing = [i for i in spec["indicators"] if i not in by_id]
            if missing:
                raise BlockError(f"Not available for {res['region']['name']}: {', '.join(missing)}.")
            items = []
            for iid in spec["indicators"]:
                c = by_id[iid]
                ind = db.get(Indicator, iid)
                items.append({"indicator": iid, "name": c["name"], "unit": c["unit"], "value": c["value"], "period": c["period"],
                              "value_kind": c["value_kind"], "rank": c.get("rank"), "national": c.get("national_same_period"),
                              "dataset_id": ind.dataset_id if ind else None})
            keep = {i["dataset_id"] for i in items}
            ctx.sources = {k: v for k, v in ctx.sources.items() if k in keep}
            ctx.numbers = set()
            ctx.track(items)
            out.update(title=spec.get("title") or f"{res['region']['name']}: key figures", region=res["region"], items=items)
        elif kind in ("bar", "map"):
            before = len(ctx.artifacts)
            _call(ctx, "rank_regions", {"indicator_id": spec["indicator"], "level": spec["level"], "within_state": spec.get("within"),
                                        "period": spec.get("period"), "order": spec.get("order"), "limit": spec.get("limit", 10 if kind == "bar" else 40)})
            out["artifact"] = _artifact(ctx, kind, before)
            if kind == "map":
                ids = list(out["artifact"]["values"])
                out["labels"] = {r.id: r.name for r in db.query(Region).filter(Region.id.in_(ids))}
        elif kind == "line":
            before = len(ctx.artifacts)
            if len(spec["regions"]) == 1:
                _call(ctx, "get_time_series", {"region_id": spec["regions"][0], "indicator_id": spec["indicator"], "start": spec.get("start"), "end": spec.get("end")})
            else:
                res = _call(ctx, "compare_regions", {"region_ids": spec["regions"], "indicator_ids": [spec["indicator"]], "start": spec.get("start"), "end": spec.get("end")})
                blocked = [p for p in res["panels"] if p["status"] == "blocked"]
                if blocked:
                    raise BlockError("INDIQ refuses this comparison: " + "; ".join(blocked[0].get("reasons") or ["no common basis"]))
            out["artifact"] = _artifact(ctx, "line", before)
        elif kind == "table":
            before = len(ctx.artifacts)
            res = _call(ctx, "compare_regions", {"region_ids": spec["regions"], "indicator_ids": spec["indicators"]})
            out["artifact"] = _artifact(ctx, "table", before)
            out["cautions"] = [c for p in res["panels"] for c in (p.get("cautions") or [])][:4]
        elif kind == "scatter":
            before = len(ctx.artifacts)
            res = _call(ctx, "analyse_relationship", {"indicator_x": spec["x"], "indicator_y": spec["y"], "level": spec["level"], "within_state": spec.get("within")})
            out["artifact"] = _artifact(ctx, "scatter", before)
            out["stats"] = {k: res[k] for k in ("pearson_r", "spearman_rho", "regions", "strength", "direction", "caveat")}
        elif kind == "dataset":
            res = _call(ctx, "get_dataset_metadata", {"dataset_id": spec["id"]})
            out["dataset"] = {k: res.get(k) for k in ("id", "title", "publisher", "source_url", "license", "update_frequency", "temporal_coverage",
                                                      "last_ingested", "methodology", "caveats")}
            out["dataset"]["methodology"] = (out["dataset"].get("methodology") or "")[:400]
            out["dataset"]["caveats"] = (out["dataset"].get("caveats") or [])[:3]
            out["title"] = res.get("title")
            ctx.numbers = set()
        else:
            raise BlockError(f"'{kind}' is not a data block.")
    except BlockError as exc:
        return {"kind": kind, "ok": False, "error": str(exc), "resolved_at": out["resolved_at"]}
    if "artifact" in out:
        if spec.get("title"):
            out["artifact"]["title"] = spec["title"]
        out["title"] = out["artifact"]["title"]
    out["sources"] = list(ctx.sources.values())
    out["numbers"] = sorted(ctx.numbers)[:3000]
    out["regions"] = [{"id": k, "name": v} for k, v in (ctx.entities.get("regions") or {}).items()][:12]
    return out


def evidence(snapshot: dict, limit: int = 3500) -> str:
    """A compact, model-readable summary of a resolved block (for AI drafting)."""
    s = {k: snapshot.get(k) for k in ("kind", "title", "items", "stats", "cautions")}
    a = snapshot.get("artifact") or {}
    if a.get("type") == "bar":
        s["values"] = [{"region": i["label"], "value": i["value"]} for i in a["items"]]
        s["unit"], s["period"], s["caption"] = a.get("unit"), a.get("period"), a.get("caption")
    elif a.get("type") == "map":
        s["unit"], s["period"], s["caption"] = a.get("unit"), a.get("period"), a.get("caption")
        s["regions_with_values"] = len([v for v in a["values"].values() if v is not None])
    elif a.get("type") == "line":
        s["unit"] = a.get("unit")
        s["series"] = [{"region": x["label"], "points": [{"period": p["label"], "value": p["value"]} for p in x["points"]][-12:]} for x in a["series"]]
    elif a.get("type") == "table":
        s["columns"], s["rows"] = a["columns"], a["rows"][:24]
    if snapshot.get("dataset"):
        s["dataset"] = {k: snapshot["dataset"].get(k) for k in ("title", "publisher", "temporal_coverage", "update_frequency")}
    s["sources"] = [{"dataset_id": x["dataset_id"], "title": x["dataset_title"], "publisher": x["publisher"], "periods": x["periods"]} for x in snapshot.get("sources", [])]
    return json.dumps(s, ensure_ascii=False, default=str)[:limit]
