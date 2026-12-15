"""Search-engine rendering: metadata, canonical URLs, status codes, structured data, sitemap and articles."""

import json
import re
from pathlib import Path
from xml.etree import ElementTree

import pytest

from app.services import articles, seo
from ingestion.regions import STATE_ISO, slugify

pytestmark = pytest.mark.usefixtures("econ")
from tests.test_economy import econ, mpi_ingested, nas_ingested  # noqa: E402,F401  (fixtures)

S = "/api/v1/seo"
SHELL = ("<!doctype html><html lang=\"en\"><head><!-- seo:head --><title>x</title><!-- /seo:head --></head>"
         "<body><div id=\"root\"><!-- seo:body --><div class=\"boot\"></div></div></body></html>")


@pytest.fixture()
def shell(monkeypatch):
    import app.api.v1.seo as api_seo
    from app.core.cache import get_cache

    get_cache().invalidate_prefix("cp:seo:")
    monkeypatch.setattr(api_seo, "shell_html", lambda: SHELL)


def meta(client, path):
    return client.get(f"{S}/meta", params={"path": path}).json()


def test_frontend_state_slugs_match_backend():
    ts = (Path(__file__).resolve().parents[2] / "frontend/src/seo/stateSlugs.ts").read_text()
    pairs = dict(re.findall(r"'(in-[a-z]{2})': '([a-z0-9-]+)'", ts))
    expected = {iso.lower(): slugify(name) for name, iso in STATE_ISO.items()}
    assert pairs == expected


def test_indian_number_formatting():
    assert seo.indian(3024621) == "30,24,621" and seo.indian(999) == "999" and seo.indian(1234567.891, 2) == "12,34,567.89"
    assert seo.fmt(3024621, "₹ crore") == "₹30.25 lakh crore" and seo.fmt(317801, "₹") == "₹3,17,801" and seo.fmt(7.80, "%") == "7.8%"


def test_unique_metadata_per_page(client):
    home, state, district = meta(client, "/"), meta(client, "/states/karnataka"), meta(client, "/states/karnataka/northtest")
    titles = {home["title"], state["title"], district["title"], meta(client, "/economy/employment")["title"]}
    assert len(titles) == 4
    assert state["title"].startswith("Karnataka Statistics") and state["canonical"] == "https://indiq.co.in/states/karnataka" and state["robots"] == "index,follow"
    assert "₹" in state["description"] and len(state["description"]) <= 160  # built from stored values
    assert district["title"].startswith("Northtest District, Karnataka") and "MPI headcount 5%" in district["description"]


def test_districts_without_district_data_are_noindex(client):
    assert meta(client, "/states/karnataka/northtest")["robots"] == "index,follow"
    assert meta(client, "/states/kerala/coasttest")["robots"] == "noindex,follow"  # no MPI or Census value: not indexable


def test_status_codes_redirects_and_noindex(client, shell):
    assert client.get(f"{S}/render/states/atlantis").status_code == 404
    assert client.get(f"{S}/render/states/karnataka/nowhere").status_code == 404
    assert client.get(f"{S}/render/no/such/page").status_code == 404
    r = client.get(f"{S}/render/economy/regions/in-ka", params={"x": "1"}, follow_redirects=False)
    assert r.status_code == 301 and r.headers["location"] == "/states/karnataka?x=1"
    assert meta(client, "/regions/in-ka")["robots"] == "noindex,follow" and meta(client, "/regions/in-ka")["canonical"].endswith("/states/karnataka")
    assert meta(client, "/settings")["robots"].startswith("noindex")
    assert meta(client, "/articles")["robots"] == "noindex,follow"  # nothing published yet


def test_render_fills_head_and_body(client, shell):
    r = client.get(f"{S}/render/states/karnataka", params={"utm_source": "x"})
    assert r.status_code == 200 and r.headers["cache-control"] == "no-cache"
    html = r.text
    assert html.count("<title>") == 1 and "<title>Karnataka Statistics" in html
    assert '<link rel="canonical" href="https://indiq.co.in/states/karnataka" />' in html  # query parameters never enter the canonical
    assert '<meta name="robots" content="index,follow" />' in html and 'property="og:image" content="https://indiq.co.in/brand/og-image.png"' in html
    body = html.split('<div class="seo-prerender">', 1)[1]
    assert body.count("<h1>") == 1 and "<h2>Key indicators</h2>" in body and 'href="/states/karnataka/northtest"' in body
    assert "<script" not in body  # content is text and links only
    ld = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S).group(1))
    types = [n["@type"] for n in ld["@graph"]]
    assert types == ["WebPage", "BreadcrumbList"] and ld["@graph"][0]["about"]["name"] == "Karnataka"
    crumbs = [i["name"] for i in ld["@graph"][1]["itemListElement"]]
    assert crumbs == ["INDIQ", "India", "States", "Karnataka"]


