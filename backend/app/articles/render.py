"""Article Markdown -> safe HTML segments, used by the public page, the server-rendered fallback and the editor preview.

* Raw HTML in the Markdown is escaped (``html=False``); links and images may only point at ``https://``, ``http://``,
  ``mailto:`` or site-relative paths, so no script URLs get through.
* ``## headings`` get stable ids for the table of contents.
* Data blocks (```` ```indiq <kind> ````) split the HTML into segments, so the web app can draw charts and maps with
  the same components as INDIQ Intelligence, while the server-rendered page shows each block as a readable table.

One renderer serves the browser and the search-engine HTML, so both always show the same text.
"""

from __future__ import annotations

import html
import re
from collections.abc import Callable
from functools import lru_cache

from markdown_it import MarkdownIt

from app.articles import blocks

SAFE_URL = re.compile(r"^(https?://|mailto:|/(?!/)|#)", re.IGNORECASE)
WORDS_PER_MINUTE = 220


def _validate_link(url: str) -> bool:
    return bool(SAFE_URL.match(url.strip()))


def _slug(text: str) -> str:
    s = re.sub(r"[^\w\s-]", "", text.lower()).strip()
    return re.sub(r"[\s_-]+", "-", s)[:60] or "section"


@lru_cache(maxsize=1)
def md() -> MarkdownIt:
    m = MarkdownIt("commonmark", {"html": False, "linkify": False, "typographer": True})
    m.enable(["table", "strikethrough", "replacements", "smartquotes"])
    m.validateLink = _validate_link

    def link_open(_self, tokens, idx, options, env):  # noqa: ANN001, ANN202
        href = tokens[idx].attrGet("href") or ""
        if href.lower().startswith(("http://", "https://")):
            tokens[idx].attrSet("rel", "noopener")
            tokens[idx].attrSet("target", "_blank")
        return m.renderer.renderToken(tokens, idx, options, env)

    def image(_self, tokens, idx, options, env):  # noqa: ANN001, ANN202
        tokens[idx].attrSet("loading", "lazy")
        tokens[idx].attrSet("decoding", "async")
        return m.renderer.image(tokens, idx, options, env)

    m.add_render_rule("link_open", link_open)
    m.add_render_rule("image", image)
    return m


def _html(tokens: list, env: dict) -> str:
    out = md().renderer.render(tokens, md().options, env)
    return out.replace("<table>", '<div class="table-wrap"><table>').replace("</table>", "</table></div>")


def markdown_html(text: str) -> str:
    """Plain Markdown (no data blocks) to safe HTML: used for callouts and short fields."""
    return _html(md().parse(text or ""), {})


def plain_text(text: str) -> str:
    """Prose without Markdown syntax or data blocks (for word counts, figure checks and the search index)."""
    # data blocks hold no prose; findings and notes do
    text = re.sub(r"```indiq[ \t]*(\w*)[^\n]*\n(.*?)```", lambda m: f" {m.group(2)} " if m.group(1).lower() in blocks.TEXT_KINDS else " ",
                  text or "", flags=re.S)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"[#>*_`|~-]{1,}", " ", text)
    return " ".join(text.split())


def render(body: str, snapshots: dict | None = None, resolve_missing: Callable[[dict], dict] | None = None) -> dict:
    """Split the body into segments: {'type': 'html'} | {'type': 'block', 'key', 'spec', 'data', 'error'} | {'type': 'callout'}.

    ``snapshots`` maps block keys to stored data; blocks without one are resolved with ``resolve_missing`` (editor
    preview) or reported as missing.
    """
    snapshots = snapshots or {}
    env: dict = {}
    tokens = md().parse(body or "", env)
    toc, seen = [], set()
    for i, t in enumerate(tokens):
        if t.type == "heading_open" and t.level == 0 and t.tag in ("h2", "h3"):
            text = tokens[i + 1].content
            sid, n = _slug(text), 2
            while sid in seen:
                sid, n = f"{_slug(text)}-{n}", n + 1
            seen.add(sid)
            t.attrSet("id", sid)
            toc.append({"id": sid, "text": re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text), "level": int(t.tag[1])})
    segments: list[dict] = []
    buf: list = []
    specs: list[dict] = []

    def flush() -> None:
        if buf:
            h = _html(buf, env).strip()
            if h:
                segments.append({"type": "html", "html": h})
            buf.clear()

    for t in tokens:
        if t.type == "fence" and t.level == 0 and t.info.strip().lower().startswith("indiq"):
            flush()
            try:
                spec = blocks.parse(t.info, t.content)
            except blocks.BlockError as exc:
                segments.append({"type": "block", "key": None, "spec": None, "data": None, "error": str(exc)})
                continue
            if spec["kind"] in blocks.TEXT_KINDS:
                segments.append({"type": "callout", "kind": spec["kind"], "title": spec.get("title"), "html": markdown_html(spec["markdown"])})
                continue
            key = blocks.key_of(spec)
            specs.append({"key": key, "spec": spec})
            data = snapshots.get(key)
            if data is None and resolve_missing is not None:
                data = resolve_missing(spec)
            error = None if data is None else (None if data.get("ok") else data.get("error"))
            if data is None:
                error = "Data not loaded yet: save the article to load it."
            segments.append({"type": "block", "key": key, "spec": spec, "data": data if data and data.get("ok") else None, "error": error})
        else:
            buf.append(t)
    flush()
    words = len(plain_text(body).split())
    return {"segments": segments, "toc": toc, "words": words, "reading_minutes": max(1, round(words / WORDS_PER_MINUTE)), "blocks": specs}


