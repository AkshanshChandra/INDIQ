"""Search-engine rendering: per-URL metadata, crawlable HTML content, JSON-LD and the sitemap.

INDIQ's frontend is a client-rendered React app. nginx sends page requests (not static files) to
``/api/v1/seo/render/<path>``, which returns the built ``index.html`` with:

* a unique ``<title>``, meta description, canonical URL, robots directive, Open Graph and Twitter tags;
* JSON-LD (``Organization``, ``WebSite``, ``WebPage``, ``BreadcrumbList``, ``Dataset``, ``Article``) describing what the page shows;
* a readable HTML version of the page (headings, statistics with periods and sources, links) inside ``#root``,
  which React replaces when it starts;
* a real HTTP status (404 for unknown regions, datasets or paths; 301 for legacy URLs).

Every number comes from the same services as the app. Pages without enough district data are ``noindex``.
"""

from __future__ import annotations

import html
import json
import re
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Dataset, Indicator, Insight, Region
from app.services import economy
from ingestion.regions import slugify

SITE_NAME = "INDIQ"
# The person behind INDIQ (keep in step with CREATOR in frontend/src/brand.ts).
CREATOR_NAME = "Akshansh Chandra"
CREATOR_LINKS = ["https://github.com/AkshanshChandra"]
CREATOR_PHOTO = "/people/akshansh-chandra.jpg"
TAGLINE = "India, Decoded."
DEFAULT_IMAGE = "/brand/og-image.png"
INDEX, NOINDEX = "index,follow", "noindex,follow"
FMT_PERIOD = economy.period_label


@dataclass
class Page:
    path: str
    title: str
    description: str
    status: int = 200
    robots: str = INDEX
    canonical: str | None = None  # site-relative; defaults to path
    og_type: str = "website"
    image: str = DEFAULT_IMAGE
    breadcrumbs: list[tuple[str, str]] = field(default_factory=list)
    jsonld: list[dict] = field(default_factory=list)
    body: str = ""
    redirect: str | None = None
    lastmod: datetime | None = None
    about: dict | None = None  # schema.org entity the page is about (merged into the WebPage node)
    article: dict | None = None  # Open Graph article:* properties
    image_alt: str | None = None

    def meta(self) -> dict:
        site = site_url()
        return {"path": self.path, "status": self.status, "title": self.title, "description": self.description, "robots": self.robots,
                "canonical": site + (self.canonical or self.path), "og_type": self.og_type, "image": site + self.image,
                "breadcrumbs": [{"name": n, "path": p} for n, p in self.breadcrumbs], "jsonld": self.graph(), "redirect": self.redirect}

    def graph(self) -> dict:
        site = site_url()
        url = site + (self.canonical or self.path)
        nodes: list[dict] = [{"@type": "WebPage", "@id": url + "#webpage", "url": url, "name": self.title, "description": self.description,
                              "isPartOf": {"@id": site + "/#website"}, "inLanguage": "en-IN"}]
        if self.about:
            nodes[0]["about"] = self.about
        if self.breadcrumbs:
            nodes[0]["breadcrumb"] = {"@id": url + "#breadcrumb"}
            nodes.append({"@type": "BreadcrumbList", "@id": url + "#breadcrumb", "itemListElement": [
                {"@type": "ListItem", "position": i + 1, "name": n, "item": site + p} for i, (n, p) in enumerate(self.breadcrumbs)]})
        nodes += self.jsonld
        return {"@context": "https://schema.org", "@graph": nodes}


def site_url() -> str:
    return get_settings().site_url.rstrip("/")


def esc(v: object) -> str:
    return html.escape(str(v), quote=True)


