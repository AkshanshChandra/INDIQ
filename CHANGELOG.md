# Changelog

All notable changes to this project are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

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
