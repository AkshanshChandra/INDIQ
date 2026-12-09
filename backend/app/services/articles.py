"""Insight articles: researched, human-reviewed articles stored as JSON files in ``app/content/articles``.

There is no CMS and no database table: an article is a reviewed file in the repository, so every change is
versioned and reviewable. Only files with ``"published": true`` are served, listed and added to the sitemap.
The format is documented in ``docs/articles.md``. INDIQ ships with no articles; none are generated automatically.

Body blocks (``body``): ``{"type": "h2"|"h3"|"p"|"quote", "text": ...}``, ``{"type": "ul"|"ol", "items": [...]}``,
``{"type": "table", "caption": ..., "head": [...], "rows": [[...]]}`` and
``{"type": "figure", "src": "/brand/...", "alt": ..., "caption": ...}``. Text may contain ``[label](url)`` links.
"""

from __future__ import annotations

import html
import json
import re
from datetime import date
from functools import lru_cache
from pathlib import Path

ARTICLES_DIR = Path(__file__).resolve().parents[1] / "content" / "articles"
REQUIRED = ("slug", "title", "description", "published_on", "author", "body", "references")
SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
LINK = re.compile(r"\[([^\]]+)\]\(((?:https://|/)[^)\s]*)\)")
BLOCK_TYPES = {"h2", "h3", "p", "quote", "ul", "ol", "table", "figure"}


class ArticleError(ValueError):
    pass


def validate(a: dict, name: str = "article") -> dict:
    missing = [k for k in REQUIRED if not a.get(k)]
    if missing:
        raise ArticleError(f"{name}: missing {', '.join(missing)}")
    if not SLUG.match(a["slug"]):
        raise ArticleError(f"{name}: slug must be lowercase words separated by hyphens")
    date.fromisoformat(a["published_on"])
    if a.get("updated_on"):
        date.fromisoformat(a["updated_on"])
    for b in a["body"]:
        if b.get("type") not in BLOCK_TYPES:
            raise ArticleError(f"{name}: unknown block type {b.get('type')!r}")
    for r in a["references"]:
        if not r.get("title") or not str(r.get("url", "")).startswith("https://"):
            raise ArticleError(f"{name}: every reference needs a title and an https URL")
    return a


@lru_cache(maxsize=1)
def _load(directory: str) -> tuple[dict, ...]:
    out = []
    for f in sorted(Path(directory).glob("*.json")):
        a = validate(json.loads(f.read_text(encoding="utf-8")), f.name)
        if a.get("published") is True:
            out.append(a)
    return tuple(sorted(out, key=lambda a: a["published_on"], reverse=True))


def published(directory: Path | None = None) -> list[dict]:
    return list(_load(str(directory or ARTICLES_DIR)))


def get(slug: str, directory: Path | None = None) -> dict | None:
    return next((a for a in published(directory) if a["slug"] == slug), None)


def inline(text: str) -> str:
    """Escape text, then turn [label](url) into links (https or site-relative URLs only)."""
    return LINK.sub(lambda m: f'<a href="{m.group(2)}">{m.group(1)}</a>', html.escape(str(text)))


def body_html(a: dict) -> str:
    parts = []
    for b in a["body"]:
        t = b["type"]
        if t in ("h2", "h3", "p"):
            parts.append(f"<{t}>{inline(b['text'])}</{t}>")
        elif t == "quote":
            parts.append(f"<blockquote>{inline(b['text'])}</blockquote>")
        elif t in ("ul", "ol"):
            parts.append(f"<{t}>" + "".join(f"<li>{inline(i)}</li>" for i in b["items"]) + f"</{t}>")
        elif t == "table":
            head = "".join(f"<th>{html.escape(str(h))}</th>" for h in b.get("head", []))
            rows = "".join("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>" for r in b.get("rows", []))
            cap = f"<caption>{inline(b['caption'])}</caption>" if b.get("caption") else ""
            parts.append(f"<table>{cap}<thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table>")
        elif t == "figure":
            cap = f"<figcaption>{inline(b['caption'])}</figcaption>" if b.get("caption") else ""
            parts.append(f'<figure><img src="{html.escape(b["src"])}" alt="{html.escape(b.get("alt", ""))}" loading="lazy">{cap}</figure>')
    return "\n".join(parts)
