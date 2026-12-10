"""Search-engine support: server-rendered page shells, page metadata for the SPA, and the XML sitemap.

nginx routes page requests to ``/api/v1/seo/render/<path>`` (falling back to the static SPA if this fails) and
``/sitemap.xml`` to ``/api/v1/seo/sitemap.xml``.
"""

import hashlib
import time

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy.orm import Session

from app.articles import service as art
from app.core.cache import get_cache
from app.core.config import get_settings
from app.core.db import get_db
from app.services import seo

router = APIRouter(prefix="/seo", tags=["seo"])
PAGE_TTL = 600
_shell: dict[str, tuple[float, str]] = {}


def _key(*parts: object) -> str:
    return "cp:seo:" + hashlib.sha1(":".join(str(p) for p in parts).encode()).hexdigest()[:24]


def shell_html() -> str:
    """The built index.html, fetched from the web container (re-read at most every 15 s, so a redeploy is picked up at once)."""
    url = get_settings().seo_shell_url
    hit = _shell.get(url)
    if hit and hit[0] > time.monotonic():
        return hit[1]
    try:
        res = httpx.get(url, timeout=3.0)
        res.raise_for_status()
    except httpx.HTTPError as exc:
        if hit:
            return hit[1]
        raise HTTPException(503, f"Page shell unavailable: {type(exc).__name__}") from exc
    _shell[url] = (time.monotonic() + 15, res.text)
    return res.text


@router.get("/meta", summary="Metadata for one page (title, description, canonical, robots, JSON-LD)")
def meta(path: str = Query(..., max_length=300, description="Site path, e.g. /states/maharashtra"), db: Session = Depends(get_db)) -> dict:
    return get_cache().cached(_key("meta", seo.normalise(path)), PAGE_TTL, lambda: seo.resolve(db, path).meta())


# HEAD is answered like GET without a body (uptime monitors, link checkers and preview tools use it).
@router.get("/sitemap.xml", summary="XML sitemap of indexable pages", response_class=Response)
@router.head("/sitemap.xml", include_in_schema=False, response_class=Response)
def sitemap(db: Session = Depends(get_db)) -> Response:
    body = get_cache().cached(_key("sitemap"), 3600, lambda: seo.sitemap(db))
    # The sitemap is not an API payload: it sets its own X-Robots-Tag, so the generic API "noindex" (main.py) does not apply.
    return Response(body, media_type="application/xml", headers={"Cache-Control": "public, max-age=3600", "X-Robots-Tag": "all"})


@router.get("/articles", summary="Published articles (newest first). See also /articles for search and filters")
def list_articles(db: Session = Depends(get_db)) -> list[dict]:
    return [art.summary(a) for a in art.published(db)]


@router.get("/articles/{slug}", summary="One published article (same as /articles/{slug})")
def get_article(slug: str, db: Session = Depends(get_db)) -> dict:
    a, moved = art.get_public(db, slug)
    if moved:
        return {"redirect": f"/articles/{moved}"}
    if a is None:
        raise HTTPException(404, f"Article '{slug}' not found")
    return art.view(db, a)


@router.api_route("/render/{path:path}", methods=["GET", "HEAD"], include_in_schema=False, response_class=HTMLResponse)
def render(path: str, request: Request, db: Session = Depends(get_db)) -> Response:
    clean = seo.normalise(path)
    shell = shell_html()
    # The key includes the shell's hash: after a frontend deploy, pages are never served with the old build's asset URLs.
    key = _key("render", clean, hashlib.sha1(shell.encode()).hexdigest()[:12])
    cached = get_cache().get(key)
    if cached is None:
        page = seo.resolve(db, clean)
        if page.status == 301 and page.redirect:
            cached = {"status": 301, "location": page.redirect}
        else:
            cached = {"status": page.status, "html": seo.render(shell, page)}
        get_cache().set(key, cached, PAGE_TTL)
    if cached["status"] == 301:
        q = request.url.query
        return RedirectResponse(cached["location"] + (f"?{q}" if q else ""), status_code=301)
    return HTMLResponse(cached["html"], status_code=cached["status"],
                        headers={"Cache-Control": "no-cache", "X-Robots-Tag": "all" if cached["status"] == 200 else "noindex"})
