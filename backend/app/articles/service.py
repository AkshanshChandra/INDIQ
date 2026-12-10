"""Article management: storage, publication rules, listing, related content, SEO checks and serialisation.

Visibility rule (the only one): an article is public when ``status == 'published'`` and ``published_at <= now()``.
Drafts and scheduled articles are reachable only through the admin API. Every change clears the cached
server-rendered pages and the sitemap, so publication and unpublication take effect at once (a scheduled article
appears within the cache lifetime of its publication time: 10 minutes for pages, 1 hour for the sitemap).
"""

from __future__ import annotations

import re
from datetime import UTC, datetime

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.ai import grounding
from app.ai.readonly import ai_session
from app.articles import blocks, render
from app.articles.catalogue import BY_SLUG, CATEGORIES, CATEGORY_PAGE_MIN
from app.core.cache import get_cache
from app.models import Article, Dataset, Region

SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
CONTENT_FIELDS = ("title", "excerpt", "body", "description")
EDITABLE = ("slug", "title", "seo_title", "description", "excerpt", "body", "category", "tags", "keywords", "image_url", "image_alt",
            "image_caption", "author_name", "author_role", "author_url", "featured", "region_ids", "dataset_ids", "references")


class ArticleError(ValueError):
    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.status = status


def now() -> datetime:
    return datetime.now(UTC)


def slugify(title: str) -> str:
    s = re.sub(r"[^a-z0-9\s-]", "", title.lower().replace("&", " and "))
    return re.sub(r"[\s-]+", "-", s).strip("-")[:90].rstrip("-") or "article"


def is_public(a: Article) -> bool:
    return a.status == "published" and a.published_at is not None and a.published_at <= now()


def state(a: Article) -> str:
    if a.status != "published":
        return "draft"
    return "published" if is_public(a) else "scheduled"


def invalidate() -> None:
    """Clear cached pages, page metadata and the sitemap."""
    get_cache().invalidate_prefix("cp:seo:")


def _public(db: Session):  # noqa: ANN202
    return select(Article).where(Article.status == "published", Article.published_at <= now())


# ------------------------------------------------------------------ public reads
def get_public(db: Session, slug: str) -> tuple[Article | None, str | None]:
    """(article, None) when published; (None, current_slug) for an old slug of a published article; (None, None) otherwise."""
    a = db.scalar(_public(db).where(Article.slug == slug))
    if a is not None:
        return a, None
    moved = db.scalar(_public(db).where(Article.old_slugs.any(slug)))
    return None, (moved.slug if moved else None)


def published(db: Session) -> list[Article]:
    return list(db.scalars(_public(db).order_by(Article.published_at.desc())))


def category_counts(db: Session) -> dict[str, int]:
    rows = db.execute(select(Article.category, func.count()).where(Article.status == "published", Article.published_at <= now())
                      .group_by(Article.category)).all()
    return {c: int(n) for c, n in rows}


def categories(db: Session) -> list[dict]:
    counts = category_counts(db)
    return [{**c, "count": counts.get(c["slug"], 0), "has_page": counts.get(c["slug"], 0) >= CATEGORY_PAGE_MIN} for c in CATEGORIES]


