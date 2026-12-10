# Changelog

All notable changes to this project are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.4.0] - 2026-12-10
### Added
- **INDIQ Intelligence** (`/intelligence`), an AI data analyst on Google Gemini (`google-genai` SDK; model set by `GEMINI_MODEL`, default `gemini-3.8-flash`). Streamed answers (Server-Sent Events) with the analysis steps shown; charts, tables and district/state maps built from retrieved data; a *Sources and methodology* panel per answer; follow-up suggestions; copy, regenerate and clear; searchable conversation history per browser; memory of regions and indicators for follow-up questions, and summarisation of long conversations. See [docs/ai.md](docs/ai.md).
- **Controlled data tools** shared by the analyst and Report Studio: region search, indicator catalogue (only data INDIQ stores), dataset provenance, region profiles, time series with change, CAGR and trend, rankings (with maps), checked comparisons, outliers and correlations. Arguments are validated twice, queries run in READ ONLY transactions with a statement timeout (optionally under a dedicated read-only role, `AI_DATABASE_URL`), results are capped, and every result carries dataset, publisher, URL, period, coverage, value kind and stored version.
- **Figure check**: numbers in AI text are matched against the values the tools returned; unmatched figures are flagged in answers and removed from reports.
- **Report Studio** (`/reports`): natural-language report requests, a plan shown before generation (regions, indicators, missing data, sections; editable), background generation in the worker with real progress stages, cancellation and retries, and branded PDFs (ReportLab and matplotlib): cover, contents, key-indicators table, indicator analysis, comparisons, ranked charts and choropleth maps, findings, limitations, sources and methodology, "Page X of Y". Eight report types and three depths. Without Gemini, reports use a data-only narrative and say so. PDFs are kept for `REPORT_RETENTION_DAYS` (30).
- API: `/api/v1/ai/status`, `/ai/chat`, `/ai/chat/stream`, `/ai/conversations` (list, create, get, delete, clear), `/api/v1/reports` (options, plan, generate, list, get, status, cancel, download, delete). Ownership through an `X-INDIQ-Client` browser id (stored hashed); per-browser and per-IP limits (`AI_MESSAGES_PER_HOUR`, `REPORTS_PER_DAY`).
- Migration 0004: `ai_conversations`, `ai_messages`, `ai_message_sources`, `reports`, `report_jobs`, `report_dataset_refs`.
- Navigation: INDIQ Intelligence and Report Studio in the sidebar; "Ask" in the phone tab bar.

### Fixed
- Validation errors from custom field checks returned 500 instead of 422 (the error handler tried to serialise exception objects).
- IMD monsoon-season periods were labelled `2025-06-01` in comparisons; they now read `Jun–Sep 2025`.
- **Hourly air quality on cloud hosts.** airquality.cpcb.gov.in refuses connections from many cloud networks, so hourly CPCB updates failed in production. With `DATA_GOV_IN_API_KEY` set, the adapter now reads CPCB's own data from its data.gov.in republication (paged, with the key kept out of stored URLs, logs and archives) and falls back to the CAAQMS feed. data.gov.in omits the station AQI, so INDIQ applies CPCB's rule (highest sub-index, at least three pollutants including PM2.5 or PM10). Checked against a live feed, the rule reproduces CPCB's AQI for every station. Polls now run at :40, after data.gov.in's half-hourly update.