def test_home_and_dataset_structured_data(client, shell):
    home = client.get(f"{S}/render/").text
    ld = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', home, re.S).group(1))
    assert {n["@type"] for n in ld["@graph"]} == {"WebPage", "Organization", "WebSite"}
    org = next(n for n in ld["@graph"] if n["@type"] == "Organization")
    assert org["founder"] == {"@type": "Person", "name": "Akshansh Chandra", "sameAs": ["https://github.com/AkshanshChandra"],
                              "image": "https://indiq.co.in/people/akshansh-chandra.jpg"}
    assert "<h2>Built by</h2>" in home and "Akshansh Chandra</a>" in home
    ds = client.get(f"{S}/render/datasets/mospi-state-accounts").text
    graph = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', ds, re.S).group(1))["@graph"]
    d = next(n for n in graph if n["@type"] == "Dataset")
    assert d["name"].startswith("State domestic product") and d["creator"]["name"].startswith("Ministry of Statistics")
    assert d["license"] and d["distribution"][0]["contentUrl"].endswith("/api/v1/export/csv?dataset=mospi-state-accounts")
    assert "aggregateRating" not in d and "review" not in json.dumps(graph)


def test_ga4_and_verification_only_when_configured(client, shell, monkeypatch):
    from app.core.cache import get_cache
    from app.core.config import get_settings

    assert "googletagmanager" not in client.get(f"{S}/render/").text
    s = get_settings()
    monkeypatch.setattr(s, "ga4_measurement_id", "G-TEST12345")
    monkeypatch.setattr(s, "google_site_verification", "abc123")
    monkeypatch.setattr(s, "business_profile_verification", "bpv-Token_1")
    get_cache().invalidate_prefix("cp:seo:")
    html = client.get(f"{S}/render/").text
    assert "gtag/js?id=G-TEST12345" in html and '"ga4":"G-TEST12345"' in html and "send_page_view:false" in html
    assert '<meta name="google-site-verification" content="abc123" />' in html
    assert '<meta name="business-profile-verification" content="bpv-Token_1" />' in html
    monkeypatch.setattr(s, "ga4_measurement_id", "G-BAD'><script>")
    get_cache().invalidate_prefix("cp:seo:")
    assert "googletagmanager" not in client.get(f"{S}/render/").text  # malformed ids are ignored, never echoed
    get_cache().invalidate_prefix("cp:seo:")


def test_clarity_only_when_configured_and_never_on_admin(client, shell, monkeypatch):
    from app.core.cache import get_cache
    from app.core.config import get_settings

    assert "clarity.ms" not in client.get(f"{S}/render/").text
    s = get_settings()
    monkeypatch.setattr(s, "clarity_project_id", "abc123xyz9")
    get_cache().invalidate_prefix("cp:seo:")
    html = client.get(f"{S}/render/").text
    assert 'https://www.clarity.ms/tag/"+i' in html and '"clarity","script","abc123xyz9")' in html
    assert "abc123xyz9" in client.get(f"{S}/render/states").text
    for private in ("/admin", "/admin/articles", "/settings"):
        assert "clarity.ms" not in client.get(f"{S}/render{private}").text, private
    monkeypatch.setattr(s, "clarity_project_id", 'x");alert(1)//')
    get_cache().invalidate_prefix("cp:seo:")
    assert "clarity.ms" not in client.get(f"{S}/render/").text  # malformed ids are ignored, never echoed
    get_cache().invalidate_prefix("cp:seo:")


def test_sitemap(client):
    r = client.get(f"{S}/sitemap.xml")
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/xml")
    root = ElementTree.fromstring(r.content)
    ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    locs = [u.find("s:loc", ns).text for u in root.findall("s:url", ns)]
    assert len(locs) == len(set(locs)) and all(u.startswith("https://indiq.co.in/") for u in locs)
    assert "https://indiq.co.in/states/karnataka/northtest" in locs and "https://indiq.co.in/datasets/mospi-state-accounts" in locs
    assert "https://indiq.co.in/states/kerala/coasttest" not in locs  # noindex pages are excluded
    assert not any("/api/" in u or "/settings" in u or "/regions/" in u or "/articles" in u for u in locs)
    lastmods = [u.find("s:lastmod", ns) for u in root.findall("s:url", ns)]
    assert any(lm is not None and re.fullmatch(r"\d{4}-\d{2}-\d{2}", lm.text) for lm in lastmods)


def test_api_responses_are_not_indexed(client):
    r = client.get("/api/v1/economy/categories")
    assert r.headers["x-robots-tag"] == "noindex"


