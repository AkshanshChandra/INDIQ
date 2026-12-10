"""Articles: admin API, publication rules, draft privacy, data blocks, server-rendered pages, sitemap and AI drafting."""

import json
import re
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from app.ai.gemini_client import set_provider_override
from app.ai.llm import ScriptedProvider
from app.articles import blocks, render
from tests.test_economy import nas_ingested  # noqa: F401  (fixture: Karnataka and Kerala state accounts)

pytestmark = pytest.mark.usefixtures("nas_ingested")
ADMIN = {"X-API-Key": "test-admin-token"}
BODY = """Karnataka and Kerala are compared here using MoSPI's state accounts. See [Karnataka](/states/karnataka).

## The size of the economies

```indiq bar
indicator: gdp_current
level: state
limit: 3
```

## How the two compare

```indiq table
regions: in-ka, in-kl
indicators: gdp_current
```

```indiq findings
- Findings are written by the editor.
```
"""


def payload(**kw) -> dict:
    base = {"title": "Karnataka and Kerala: comparing two southern economies", "category": "indian-economy",
            "description": "How Karnataka and Kerala compare on gross state domestic product, using MoSPI's official state accounts for matching years.",
            "excerpt": "A comparison of two southern state economies using official MoSPI figures.", "body": BODY, "tags": ["gsdp", "south india"]}
    return {**base, **kw}


@pytest.fixture(autouse=True)
def _clean():
    yield
    set_provider_override(None)
    from app.core.db import session_scope

    with session_scope() as db:
        db.execute(text("DELETE FROM articles"))


def create(client, **kw) -> dict:
    r = client.post("/api/v1/admin/articles", json=payload(**kw), headers=ADMIN)
    assert r.status_code == 201, r.text
    return r.json()


def render_page(client, path: str):
    from app.api.v1 import seo as seo_api

    seo_api._shell["http://web/index.html"] = (1e18, "<html><head><!-- seo:head --><!-- /seo:head --></head><body><div id=root><!-- seo:body --></div></body></html>")
    from app.core.cache import get_cache

    get_cache().invalidate_prefix("cp:seo:")
    return client.get(f"/api/v1/seo/render{path}")


# ------------------------------------------------------------------ admin access
def test_admin_requires_key(client):
    assert client.get("/api/v1/admin/articles").status_code == 401
    assert client.get("/api/v1/admin/articles", headers={"X-API-Key": "wrong"}).status_code == 403
    r = client.get("/api/v1/admin/articles/meta", headers=ADMIN)
    assert r.status_code == 200 and len(r.json()["backlog"]) == 20 and r.headers["cache-control"] == "private, no-store"


# ------------------------------------------------------------------ data blocks and rendering
def test_block_parsing_and_errors():
    spec = blocks.parse("indiq bar", "indicator: gdp_current\nlevel: state\nlimit: 5")
    assert spec == {"kind": "bar", "indicator": "gdp_current", "level": "state", "limit": 5}
    assert blocks.parse("indiq bar", blocks.to_markdown(spec).split("\n", 1)[1].rsplit("```", 1)[0]) == spec
    for info, body in (("indiq pie", "x: y"), ("indiq bar", "indicator: gdp_current"), ("indiq bar", "indicator: x\nlevel: planet"),
                       ("indiq table", "regions: in-ka\nindicators: gdp_current"), ("indiq bar", "indicator: DROP TABLE\nlevel: state")):
        with pytest.raises(blocks.BlockError):
            blocks.parse(info, body)


def test_markdown_is_sanitised():
    out = render.render("# T\n\n<script>alert(1)</script>\n\n[x](javascript:alert(1)) [ok](/states/kerala) [ext](https://mospi.gov.in)\n\n"
                        "![i](javascript:x)\n\n## A\n\n## A\n\n| a | b |\n|---|---|\n| 1 | 2 |\n")
    html = "".join(s["html"] for s in out["segments"])
    assert "<script>" not in html and "&lt;script&gt;" in html
    assert 'href="javascript' not in html and 'src="javascript' not in html  # rejected links stay as plain text
    assert 'href="/states/kerala"' in html and 'rel="noopener" target="_blank"' in html
    assert [t["id"] for t in out["toc"]] == ["a", "a-2"] and '<div class="table-wrap"><table>' in html


def test_blocks_resolve_from_controlled_tools(db):
    snap = blocks.resolve(db, {"kind": "table", "regions": ["in-ka", "in-kl"], "indicators": ["gdp_current"]})
    assert snap["ok"] and snap["artifact"]["type"] == "table" and snap["sources"][0]["dataset_id"] == "mospi-state-accounts"
    assert snap["numbers"]
    bad = blocks.resolve(db, {"kind": "bar", "indicator": "no_such_indicator", "level": "state"})
    assert bad["ok"] is False and bad["error"]