# ------------------------------------------------------------------ number formatting (matches the web app)
def indian(v: float, decimals: int = 0) -> str:
    neg, v = v < 0, abs(v)
    s = f"{v:.{decimals}f}"
    whole, _, frac = s.partition(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        whole = ",".join([head, *groups, tail]) if head else ",".join([*groups, tail])
    return ("-" if neg else "") + whole + (f".{frac}" if frac else "")


def fmt(v: float | None, unit: str) -> str:
    if v is None:
        return "—"
    if unit == "₹ crore":
        return f"₹{indian(v / 1e5, 2)} lakh crore" if abs(v) >= 1e5 else f"₹{indian(v)} crore"
    if unit == "₹":
        return f"₹{indian(v)}"
    if unit == "%":
        return f"{v:.2f}".rstrip("0").rstrip(".") + "%"
    if unit == "index":
        return f"{v:.3f}"
    if unit in ("persons", "households"):
        return indian(v)
    return f"{indian(v, 0 if abs(v) >= 100 else 1)} {unit}"


# ------------------------------------------------------------------ geography <-> URLs
def state_slugs(db: Session) -> dict[str, tuple[str, str]]:
    """slug -> (region id, name) for current states/UTs."""
    rows = db.execute(text("SELECT id, name FROM regions WHERE level = 'state' ORDER BY name")).all()
    return {slugify(r.name): (r.id, r.name) for r in rows}


def region_path(r: Region | None, state: Region | None = None) -> str | None:
    """Canonical public URL of India, a state/UT or a district."""
    if r is None:
        return None
    if r.level == "country":
        return "/india"
    if r.level == "state":
        return f"/states/{slugify(r.name)}"
    if r.level == "district" and state is not None and r.id.startswith(state.id + "-"):
        return f"/states/{slugify(state.name)}/{r.id[len(state.id) + 1:]}"
    return None


def indexable_districts(db: Session) -> set[str]:
    """Districts with district-level data beyond gridded rainfall: NITI MPI (NFHS-5) or Census 2011."""
    return set(db.scalars(text(
        """
        SELECT DISTINCT d.region_id FROM dataset_records d JOIN regions r ON r.id = d.region_id
        WHERE r.level = 'district' AND d.value IS NOT NULL
          AND (d.indicator_id = 'mpi_headcount' OR d.dataset_id = 'census-2011-population')
        """)))


# ------------------------------------------------------------------ HTML helpers
def crumbs_html(c: list[tuple[str, str]]) -> str:
    if not c:
        return ""
    items = " › ".join(f'<a href="{esc(p)}">{esc(n)}</a>' for n, p in c[:-1]) + (" › " if len(c) > 1 else "") + esc(c[-1][0])
    return f'<nav aria-label="Breadcrumb">{items}</nav>'


def links_html(items: list[tuple[str, str]], cls: str = "") -> str:
    return f'<ul{f" class={cls!r}" if cls else ""}>' + "".join(f'<li><a href="{esc(p)}">{esc(n)}</a></li>' for n, p in items) + "</ul>"


def stats_table(cards: list[dict], caption: str) -> str:
    rows = []
    for c in cards:
        ind = c["indicator"]
        rank = c.get("rank")
        note = f"#{rank['rank']} of {rank['of']} {rank['scope']}" if rank else ""
        src = f'<a href="/datasets/{esc(ind["dataset_id"])}">{esc(ind["provider"] or ind["dataset_title"] or "")}</a>'
        rows.append(f"<tr><th scope=\"row\">{esc(ind['name'])}</th><td>{esc(fmt(c['value'], ind['unit']))}</td><td>{esc(c['period_label'])}"
                    f"{(' (' + esc(c['revision']) + ')') if c.get('revision') else ''}</td><td>{esc(note)}</td><td>{src}</td></tr>")
    return (f"<table><caption>{esc(caption)}</caption><thead><tr><th>Indicator</th><th>Value</th><th>Period</th><th>Rank</th><th>Source</th></tr></thead>"
            f"<tbody>{''.join(rows)}</tbody></table>")


def org_nodes() -> list[dict]:
    site = site_url()
    org = {"@type": "Organization", "@id": site + "/#organization", "name": SITE_NAME, "slogan": TAGLINE, "url": site + "/",
           "logo": site + "/brand/icon-512.png", "sameAs": ["https://github.com/AkshanshChandra/civicpulse"],
           "founder": {"@type": "Person", "name": CREATOR_NAME, "sameAs": CREATOR_LINKS, "image": site + CREATOR_PHOTO}}
    web = {"@type": "WebSite", "@id": site + "/#website", "url": site + "/", "name": SITE_NAME, "alternateName": f"{SITE_NAME} — {TAGLINE}",
           "description": "Open platform for India's public data: maps, state and district statistics and datasets with sources.",
           "publisher": {"@id": site + "/#organization"}, "inLanguage": "en-IN"}
    return [org, web]


def clip(s: str, n: int = 158) -> str:
    s = " ".join(s.split())
    return s if len(s) <= n else s[: n - 1].rsplit(" ", 1)[0] + "…"


# ------------------------------------------------------------------ static sections
SECTIONS: dict[str, tuple[str, str, str, list[tuple[str, str]]]] = {
    # path: (title, description, h1, links)
    "/dashboard": ("Overview: India's Public Data at a Glance | INDIQ", "Live overview of INDIQ's datasets on India: coverage by state, latest air quality and rainfall, insights and ingestion activity.",
                   "Overview of India's public data", [("Explore the map", "/explore"), ("Datasets", "/datasets"), ("Insights", "/insights")]),
    "/explore": ("Interactive Map of India: States, Districts, Air Quality and Rainfall | INDIQ",
                 "Interactive map of India's 36 states and union territories and 735 districts: air quality stations, monsoon rainfall, population, economy and poverty layers.",
                 "Interactive map of India", [("States and union territories", "/states"), ("Districts", "/districts"), ("Datasets", "/datasets")]),
    "/datasets": ("India Datasets: Official Public Data with Sources | INDIQ",
                  "Catalogue of official Indian datasets in INDIQ: MoSPI national accounts, PLFS, ASI, NFHS, NITI Aayog MPI, Census 2011, IMD rainfall and CPCB air quality.",
                  "Datasets", []),
    "/insights": ("Data Insights on India: Rainfall, Air Quality and Population | INDIQ",
                  "Rule-based findings from official Indian data: monsoon anomalies, rainfall trends, air-quality hotspots and census rankings, each with evidence and method.",
                  "Insights", []),
    "/compare": ("Compare Indian States, Districts and Cities | INDIQ", "Compare Indian states, districts and cities on rainfall, air quality and population over time, with units and sources kept explicit.",
                 "Comparison Studio", [("Economic comparisons", "/economy/compare")]),
    "/developers": ("India Public Data API: REST, GeoJSON and Vector Tiles | INDIQ",
                    "Free REST API for India's public data: states, districts, boundaries as GeoJSON and vector tiles, economic indicators, time series and dataset provenance.",
                    "Developer API", [("Interactive API docs", "/api/docs")]),
    "/economy": ("Indian Economy by State: GSDP, Per Capita Income, Jobs and Poverty | INDIQ",
                 "India's economy state by state: GDP and GSDP, per capita income, growth, unemployment, industry, household amenities and multidimensional poverty from MoSPI and NITI Aayog.",
                 "India's economy, state by state", []),
    "/economy/states": ("State Economy of India: GSDP, Per Capita Income and Growth by State | INDIQ",
                        "Map and ranking of India's states and union territories by GSDP, per capita income, growth, sector composition, employment and living standards, with official sources.",
                        "State Economy", []),
    "/economy/districts": ("District-level Data for India: Multidimensional Poverty and Census | INDIQ",
                           "District-wise multidimensional poverty (NITI Aayog, NFHS-5) and Census 2011 data for India's districts, with maps, rankings and sources.",
                           "District Economy", [("All districts", "/districts")]),
    "/economy/industry": ("Industry in India by State: Factories, Workers and Output (ASI) | INDIQ",
                          "Registered factories, workers, output and value added by state from the Annual Survey of Industries, plus manufacturing value added from the state accounts.",
                          "Industry and Business", []),
    "/economy/agriculture": ("Agriculture in India by State: Value Added by Crops, Livestock and Fishing | INDIQ",
                             "State-wise gross value added by agriculture, crops, livestock, forestry and fishing from MoSPI's national accounts, with history from 2011-12.",
                             "Agriculture", []),
    "/economy/employment": ("Unemployment and Labour Force by State in India (PLFS) | INDIQ",
                            "State-wise unemployment rate, labour force participation and worker population ratio, rural and urban, from MoSPI's Periodic Labour Force Survey.",
                            "Employment", []),
    "/economy/infrastructure": ("Household Electricity, Water, Sanitation and Internet Use by State (NFHS) | INDIQ",
                                "State-wise household access to electricity, improved water and sanitation, clean cooking fuel and internet use from NFHS-4 and NFHS-5.",
                                "Infrastructure and Development", []),
    "/economy/living-standards": ("Poverty and Living Standards in India by State and District | INDIQ",
                                  "Multidimensional poverty for every state and district (NITI Aayog), literacy, health insurance and urbanisation, with maps and sources.",
                                  "Living Standards", []),
    "/economy/compare": ("Compare Indian States and Districts: Economy and Poverty | INDIQ",
                         "Compare states, districts and India on GSDP, per capita income, unemployment, poverty and sector composition, with comparability checks.",
                         "Economic Comparison Studio", []),
    "/economy/sources": ("Indian Economic Data Sources and Coverage | INDIQ",
                         "Which official Indian economic statistics INDIQ integrates, their coverage, years, access method and known limitations, including District Domestic Product.",
                         "Sources and coverage", []),
}
SECTION_CATEGORY = {"/economy/industry": "econ-industry", "/economy/agriculture": "econ-agriculture", "/economy/employment": "econ-employment",
                    "/economy/infrastructure": "econ-infrastructure", "/economy/living-standards": "econ-living"}
NOINDEX_PREFIXES = ("/settings", "/regions/")
ECON_LINKS = [("Economic Overview", "/economy"), ("State Economy", "/economy/states"), ("District Economy", "/economy/districts"),
              ("Industry and Business", "/economy/industry"), ("Agriculture", "/economy/agriculture"), ("Employment", "/economy/employment"),
              ("Infrastructure and Development", "/economy/infrastructure"), ("Living Standards", "/economy/living-standards"),
              ("Comparison Studio", "/economy/compare"), ("Sources and Coverage", "/economy/sources")]


# ------------------------------------------------------------------ page builders
def _home(db: Session) -> Page:
    states = state_slugs(db)
    datasets = db.query(Dataset).filter(Dataset.integration_status == "integrated").order_by(Dataset.title).all()
    body = (
        "<h1>INDIQ — India, Decoded.</h1>"
        "<p>Explore India's public data through interactive maps, state and district statistics and official datasets. Every number shows its "
        "source, period and method: national accounts and labour surveys from MoSPI, multidimensional poverty from NITI Aayog, Census 2011, "
        "IMD rainfall and CPCB air quality.</p>"
        "<h2>Explore</h2>" + links_html([("Interactive map of India", "/explore"), ("India's economy", "/economy"), ("India profile", "/india"),
                                         ("States and union territories", "/states"), ("Districts", "/districts"), ("Datasets", "/datasets"),
                                         ("Insights", "/insights"), ("Developer API", "/developers")])
        + "<h2>States and union territories</h2>" + links_html([(n, f"/states/{s}") for s, (_, n) in states.items()])
        + "<h2>Datasets</h2>" + links_html([(d.title, f"/datasets/{d.id}") for d in datasets])
        + f"<h2>Built by</h2><p>INDIQ is designed and built by <a href=\"{esc(CREATOR_LINKS[0])}\" rel=\"me\">{esc(CREATOR_NAME)}</a>.</p>"
    )
    return Page("/", f"{SITE_NAME} — {TAGLINE} India's Public Data, Maps and Statistics",
                "Explore India's public data through interactive maps and state and district statistics: economy, poverty, population, "
                "rainfall and air quality from official sources.", jsonld=org_nodes(), body=body, about={"@id": site_url() + "/#organization"})


def _section(db: Session, path: str) -> Page:
    title, desc, h1, extra = SECTIONS[path]
    body = f"<h1>{esc(h1)}</h1><p>{esc(desc)}</p>"
    if path.startswith("/economy"):
        cat = SECTION_CATEGORY.get(path)
        inds = economy.indicators(db, category=cat) if cat or path in ("/economy", "/economy/states") else []
        if inds:
            body += "<h2>Indicators</h2><ul>" + "".join(
                f"<li>{esc(i['name'])} ({esc(i['unit'])}; {', '.join(esc(economy.LEVEL_PLURAL[lv]) for lv in i['levels'])}; "
                f"{esc(next(iter(i['coverage'].values()))['first_label'])}–{esc(next(iter(i['coverage'].values()))['last_label'])}). "
                f"Source: <a href=\"/datasets/{esc(i['dataset_id'])}\">{esc(i['provider'] or '')}</a></li>" for i in inds) + "</ul>"
        body += "<h2>Economic Intelligence</h2>" + links_html([x for x in ECON_LINKS if x[1] != path])
    if path == "/datasets":
        body += links_html([(d.title, f"/datasets/{d.id}") for d in db.query(Dataset).filter(Dataset.integration_status == "integrated").order_by(Dataset.title)])
    if path == "/insights":
        body += links_html([(i.title, f"/insights/{i.id}") for i in db.query(Insight).order_by(Insight.magnitude.desc()).limit(200)])
    if path in ("/explore", "/economy/states", "/economy"):
        body += "<h2>States and union territories</h2>" + links_html([(n, f"/states/{s}") for s, (_, n) in state_slugs(db).items()])
    if extra:
        body += "<h2>See also</h2>" + links_html(extra)
    name = h1 if path != "/economy" else "Economy"
    crumbs = [("INDIQ", "/")] + ([("Economy", "/economy")] if path.startswith("/economy/") else []) + [(name, path)]
    return Page(path, title, desc, breadcrumbs=crumbs, body=crumbs_html(crumbs) + body)


def _region_page(db: Session, region: Region, state: Region | None, path: str, robots: str = INDEX) -> Page:
    prof = economy.region_profile(db, region)
    available = [c for cat in prof["categories"] for c in cat["cards"] if c["status"] == "available"]
    level = region.level
    name = "India" if level == "country" else region.name
    crumbs = [("INDIQ", "/"), ("India", "/india")]
    if level == "state":
        crumbs += [("States", "/states"), (name, path)]
    elif level == "district":
        crumbs += [("States", "/states"), (state.name, region_path(state)), (name, path)]  # type: ignore[union-attr]
    # Description from real values only: the first few headline indicators with their periods.
    facts = [f"{c['indicator']['short_name']} {fmt(c['value'], c['indicator']['unit'])}"
             + (f" in {c['period_label']}" if "(" in c["period_label"] or c["period_label"].startswith("Census") else f" ({c['period_label']})")
             for c in prof["headline"][:4]]
    if level == "district":
        title = f"{name} District, {state.name}: Poverty, Population and Statistics | {SITE_NAME}"  # type: ignore[union-attr]
        lead = f"{name} is a district of {state.name}."  # type: ignore[union-attr]
    elif level == "state":
        kind = "union territory" if name in UNION_TERRITORIES else "state"
        title = f"{name} Statistics, Economy, Population and Interactive Maps | {SITE_NAME}"
        lead = f"{name} is a {kind} of India" + (f" with {len(prof['children'])} districts." if prof["children"] else ".")
    else:
        title = f"India Economy and Development Statistics: GDP, Jobs, Poverty | {SITE_NAME}"
        lead = "India's national economic and development statistics from official sources."
    desc = clip(f"{lead} " + ("; ".join(facts) + ". " if facts else "") + "Official data with sources, maps and comparisons.")
    body = crumbs_html(crumbs)
    body += f"<h1>{esc(name)}{' district' if level == 'district' else ''}: economy, population and development statistics</h1><p>{esc(lead)}"
    if region.area_km2:
        body += f" It covers about {indian(region.area_km2)} km² (area of the boundary used by INDIQ)."
    body += " Figures below are the latest published values, each with its period and source.</p>"
    if prof["headline"]:
        body += "<h2>Key indicators</h2>" + stats_table(prof["headline"], f"Key indicators for {name}")
    if prof.get("district_note"):
        body += f"<h2>District Domestic Product</h2><p>{esc(prof['district_note']['detail'])}</p>"
    for cat in prof["categories"]:
        cards = [c for c in cat["cards"] if c["status"] == "available"]
        if cards:
            body += f"<h2>{esc(cat['name'])}</h2>" + stats_table(cards, f"{cat['name']} — {name}")
        missing = [c["indicator"]["short_name"] for c in cat["cards"] if c["status"] == "unavailable_at_level"]
        if missing and level == "district":
            body += f"<p>Not published for districts: {esc(', '.join(missing))}.</p>"
    if prof["children"]:
        ok = indexable_districts(db)
        body += f"<h2>Districts of {esc(name)}</h2>" + links_html([(c["name"], f"{path}/{c['id'][len(region.id) + 1:]}") for c in prof["children"] if c["id"] in ok])
    if level == "district" and state is not None:
        siblings = db.execute(text("SELECT id, name FROM regions WHERE level = 'district' AND state_id = :s AND id <> :r ORDER BY name"),
                              {"s": state.id, "r": region.id}).all()
        ok = indexable_districts(db)
        body += f"<h2>Other districts of {esc(state.name)}</h2>" + links_html([(s.name, f"{region_path(state)}/{s.id[len(state.id) + 1:]}") for s in siblings if s.id in ok])
        body += "<h2>Compare</h2>" + links_html([(f"{name} vs {state.name} vs India: multidimensional poverty",
                                                  f"/economy/compare?regions={region.id},{state.id},in&indicators=mpi_headcount")])
    datasets = sorted({(c["indicator"]["dataset_title"], c["indicator"]["dataset_id"]) for c in available if c["indicator"]["dataset_title"]})
    if datasets:
        body += "<h2>Sources</h2>" + links_html([(t, f"/datasets/{d}") for t, d in datasets])
    place = {"@type": "Country" if level == "country" else "AdministrativeArea", "name": name,
             "containedInPlace": {"@type": "AdministrativeArea", "name": state.name} if level == "district" and state else {"@type": "Country", "name": "India"}}
    if level == "country":
        place.pop("containedInPlace")
    lastmod = db.scalar(text("SELECT max(last_ingested_at) FROM datasets WHERE id IN (SELECT DISTINCT dataset_id FROM indicators WHERE category_id IS NOT NULL)"))
    return Page(path, title, desc, robots=robots, breadcrumbs=crumbs, body=body, lastmod=lastmod, about=place)


UNION_TERRITORIES = {"Andaman and Nicobar Islands", "Chandigarh", "Dadra and Nagar Haveli and Daman and Diu", "Delhi", "Jammu and Kashmir", "Ladakh",
                     "Lakshadweep", "Puducherry"}


def _states_index(db: Session) -> Page:
    states = state_slugs(db)
    ind = db.get(Indicator, "pc_nsdp_current")
    pc = economy.distribution(db, ind, "state", None) if ind else None
    pcv = {i["region_id"]: i for i in (pc or {}).get("items", [])} if pc and pc.get("status") == "ok" else {}
    crumbs = [("INDIQ", "/"), ("States", "/states")]
    rows = "".join(
        f"<tr><th scope=\"row\"><a href=\"/states/{esc(s)}\">{esc(n)}</a></th><td>{esc(fmt(pcv[rid]['value'], '₹')) if rid in pcv else '—'}</td></tr>"
        for s, (rid, n) in states.items())
    period = pc["period_label"] if pcv else None
    body = (crumbs_html(crumbs) + "<h1>States and union territories of India</h1>"
            f"<p>Statistics for India's {len(states)} states and union territories: economy, employment, poverty, population and development, from official sources.</p>"
            + (f"<table><caption>Per capita income (per capita NSDP, current prices), {esc(period)}. Source: MoSPI.</caption><thead><tr><th>State / UT</th>"
               f"<th>Per capita income</th></tr></thead><tbody>{rows}</tbody></table>" if pcv else links_html([(n, f"/states/{s}") for s, (_, n) in states.items()]))
            + "<h2>Also</h2>" + links_html([("All districts", "/districts"), ("India profile", "/india"), ("State Economy map", "/economy/states")]))
    return Page("/states", f"States and Union Territories of India: Statistics and Maps | {SITE_NAME}",
                f"Economic, demographic and development statistics for India's {len(states)} states and union territories, with maps, rankings and sources.",
                breadcrumbs=crumbs, body=body)


def _districts_index(db: Session) -> Page:
    ok = indexable_districts(db)
    rows = db.execute(text(
        "SELECT d.id, d.name, s.id AS sid, s.name AS sname FROM regions d JOIN regions s ON s.id = d.state_id WHERE d.level = 'district' ORDER BY s.name, d.name")).all()
    by_state: dict[tuple[str, str], list] = {}
    for r in rows:
        if r.id in ok:
            by_state.setdefault((r.sid, r.sname), []).append(r)
    crumbs = [("INDIQ", "/"), ("Districts", "/districts")]
    body = crumbs_html(crumbs) + "<h1>Districts of India</h1>" + (
        f"<p>{len(ok)} districts with district-level official data (NITI Aayog multidimensional poverty, Census 2011). "
        "Districts with only gridded rainfall are not listed.</p>")
    for (sid, sname), ds in by_state.items():
        base = f"/states/{slugify(sname)}"
        body += f"<h2><a href=\"{esc(base)}\">{esc(sname)}</a></h2>" + links_html([(d.name, f"{base}/{d.id[len(sid) + 1:]}") for d in ds])
    return Page("/districts", f"Districts of India: Poverty, Population and Statistics by District | {SITE_NAME}",
                f"District-wise statistics for {len(ok)} Indian districts: multidimensional poverty, population, density and urbanisation, grouped by state.",
                breadcrumbs=crumbs, body=body)


def license_node(ds: Dataset) -> dict | None:
    """Dataset ``license`` as the publisher states it: a ``CreativeWork`` named after the licence or terms, linked to them when
    there is a URL. The name is the verified wording stored on the dataset, so terms that are not an open licence (for example
    "no open licence; permission required") are described as such rather than implied to be open."""
    name = (ds.license_name or "").strip()
    if not name and not ds.license_url:
        return None
    node: dict = {"@type": "CreativeWork", "name": name or ds.license_url}
    if ds.license_url:
        node["url"] = ds.license_url
    return node


def _dataset_page(db: Session, ds: Dataset) -> Page:
    path = f"/datasets/{ds.id}"
    crumbs = [("INDIQ", "/"), ("Datasets", "/datasets"), (ds.title, path)]
    inds = [i.name for i in ds.indicators]
    temporal = f"{ds.temporal_start.isoformat()}/{ds.temporal_end.isoformat()}" if ds.temporal_start and ds.temporal_end else None
    site = site_url()
    node: dict = {"@type": "Dataset", "@id": site + path + "#dataset", "name": ds.title, "description": clip(ds.description, 4900), "url": site + path,
                  "isBasedOn": ds.source_url, "creator": {"@type": "Organization", "name": ds.provider}, "keywords": ds.tags,
                  "isAccessibleForFree": True, "variableMeasured": inds,
                  "spatialCoverage": {"@type": "Place", "name": "India"}, "includedInDataCatalog": {"@type": "DataCatalog", "name": SITE_NAME, "url": site + "/datasets"}}
    if lic := license_node(ds):
        node["license"] = lic
    if ds.citation:
        node["citation"] = ds.citation
    if temporal:
        node["temporalCoverage"] = temporal
    if ds.last_ingested_at:
        node["dateModified"] = ds.last_ingested_at.date().isoformat()
    if ds.integration_status == "integrated" and ds.record_count:
        node["distribution"] = [{"@type": "DataDownload", "encodingFormat": "text/csv", "contentUrl": f"{site}/api/v1/export/csv?dataset={ds.id}"},
                                {"@type": "DataDownload", "encodingFormat": "application/json", "contentUrl": f"{site}/api/v1/export/json?dataset={ds.id}"}]
    licence_html = f'<a href="{esc(ds.license_url)}" rel="nofollow">{esc(ds.license_name)}</a>' if ds.license_url else esc(ds.license_name)
    body = (crumbs_html(crumbs) + f"<h1>{esc(ds.title)}</h1><p>{esc(ds.description)}</p><h2>About this dataset</h2><dl>"
            f"<dt>Publisher</dt><dd>{esc(ds.provider)}</dd><dt>Original source</dt><dd><a href=\"{esc(ds.source_url)}\" rel=\"nofollow\">{esc(ds.source_url)}</a></dd>"
            f"<dt>Licence</dt><dd>{licence_html}</dd><dt>Update frequency</dt><dd>{esc(ds.update_frequency)}</dd>"
            f"<dt>Geographic levels</dt><dd>{esc(', '.join(ds.geographic_levels))}</dd><dt>Format at source</dt><dd>{esc(ds.source_format)}</dd>"
            + (f"<dt>Temporal coverage</dt><dd>{esc(ds.temporal_start)} to {esc(ds.temporal_end)}</dd>" if temporal else "")
            + f"<dt>Records</dt><dd>{indian(ds.record_count)}</dd><dt>Attribution</dt><dd>{esc(ds.attribution)}</dd></dl>")
    if inds:
        body += "<h2>Indicators</h2><ul>" + "".join(f"<li>{esc(i.name)} ({esc(i.unit)})</li>" for i in ds.indicators) + "</ul>"
    if ds.methodology:
        body += f"<h2>Methodology</h2><p>{esc(ds.methodology)}</p>"
    if ds.caveats:
        body += "<h2>Caveats</h2><ul>" + "".join(f"<li>{esc(c)}</li>" for c in ds.caveats) + "</ul>"
    others = db.query(Dataset).filter(Dataset.id != ds.id, Dataset.integration_status == "integrated", Dataset.category == ds.category).order_by(Dataset.title).all()
    if others:
        body += "<h2>Related datasets</h2>" + links_html([(o.title, f"/datasets/{o.id}") for o in others])
    desc = clip(f"{ds.summary} Source: {ds.provider}. Licence, coverage, methodology and downloads.")
    page = Page(path, f"{clip(ds.title, 70)} | {SITE_NAME}", desc, breadcrumbs=crumbs, body=body, jsonld=[node], lastmod=ds.last_ingested_at,
                robots=INDEX if ds.integration_status == "integrated" else NOINDEX)
    return page


def _insight_page(db: Session, ins: Insight) -> Page:
    path = f"/insights/{ins.id}"
    crumbs = [("INDIQ", "/"), ("Insights", "/insights"), (clip(ins.title, 60), path)]
    ds = db.get(Dataset, ins.dataset_id)
    body = (crumbs_html(crumbs) + f"<h1>{esc(ins.title)}</h1><p>{esc(ins.summary)}</p><h2>Method</h2><p>{esc(ins.method)}</p>"
            + (f"<h2>Source</h2><p><a href=\"/datasets/{esc(ds.id)}\">{esc(ds.title)}</a> — {esc(ds.provider)}</p>" if ds else ""))
    return Page(path, f"{clip(ins.title, 80)} | {SITE_NAME}", clip(ins.summary), breadcrumbs=crumbs, body=body, lastmod=ins.generated_at)


def _article_card(a: dict) -> str:
    date = (a.get("published_at") or "")[:10]
    return (f'<li><a href="/articles/{esc(a["slug"])}">{esc(a["title"])}</a> <small>{esc(a["category"]["name"])} · '
            f'<time datetime="{esc(date)}">{esc(date)}</time></small><p>{esc(a["description"])}</p></li>')


def _articles_index(db: Session, category: dict | None = None) -> Page:
    from app.articles import service as art

    cats = art.categories(db)
    if category is None:
        items = [art.summary(a) for a in art.published(db)]
        path, h1 = "/articles", "Articles"
        title = f"Articles on India's Economy, States and Public Data | {SITE_NAME}"
        desc = "Data-backed articles on India's economy, states, districts and public data, with the official datasets and periods behind every figure."
        crumbs = [("INDIQ", "/"), ("Articles", "/articles")]
    else:
        items = [art.summary(a) for a in art.published(db) if a.category == category["slug"]]
        path, h1 = f"/articles/category/{category['slug']}", category["name"]
        title = f"{category['name']}: Articles | {SITE_NAME}"
        desc = clip(category["description"])
        crumbs = [("INDIQ", "/"), ("Articles", "/articles"), (category["name"], path)]
    cat_links = [(c["name"], f"/articles/category/{c['slug']}") for c in cats if c["has_page"] and (category is None or c["slug"] != category["slug"])]
    body = (crumbs_html(crumbs) + f"<h1>{esc(h1)}</h1>" + (f"<p>{esc(desc)}</p>" if category else "")
            + (("<ul>" + "".join(_article_card(a) for a in items[:200]) + "</ul>") if items else "<p>No articles have been published yet.</p>")
            + (("<h2>Topics</h2>" + links_html(cat_links)) if cat_links else ""))
    node = {"@type": "CollectionPage", "@id": site_url() + path + "#collection", "name": h1, "hasPart": [
        {"@type": "Article", "headline": a["title"][:110], "url": site_url() + f"/articles/{a['slug']}"} for a in items[:30]]}
    # An empty listing is not worth indexing.
    return Page(path, title, desc, robots=INDEX if items else NOINDEX, breadcrumbs=crumbs, body=body, jsonld=[node] if items else [])


def _article_page(db: Session, art_row) -> Page:  # noqa: ANN001
    from app.articles import render as art_render
    from app.articles import service as art

    v = art.view(db, art_row)
    path = f"/articles/{v['slug']}"
    site = site_url()
    crumbs = [("INDIQ", "/"), ("Articles", "/articles")]
    if v["category"].get("has_page"):
        crumbs.append((v["category"]["name"], f"/articles/category/{v['category']['slug']}"))
    crumbs.append((clip(v["title"], 60), path))
    published = (v["published_at"] or "")[:10]
    updated = (v["updated_at"] or v["published_at"] or "")[:10]
    image = v["image"] or DEFAULT_IMAGE
    toc = ("<nav aria-label=\"Contents\"><h2>Contents</h2><ol>" + "".join(f'<li><a href="#{esc(t["id"])}">{esc(t["text"])}</a></li>' for t in v["toc"] if t["level"] == 2)
           + "</ol></nav>") if v["toc"] else ""
    fig = (f'<figure><img src="{esc(v["image"])}" alt="{esc(v["image_alt"])}" width="1200" loading="eager">'
           + (f"<figcaption>{esc(v['image_caption'])}</figcaption>" if v["image_caption"] else "") + "</figure>") if v["image"] else ""
    srcs = "".join(f'<li><a href="/datasets/{esc(s["dataset_id"])}">{esc(s["title"])}</a> — {esc(s["publisher"])}'
                   + (f" ({esc(', '.join(s['periods'][:4]))})" if s["periods"] else "") + "</li>" for s in v["sources"])
    refs = "".join(f'<li><a href="{esc(r["url"])}" rel="noopener">{esc(r["title"])}</a>' + (f" — {esc(r['publisher'])}" if r.get("publisher") else "") + "</li>"
                   for r in v["references"])
    sources_html = ("<section><h2>Sources and references</h2>" + (f"<h3>Data used in this article</h3><ul>{srcs}</ul>" if srcs else "")
                    + (f"<h3>References</h3><ol>{refs}</ol>" if refs else "") + "</section>") if (srcs or refs) else ""
    explore = [(r["name"], r["path"]) for r in v["links"]["regions"]] + [(d["title"], d["path"]) for d in v["links"]["datasets"]]
    related = v["related"]
    author = v["author_info"]
    body = (crumbs_html(crumbs) + "<article>"
            + f"<p>{esc(v['category']['name'])}</p><h1>{esc(v['title'])}</h1>" + (v["excerpt_html"] or "")
            + f"<p>By {esc(author['name'])}" + (f", {esc(author['role'])}" if author["role"] else "")
            + f' · <time datetime="{esc(published)}">{esc(published)}</time>'
            + (f' · updated <time datetime="{esc(updated)}">{esc(updated)}</time>' if updated and updated != published else "")
            + f" · {v['reading_minutes']} min read</p>" + fig + toc
            + art_render.segments_html(v["segments"]) + sources_html
            + (("<section><h2>Explore the data</h2>" + links_html(explore) + "</section>") if explore else "")
            + (("<section><h2>Related articles</h2><ul>" + "".join(_article_card(a) for a in related) + "</ul></section>") if related else "")
            + '<p><a href="/explore">Explore India\'s data on INDIQ</a></p></article>')
    author_node = {"@type": "Person", "name": author["name"], **({"url": author["url"]} if author["url"] else {}),
                   **({"jobTitle": author["role"]} if author["role"] else {})}
    node = {"@type": "Article", "@id": site + path + "#article", "headline": v["title"][:110], "description": v["description"],
            "datePublished": v["published_at"], "dateModified": v["updated_at"] or v["published_at"], "author": author_node,
            "publisher": {"@id": site + "/#organization"}, "mainEntityOfPage": {"@id": site + path + "#webpage"},
            "image": [site + image if image.startswith("/") else image], "articleSection": v["category"]["name"], "inLanguage": "en-IN",
            "wordCount": v["words"], "isPartOf": {"@id": site + "/#website"},
            **({"keywords": ", ".join(v["keywords"] or v["tags"])} if (v["keywords"] or v["tags"]) else {}),
            "citation": [r["url"] for r in v["references"]] + [site + f"/datasets/{s['dataset_id']}" for s in v["sources"]],
            "isBasedOn": [{"@type": "Dataset", "name": s["title"], "url": site + f"/datasets/{s['dataset_id']}"} for s in v["sources"]]}
    page = Page(path, f"{clip(v.get('seo_title') or v['title'], 70)} | {SITE_NAME}", clip(v["description"] or v["excerpt"]), og_type="article",
                image=image, breadcrumbs=crumbs, body=body, jsonld=[node])
    page.lastmod = art_row.content_updated_at or art_row.published_at
    page.image_alt = v["image_alt"] or None
    page.article = {"published": v["published_at"], "modified": v["updated_at"], "section": v["category"]["name"], "tags": v["tags"], "author": author["name"]}
    return page


def not_found(path: str) -> Page:
    return Page(path, f"Page not found | {SITE_NAME}", "This page does not exist on INDIQ.", status=404, robots="noindex,nofollow",
                canonical=None, body="<h1>Page not found</h1><p><a href=\"/\">Go to the INDIQ home page</a></p>")


# ------------------------------------------------------------------ resolver
def normalise(path: str) -> str:
    path = "/" + path.strip("/")
    return re.sub(r"/{2,}", "/", path)


def resolve(db: Session, raw_path: str) -> Page:
    path = normalise(raw_path)
    parts = [p for p in path.split("/") if p]
    if path == "/":
        return _home(db)
    if path in SECTIONS:
        return _section(db, path)
    if path == "/india":
        india = db.get(Region, "in")
        return _region_page(db, india, None, path) if india else not_found(path)
    if path == "/states":
        return _states_index(db)
    if path == "/districts":
        return _districts_index(db)
    if parts[0] == "states" and len(parts) in (2, 3):
        hit = state_slugs(db).get(parts[1])
        if not hit:
            return not_found(path)
        state = db.get(Region, hit[0])
        if len(parts) == 2:
            return _region_page(db, state, None, path)
        district = db.get(Region, f"{state.id}-{parts[2]}")
        if district is None or district.level != "district":
            return not_found(path)
        robots = INDEX if district.id in indexable_districts(db) else NOINDEX
        return _region_page(db, district, state, path, robots)
    if (parts[0] == "economy" and len(parts) == 3 and parts[1] == "regions") or (parts[0] == "regions" and len(parts) == 2):
        rid = parts[-1].lower()
        region = db.get(Region, rid)
        state = db.get(Region, region.state_id) if region is not None and region.state_id else None
        target = region_path(region, state)
        if target is None:
            return not_found(path) if region is None else Page(path, f"{region.name} | {SITE_NAME}", f"{region.name} on INDIQ.", robots=NOINDEX)
        if parts[0] == "economy":
            return Page(path, "", "", status=301, redirect=target)
        # The environment dashboard (/regions/:id) is a tool view; the indexable page is the region's canonical URL.
        return Page(path, f"{region.name}: Rainfall, Air Quality and Data | {SITE_NAME}", f"Data dashboard for {region.name}.", robots=NOINDEX, canonical=target)
    if parts[0] == "datasets" and len(parts) == 2:
        ds = db.get(Dataset, parts[1])
        return _dataset_page(db, ds) if ds is not None else not_found(path)
    if parts[0] == "insights" and len(parts) == 2 and parts[1].isdigit():
        ins = db.get(Insight, int(parts[1]))
        return _insight_page(db, ins) if ins is not None else not_found(path)
    if path == "/articles":
        return _articles_index(db)
    if parts[0] == "articles" and len(parts) == 3 and parts[1] == "category":
        from app.articles import service as art

        cat = next((c for c in art.categories(db) if c["slug"] == parts[2]), None)
        # Category pages exist only once they hold enough articles (no thin pages).
        return _articles_index(db, cat) if cat and cat["has_page"] else not_found(path)
    if parts[0] == "articles" and len(parts) == 2:
        from app.articles import service as art

        a, moved = art.get_public(db, parts[1])
        if moved:
            return Page(path, "", "", status=301, redirect=f"/articles/{moved}")
        return _article_page(db, a) if a else not_found(path)
    if parts[0] in ("intelligence", "reports"):  # AI workspaces: the landing pages are public, conversations and reports are private
        if parts[0] == "intelligence":
            title, desc = (f"INDIQ Intelligence: Ask Questions About India's Data | {SITE_NAME}",
                           "An AI data analyst that answers questions about India's economy, poverty, rainfall and air quality using only official datasets, "
                           "with charts, maps and sources for every answer.")
        else:
            title, desc = (f"Report Studio: PDF Reports on Indian States and Districts | {SITE_NAME}",
                           "Generate professional PDF reports on Indian states and districts from official statistics, with charts, maps, sources and methodology.")
        return Page(path, title, desc, robots="index,follow" if len(parts) == 1 else "noindex,nofollow",
                    canonical=f"/{parts[0]}", body=f"<h1>{esc(title.split(' | ')[0])}</h1><p>{esc(desc)}</p>")
    if parts[0] == "admin":  # editorial admin area: never indexed
        return Page(path, f"Admin | {SITE_NAME}", "INDIQ administration.", robots="noindex,nofollow", canonical=None)
    if path.startswith(NOINDEX_PREFIXES) or path == "/settings":
        return Page(path, f"Settings | {SITE_NAME}", "INDIQ settings.", robots="noindex,nofollow")
    return not_found(path)


# ------------------------------------------------------------------ HTML rendering
HEAD_START, HEAD_END = "<!-- seo:head -->", "<!-- /seo:head -->"
BODY_MARK = "<!-- seo:body -->"


def head_html(page: Page) -> str:
    m = page.meta()
    graph = m["jsonld"]
    s = get_settings()
    tags = [
        f"<title>{esc(m['title'])}</title>",
        f'<meta name="description" content="{esc(m["description"])}" />',
        f'<meta name="robots" content="{esc(m["robots"])}" />',
        f'<link rel="canonical" href="{esc(m["canonical"])}" />' if page.status == 200 else "",
        f'<meta property="og:type" content="{esc(m["og_type"])}" />',
        f'<meta property="og:site_name" content="{SITE_NAME}" />',
        '<meta property="og:locale" content="en_IN" />',
        f'<meta property="og:url" content="{esc(m["canonical"])}" />',
        f'<meta property="og:title" content="{esc(m["title"])}" />',
        f'<meta property="og:description" content="{esc(m["description"])}" />',
        f'<meta property="og:image" content="{esc(m["image"])}" />',
        '<meta property="og:image:width" content="1200" />' if page.image == DEFAULT_IMAGE else "",
        '<meta property="og:image:height" content="630" />' if page.image == DEFAULT_IMAGE else "",
        f'<meta property="og:image:alt" content="{esc(page.image_alt or (SITE_NAME + " — " + TAGLINE))}" />',
        *([f'<meta property="article:published_time" content="{esc(page.article["published"])}" />',
           f'<meta property="article:modified_time" content="{esc(page.article["modified"] or page.article["published"])}" />',
           f'<meta property="article:section" content="{esc(page.article["section"])}" />',
           f'<meta property="article:author" content="{esc(page.article["author"])}" />']
          + [f'<meta property="article:tag" content="{esc(t)}" />' for t in page.article["tags"][:6]] if page.article else []),
        '<meta name="twitter:card" content="summary_large_image" />',
        f'<meta name="twitter:title" content="{esc(m["title"])}" />',
        f'<meta name="twitter:description" content="{esc(m["description"])}" />',
        f'<meta name="twitter:image" content="{esc(m["image"])}" />',
        f'<meta name="google-site-verification" content="{esc(s.google_site_verification)}" />' if s.google_site_verification else "",
        f'<meta name="msvalidate.01" content="{esc(s.bing_site_verification)}" />' if s.bing_site_verification else "",
        (f'<meta name="business-profile-verification" content="{esc(s.business_profile_verification)}" />'
         if s.business_profile_verification else ""),
        '<script type="application/ld+json">' + json.dumps(graph, ensure_ascii=False).replace("</", "<\\/") + "</script>",
    ]
    if s.ga4_measurement_id and re.fullmatch(r"G-[A-Z0-9]{4,16}", s.ga4_measurement_id):
        gid = s.ga4_measurement_id
        tags += [f'<script>window.__INDIQ__={{"ga4":"{gid}"}}</script>',
                 f'<script async src="https://www.googletagmanager.com/gtag/js?id={gid}"></script>',
                 "<script>window.dataLayer=window.dataLayer||[];function gtag(){dataLayer.push(arguments)}gtag('js',new Date());"
                 "gtag('consent','default',{ad_storage:'denied',ad_user_data:'denied',ad_personalization:'denied',analytics_storage:'granted'});"
                 f"gtag('config','{gid}',{{send_page_view:false,allow_google_signals:false,allow_ad_personalization_signals:false}});</script>"]
    private = page.path == "/settings" or page.path.startswith(("/admin", "/settings/"))
    if s.clarity_project_id and re.fullmatch(r"[a-z0-9]{6,16}", s.clarity_project_id) and not private:
        # Microsoft Clarity's standard snippet. Not on admin or settings pages, so admin keys and preferences are never recorded.
        tags.append('<script>(function(c,l,a,r,i,t,y){c[a]=c[a]||function(){(c[a].q=c[a].q||[]).push(arguments)};'
                    't=l.createElement(r);t.async=1;t.src="https://www.clarity.ms/tag/"+i;y=l.getElementsByTagName(r)[0];'
                    f'y.parentNode.insertBefore(t,y)}})(window,document,"clarity","script","{s.clarity_project_id}");</script>')
    return "\n    ".join(t for t in tags if t)


def render(shell: str, page: Page) -> str:
    """Fill the built index.html with this page's head tags and crawlable body content."""
    if HEAD_START in shell and HEAD_END in shell:
        a, b = shell.index(HEAD_START), shell.index(HEAD_END) + len(HEAD_END)
        shell = shell[:a] + HEAD_START + "\n    " + head_html(page) + "\n    " + HEAD_END + shell[b:]
    if BODY_MARK in shell:
        shell = shell.replace(BODY_MARK, f'<div class="seo-prerender">{page.body}</div>', 1)
    return shell


# ------------------------------------------------------------------ sitemap
def sitemap(db: Session) -> str:
    site = site_url()
    urls: list[tuple[str, datetime | None]] = [("/", None), ("/india", None), ("/states", None), ("/districts", None)]
    urls += [(p, None) for p in SECTIONS]
    data_lastmod = db.scalar(text("SELECT max(last_ingested_at) FROM datasets WHERE id IN (SELECT DISTINCT dataset_id FROM indicators WHERE category_id IS NOT NULL)"))
    states = state_slugs(db)
    ok = indexable_districts(db)
    urls += [(f"/states/{s}", data_lastmod) for s in states]
    rows = db.execute(text("SELECT d.id, d.state_id, s.name AS sname FROM regions d JOIN regions s ON s.id = d.state_id WHERE d.level = 'district' ORDER BY d.id")).all()
    urls += [(f"/states/{slugify(r.sname)}/{r.id[len(r.state_id) + 1:]}", data_lastmod) for r in rows if r.id in ok]
    urls += [(f"/datasets/{d.id}", d.last_ingested_at) for d in db.query(Dataset).filter(Dataset.integration_status == "integrated").order_by(Dataset.id)]
    urls += [(f"/insights/{i.id}", i.generated_at) for i in db.query(Insight).order_by(Insight.id)]
    from app.articles import service as art

    pub = art.published(db)
    if pub:
        urls.append(("/articles", max(a.content_updated_at or a.published_at for a in pub)))
        urls += [(f"/articles/category/{c['slug']}", None) for c in art.categories(db) if c["has_page"]]
        urls += [(f"/articles/{a.slug}", a.content_updated_at or a.published_at) for a in pub]
    body = "".join(f"<url><loc>{esc(site + p)}</loc>" + (f"<lastmod>{lm.date().isoformat()}</lastmod>" if lm else "") + "</url>\n" for p, lm in urls)
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{body}</urlset>\n'
