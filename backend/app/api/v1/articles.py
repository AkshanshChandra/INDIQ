"""Articles: the public reading API and the admin API used by the article editor (``/admin/articles``).

Public routes return published articles only. Admin routes need an admin ``X-API-Key`` (the same keys as ingestion:
``ADMIN_TOKEN`` or ``python -m app.cli create-api-key``).
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.articles import blocks, catalogue, drafting, media, service
from app.core.config import get_settings
from app.core.db import get_db
from app.core.security import require_admin
from app.models import Article

router = APIRouter(tags=["articles"])
admin = APIRouter(prefix="/admin/articles", tags=["articles (admin)"], dependencies=[Depends(require_admin)])


def _author_default() -> str:
    from app.services.seo import CREATOR_NAME

    return CREATOR_NAME


# ------------------------------------------------------------------ public
@router.get("/articles", summary="Published articles, newest first, with search, category and tag filters")
def list_articles(q: str | None = Query(None, max_length=80), category: str | None = Query(None, max_length=40), tag: str | None = Query(None, max_length=48),
                  page: int = Query(1, ge=1, le=500), per_page: int = Query(12, ge=1, le=48), db: Session = Depends(get_db)) -> dict:
    return service.list_public(db, q=q, category=category, tag=tag, page=page, per_page=per_page)


@router.get("/articles/categories", summary="Article categories with the number of published articles")
def list_categories(db: Session = Depends(get_db)) -> list[dict]:
    return service.categories(db)


@router.get("/articles/{slug}", summary="One published article (an old slug answers with the new path in 'redirect')")
def get_article(slug: str, db: Session = Depends(get_db)) -> dict:
    a, moved = service.get_public(db, slug)
    if moved:
        return {"redirect": f"/articles/{moved}"}
    if a is None:
        raise HTTPException(404, f"Article '{slug}' not found")
    return service.view(db, a)


@router.get("/media/{name}", summary="An article image", include_in_schema=False)
def get_media(name: str) -> FileResponse:
    p = media.path_for(name)
    if p is None:
        raise HTTPException(404, "Image not found")
    # Article images may appear in image search (other API responses are noindex).
    return FileResponse(p, media_type="image/webp", headers={"Cache-Control": "public, max-age=31536000, immutable", "X-Robots-Tag": "all"})


# ------------------------------------------------------------------ admin
class Reference(BaseModel):
    title: str = Field(..., max_length=300)
    url: str = Field(..., max_length=1000)
    publisher: str | None = Field(None, max_length=200)


class ArticleIn(BaseModel):
    slug: str | None = Field(None, max_length=120)
    title: str | None = Field(None, max_length=200)
    seo_title: str | None = Field(None, max_length=120)
    description: str | None = Field(None, max_length=320)
    excerpt: str | None = Field(None, max_length=1200)
    body: str | None = Field(None, max_length=200_000)
    category: str | None = Field(None, max_length=40)
    tags: list[str] | None = Field(None, max_length=12)
    keywords: list[str] | None = Field(None, max_length=12)
    image_url: str | None = Field(None, max_length=1000)
    image_alt: str | None = Field(None, max_length=300)
    image_caption: str | None = Field(None, max_length=300)
    author_name: str | None = Field(None, max_length=120)
    author_role: str | None = Field(None, max_length=160)
    author_url: str | None = Field(None, max_length=1000)
    featured: bool | None = None
    region_ids: list[str] | None = Field(None, max_length=12)
    dataset_ids: list[str] | None = Field(None, max_length=12)
    references: list[Reference] | None = Field(None, max_length=40)

    def data(self) -> dict:
        d = self.model_dump(exclude_unset=True, exclude_none=False)
        if d.get("references") is not None:
            d["references"] = [r.model_dump(exclude_none=True) for r in self.references or []]
        return {k: ("" if v is None and k in ("description", "excerpt", "body", "image_alt", "image_caption", "author_role") else v) for k, v in d.items()}


class ArticleUpdate(ArticleIn):
    version: int


class PreviewIn(ArticleIn):
    id: int | None = None


class PublishIn(BaseModel):
    publish_at: datetime | None = None
    confirm_reviewed: bool = False


class DraftIn(BaseModel):
    topic: str = Field(..., min_length=8, max_length=200)
    category: str = Field(..., max_length=40)
    brief: str = Field("", max_length=2000)
    indicator_ids: list[str] = Field(..., min_length=1, max_length=4)
    region_ids: list[str] = Field(default_factory=list, max_length=8)
    level: Literal["state", "district"] = "state"


def _get(db: Session, article_id: int) -> Article:
    a = db.get(Article, article_id)
    if a is None:
        raise HTTPException(404, "Article not found")
    return a


def _run(fn, *args, **kwargs):  # noqa: ANN001, ANN202
    try:
        return fn(*args, **kwargs)
    except service.ArticleError as exc:
        raise HTTPException(exc.status, str(exc)) from None
    except (drafting.DraftError, media.MediaError) as exc:
        raise HTTPException(400, str(exc)) from None


@admin.get("/meta", summary="Categories, block reference, topic backlog and whether AI drafting is available")
def admin_meta() -> dict:
    return {"categories": catalogue.CATEGORIES, "category_page_min": catalogue.CATEGORY_PAGE_MIN, "backlog": catalogue.BACKLOG,
            "blocks": [{"kind": k.name, "label": k.label, "required": k.required, "optional": k.optional, "example": f"```indiq {k.name}\n{k.example}\n```"}
                       for k in blocks.KINDS.values()],
            "ai_enabled": get_settings().ai_enabled, "author_default": _author_default()}


@admin.get("", summary="All articles (drafts, scheduled and published) with SEO completeness")
def admin_list(q: str | None = Query(None, max_length=80), status: Literal["draft", "scheduled", "published"] | None = None,
               category: str | None = Query(None, max_length=40), db: Session = Depends(get_db)) -> list[dict]:
    return service.admin_list(db, q=q, status=status, category=category)


@admin.post("", status_code=201, summary="Create a draft")
def admin_create(body: ArticleIn, db: Session = Depends(get_db)) -> dict:
    a = _run(service.create, db, body.data(), author_default=_author_default())
    db.commit()
    return service.admin_view(db, a)


@admin.post("/preview", summary="Render unsaved changes exactly as the public page would show them")
def admin_preview(body: PreviewIn, db: Session = Depends(get_db)) -> dict:
    base = db.get(Article, body.id) if body.id else None
    data = body.data()
    data.pop("id", None)
    a = Article(id=base.id if base else None, slug=(base.slug if base else "preview"), title="Untitled article", seo_title=None, description="", excerpt="", body="",
                category="indian-economy", tags=[], keywords=[], image_url=None, image_alt="", image_caption="", author_name=_author_default(),
                author_role="", author_url=None, status="draft", featured=False, published_at=base.published_at if base else None,
                content_updated_at=base.content_updated_at if base else None, region_ids=[], dataset_ids=[], references=[],
                data_snapshots=dict(base.data_snapshots) if base else {}, data_refreshed_at=None, ai_assisted=bool(base and base.ai_assisted),
                ai_notes={}, reviewed_at=base.reviewed_at if base else None, old_slugs=[], version=0)
    for k, v in service._clean(data).items():  # noqa: SLF001
        if k in service.EDITABLE and v is not None:
            setattr(a, k, v)
    out = service.view(db, a, resolve_missing=True)
    # the preview's resolved blocks count for the checks, as they will once saved
    for seg in out["segments"]:
        if seg["type"] == "block" and seg["key"] and seg["data"]:
            a.data_snapshots[seg["key"]] = seg["data"]
    chks = service.checks(db, a)
    if base is None:
        db.expunge_all()
    else:
        db.rollback()
    return {"view": out, "checks": chks, "score": service.score(chks)}


@admin.get("/{article_id}", summary="One article, with checks and link suggestions")
def admin_get(article_id: int, db: Session = Depends(get_db)) -> dict:
    return service.admin_view(db, _get(db, article_id))


@admin.put("/{article_id}", summary="Save changes (send the version you loaded; a newer one answers 409)")
def admin_update(article_id: int, body: ArticleUpdate, db: Session = Depends(get_db)) -> dict:
    a = _get(db, article_id)
    data = body.data()
    version = data.pop("version")
    _run(service.update, db, a, data, version)
    db.commit()
    return service.admin_view(db, a)


@admin.post("/{article_id}/publish", summary="Publish now, or schedule with publish_at")
def admin_publish(article_id: int, body: PublishIn, db: Session = Depends(get_db)) -> dict:
    a = _get(db, article_id)
    _run(service.publish, db, a, at=body.publish_at, confirm_reviewed=body.confirm_reviewed)
    db.commit()
    return service.admin_view(db, a)


@admin.post("/{article_id}/unpublish", summary="Return to draft: removed from the site and the sitemap at once")
def admin_unpublish(article_id: int, db: Session = Depends(get_db)) -> dict:
    a = _get(db, article_id)
    service.unpublish(db, a)
    db.commit()
    return service.admin_view(db, a)


@admin.post("/{article_id}/refresh-data", summary="Reload every data block from the current data")
def admin_refresh(article_id: int, db: Session = Depends(get_db)) -> dict:
    a = _get(db, article_id)
    errors = service.sync_data(a, refresh=True)
    a.version += 1
    if service.is_public(a):
        service.invalidate()
    db.commit()
    return {**service.admin_view(db, a), "refresh_errors": errors}


@admin.delete("/{article_id}", status_code=204, summary="Delete a draft (published articles must be unpublished first)")
def admin_delete(article_id: int, db: Session = Depends(get_db)) -> None:
    _run(service.delete, db, _get(db, article_id))
    db.commit()


@admin.post("/media", status_code=201, summary="Upload a featured or inline image (PNG, JPEG or WebP; re-encoded to WebP)")
async def admin_upload(file: UploadFile = File(...)) -> dict:
    raw = await file.read(media.MAX_BYTES + 1)
    return _run(media.save_image, raw)


@admin.post("/ai-draft", status_code=201, summary="Generate a draft with Gemini from selected INDIQ data (saved as a draft, never published)")
def admin_ai_draft(body: DraftIn, db: Session = Depends(get_db)) -> dict:
    a = _run(drafting.draft, db, topic=body.topic, category=body.category, brief=body.brief, indicator_ids=body.indicator_ids,
             region_ids=body.region_ids, level=body.level, author=_author_default())
    db.commit()
    return service.admin_view(db, a)


@admin.post("/{article_id}/ai-seo", summary="Suggest an SEO title, meta description, standfirst and tags (not saved)")
def admin_ai_seo(article_id: int, db: Session = Depends(get_db)) -> dict:
    return _run(drafting.suggest_seo, db, _get(db, article_id))
