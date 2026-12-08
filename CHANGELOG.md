# Changelog

All notable changes to this project are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]
### Added
- Geographic API under `/api/v1/geo`: `states`, `districts` (bounding box, state and id filters, pagination, simplified/full/point geometry), `boundaries/{region_id}` (full resolution with provenance), `indicators` (mappable layers and their real temporal coverage; layers without data are reported as unavailable), `choropleth` (date resolves to the latest stored period at or before it, plus period range, state and bounding-box filters, legend classes, statistics and an explicit `value_type`), `observations` (station readings at a snapshot, by bounding box, state or district), and PostGIS-generated vector tiles.
- Map: a border-free OpenStreetMap base map (ADR 0005), state and district labels, vector-tile boundaries, a layer panel (shading by air quality, rainfall or population; independent toggles for stations, state and district boundaries, labels and the base map), clustered stations, hatched no-data regions, a legend with class ranges and value semantics, a timeline over stored periods with a date range, fullscreen, and loading and error states.
- Region drawer: identification, the map value with its meaning, a trend chart over the selected range with the current period marked, and boundary provenance.
- Region dashboard page (`/regions/:id`) and global filters: the focused region and date range are shared by the map, the overview and region dashboards.
### Changed
- Station values are drawn more lightly than measured points when shown as regional means; the station heatmap was removed because it implied measurements where there are none.
- `map_values` no longer falls back to the latest period when an explicit date has no data.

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