# ------------------------------------------------------------------ server-rendered fallback for data blocks
def _fmt(v: object, unit: str | None) -> str:
    from app.services.seo import fmt  # local import: seo imports this package

    if isinstance(v, int | float):
        return fmt(float(v), unit or "")
    return "—" if v is None else str(v)


def _table(caption: str, head: list[str], rows: list[list[str]]) -> str:
    e = html.escape
    return (f'<div class="table-wrap"><table><caption>{e(caption)}</caption><thead><tr>' + "".join(f"<th>{e(h)}</th>" for h in head)
            + "</tr></thead><tbody>" + "".join("<tr>" + "".join(f"<td>{e(str(c))}</td>" for c in r) + "</tr>" for r in rows) + "</tbody></table></div>")


def _source_line(data: dict) -> str:
    srcs = data.get("sources") or []
    if not srcs:
        return ""
    links = ", ".join(f'<a href="/datasets/{html.escape(s["dataset_id"])}">{html.escape(s["dataset_title"])}</a> ({html.escape(s["publisher"])})' for s in srcs)
    return f"<p><small>Source: {links}</small></p>"


def block_html(seg: dict) -> str:
    """A data block as plain HTML (tables of the values with period and source) for crawlers and no-JS readers."""
    e = html.escape
    if seg["type"] == "callout":
        title = seg.get("title") or ("Key findings" if seg["kind"] == "findings" else "Note")
        return f'<aside class="callout"><h3>{e(title)}</h3>{seg["html"]}</aside>'
    data = seg.get("data")
    if not data:
        return ""
    kind = data["kind"]
    a = data.get("artifact") or {}
    if kind == "stats":
        rows = [[i["name"], _fmt(i["value"], i["unit"]), i["period"]] for i in data["items"]]
        body = _table(data["title"], ["Indicator", "Value", "Period"], rows)
    elif kind in ("bar", "map"):
        items = a.get("items") or sorted(({"label": k, "value": v} for k, v in (a.get("values") or {}).items() if v is not None),
                                         key=lambda x: -x["value"])
        if kind == "map":  # region ids -> names via the snapshot's regions where known
            names = data.get("labels") or {}
            items = [{"label": names.get(i["label"], i["label"]), "value": i["value"]} for i in items]
        rows = [[n + 1, i["label"], _fmt(i["value"], a.get("unit"))] for n, i in enumerate(items[:40])]
        body = _table(f"{a['title']} ({a.get('period') or ''})".replace(" ()", ""), ["Rank", "Region", "Value"], rows)
    elif kind == "line":
        rows = [[s["label"], p["label"], _fmt(p["value"], a.get("unit"))] for s in a.get("series", []) for p in s["points"][-8:]]
        body = _table(a["title"], ["Region", "Period", "Value"], rows)
    elif kind == "table":
        body = _table(a["title"], a["columns"], [[_fmt(c, None) if isinstance(c, int | float) else (c or "") for c in r] for r in a["rows"]])
    elif kind == "scatter":
        rows = [[p["label"], p["x"], p["y"]] for p in a.get("points", [])[:40]]
        body = _table(a["title"], ["Region", a.get("x_label", "x"), a.get("y_label", "y")], rows) + (f"<p>{e(a.get('caption', ''))}</p>")
    elif kind == "dataset":
        d = data["dataset"]
        cov = " to ".join(x for x in (d.get("temporal_coverage") or []) if x)
        body = (f'<aside class="dataset-cite"><p><strong><a href="/datasets/{e(d["id"])}">{e(d["title"])}</a></strong> — {e(d.get("publisher") or "")}'
                + (f". Coverage: {e(cov)}" if cov else "") + "</p></aside>")
        return body
    else:
        return ""
    return f"<figure>{body}{_source_line(data)}</figure>"


def segments_html(segments: list[dict]) -> str:
    return "\n".join(s["html"] if s["type"] == "html" else block_html(s) for s in segments)