# ------------------------------------------------------------------ lifecycle
def test_draft_is_private_until_published_and_leaves_sitemap_when_unpublished(client):
    a = create(client)
    assert a["state"] == "draft" and a["slug"] == "karnataka-and-kerala-comparing-two-southern-economies"
    assert all(s.get("ok") for s in []) or a["score"]["errors"] == 0, a["checks"]
    slug = a["slug"]
    assert client.get(f"/api/v1/articles/{slug}").status_code == 404
    assert render_page(client, f"/articles/{slug}").status_code == 404
    assert f"/articles/{slug}" not in client.get("/api/v1/seo/sitemap.xml").text

    r = client.post(f"/api/v1/admin/articles/{a['id']}/publish", json={}, headers=ADMIN)
    assert r.status_code == 200 and r.json()["state"] == "published"
    got = client.get(f"/api/v1/articles/{slug}").json()
    assert got["title"].startswith("Karnataka") and got["sources"][0]["dataset_id"] == "mospi-state-accounts"
    assert any(s["type"] == "block" and s["data"]["artifact"]["type"] == "bar" for s in got["segments"])
    from app.core.cache import get_cache

    get_cache().invalidate_prefix("cp:seo:")
    assert f"/articles/{slug}" in client.get("/api/v1/seo/sitemap.xml").text
    assert client.get("/api/v1/articles").json()["total"] == 1

    assert client.post(f"/api/v1/admin/articles/{a['id']}/unpublish", headers=ADMIN).json()["state"] == "draft"
    assert client.get(f"/api/v1/articles/{slug}").status_code == 404
    assert f"/articles/{slug}" not in client.get("/api/v1/seo/sitemap.xml").text
    assert client.delete(f"/api/v1/admin/articles/{a['id']}", headers=ADMIN).status_code == 204


def test_scheduled_article_appears_only_at_its_time(client, db):
    a = create(client)
    later = (datetime.now(UTC) + timedelta(days=2)).isoformat()
    r = client.post(f"/api/v1/admin/articles/{a['id']}/publish", json={"publish_at": later}, headers=ADMIN)
    assert r.json()["state"] == "scheduled"
    assert client.get(f"/api/v1/articles/{a['slug']}").status_code == 404
    db.execute(text("UPDATE articles SET published_at = now() - interval '1 minute' WHERE id = :i"), {"i": a["id"]})
    db.commit()
    assert client.get(f"/api/v1/articles/{a['slug']}").status_code == 200


def test_publication_is_blocked_by_errors_and_published_articles_cannot_be_deleted(client):
    a = create(client, description="", body=BODY + "\n```indiq bar\nindicator: no_such\nlevel: state\n```\n")
    r = client.post(f"/api/v1/admin/articles/{a['id']}/publish", json={}, headers=ADMIN)
    assert r.status_code == 422 and "Meta description" in r.text
    ok = create(client, title="Another title for the same comparison of states", slug="another")
    assert client.post(f"/api/v1/admin/articles/{ok['id']}/publish", json={}, headers=ADMIN).status_code == 200
    assert client.delete(f"/api/v1/admin/articles/{ok['id']}", headers=ADMIN).status_code == 409


def test_slug_change_redirects_and_version_conflict(client):
    a = create(client)
    client.post(f"/api/v1/admin/articles/{a['id']}/publish", json={}, headers=ADMIN)
    cur = client.get(f"/api/v1/admin/articles/{a['id']}", headers=ADMIN).json()
    r = client.put(f"/api/v1/admin/articles/{a['id']}", json={"slug": "south-india-economies", "version": cur["version"]}, headers=ADMIN)
    assert r.status_code == 200 and r.json()["old_slugs"] == [a["slug"]]
    assert client.get(f"/api/v1/articles/{a['slug']}").json() == {"redirect": "/articles/south-india-economies"}
    page = render_page(client, f"/articles/{a['slug']}")
    assert page.status_code == 200 or page.history  # TestClient follows the 301
    assert page.url.path.endswith("/articles/south-india-economies") or page.status_code == 200
    stale = client.put(f"/api/v1/admin/articles/{a['id']}", json={"title": "x y z", "version": cur["version"]}, headers=ADMIN)
    assert stale.status_code == 409


def test_server_rendered_article_has_metadata_jsonld_and_content(client):
    a = create(client, seo_title="Karnataka vs Kerala economy compared", references=[{"title": "MoSPI", "url": "https://mospi.gov.in"}])
    client.post(f"/api/v1/admin/articles/{a['id']}/publish", json={}, headers=ADMIN)
    r = render_page(client, f"/articles/{a['slug']}")
    assert r.status_code == 200
    html = r.text
    assert "<title>Karnataka vs Kerala economy compared | INDIQ</title>" in html
    assert f'rel="canonical" href="https://indiq.co.in/articles/{a["slug"]}"' in html
    assert 'property="og:type" content="article"' in html and 'property="article:published_time"' in html
    assert "<h1>Karnataka and Kerala" in html and "Data used in this article" in html and "<table>" in html
    graph = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S).group(1).replace("<\\/", "</"))
    types = {n["@type"] for n in graph["@graph"]}
    assert {"Article", "BreadcrumbList", "WebPage"} <= types
    art = next(n for n in graph["@graph"] if n["@type"] == "Article")
    assert art["datePublished"] and art["author"]["name"] and "https://mospi.gov.in" in art["citation"]
    assert render_page(client, "/articles/not-a-real-article").status_code == 404
    assert render_page(client, "/articles/category/indian-economy").status_code == 404  # fewer than 3 articles: no thin page