def test_articles_infrastructure(tmp_path):
    good = {"slug": "state-economies", "title": "Which states have the largest economies?", "description": "A look at GSDP.", "published_on": "2026-12-10",
            "author": "INDIQ", "published": True,
            "body": [{"type": "h2", "text": "GSDP"}, {"type": "p", "text": "See [the data](/economy/states) <b>now</b>."},
                     {"type": "table", "head": ["State", "GSDP"], "rows": [["A", "1"]]}],
            "references": [{"title": "MoSPI", "url": "https://esankhyiki.mospi.gov.in/"}]}
    (tmp_path / "a.json").write_text(json.dumps(good))
    (tmp_path / "draft.json").write_text(json.dumps({**good, "slug": "draft", "published": False}))
    articles._load.cache_clear()
    pub = articles.published(tmp_path)
    assert [a["slug"] for a in pub] == ["state-economies"] and articles.get("draft", tmp_path) is None
    body = articles.body_html(pub[0])
    assert '<a href="/economy/states">the data</a>' in body and "&lt;b&gt;now&lt;/b&gt;" in body  # links allowed, HTML escaped
    with pytest.raises(articles.ArticleError):
        articles.validate({**good, "references": [{"title": "x", "url": "javascript:alert(1)"}]})
    with pytest.raises(articles.ArticleError):
        articles.validate({**good, "slug": "Bad Slug"})
    articles._load.cache_clear()


def test_head_requests_are_answered_like_get(client):
    from app.api.v1 import seo as seo_api

    seo_api._shell["http://web/index.html"] = (1e18, "<html><head><!-- seo:head --><!-- /seo:head --></head><body><div id=root><!-- seo:body --></div></body></html>")
    get, head = client.get("/api/v1/seo/sitemap.xml"), client.head("/api/v1/seo/sitemap.xml")
    assert head.status_code == 200 and head.content == b"" and head.headers["content-type"] == get.headers["content-type"]
    assert head.headers["content-length"] == get.headers["content-length"]  # same (compressed) length as GET
    assert client.head("/api/v1/seo/render/states").status_code == 200
    assert client.head("/api/v1/seo/render/states/atlantis").status_code == 404


def test_sitemap_is_not_marked_noindex_but_api_responses_still_are(client):
    assert client.get("/api/v1/seo/sitemap.xml").headers["x-robots-tag"] == "all"
    assert client.head("/api/v1/seo/sitemap.xml").headers["x-robots-tag"] == "all"
    for path in ("/api/v1/articles", "/api/v1/seo/meta?path=/", "/api/v1/admin/articles", "/api/v1/ai/status", "/api/v1/health"):
        assert client.get(path).headers["x-robots-tag"] == "noindex", path


def _dataset_jsonld(client, dataset_id: str) -> tuple[dict, str]:
    html = client.get(f"{S}/render/datasets/{dataset_id}").text
    graph = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S).group(1))["@graph"]
    return next(n for n in graph if n["@type"] == "Dataset"), html


def test_dataset_license_states_verified_terms(client, shell):
    # NITI Aayog's MPI report states only "Copyright @ NITI Aayog, 2023": the licence must say so, not imply an open licence.
    d, html = _dataset_jsonld(client, "niti-mpi-2023")
    lic = d["license"]
    assert lic["@type"] == "CreativeWork" and lic["url"] == "https://www.niti.gov.in/website-policy"
    assert "No open licence" in lic["name"] and "NITI Aayog" in lic["name"]
    assert not re.search(r"(?i)creative commons|\bCC[ -]BY|public domain|GODL|Open Data Licen", lic["name"])
    assert '<dt>Licence</dt><dd><a href="https://www.niti.gov.in/website-policy" rel="nofollow">' in html
    # An open licence keeps its name and URL.
    d, _ = _dataset_jsonld(client, "mospi-state-accounts")
    assert d["license"] == {"@type": "CreativeWork", "name": "Government Open Data License – India",
                            "url": "https://data.gov.in/government-open-data-license-india"}


def test_license_node_without_url_uses_the_stated_terms():
    from app.models import Dataset

    assert seo.license_node(Dataset(license_name="Attribution required", license_url=None)) == {"@type": "CreativeWork", "name": "Attribution required"}
    assert seo.license_node(Dataset(license_name="", license_url=None)) is None


def test_every_catalogued_dataset_declares_its_licence():
    """Convention: each adapter's dataset states its licence (or the publisher's terms, verified) by name and links to them."""
    from ingestion.registry import all_adapters

    for adapter in all_adapters():
        for spec in adapter.datasets:
            assert len(spec["license_name"]) >= 2, spec["id"]
            assert len(spec["license_name"]) <= 160, spec["id"]  # column width
            assert (spec.get("license_url") or "").startswith("https://"), spec["id"]
