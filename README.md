<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="frontend/public/brand/indiq-logo-dark.png">
  <img alt="INDIQ: India, Decoded." src="frontend/public/brand/indiq-logo-light.png" width="420">
</picture>

An open data and economic intelligence platform for India: interactive maps, state and district economic profiles, regional analytics and public datasets, with the source of every number.

**v0.5.2** · [Features](#features) · [INDIQ Intelligence and Report Studio](#indiq-intelligence-and-report-studio) · [Articles](#articles) · [Economic Intelligence](#economic-intelligence) · [Getting started](#getting-started) · [API](#api-documentation) · [Data sources](#data-sources) · [Architecture](#architecture) · [Roadmap](#roadmap) · [Changelog](CHANGELOG.md)

![INDIQ landing page](docs/screenshots/landing.jpg)

</div>

---

## About INDIQ

India publishes a great deal of open data, but it is spread across portals, file formats and boundary versions. Comparing a district's monsoon with its air quality and population usually means three downloads, two spreadsheets and a lot of guesswork about which boundaries each number refers to.

**INDIQ** ingests that data directly from the official publishers (CPCB, IMD, the Census, MoSPI and NITI Aayog). It validates and normalises it, joins it to one consistent geography of states and districts in PostGIS, and serves it through an interactive map, region dashboards and a versioned REST API. Every value can be traced to its publisher, licence, dataset version and method, and INDIQ says plainly when a number is an aggregate, an estimate or missing.

**Who it is for**
* **Journalists, researchers and students** who need a quick, citable answer to "what does the data say about this place?"
* **Civic technologists and analysts** who want clean, versioned Indian public data through an API instead of hand-cleaning downloads.
* **Policy and NGO teams** comparing regions, or tracking rainfall and air quality over time.
* **Anyone asking how a state or district is doing economically**: domestic product, per capita income, jobs, industry, poverty and household amenities, with the period, method and source of each figure.

INDIQ is open source (MIT) and stores only data from the sources listed under [Data sources](#data-sources). Nothing is typed in by hand, and there is no sample or mock data in the product.

## Features

Status key: ✅ implemented · 🟡 partially implemented · 🗺️ planned (see [Roadmap](#roadmap))

### Map and geospatial
| | Feature | Details |
|---|---|---|
| ✅ | **Interactive India map** | MapLibre GL over a border-free OpenStreetMap base map (water, roads, towns). All borders come from INDIQ's own boundary data; see [ADR 0005](docs/adr/0005-basemap-without-borders.md). Dark and light map styles. |
| ✅ | **State and district boundaries** | 36 states/UTs and 735 districts (2021), served as **vector tiles generated in PostGIS**. Only the area in view is fetched, and full-resolution geometry is used from zoom 7. State and district labels. |
| ✅ | **Data layers** | Shade regions by **air quality**, **rainfall**, **population**, **economy**, **employment**, **poverty** or **household infrastructure** (one shaded layer at a time). **Air-quality stations**, state boundaries, district boundaries, labels and the base map each toggle independently. Layers without data are not offered. |
| ✅ | **Choropleths with honest legends** | Quantile classes with every class range labelled, the period's actual min/max, coverage ("533/735 districts") and a hatched *no data* pattern. CPCB AQI uses the official category bands. |
| ✅ | **Measured vs aggregated** | Station readings are drawn as points. Regional air quality is labelled and drawn lighter as a *mean of the stations inside the region*, not a district-wide measurement. Districts without a station are left blank; nothing is interpolated. |
| ✅ | **Station clustering** | About 570 CPCB stations, clustered by zoom. A cluster's colour is its worst station, and the tooltip gives the count, worst reading and mean. |
| ✅ | **Timeline** | A slider over the periods actually stored (11 monsoon seasons, 132 months, hourly AQ snapshots), with step and play buttons and a date range. No tweening between dates. |
| ✅ | **Region drawer** | Click a state or district: identifiers (region ID, ISO 3166-2, Census 2011 code), the map value and what it means, a trend chart with the current period marked, all indicators, data availability, datasets and boundary provenance. |
| ✅ | **Search, fullscreen, reset** | Search states, districts and CPCB cities; fly to the result. Fullscreen, reset to India, keyboard zoom, loading and error states, responsive layout. |

### INDIQ Intelligence and Report Studio
| | Feature | Details |
|---|---|---|
| ✅ | **INDIQ Intelligence** (`/intelligence`) | A Gemini-powered data analyst. Ask in plain English; answers stream with the analysis steps shown, and come with interactive charts, comparison tables and choropleth maps built from the data retrieved, a collapsible *Sources and methodology* panel (dataset, publisher, source link, periods, coverage, nature of each value, stored version), follow-up suggestions, copy and regenerate. Conversations are saved per browser, searchable, and remember the regions and indicators discussed. |
| ✅ | **Controlled data tools** | Gemini never sees SQL or tables. It can call 9 tools (region search, indicator catalogue, dataset provenance, region profiles, time series with growth and trends, rankings with maps, checked comparisons, outliers, correlations) that validate every argument, run read-only queries with a time limit through INDIQ's existing services, cap results and return sources. Unavailable data is reported as unavailable. |
| ✅ | **Figure check** | Every number in an answer is matched against the values the tools returned; untraceable figures are flagged under the answer (and removed from reports). |
| ✅ | **Report Studio** (`/reports`) | Describe a report in natural language; INDIQ shows a plan (regions, indicators, missing data, sections) before generating. Reports run in the background with real progress stages, and produce branded PDFs: cover, contents, executive summary, key-indicators table, indicator analysis with charts, regional comparisons, ranked charts and choropleth maps, findings, limitations, sources with versions, and methodology. Eight report types and three depths; history with download and delete; kept for 30 days. |
| 🟡 | **Without a Gemini key** | The analyst is disabled and says so; Report Studio still works, writing factual data-only narrative. Answer quality with the production model must be checked with a real key ([docs/ai.md](docs/ai.md#known-limitations)). |

Details, security model and configuration: [docs/ai.md](docs/ai.md).

### Articles

- Data-backed articles at `/articles`, managed in an admin area at `/admin/articles` (existing admin API keys). Drafts, scheduling, featured articles, categories, SEO fields, images and slug redirects are supported.
- Charts, maps, tables and statistics are **data blocks** loaded from INDIQ's own data, each with its source and period. A figure check flags numbers that do not trace to the data.
- Optional Gemini drafting from selected data: drafts stay unpublished until an editor confirms the review.
- Articles are fully server-rendered for search engines, with `Article` JSON-LD and sitemap entries.
- See [docs/articles.md](docs/articles.md) and [docs/content-strategy.md](docs/content-strategy.md).

### Economic Intelligence
| | Feature | Details |
|---|---|---|
| ✅ | **Economic Overview** (`/economy`) | India's GDP (new 2022-23 series) and growth, GVA, unemployment and participation, multidimensional poverty, household electricity and internet use, per capita income by state, growth and unemployment leaders, India's sector mix and dataset freshness. |
| ✅ | **State Economy** | Choropleth and ranking of any state indicator (62 economic indicators across 6 categories) with period selection, the India value for the same period, a selection card and the indicator passport. |
| ✅ | **District Economy** | District maps and rankings for indicators officially published for every district (NITI Aayog MPI 2015-16 and 2019-21 for 699 districts; Census 2011), filtered by state. District Domestic Product is explicitly marked unavailable, with the reason. |
| ✅ | **Thematic sections** | Industry and Business (ASI factories, workers, output, GVA; industry GVA), Agriculture (GVA by crops, livestock, forestry, fishing), Employment (PLFS by rural/urban), Infrastructure and Development (NFHS electricity, water, sanitation, clean fuel, internet use), Living Standards (MPI, literacy, insurance, urbanisation). |
| ✅ | **India → state → district profiles** (`/economy/regions/:id`) | Headline indicators, sector composition against India, every indicator with period, revision stage, change, rank (nationally and within the state), parent-state and India references, trend charts and passports. Indicators that are not published at the region's level are listed as unavailable with the levels that do publish them; nothing is substituted. |
| ✅ | **Economic Comparison Studio** (`/economy/compare`) | Compare 2–8 regions (states, districts, India) on up to 6 indicators or on sector composition. Each comparison is checked: blocked for unsupported levels, totals across levels or no common period; cautioned for revision stages, territory/boundary notes and survey error; base years never mixed. |
| ✅ | **Dataset passport for every indicator** | Dataset, organisation, original URL, source table, unit, price basis, base year, nature of the value (official estimate, survey estimate, census count, derived), reporting periods, coverage and missing regions, revision stages, last update, version and validation. |
| ✅ | **Availability matrix** (`/economy/sources`) | All 32 indicator families investigated, with source, coverage actually stored, years, frequency, unit, access method, status and known limitations ([docs/economy.md](docs/economy.md)). |
| 🟡 | **District economics** | District coverage is limited to poverty (MPI) and Census 2011: no official machine-readable District Domestic Product exists yet. |
| 🗺️ | **More economic sources** | Crop production, banking, roads, exports, MSME and state accounts on the 2022-23 base; see the matrix for why each is not yet integrated. |

### Analysis and data
| | Feature | Details |
|---|---|---|
| ✅ | **Overview dashboard** | Live statistics, featured insights, a coverage map, ingestion activity and recently viewed regions. |
| ✅ | **Region dashboards** (`/regions/:id`) | Latest values, history charts for every indicator, sub-districts, a locator map and sources. |
| ✅ | **Global filters** | The region you select and the date range carry across the map, the overview and region dashboards. |
| ✅ | **Comparison Studio** | Up to 6 states, districts or cities across up to 8 indicators. Incompatible units never share an axis, and city→district substitutions are explained. Shareable links, CSV report, print/PDF. |
| ✅ | **Dataset catalogue and Dataset Passport** | Faceted search; provenance, licence, coverage, schema, validation results, version history and a documented [quality score](docs/data-quality.md). |
| ✅ | **Insights engine** | Rule-based monsoon anomalies, rainfall trends (Theil–Sen + Mann–Kendall), contrasts, AQI hotspots and census rankings. Each comes with evidence and its method, and stays silent below minimum data requirements. |
| ✅ | **Exports** | CSV/JSON export of any dataset (filtered by indicator, region and dates), chart CSV and SVG downloads. |
| ✅ | **Command palette** | ⌘K search across regions, datasets, indicators and insights. |
| ✅ | **Search engine optimisation** | Server-rendered title, description, canonical, Open Graph and JSON-LD for every page, crawlable state and district URLs (`/states/maharashtra/pune`), a database-generated sitemap and optional GA4, Microsoft Clarity and Search Console. See [docs/seo.md](docs/seo.md). |
| 🟡 | **CSV upload** | Admin-only `POST /ingestion/uploads` with provenance metadata and validation. There is no upload screen in the web app yet. |
| 🟡 | **data.gov.in connector** | Catalogues selected OGD resources when `DATA_GOV_IN_API_KEY` is set. Records stay at data.gov.in and are not stored or mapped. |
| 🟡 | **Air-quality history** | CPCB's feed exposes only the latest hour, so history accumulates from the moment INDIQ starts polling hourly. A fresh install starts with one snapshot. |

### Platform
| | Feature | Details |
|---|---|---|
| ✅ | **Versioned REST API** | `/api/v1`, OpenAPI docs at `/api/docs` and `/api/redoc`, consistent error shape, pagination. |
| ✅ | **Ingestion pipeline** | Adapter framework with retries, validation (schema, temporal, geographic), de-duplication, `COPY` upserts, checksummed raw-file archive, dataset versions and quality scores. |
| ✅ | **Scheduling and queue** | APScheduler and a Postgres-backed job queue ([ADR 0001](docs/adr/0001-postgres-as-queue.md)). CPCB hourly, IMD monthly check, data.gov.in weekly. |
| ✅ | **Security** | Public reads need no key. Management endpoints need an `X-API-Key` (keys stored hashed, created with the CLI). Per-IP rate limiting, security headers and a strict CSP in nginx. |
| 🗺️ | **User accounts and saved views** | `users` and `saved_views` tables exist in the schema, but there is no sign-up, login or saved-view feature. The web app has no accounts and does no tracking. |

Also: light and dark themes, `prefers-reduced-motion` support, skip links and keyboard-operable controls, and axe-core accessibility checks in component tests.

## Screenshots

| Air quality: measured stations and state means | Monsoon rainfall by district, with the region panel |
|---|---|
| ![Air quality map](docs/screenshots/explore-aqi.jpg) | ![Rainfall map and region panel](docs/screenshots/explore-rain.jpg) |
| **Population density, dark theme** | **Compare regions: monsoon rainfall, 2015–2025** |
| ![Dark theme map](docs/screenshots/explore-dark.jpg) | ![Compare Maharashtra, Kerala and Rajasthan](docs/screenshots/compare.jpg) |
| **Dashboard** | **Dataset Passport** |
| ![Dashboard](docs/screenshots/dashboard.jpg) | ![Dataset passport](docs/screenshots/passport.jpg) |
| **Economic Intelligence overview** | **District economy: poverty by district** |
| ![Economic overview](docs/screenshots/economy-overview.jpg) | ![District economy](docs/screenshots/economy-districts.jpg) |
| **State profile** | **Economic comparison** |
| ![Maharashtra profile](docs/screenshots/economy-profile.jpg) | ![Economic comparison](docs/screenshots/economy-compare.jpg) |
| **Dataset catalogue** | **Insights** |
| ![Datasets](docs/screenshots/datasets.jpg) | ![Insights](docs/screenshots/insights.jpg) |

**Phone layouts:** landing page, dashboard and state profile, with the bottom tab bar.

![Phone layouts](docs/screenshots/mobile.jpg)

All screenshots are of the running application with real data, captured from a normal browser window at 1456 px wide (map views need WebGL and live tiles, so headless capture is not used).

## Technology stack

| Layer | Technologies (versions from the manifests) |
|---|---|
| **Frontend** | React 19, TypeScript 7, Vite 8, Tailwind CSS 4, TanStack Query 5, React Router 7, Motion (Framer Motion) 15, Recharts 3, Lucide icons, Geist and IBM Plex Mono (self-hosted via Fontsource) |
| **Mapping** | MapLibre GL JS 6, PostGIS-generated Mapbox Vector Tiles (`ST_AsMVT`), GeoJSON, OpenFreeMap / OpenMapTiles base map |
| **Backend** | Python 3.12+, FastAPI, Pydantic v2 and pydantic-settings, SQLAlchemy 2, GeoAlchemy2, Alembic, structlog, APScheduler 3 |
| **Data processing** | pandas, NumPy, SciPy (sparse grid aggregation, trend statistics), openpyxl, defusedxml, httpx, pypdf (positional table extraction) |
| **Storage** | PostgreSQL 16 + PostGIS 3.4 (GiST and trigram indexes), Redis 7 (optional cache; falls back to in-process) |
| **Infrastructure** | Docker Compose (db, redis, migrate, api, worker, web), nginx (SPA, API proxy, CSP), GitHub Actions |
| **Testing and quality** | pytest, pytest-cov, respx, ruff · Vitest, Testing Library, jsdom, axe-core, oxlint, `tsc` |

## Architecture

```mermaid
flowchart LR
  subgraph Sources["Official sources"]
    CPCB["CPCB CAAQMS<br/>(hourly XML)"]
    IMD["IMD 0.25° grids<br/>(NetCDF)"]
    CEN["Census 2011<br/>(XLSX)"]
    GB["DataMeet + LGD<br/>via geoBoundaries"]
    OGD["data.gov.in<br/>(optional, key)"]
    MOSPI["MoSPI eSankhyiki API<br/>(NAS, PLFS, ASI, NFHS)"]
    NITI["NITI Aayog MPI 2023<br/>(PDF tables)"]
  end
  Sources --> W["Worker<br/>scheduler + Postgres job queue<br/>fetch → validate → normalise → upsert → version"]
  W --> DB[("PostgreSQL 16 + PostGIS<br/>regions · boundaries · stations<br/>records · versions · insights")]
  API["FastAPI /api/v1<br/>REST · GeoJSON · vector tiles"] --> DB
  API <--> R[("Redis cache")]
  WEB["React + MapLibre (nginx)"] -->|"/api"| API
  WEB -->|"base map tiles"| OFM["OpenFreeMap<br/>(OSM, no borders drawn)"]
```

* **Ingestion** (`backend/ingestion`): each source is an adapter (`fetch` → `transform`) run by the worker. The pipeline validates every frame, joins it to `regions` (points to districts with point-in-polygon, names to regions by area-checked matching), upserts records, archives the raw file with a checksum, writes a dataset version with its validation report, recomputes the quality score and regenerates insights.
* **Geography**: `regions` (country → state → district, plus CPCB cities and two former 2011 states) with `geographic_boundaries` (full-resolution and web-simplified polygons) and `monitoring_stations`. Region IDs are readable slugs: `in`, `in-mh` (ISO 3166-2), `in-mh-pune`, `in-mh-city-mumbai`.
* **Economic Intelligence**: the same generic model (datasets → indicators → observations) extended with indicator categories and economic metadata (price basis, base year, nature of the value, reference period). Services in `backend/app/services/economy.py` build profiles, distributions, sector breakdowns and checked comparisons; the availability matrix lives in `economy_catalogue.py`.
* **API** (`backend/app`): read endpoints are cached in Redis and invalidated after each ingestion. Boundary tiles and GeoJSON are cached for a day, observations for minutes. Values carry their `value_type` and any geographic substitution note ([ADR 0004](docs/adr/0004-geographic-substitution-is-explicit.md)).
* **Frontend** (`frontend/src`): pages are lazy-loaded, data comes through TanStack Query, and the map lives in `components/maps` (style, layers, legend, timeline). MapLibre is isolated in its own chunk.

More in [docs/architecture.md](docs/architecture.md) and the [ADRs](docs/adr).

## Data sources

| Dataset | Publisher | Access | Licence and attribution | Freshness | Coverage |
|---|---|---|---|---|---|
| Real-time AQI and pollutant sub-indices | [Central Pollution Control Board](https://airquality.cpcb.gov.in/caaqms/rss_feed) (CAAQMS) | Public XML feed | Government Open Data License – India | Polled hourly; history from first poll | ~570 reporting stations; station, city, district and state |
| Gridded daily rainfall 0.25° | [India Meteorological Department](https://www.imdpune.gov.in/), Pune | Public NetCDF download | Open download with attribution; cite Pai et al. (2014). Check IMD's data policy before commercial redistribution | Monthly check for a new year; `RAINFALL_YEARS` (default 2015–2025) | All 735 districts, 36 states, India; monthly, Jun–Sep, annual |
| Population, households, area, sex ratio, urbanisation (A-01) | Census of India 2011 (ORGI) | Public XLSX | GoI open data, attribution | Static (2011) | States and 533 of 735 current districts (area-verified matches); redrawn districts have no value |
| State and district boundaries | [DataMeet](https://datameet.org) (states); Pathways/LGD via [geoBoundaries](https://www.geoboundaries.org) (districts) | Public API | CC BY 2.5 IN (states); ODbL 1.0 (districts) | Static | 36 states/UTs, 735 districts (2021) |
| Base map (water, roads, towns) | OpenStreetMap contributors via [OpenFreeMap](https://openfreemap.org) / OpenMapTiles | Public vector tiles, no key | OSM data ODbL; attribution "OpenFreeMap © OpenMapTiles Data from OpenStreetMap" shown on the map | Weekly upstream | Global; INDIQ draws no borders or country names from it |
| State and national accounts: GSDP, NSDP, per capita NSDP, growth, GSVA by industry (base 2011-12); India GDP (base 2022-23) | [MoSPI](https://esankhyiki.mospi.gov.in/) National Accounts Statistics | Public REST API (api.mospi.gov.in), no key | GODL-India, attribution | Monthly check; annual releases, latest years provisional | India and 36 states/UTs, 2011-12 to 2025-26 |
| Labour force, employment, unemployment (PLFS) | MoSPI | Public REST API | GODL-India | Annual | India and 37 states/UTs; calendar 2022–2025 and July–June 2017-18 to 2023-24 |
| Registered factories (ASI) | MoSPI | Public REST API | GODL-India | Annual | India and states/UTs, 2008-09 onwards |
| Household amenities, literacy, internet use (NFHS-4, NFHS-5) | MoHFW/IIPS via MoSPI | Public REST API | GODL-India | Static (survey rounds) | India and states/UTs |
| Multidimensional poverty (National MPI 2023) | [NITI Aayog](https://www.niti.gov.in/) | PDF tables (read by position, arithmetically checked) | © NITI Aayog 2023, **no open licence**: NITI's [copyright policy](https://www.niti.gov.in/website-policy) allows reproduction with permission and attribution | Static (2015-16, 2019-21) | India, 36 states/UTs, **699 districts** |
| OGD catalogue (optional) | data.gov.in (NIC/MeitY) | API, **free key required** | GODL-India | Weekly when enabled | Catalogue metadata only |

**Validation example:** INDIQ's all-India 2024 monsoon total is 942 mm, against IMD's published 934.8 mm. The 0.8% gap comes from unweighted cell means. Methods, validation results, the evaluated-but-not-integrated sources and the boundary disclaimer are in **[docs/data.md](docs/data.md)**; economic sources, the indicator availability matrix and mapping rules are in **[docs/economy.md](docs/economy.md)**. Boundaries are for visualisation and statistics only; consult the Survey of India for official boundaries.

**Sample data:** none ships with INDIQ. The only synthetic geography is in the backend test fixtures (`backend/tests/conftest.py`, small squares named "Northtest" and so on), used only by the test suite.

## Getting started

### Prerequisites
* **Docker** with Compose v2 (for the full stack, or just PostGIS and Redis for local development)
* For local development: **Python 3.12+** and **Node.js 20+**
* About 300 MB of disk for the default rainfall years (each IMD year is ~25 MB)

### Production deployment

The live site is deployed with Docker Compose behind Caddy (automatic HTTPS) on a single server: see **[docs/deployment.md](docs/deployment.md)** (server, DNS for indiq.co.in, seed data, backups).

### Quick start with Docker (everything)
```bash
git clone https://github.com/AkshanshChandra/civicpulse.git indiq && cd indiq
cp .env.example .env              # set POSTGRES_PASSWORD (and update it in DATABASE_URL)
docker compose up --build -d
open http://localhost:8080        # API docs: http://localhost:8080/api/docs
```
On first start the `migrate` service applies the migrations. The worker then bootstraps an empty database from the real sources, in order: boundaries → Census 2011 → IMD rainfall → CPCB air quality. Follow it with `docker compose logs -f worker`. After that, air quality refreshes hourly.

> **Apple Silicon:** `postgis/postgis` publishes amd64 images, so Docker runs the database under emulation. It works, just more slowly. Set `POSTGIS_IMAGE` to another PostGIS 3.4 image to avoid this.

### Local development
```bash
# 1. Database and cache (credentials match the backend's defaults)
docker run -d --name civicpulse-dev-db -e POSTGRES_USER=civicpulse -e POSTGRES_PASSWORD=civicpulse \
  -e POSTGRES_DB=civicpulse -p 5433:5432 postgis/postgis:16-3.4
docker run -d --name civicpulse-dev-redis -p 6380:6379 redis:7-alpine        # optional

# 2. Backend
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
alembic upgrade head                   # migrations 0001 (schema) and 0002 (map indexes)
python -m app.cli bootstrap            # ingest every public source (a few minutes)
uvicorn app.main:app --reload          # http://localhost:8000/api/docs

# Optional: the scheduler and queue worker (hourly air quality, etc.)
python -m ingestion.jobs.ingestion_worker

# 3. Frontend
cd ../frontend
npm ci
npm run dev                            # http://localhost:5173 (proxies /api to :8000)
```
The backend reads `.env` (in `backend/` or the repository root). If a root `.env` sets `DATABASE_URL` for Docker, make sure it matches the database you run locally. Point the frontend at an API on another port with `VITE_API_PROXY=http://localhost:8001 npm run dev`.

**Useful CLI commands** (`python -m app.cli …`): `ingest <adapter>` (for example `ingest cpcb-caaqms` to refresh air quality now), `bootstrap`, `insights`, `sources`, `create-api-key "<name>"`.

## Configuration

Copy `.env.example` to `.env`. Never commit `.env`.

| Variable | Default | Purpose |
|---|---|---|
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | `civicpulse` / — / `civicpulse` | Credentials Docker Compose creates the database with |
| `DATABASE_URL` | `postgresql+psycopg://civicpulse:civicpulse@localhost:5433/civicpulse` | PostgreSQL + PostGIS connection for the API and worker |
| `REDIS_URL` | `redis://localhost:6380/0` | Cache and rate-limit counters. Empty means in-process memory |
| `CORS_ORIGINS` | `http://localhost:5173` | Comma-separated allowed browser origins |
| `RATE_LIMIT_PER_MINUTE` | `240` | Per-IP limit on public endpoints (`0` disables; vector tiles are exempt) |
| `ADMIN_TOKEN` | — | Bootstrap admin key for management endpoints (prefer `create-api-key`) |
| `DATA_GOV_IN_API_KEY` | — | data.gov.in catalogue connector, and hourly CPCB air quality on cloud servers |
| `GEMINI_API_KEY` | — | Enables INDIQ Intelligence and AI-written report narrative (server-side only) |
| `GEMINI_MODEL` | `gemini-3.8-flash` | Gemini model with function calling and structured output |
| `AI_DATABASE_URL` | — | Optional read-only Postgres role for AI tool queries |
| `AI_MESSAGES_PER_HOUR` / `REPORTS_PER_DAY` | `30` / `10` | Per-browser limits (3× per IP) |
| `REPORTS_DIR` / `REPORT_RETENTION_DAYS` | `backend/data/reports` / `30` | Where PDFs are stored and how long they are kept |
| `RAINFALL_YEARS` | `2015-2025` | IMD years to download (from 1901) |
| `UPLOAD_MAX_BYTES` | `10485760` | CSV upload size limit |
| `ENVIRONMENT` / `LOG_LEVEL` | `development` / `INFO` | JSON logs outside development |
| `BOOTSTRAP_ON_START` | `false` (`true` in Compose) | Worker ingests all sources into an empty database |
| `SCHEDULER_ENABLED` | `true` | Run scheduled ingestion in the worker |
| `DATA_CACHE_DIR` | `backend/data/cache` | Raw-file archive and download cache |
| `POSTGIS_IMAGE`, `API_PORT`, `WEB_PORT` | `postgis/postgis:16-3.4`, `8000`, `8080` | Compose overrides |
| `VITE_API_BASE` | `/api/v1` | Frontend build-time API base |
| `VITE_BASEMAP_TILEJSON` | `https://tiles.openfreemap.org/planet` | Base map tileset (OpenMapTiles schema); `none` disables it |
| `VITE_MAP_GLYPHS` | OpenFreeMap fonts | Map label fonts; `none` disables labels |

The database role and name are still `civicpulse`, the project's former name, so existing databases and Docker volumes keep working. Nothing user-facing shows them.

## API documentation

Interactive docs: **`/api/docs`** (Swagger UI) and **`/api/redoc`**. OpenAPI schema: `/api/v1/openapi.json`. The web app also has a reference page with "try it" buttons at `/developers`. Reading public data needs no key. INDIQ Intelligence and Report Studio endpoints (`/api/v1/ai/*`, `/api/v1/reports/*`) are listed in [docs/ai.md](docs/ai.md#api); they need an `X-INDIQ-Client` header and are scoped to it.

| Group | Endpoints |
|---|---|
| **System** | `GET /health` · `GET /stats/overview` · `GET /search?q=` |
| **Regions** | `GET /regions` · `GET /regions/geojson` · `GET /regions/{id}` · `/children` · `/indicators` · `/series` · `/datasets` · `GET /cities` |
| **Geography and maps** | `GET /geo/states` · `GET /geo/districts` · `GET /geo/boundaries/{id}` · `GET /geo/indicators` · `GET /geo/choropleth` · `GET /geo/observations` · `GET /geo/tiles/{state\|district}/{z}/{x}/{y}.pbf` |
| **Economic intelligence** | `GET /economy/overview` · `/economy/categories` · `/economy/indicators` · `/economy/indicators/{id}` · `/economy/regions/{id}/profile` · `/economy/regions/{id}/sectors` · `/economy/distribution` · `/economy/observations` · `/economy/compare` · `/economy/availability` |
| **Datasets** | `GET /datasets` · `/datasets/facets` · `/datasets/{id}` · `/records` · `/versions` · `/quality` · `GET /sources` · `GET /indicators` |
| **Analysis** | `GET /explore/map` · `GET /explore/stations` · `GET /compare` · `POST /comparisons` · `GET /comparisons/{slug}` · `GET /insights` · `GET /insights/{id}` |
| **Export** | `GET /export/csv` · `GET /export/json` |
| **Ingestion** | `GET /ingestion/adapters` · `GET /ingestion/jobs` · `GET /ingestion/jobs/{id}` · `POST /ingestion/jobs` 🔑 · `POST /ingestion/uploads` 🔑 |

🔑 requires `X-API-Key`. All paths are under `/api/v1`. Errors use one shape: `{"error": {"code": "not_found", "message": "…"}}`.

**Examples**
```bash
# District monsoon rainfall on a date (resolves to the latest stored season at or before it)
curl "http://localhost:8000/api/v1/geo/choropleth?indicator=rainfall_jjas&level=district&date=2020-09-30T00:00:00Z"
```
```jsonc
{
  "indicator": { "id": "rainfall_jjas", "short_name": "Monsoon rainfall", "unit": "mm", "granularity": "season", … },
  "level": "district",
  "period": "2020-06-01T00:00:00Z",
  "requested_date": "2020-09-30T00:00:00Z",
  "periods": ["2015-06-01T00:00:00Z", …, "2025-06-01T00:00:00Z"],
  "values": { "in-mh-pune": 831.31, … },
  "legend": [{ "min": 24.35, "max": 453.09, "label": "24–453", "color_index": 0 }, …],
  "coverage": { "with_data": 735, "total": 735 },
  "value_type": "gridded_area_mean",
  "classification": "quantile",
  "stats": { "min": 24.35, "max": 10064.51, "mean": 1074.8, "count": 735 },
  …
}
```
```bash
# Station readings in a bounding box (Delhi NCR) at the latest snapshot
curl "http://localhost:8000/api/v1/geo/observations?indicator=aqi&bbox=76.8,28.4,77.4,28.9"
# One district's full-resolution boundary with provenance
curl "http://localhost:8000/api/v1/geo/boundaries/in-mh-pune"
# Compare Mumbai and Pune (cities resolve to their district for rainfall and population, with a note)
curl "http://localhost:8000/api/v1/compare?regions=in-mh-city-mumbai,in-mh-city-pune&indicators=aqi,rainfall_annual,population_total"
# Kerala's monsoon history and a CSV export
curl "http://localhost:8000/api/v1/regions/in-kl/series?indicator=rainfall_jjas"
curl -OJ "http://localhost:8000/api/v1/export/csv?dataset=census-2011-population&indicator=sex_ratio"
# District poverty in Bihar, ranked, with India for the same survey round
curl "http://localhost:8000/api/v1/economy/distribution?indicator=mpi_headcount&level=district&state=in-br"
# A district profile: district values, plus state-only indicators listed as unavailable (never substituted)
curl "http://localhost:8000/api/v1/economy/regions/in-br-araria/profile"
# A checked comparison: GSDP across district/state/India is blocked; MPI is comparable
curl "http://localhost:8000/api/v1/economy/compare?regions=in-br-araria,in-br,in&indicators=mpi_headcount,gdp_current"
# Queue an ingestion run (admin key)
curl -X POST -H "X-API-Key: cp_…" -H "Content-Type: application/json" -d '{"adapter":"cpcb-caaqms"}' http://localhost:8000/api/v1/ingestion/jobs
```
The JSON above is abridged from a real response for the default 2015–2025 data.

## Project structure

```
├── backend/
│   ├── app/
│   │   ├── api/v1/          # routers: system, regions, geo, economy, seo, datasets, explore, insights, ingestion, export, ai, reports
│   │   ├── ai/              # INDIQ Intelligence: Gemini client, data tools, agent, figure check, conversations
│   │   ├── reports/         # Report Studio: planner, analysis, writer, charts, PDF, background runner
│   │   ├── core/            # settings, database, cache, logging, security, outbound HTTP
│   │   ├── models/          # SQLAlchemy + GeoAlchemy2 models (geo, catalog, records, ops)
│   │   ├── services/        # geo (tiles, choropleth), series, compare, insights, quality, search
│   │   ├── cli.py           # python -m app.cli …
│   │   └── main.py          # FastAPI app, middleware, branded docs pages
│   ├── ingestion/
│   │   ├── sources/         # adapters: cpcb, imd, census, boundaries, data_gov_in, csv_import
│   │   ├── validators/      # schema, temporal, geographic checks + validation report
│   │   ├── normalizers/     # air-quality and rainfall normalisation
│   │   └── jobs/            # scheduler, queue runner, worker entry point
│   ├── alembic/versions/    # 0001 schema, 0002 map indexes, 0003 economy, 0004 AI conversations and reports
│   └── tests/               # pytest suite against a real PostGIS database
├── frontend/
│   ├── public/              # favicon, app icons, web manifest, brand/ (logo, app icons, social image; originals in brand/source)
│   └── src/
│       ├── pages/           # Landing, Dashboard, intelligence/, reports/, Explore, RegionDashboard, Datasets, DatasetDetails, Compare, Insights, DeveloperAPI, Settings
│       ├── components/      # maps/ (IndiaMap, mapStyle, LayerPanel, Legend, TimelineControl), charts/, datasets/, navigation/ (Logo), ui/
│       ├── api/             # typed client and TanStack Query hooks
│       ├── contexts/        # theme and global filters
│       └── brand.ts         # product name, tagline, repository URL
├── docs/                    # architecture, data, data quality, design system, brand, operations, ADRs, screenshots
├── docker-compose.yml       # db, redis, migrate, api, worker, web
└── .github/workflows/ci.yml # backend, frontend and Compose checks
```

## Testing

```bash
# Backend: needs PostGIS. Tests create and drop a `civicpulse_test` database.
cd backend
ruff check app ingestion tests
TEST_DATABASE_URL=postgresql+psycopg://civicpulse:civicpulse@localhost:5433/civicpulse_test pytest
pytest --cov=app --cov=ingestion          # coverage report

# Frontend
cd frontend
npx tsc -b && npm run lint && npm test && npm run build
```
**Current status (v0.5.2):** 216 backend tests pass (3 opt-in live Gemini tests are skipped by default), with **83% line coverage** of `app` and `ingestion`, covering the API, geo endpoints and vector tiles, the ingestion pipeline, validators, insights, branding and the Economic Intelligence module (MoSPI parsing and revision selection, territory rules, derived sector shares, NITI MPI table parsing including stray-table removal and the MPI = H × A check, district matching, profiles that never substitute levels, rankings and comparability rules). The AI and report tests use scripted model responses and a mocked Gemini SDK: tool validation, read-only enforcement, the agent loop, citations, the figure check, owner isolation, report planning, PDF content, cancellation and retention. The article tests cover publication, scheduling, draft privacy, slug redirects, data blocks, Markdown sanitising, server-rendered HTML and JSON-LD, image upload checks and AI drafts. 55 frontend tests pass, covering UI components, the map controls, legend and timeline, the command palette, the API client, formatting, the logo and the economy components, including axe-core accessibility checks. Tests never call external services. The map canvas itself (WebGL) is not unit-tested and is checked in a browser.

CI (`.github/workflows/ci.yml`) runs the backend suite against PostGIS, the frontend typecheck, lint, tests and build, and a Docker Compose smoke test.

## Roadmap

Based on the current state of the repository; none of these is implemented yet.

* **Economic sources not yet integrated** (reasons in [docs/economy.md](docs/economy.md)): District Domestic Product from state DES publications once a uniform machine-readable release exists (MoSPI's 2022-23-base guideline); state accounts on base 2022-23 when MoSPI publishes them; crop production and irrigation; banking penetration; roads; state exports; UDISE+ school infrastructure (available through the MoSPI API); NFHS district fact sheets.
* **Physical infrastructure layer** (roads, power capacity) on the map; household infrastructure from NFHS is already available.
* **CSV upload screen** in the web app for the existing admin upload API.
* **User accounts and saved map views** (the schema has `users` and `saved_views`, but there is no feature yet).
* **Longer air-quality history**: CPCB's live feed has no archive, so history depends on continuous polling.
* **More sources**: IMD district normals, so rainfall can be compared with the long-period average (candidates are listed in [docs/data.md](docs/data.md)).
* **Self-hosted base map** (OpenFreeMap PMTiles) for deployments that must not call third-party tile servers.
* **Absolute URLs for social previews** once there is a public deployment.

## Contributing

Contributions of every size are welcome: a new data source adapter, a map improvement, a check of our methods. Read **[CONTRIBUTING.md](CONTRIBUTING.md)** for setup, the adapter guide and pre-PR checks, plus the [Code of Conduct](CODE_OF_CONDUCT.md) and [Security policy](SECURITY.md).

The ground rules: no invented data, provenance for every dataset, and say so whenever a value comes from a different geography or period than the one requested. The visual identity and logo usage are described in [docs/brand.md](docs/brand.md) and [docs/design-system.md](docs/design-system.md).

## License

Code: **[MIT](LICENSE)** © 2026 INDIQ contributors.
Data is **not** covered by the MIT licence. Each dataset keeps its publisher's licence and attribution requirements, which are shown on its Dataset Passport and in [Data sources](#data-sources). Please credit the original publishers when you reuse data.

**Dataset licence metadata.** Each adapter declares, for every dataset, `license_name` (the licence, or the publisher's own terms when there is no licence, in the publisher's words; never an open licence the source does not state) and `license_url` (the licence or terms page). They are shown on the Dataset Passport and emitted as the `license` of the `Dataset` JSON-LD (a `CreativeWork` with that name and URL). A test checks that every dataset declares both. After changing them, run `python -m app.cli sync-catalogue <adapter-id>` to update the database without re-ingesting the source.

## Version and changelog

**Current version: 0.3.0** (9 December 2026), pre-1.0 and under active development. The version is defined in `backend/pyproject.toml`, `backend/app/__init__.py` (reported by `/api/v1/health` and the API docs) and `frontend/package.json`.

**What's new in 0.3.0**
* **Economic Intelligence**: national overview, state and district economy, five thematic sections, India/state/district profiles, the Economic Comparison Studio and an availability matrix.
* Real data from MoSPI (national accounts, PLFS, ASI, NFHS) and NITI Aayog (MPI for 699 districts), each with a full indicator passport.
* `/api/v1/economy/*` endpoints and economic layers on the Explore map.

**0.2.0**
* Rebranded as **INDIQ — India, Decoded.**, with a new logo, favicon and app icons, social preview, brand guidelines and branded API docs.
* A full geospatial map: a border-free base map, vector-tile boundaries, state and district labels, layer toggles, clustered stations, a timeline over stored periods, and honest legends.
* New `/api/v1/geo/*` endpoints (bounding-box, region, indicator and date filters; vector tiles).
* Region dashboards, a richer region drawer and global filters shared across pages.

**Known limitations**
* Air-quality history starts when polling starts; gaps appear whenever the worker isn't running.
* Census 2011 values exist only for districts whose boundaries have not changed since 2011 (533 of today's 735 districts).
* The base map depends on OpenFreeMap's free public service (no SLA). The map keeps working without it.
* The source repository is still named `civicpulse` on GitHub.
* Economic data: state accounts use base 2011-12 while India's GDP uses 2022-23; the newest years are provisional. No District Domestic Product; district economics cover poverty and Census 2011 only. niti.gov.in refuses automated downloads, so the MPI report may need to be saved manually (`--param file=`).

Full history: **[CHANGELOG.md](CHANGELOG.md)**.
