# Changelog

All notable changes to this project are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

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