def list_public(db: Session, *, q: str | None = None, category: str | None = None, tag: str | None = None, page: int = 1, per_page: int = 12) -> dict:
    stmt = _public(db)
    if category:
        stmt = stmt.where(Article.category == category)
    if tag:
        stmt = stmt.where(Article.tags.any(tag))
    for term in (q or "").split()[:6]:
        like = f"%{term[:40]}%"
        stmt = stmt.where(or_(Article.title.ilike(like), Article.description.ilike(like), Article.excerpt.ilike(like),
                              func.array_to_string(Article.tags, " ").ilike(like)))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(Article.published_at.desc(), Article.id.desc()).offset((page - 1) * per_page).limit(per_page)).all()
    featured = db.scalar(_public(db).where(Article.featured.is_(True)).order_by(Article.published_at.desc()).limit(1))
    if featured is None:
        featured = db.scalar(_public(db).order_by(Article.published_at.desc()).limit(1))
    return {"items": [summary(a) for a in rows], "total": total, "page": page, "per_page": per_page, "pages": max(1, -(-total // per_page)),
            "featured": summary(featured) if featured else None, "categories": categories(db)}


def summary(a: Article) -> dict:
    cat = BY_SLUG.get(a.category, {"slug": a.category, "name": a.category})
    return {"slug": a.slug, "title": a.title, "description": a.description, "excerpt": a.excerpt, "category": {"slug": cat["slug"], "name": cat["name"]},
            "tags": a.tags, "author": a.author_name, "image": a.image_url, "image_alt": a.image_alt, "featured": a.featured,
            "published_at": a.published_at.isoformat() if a.published_at else None,
            "updated_at": (a.content_updated_at or a.published_at).isoformat() if (a.content_updated_at or a.published_at) else None,
            "reading_minutes": max(1, round(len(render.plain_text(a.body).split()) / render.WORDS_PER_MINUTE)),
            # Fields of the earlier file-based format, kept for API compatibility.
            "published_on": a.published_at.date().isoformat() if a.published_at else None,
            "updated_on": a.content_updated_at.date().isoformat() if a.content_updated_at else None}


def article_regions(a: Article) -> list[str]:
    """Regions the article is about: chosen by the editor, then those its data blocks name (not every region a
    national ranking happens to show, which would add irrelevant links)."""
    named: list[str] = []
    for b in render.render(a.body, {})["blocks"]:
        spec = b["spec"]
        named += [spec[k] for k in ("region", "within") if spec.get(k)] + list(spec.get("regions") or [])
    return list(dict.fromkeys([*a.region_ids, *named]))


def related(db: Session, a: Article, limit: int = 3) -> list[dict]:
    pool = [x for x in published(db) if x.id != a.id]
    regions = set(article_regions(a))

    def score(x: Article) -> tuple:
        xr = set(article_regions(x))
        return (3 * (x.category == a.category) + 2 * len(set(x.tags) & set(a.tags)) + len(xr & regions), x.published_at)

    return [summary(x) for x in sorted(pool, key=score, reverse=True)[:limit]]


def _region_link(db: Session, rid: str) -> dict | None:
    from app.services.seo import region_path  # local import: seo imports this module

    r = db.get(Region, rid)
    if r is None:
        return None
    path = region_path(r, db.get(Region, r.state_id) if r.state_id else None)
    return {"id": r.id, "name": r.name, "level": r.level, "path": path} if path else None


def linked_pages(db: Session, a: Article) -> dict:
    """Regions and datasets the article links to: chosen by the editor, then those its data blocks use."""
    rids = article_regions(a)
    dids = list(dict.fromkeys([*a.dataset_ids, *(x["dataset_id"] for s in a.data_snapshots.values() for x in s.get("sources", []))]))
    regions = [x for x in (_region_link(db, r) for r in rids[:10]) if x]
    datasets = []
    for did in dids[:8]:
        d = db.get(Dataset, did)
        if d is not None:
            datasets.append({"id": d.id, "title": d.title, "publisher": d.provider, "path": f"/datasets/{d.id}"})
    return {"regions": regions, "datasets": datasets}


def sources(a: Article, rendered: dict) -> list[dict]:
    """Datasets behind the article's data blocks, with the periods and indicators used."""
    out: dict[str, dict] = {}
    for b in rendered["blocks"]:
        for s in (a.data_snapshots.get(b["key"]) or {}).get("sources", []):
            cur = out.setdefault(s["dataset_id"], {"dataset_id": s["dataset_id"], "title": s["dataset_title"], "publisher": s["publisher"],
                                                   "source_url": s.get("source_url"), "license": s.get("license_name"), "periods": [],
                                                   "version": s.get("version_number"), "last_updated": s.get("last_updated")})
            for p in s.get("periods", []):
                if p and p not in cur["periods"]:
                    cur["periods"].append(p)
    return list(out.values())


def view(db: Session, a: Article, *, resolve_missing: bool = False) -> dict:
    """Everything the article page needs (also used for the admin preview)."""
    resolver = _live_resolver() if resolve_missing else None
    rendered = render.render(a.body, a.data_snapshots, resolver)
    cat = BY_SLUG.get(a.category, {"slug": a.category, "name": a.category})
    return {**summary(a), "seo_title": a.seo_title, "keywords": a.keywords, "category": {**cat, "has_page": category_counts(db).get(a.category, 0) >= CATEGORY_PAGE_MIN},
            "author": a.author_name, "author_info": {"name": a.author_name, "role": a.author_role, "url": a.author_url},
            "image_caption": a.image_caption, "segments": rendered["segments"], "toc": rendered["toc"] if len(rendered["toc"]) >= 3 else [],
            "words": rendered["words"], "reading_minutes": rendered["reading_minutes"],
            "excerpt_html": render.markdown_html(a.excerpt) if a.excerpt else "",
            "sources": sources(a, rendered), "references": a.references, "links": linked_pages(db, a), "related": related(db, a),
            "ai_assisted": a.ai_assisted, "data_refreshed_at": a.data_refreshed_at.isoformat() if a.data_refreshed_at else None}


# ------------------------------------------------------------------ data blocks
def _live_resolver():  # noqa: ANN202
    cache: dict[str, dict] = {}

    def resolve(spec: dict) -> dict:
        key = blocks.key_of(spec)
        if key not in cache:
            with ai_session() as rdb:
                cache[key] = blocks.resolve(rdb, spec)
        return cache[key]

    return resolve


def sync_data(a: Article, *, refresh: bool = False) -> list[str]:
    """Resolve data blocks that have no stored data (all of them with refresh=True); drop data no longer used. Returns errors."""
    rendered = render.render(a.body, {})
    keep: dict[str, dict] = {}
    errors = []
    resolver = _live_resolver()
    for b in rendered["blocks"]:
        old = a.data_snapshots.get(b["key"])
        snap = old if (old and old.get("ok") and not refresh) else resolver(b["spec"])
        keep[b["key"]] = snap
        if not snap.get("ok"):
            errors.append(snap.get("error", "error"))
    errors += [s["error"] for s in rendered["segments"] if s["type"] == "block" and s["key"] is None]
    if keep != a.data_snapshots:
        a.data_snapshots = keep
    if refresh or (keep and a.data_refreshed_at is None):
        a.data_refreshed_at = now()
    return errors


# ------------------------------------------------------------------ editorial checks
def checks(db: Session, a: Article) -> list[dict]:
    """SEO and quality checks shown in the editor. 'error' blocks publication; 'warning' is advice."""
    rendered = render.render(a.body, a.data_snapshots)
    out: list[dict] = []

    def add(cid: str, label: str, ok: bool, level: str = "warning", detail: str = "") -> None:
        out.append({"id": cid, "label": label, "ok": bool(ok), "level": level, "detail": "" if ok else detail})

    title = a.seo_title or a.title
    add("title", "Title present", bool(a.title.strip()), "error", "Add a headline.")
    add("seo_title", "Search title is 20-65 characters", 20 <= len(title) <= 65, "warning", f"Currently {len(title)} characters; ' | INDIQ' is appended.")
    add("description", "Meta description written", bool(a.description.strip()), "error", "Write a meta description: it is the snippet under the search result.")
    add("description_len", "Meta description is 70-160 characters", 70 <= len(a.description) <= 160, "warning", f"Currently {len(a.description)} characters.")
    add("slug", "URL slug is short and readable", bool(SLUG.match(a.slug)) and len(a.slug) <= 75, "error", "Lowercase words separated by hyphens, at most 75 characters.")
    add("category", "Category chosen", a.category in BY_SLUG, "error", "Choose a category.")
    add("excerpt", "Introduction (standfirst) written", len(a.excerpt.strip()) >= 40, "warning", "One or two sentences that say what the reader will learn.")
    add("tags", "At least one tag", bool(a.tags), "warning", "Tags connect related articles.")
    if a.image_url:
        add("image_alt", "Featured image has alt text", len(a.image_alt.strip()) >= 8, "error", "Describe the image for screen readers and search engines.")
    else:
        add("image", "Featured image", False, "warning", "Articles with an image get richer previews when shared.")
    add("body", "Body has at least 300 words", rendered["words"] >= 300, "warning", f"{rendered['words']} words so far.")
    add("headings", "Organised with section headings (##)", any(t["level"] == 2 for t in rendered["toc"]), "warning", "Break the text into sections.")
    block_errors = [s["error"] for s in rendered["segments"] if s["type"] == "block" and s["error"]]
    add("blocks", "Data blocks load without errors", not block_errors, "error", "; ".join(block_errors[:3]))
    has_data = bool(rendered["blocks"])
    add("sources", "Sources cited (data blocks or references)", has_data or bool(a.references), "error", "Add a data block or a reference for the figures.")
    internal = bool(re.search(r"\]\(/(?!/)", a.body)) or has_data or bool(a.region_ids or a.dataset_ids)
    add("internal_links", "Links to INDIQ pages", internal, "warning", "Link to the state, district or dataset pages the article discusses.")
    known = {n for s in a.data_snapshots.values() for n in s.get("numbers", [])}
    fig = grounding.check(" ".join([render.plain_text(a.body), a.excerpt, a.description]), known)
    add("figures", "Every figure traces to a data block", not fig["unmatched"], "warning",
        "Not found in this article's data: " + ", ".join(fig["unmatched"][:8]) + ". Check each has a cited source and period.")
    dup = db.scalar(select(Article.id).where(Article.id != (a.id or 0), func.lower(Article.title) == a.title.lower().strip()).limit(1))
    add("unique", "Title is unique on INDIQ", dup is None, "warning", "Another article has the same title.")
    if a.ai_assisted:
        add("review", "AI draft reviewed by an editor", a.reviewed_at is not None, "error", "Confirm you have checked every statement and figure.")
    return out


def score(chks: list[dict]) -> dict:
    return {"passed": sum(c["ok"] for c in chks), "total": len(chks), "errors": sum((not c["ok"]) and c["level"] == "error" for c in chks)}


def suggest_links(db: Session, a: Article) -> list[dict]:
    """States named in the text (and regions in its data blocks) that the text does not link to yet."""
    from app.services.seo import state_slugs  # local import

    text = render.plain_text(a.body)
    linked = set(re.findall(r"\]\((/[^)\s]+)\)", a.body))
    out = []
    for slug, (_rid, name) in state_slugs(db).items():
        path = f"/states/{slug}"
        if path not in linked and re.search(rf"\b{re.escape(name)}\b", text):
            out.append({"text": name, "path": path, "reason": "mentioned in the text"})
    for r in linked_pages(db, a)["regions"]:
        if r["path"] not in linked and all(o["path"] != r["path"] for o in out):
            out.append({"text": r["name"], "path": r["path"], "reason": "used in a data block"})
    for d in linked_pages(db, a)["datasets"]:
        if d["path"] not in linked:
            out.append({"text": d["title"], "path": d["path"], "reason": "dataset behind the figures"})
    return out[:12]


# ------------------------------------------------------------------ admin writes
def admin_view(db: Session, a: Article) -> dict:
    chks = checks(db, a)
    return {"id": a.id, "state": state(a), "version": a.version, "status": a.status,
            **{f: getattr(a, f) for f in EDITABLE}, "published_at": a.published_at.isoformat() if a.published_at else None,
            "content_updated_at": a.content_updated_at.isoformat() if a.content_updated_at else None,
            "created_at": a.created_at.isoformat(), "updated_at": a.updated_at.isoformat(), "old_slugs": a.old_slugs,
            "data_refreshed_at": a.data_refreshed_at.isoformat() if a.data_refreshed_at else None,
            "ai_assisted": a.ai_assisted, "ai_notes": a.ai_notes, "reviewed_at": a.reviewed_at.isoformat() if a.reviewed_at else None,
            "checks": chks, "score": score(chks), "link_suggestions": suggest_links(db, a)}


def admin_row(db: Session, a: Article) -> dict:
    chks = checks(db, a)
    return {"id": a.id, "slug": a.slug, "title": a.title, "category": a.category, "state": state(a), "featured": a.featured,
            "published_at": a.published_at.isoformat() if a.published_at else None, "updated_at": a.updated_at.isoformat(),
            "author": a.author_name, "ai_assisted": a.ai_assisted, "score": score(chks)}


def admin_list(db: Session, *, q: str | None, status: str | None, category: str | None) -> list[dict]:
    stmt = select(Article)
    if category:
        stmt = stmt.where(Article.category == category)
    for term in (q or "").split()[:6]:
        like = f"%{term[:40]}%"
        stmt = stmt.where(or_(Article.title.ilike(like), Article.slug.ilike(like), func.array_to_string(Article.tags, " ").ilike(like)))
    rows = [a for a in db.scalars(stmt.order_by(Article.updated_at.desc())) if not status or state(a) == status]
    return [admin_row(db, a) for a in rows[:500]]


def _validate_fields(data: dict) -> None:
    if "slug" in data and (not SLUG.match(data["slug"] or "") or len(data["slug"]) > 120):
        raise ArticleError("The slug must be lowercase words separated by hyphens.")
    if "category" in data and data["category"] not in BY_SLUG:
        raise ArticleError(f"Unknown category '{data['category']}'.")
    url = data.get("image_url")
    if url and not re.match(r"^(https://|/(?!/))", url):
        raise ArticleError("The image must be a site path (/...) or an https URL.")
    for key in ("author_url",):
        if data.get(key) and not str(data[key]).startswith("https://"):
            raise ArticleError("The author link must be an https URL.")
    for r in data.get("references") or []:
        if not str(r.get("title", "")).strip() or not str(r.get("url", "")).startswith("https://"):
            raise ArticleError("Every reference needs a title and an https URL.")


def _set_slug(db: Session, a: Article, slug: str) -> None:
    if slug == a.slug:
        return
    if db.scalar(select(Article.id).where(Article.slug == slug, Article.id != (a.id or 0))):
        raise ArticleError(f"Another article already uses the URL /articles/{slug}.", 409)
    for other in db.scalars(select(Article).where(Article.old_slugs.any(slug), Article.id != (a.id or 0))):
        other.old_slugs = [s for s in other.old_slugs if s != slug]  # the slug is reused: it stops redirecting
    if a.slug and a.published_at is not None and a.published_at <= now():  # once public, the old URL keeps working (301)
        a.old_slugs = list(dict.fromkeys([*a.old_slugs, a.slug]))[-20:]
    a.old_slugs = [s for s in a.old_slugs if s != slug]
    a.slug = slug


def _clean(data: dict) -> dict:
    out = dict(data)
    for k in ("tags", "keywords"):
        if k in out:
            out[k] = list(dict.fromkeys(t.strip().lower() if k == "tags" else t.strip() for t in out[k] if t and t.strip()))[:12]
    for k in ("region_ids", "dataset_ids"):
        if k in out:
            out[k] = list(dict.fromkeys(x.strip() for x in out[k] if x and x.strip()))[:12]
    if "seo_title" in out:
        out["seo_title"] = (out["seo_title"] or "").strip() or None
    if "image_url" in out:
        out["image_url"] = (out["image_url"] or "").strip() or None
    if "author_url" in out:
        out["author_url"] = (out["author_url"] or "").strip() or None
    return out


def create(db: Session, data: dict, *, author_default: str, snapshots: dict | None = None) -> Article:
    data = _clean(data)
    if not data.get("slug"):
        data["slug"] = slugify(data.get("title", ""))
    _validate_fields(data)
    a = Article(title=data.get("title", "").strip() or "Untitled article", category=data.get("category") or "indian-economy",
                author_name=(data.get("author_name") or author_default).strip(), status="draft", slug="")
    for f in EDITABLE:
        if f in data and f not in ("slug",):
            setattr(a, f, data[f])
    base, n = data["slug"], 2
    while db.scalar(select(Article.id).where(Article.slug == data["slug"])):
        data["slug"], n = f"{base}-{n}", n + 1
    a.slug = data["slug"]
    a.data_snapshots = dict(snapshots or {})
    sync_data(a)
    db.add(a)
    db.flush()
    return a


def update(db: Session, a: Article, data: dict, version: int) -> Article:
    if version != a.version:
        raise ArticleError("This article was changed in another window. Reload it before saving.", 409)
    data = _clean(data)
    _validate_fields(data)
    changed_content = any(f in data and data[f] != getattr(a, f) for f in CONTENT_FIELDS)
    if "slug" in data:
        _set_slug(db, a, data.pop("slug"))
    for f in EDITABLE:
        if f in data and f != "slug":
            setattr(a, f, data[f])
    if not a.title.strip():
        raise ArticleError("The title cannot be empty.")
    if changed_content and is_public(a):
        a.content_updated_at = now()
    sync_data(a)
    a.version += 1
    if is_public(a) or a.status == "published":
        invalidate()
    return a


def publish(db: Session, a: Article, *, at: datetime | None, confirm_reviewed: bool) -> Article:
    if a.ai_assisted and confirm_reviewed and a.reviewed_at is None:
        a.reviewed_at = now()
    errors = sync_data(a)
    blocking = [c for c in checks(db, a) if not c["ok"] and c["level"] == "error"]
    if errors or blocking:
        raise ArticleError("Fix these before publishing: " + "; ".join(c["label"] + (f" ({c['detail']})" if c["detail"] else "") for c in blocking)
                           + ("; " + "; ".join(errors) if errors and not blocking else ""), 422)
    if at is not None and at.tzinfo is None:
        at = at.replace(tzinfo=UTC)
    if at is None:
        # Republishing keeps the original publication date; a first publication (or a cancelled schedule) is dated now.
        at = a.published_at if (a.published_at and a.published_at <= now()) else now()
    a.status, a.published_at = "published", at
    a.version += 1
    invalidate()
    return a


def unpublish(db: Session, a: Article) -> Article:
    a.status = "draft"
    a.version += 1
    invalidate()
    return a


def delete(db: Session, a: Article) -> None:
    if a.status == "published":
        raise ArticleError("Unpublish the article before deleting it.", 409)
    db.delete(a)
    invalidate()