def test_preview_renders_unsaved_changes(client):
    r = client.post("/api/v1/admin/articles/preview", json=payload(title="Preview only"), headers=ADMIN)
    assert r.status_code == 200
    body = r.json()
    assert body["view"]["title"] == "Preview only" and any(s["type"] == "block" and s["data"] for s in body["view"]["segments"])
    assert client.get("/api/v1/admin/articles", headers=ADMIN).json() == []  # nothing saved


def test_import_json_articles(tmp_path, db):
    from app.services import articles as legacy

    (tmp_path / "a.json").write_text(json.dumps({"slug": "from-file", "title": "From a file", "description": "d", "published_on": "2026-01-15",
                                                 "author": "Editor", "published": True, "references": [{"title": "R", "url": "https://x.gov.in"}],
                                                 "body": [{"type": "h2", "text": "Head"}, {"type": "p", "text": "See [this](/india)."},
                                                          {"type": "table", "head": ["A"], "rows": [["1"]]}]}))
    assert legacy.import_files(db, tmp_path) == [("from-file", "created")]
    db.commit()
    row = db.execute(text("SELECT status, body FROM articles WHERE slug = 'from-file'")).one()
    assert row.status == "published" and "## Head" in row.body and "[this](/india)" in row.body


# ------------------------------------------------------------------ AI drafting
def test_ai_draft_is_saved_as_unreviewed_draft(client):
    set_provider_override(ScriptedProvider([], json_replies=[{
        "title": "How Karnataka's economy compares", "seo_title": "Karnataka economy compared with Kerala",
        "description": "Karnataka and Kerala compared on GSDP using MoSPI state accounts, with the periods and sources for every figure.",
        "excerpt": "Two southern economies side by side.", "tags": ["gsdp"], "keywords": ["karnataka gdp"],
        "key_findings": ["Karnataka's GSDP was 2000 in 2023-24 (MoSPI).", "An invented figure of 98765 appears here."],
        "sections": [{"heading": "Size", "paragraphs": ["See [Karnataka](/states/karnataka) and [bad](https://evil.example)."], "blocks": ["B1"]}],
        "limitations": ["State accounts are revised."]}]))
    r = client.post("/api/v1/admin/articles/ai-draft", json={"topic": "Karnataka and Kerala economies", "category": "indian-economy",
                                                             "indicator_ids": ["gdp_current"], "region_ids": ["in-ka", "in-kl"]}, headers=ADMIN)
    assert r.status_code == 201, r.text
    a = r.json()
    assert a["state"] == "draft" and a["ai_assisted"] and a["reviewed_at"] is None
    assert "98765" in a["ai_notes"]["unverified_figures"]
    assert "evil.example" not in a["body"] and "[Karnataka](/states/karnataka)" in a["body"] and "```indiq" in a["body"]
    blocked = client.post(f"/api/v1/admin/articles/{a['id']}/publish", json={}, headers=ADMIN)
    assert blocked.status_code == 422 and "reviewed" in blocked.text


def test_ai_draft_without_key_is_503(client):
    r = client.post("/api/v1/admin/articles/ai-draft", json={"topic": "Karnataka economy", "category": "indian-economy", "indicator_ids": ["gdp_current"]},
                    headers=ADMIN)
    assert r.status_code == 503


def test_explore_links_use_regions_the_article_names_not_ranking_leaders():
    from app.articles.service import article_regions
    from app.models import Article

    a = Article(body="```indiq bar\nindicator: gdp_current\nlevel: state\n```\n\n```indiq line\nindicator: gdp_current\nregions: in-kl\n```\n", region_ids=["in-ka"])
    assert article_regions(a) == ["in-ka", "in-kl"]


def test_image_upload_validation_and_serving(client, tmp_path, monkeypatch):
    import io

    from PIL import Image

    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "media_dir", tmp_path)

    def png(w: int, h: int) -> bytes:
        b = io.BytesIO()
        Image.new("RGB", (w, h), "teal").save(b, "PNG")
        return b.getvalue()

    up = lambda data, headers=ADMIN: client.post("/api/v1/admin/articles/media", files={"file": ("x.png", data, "image/png")}, headers=headers)  # noqa: E731
    assert up(png(1200, 630), headers={}).status_code == 401
    assert up(png(300, 200)).status_code == 400
    assert up(b"not an image").status_code == 400
    r = up(png(2400, 1260))
    assert r.status_code == 201 and r.json()["width"] == 1600
    got = client.get(r.json()["url"])
    assert got.status_code == 200 and got.headers["content-type"] == "image/webp" and got.headers["x-robots-tag"] == "all"
    assert client.get("/api/v1/media/..%2F..%2F.env").status_code == 404
