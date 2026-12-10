"""Articles kept as JSON files (the format used before the article editor), and their import into the database.

Articles are now stored in the ``articles`` table and managed at ``/admin/articles`` (see ``app/articles``). Files in
``app/content/articles`` are still accepted: ``python -m app.cli import-articles`` validates them and creates or
updates the matching article (by slug), converting the body to Markdown. Files with ``"published": true`` are
published with their ``published_on`` date. The format is documented in ``docs/articles.md``.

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


def to_markdown(a: dict) -> str:
    """Convert the JSON body blocks to the editor's Markdown ([label](url) links are already Markdown)."""
    out = []
    for b in a["body"]:
        t = b["type"]
        if t == "h2":
            out.append(f"## {b['text']}")
        elif t == "h3":
            out.append(f"### {b['text']}")
        elif t == "p":
            out.append(b["text"])
        elif t == "quote":
            out.append("> " + b["text"])
        elif t in ("ul", "ol"):
            out.append("\n".join(f"{'-' if t == 'ul' else f'{i}.'} {x}" for i, x in enumerate(b["items"], 1)))
        elif t == "table":
            cell = lambda c: str(c).replace("|", "\\|")  # noqa: E731
            rows = [b.get("head", []), ["---"] * len(b.get("head", [])), *b.get("rows", [])]
            out.append(("*" + b["caption"] + "*\n\n" if b.get("caption") else "") + "\n".join("| " + " | ".join(cell(c) for c in r) + " |" for r in rows))
        elif t == "figure":
            out.append(f"![{b.get('alt', '')}]({b['src']})" + (f"\n*{b['caption']}*" if b.get("caption") else ""))
    return "\n\n".join(out) + "\n"


def import_files(db, directory: Path | None = None, category: str = "indian-economy") -> list[tuple[str, str]]:  # noqa: ANN001
    """Create or update database articles from JSON files. Returns [(slug, 'created'|'updated')]."""
    from datetime import UTC, datetime

    from sqlalchemy import select

    from app.articles import service
    from app.models import Article

    done = []
    for f in sorted(Path(directory or ARTICLES_DIR).glob("*.json")):
        a = validate(json.loads(f.read_text(encoding="utf-8")), f.name)
        data = {"slug": a["slug"], "title": a["title"], "seo_title": a.get("meta_title"), "description": a["description"],
                "excerpt": a.get("excerpt", ""), "body": to_markdown(a), "category": a.get("category", category), "tags": a.get("tags", []),
                "image_url": a.get("image"), "image_alt": a.get("image_alt", a["title"] if a.get("image") else ""), "author_name": a["author"],
                "references": [{"title": r["title"], "url": r["url"]} for r in a["references"]]}
        row = db.scalar(select(Article).where(Article.slug == a["slug"]))
        if row is None:
            row = service.create(db, data, author_default=a["author"])
            done.append((a["slug"], "created"))
        else:
            data.pop("slug")
            service.update(db, row, data, row.version)
            done.append((a["slug"], "updated"))
        if a.get("published") is True:
            row.status = "published"
            row.published_at = datetime.fromisoformat(a["published_on"]).replace(tzinfo=UTC)
            if a.get("updated_on"):
                row.content_updated_at = datetime.fromisoformat(a["updated_on"]).replace(tzinfo=UTC)
    service.invalidate()
    return done