### Changed
- Deployment: the api and worker share a `reports` volume; nginx streams `/api/v1/ai/` without buffering; the CSP allows `blob:` frames for PDF previews; robots.txt excludes the private AI and report URLs.
- New logo: the supplied INDIQ artwork (India outline with data line, wordmark, tagline), used as is, with separate light and dark versions that follow the theme. Favicons, app icons and the social preview are cut from the same artwork by `scripts/build_brand.py`.
- Pollutant sub-index layers now hold the sub-index CPCB builds the AQI from (the feed's `Avg`), not `Hourly_sub_index`. Earlier stored values keep the old definition, as noted in the indicator methodology.
- UI redesign: light default theme with a navy accent and teal for data, grouped navigation, a mobile tab bar, a dashboard built around a real-data state map, and a landing page with a live product preview.

### Added
- **Search engine optimisation** ([docs/seo.md](docs/seo.md)):
  - Server-rendered metadata for every page: unique title, description, canonical, robots, Open Graph/Twitter tags, JSON-LD (Organization, WebSite, WebPage, BreadcrumbList, Dataset, Article), crawlable page content and real 404/301 statuses. nginx falls back to the SPA if the renderer is unavailable.
  - Crawlable URLs: `/india`, `/states`, `/states/<state>`, `/states/<state>/<district>`, `/districts`. District pages are indexed only when the district has district-level data.
  - Database-generated `sitemap.xml` with `lastmod`; robots.txt that keeps the public API crawlable; `X-Robots-Tag: noindex` on API responses; trailing-slash redirects.
  - Optional Google Search Console / Bing verification and Google Analytics 4 (environment variables, injected at request time) with page views, dataset views, downloads, searches and map selections.
  - Article infrastructure (reviewed JSON files, `/articles`, Article structured data); no articles are published.
  - Internal links: "India data" footer column, "States and Districts" in the sidebar, all states on the landing page, district and sibling links on region pages.
- Production deployment for **indiq.co.in**: `deploy/compose.prod.yml` (Caddy with automatic HTTPS; only ports 80/443 public), `deploy/Caddyfile` (www → apex redirect, HSTS), `deploy/.env.example`, `deploy/deploy.sh`, `deploy/backup.sh` and [docs/deployment.md](docs/deployment.md).
- Absolute social-preview URLs for https://indiq.co.in.

### Fixed
- The MapLibre worker (`.mjs`) is served as JavaScript; nginx served it as `application/octet-stream`, which stopped the map from loading in production.
- React is bundled in its own chunk: it had been grouped with Recharts, so every page downloaded the 120 KB (gzipped) chart library before rendering. Initial JavaScript dropped from about 292 KB to 176 KB gzipped.
- nginx keeps its security headers on every location and sends relative redirects.

## [0.3.0] - 2026-12-09
Adds the **Economic Intelligence** module: economic and development indicators for India, every state/UT and, where officially published, every district.

### Added
- Navigation section *Economic Intelligence*: Economic Overview, State Economy, District Economy, Industry and Business, Agriculture, Employment, Infrastructure and Development, Living Standards, Comparison Studio, and Sources and Coverage.
- Data from official sources, each ingested through the existing pipeline (archived raw payloads, checksums, versions, validation reports):
  - **MoSPI National Accounts** (eSankhyiki API, base 2011-12): GSDP and NSDP at current and constant prices, per capita NSDP, published growth rates and GSVA by 11 industries and 4 agricultural sub-sectors, for 36 states/UTs from 2011-12, plus India's GDP and GVA on the same base; India's GDP, new series (base 2022-23). The latest revision of each national year is kept and its stage recorded.
  - **Periodic Labour Force Survey** (MoSPI): LFPR, WPR and unemployment, total/rural/urban, calendar years 2022–2025, female LFPR, and the July–June series 2017-18 to 2023-24.
  - **Annual Survey of Industries** (MoSPI): registered factories, workers, persons engaged, output, GVA and fixed capital by state, 2008-09 onwards.
  - **NFHS-4 and NFHS-5** (via MoSPI): household electricity, improved water and sanitation, clean cooking fuel, health insurance, literacy, female schooling and internet use.
  - **NITI Aayog National MPI 2023**: multidimensional poverty headcount, intensity and MPI for India, 36 states/UTs and 699 districts (2015-16 and 2019-21), read from the report's PDF tables by position and kept only where MPI = H × A holds.
- Derived primary/secondary/tertiary shares of GVA, computed only when every industry is reported and the industries add up to the total.
- API `/api/v1/economy`: `overview`, `categories`, `indicators`, `indicators/{id}` (indicator passport), `regions/{id}/profile`, `regions/{id}/sectors`, `distribution`, `observations` (paginated), `compare` (comparability status `ok`/`caution`/`blocked` with reasons and disclosures) and `availability` (the indicator availability matrix with live coverage).
- Interactive economic choropleths (state and district), ranking tables, India/state/district profiles with drill-down and breadcrumbs, sector composition charts, the Comparison Studio, an indicator passport on every indicator and an availability matrix page.
- Economic layers (Economy, Employment, Living standards, Household infrastructure) on the Explore map.
- Migration `0003`: `indicator_categories` and indicator metadata (category, price basis, base year, nature of the value, reference period, breakdown, source table).
- `docs/economy.md`: sources, availability matrix, mapping rules and methodology. 34 new backend tests (ingestion rules, PDF table parsing, mapping, derivations, API) and 6 new frontend tests.

### Changed
- Region levels never substitute for each other: a district page lists state-only indicators as *not published for districts*, with the supported levels, the latest period and the source.
- Time-series charts label fiscal years (2023-24), July–June years and survey rounds (NFHS-5 (2019-21)) as published.
- Sidebar navigation is grouped into Platform, Economic Intelligence and Build.
- Backend dependency: `pypdf` (for the NITI Aayog report).

### Not available (investigated)
- **District Domestic Product**: no national machine-readable series exists. MoSPI's uniform DDP guideline (base 2022-23, June 2026) standardises compilation, but DDP is still published by each state DES, mostly as PDFs. Nothing is allocated or substituted.
- RBI Handbook of Statistics on Indian States (exports, banking, roads, crops): the document server answers automated requests with a JavaScript challenge, which INDIQ does not bypass.
- Crop production (data.desagri.gov.in did not respond), MSME (dashboard only), district household amenities from Census 2011 HL-14 (429 of 640 districts on the catalogue).

## [0.2.0] - 2026-12-08
The project is now **INDIQ — India, Decoded.** (formerly CivicPulse). This release also adds the full geospatial map.

### Brand
- New name, tagline and identity: an INDIQ logo (an abstract geometric India with coordinate and data-network lines meeting at a centre node) and a custom uppercase wordmark, both drawn as SVG paths.
- Brand assets in `frontend/public/brand/`: primary logo for dark and light backgrounds, symbol, wordmarks, app icons (192/512), a 1200×630 social preview, plus `favicon.svg`, `favicon.ico` (16/32/48), `apple-touch-icon.png` and `site.webmanifest`.
- Reusable `Logo`, `LogoMark` and `Wordmark` components that follow the theme; product constants in `frontend/src/brand.ts`.
- HTML metadata (title, description, Open Graph and Twitter cards), a branded boot screen and a compact logo in the mobile header.
- API: title "INDIQ API", the tagline in the OpenAPI summary, branded Swagger UI and ReDoc pages with the INDIQ favicon. Exports are named `indiq_*.csv` / `.json`. CLI program name `indiq`; the outbound User-Agent is `INDIQ/<version>`.
- All user-facing copy, dataset methodology text, insights, the quality-score disclaimer, docs, the license holder line and community files now say INDIQ. Added `docs/brand.md` (logo usage, colour roles, typography, tone).
- README rewritten from the code: features with implementation status, architecture, data sources, configuration, API, testing, roadmap and known limitations. Screenshots regenerated from the running app.
- Package names `indiq-backend` and `indiq-frontend`; version 0.2.0 everywhere. The generated `egg-info` is no longer tracked.

### Added
- Geographic API under `/api/v1/geo`: `states`, `districts` (bounding box, state and id filters, pagination, simplified/full/point geometry), `boundaries/{region_id}` (full resolution with provenance), `indicators` (mappable layers and their real temporal coverage; layers without data are reported as unavailable), `choropleth` (date resolves to the latest stored period at or before it, plus period range, state and bounding-box filters, legend classes, statistics and an explicit `value_type`), `observations` (station readings at a snapshot, by bounding box, state or district), and PostGIS-generated vector tiles.
- Map: a border-free OpenStreetMap base map (ADR 0005), state and district labels, vector-tile boundaries, a layer panel (shading by air quality, rainfall or population; independent toggles for stations, state and district boundaries, labels and the base map), clustered stations, hatched no-data regions, a legend with class ranges and value semantics, a timeline over stored periods with a date range, fullscreen, and loading and error states.
- Region drawer: identification, the map value with its meaning, a trend chart over the selected range with the current period marked, and boundary provenance.
- Region dashboard page (`/regions/:id`) and global filters: the focused region and date range are shared by the map, the overview and region dashboards.
### Changed
- Station values are drawn more lightly than measured points when shown as regional means; the station heatmap was removed because it implied measurements where there are none.
- `map_values` no longer falls back to the latest period when an explicit date has no data.
- Timeline ticks for hourly data show the date when the day changes, so gaps between days are never read as consecutive hours.
- The in-app API reference lists the `/geo` endpoints.

### Not renamed (on purpose)
- The PostgreSQL role and database (`civicpulse`), the Docker volume and dev-container names, the API-key prefix `cp_`, cache-key prefixes `cp:` and browser storage keys `cp-*`. These are internal identifiers that users never see, and renaming them would break existing databases, issued keys and saved preferences.
- The GitHub repository slug (`AkshanshChandra/civicpulse`) until the repository itself is renamed.

## [0.1.0] - 2026-12-05
### Added
- PostgreSQL + PostGIS schema with Alembic migrations: regions, boundaries, monitoring stations, datasets, versions, indicators, records, ingestion jobs/logs, insights, users, API keys, saved comparisons/views.
- Ingestion framework: adapter contract, retries and pacing, schema/temporal/geographic validators, de-duplication, `COPY`-based upserts, raw-file archiving with checksums, version history and a quality score.
- Adapters: CPCB CAAQMS live AQI (hourly), IMD 0.25° gridded rainfall (district/state/India monthly, monsoon, annual), Census 2011 A-01 with area-verified boundary matching, geoBoundaries states and districts, data.gov.in catalogue connector (needs key), admin CSV import.
- Postgres-backed job queue, APScheduler schedules and a worker that bootstraps an empty database.
- Rule-based insights engine (monsoon anomalies, rainfall trends, contrasts, AQI hotspots and 24 h changes, census rankings) with evidence and methods.
- Versioned REST API with OpenAPI docs, pagination, filtering, search, comparisons, CSV/JSON export, rate limiting, security headers and API-key authentication for management.
- React frontend: landing page, overview dashboard, MapLibre India explorer with region drawer, dataset catalogue and Dataset Passport, Comparison Studio, insights, developer reference and settings. Dark and light themes.
- Docker Compose stack, GitHub Actions CI, and backend (pytest) and frontend (Vitest, axe-core) test suites.
