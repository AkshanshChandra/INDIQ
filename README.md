<div align="center">

# CivicPulse

**Understand India. Through Data.**

An open-source platform that makes India's public data searchable, explorable and comparable, with full provenance for every number.

[Features](#features) · [Quick start](#quick-start) · [Data sources](#data-sources) · [API](#api) · [Architecture](#architecture) · [Contributing](#contributing)

![CivicPulse landing page](docs/screenshots/landing.png)

</div>

---

## Why CivicPulse

India publishes a great deal of open data, but it is spread across portals, formats and boundary versions. CivicPulse ingests it from the official publishers, validates and normalises it, joins it to a common geography, and serves it through a fast interface and a versioned API. It also tells you exactly where each value came from and how it was computed.

* **Real data only.** Live CPCB air quality from ~570 stations, IMD gauge-based gridded rainfall aggregated to all 735 districts, Census 2011 demographics, and state/district boundaries. Nothing is typed in by hand.
* **Provenance by default.** Every dataset has a *Dataset Passport*: source, licence, coverage, schema, validation results, version history and a transparent quality score.
* **Honest comparisons.** If a city has no polygon, its rainfall comes from the containing district, and the API says so. Incompatible units never share an axis. Missing or redrawn boundaries are flagged rather than hidden.

## Features

| | |
|---|---|
| **Explore India**: an interactive MapLibre map over a border-free OpenStreetMap base map, with vector-tile state and district boundaries and labels, air-quality, rainfall and population layers, clustered live CPCB stations, a timeline over stored periods, region search and a synchronised region drawer and dashboard. | ![Explore: air quality](docs/screenshots/explore-aqi.jpg) |
| **Region drawer**: every indicator for a place, with sparklines, full history charts, data-availability explanations and source links. | ![Explore: monsoon rainfall by district](docs/screenshots/explore-rain.jpg) |
| **Comparison Studio**: up to six states, districts or cities across up to eight indicators, with compatibility checks, geographic-substitution notes, a CSV report, print/PDF and shareable links. | ![Compare Mumbai and Pune](docs/screenshots/compare.jpg) |
| **Dataset Passport**: provenance, coverage, validation checks, schema, versions and a documented quality score. | ![Dataset passport](docs/screenshots/passport.png) |
| **Overview dashboard**: live application statistics, featured insights, coverage map, ingestion activity and recently viewed regions. | ![Dashboard](docs/screenshots/dashboard.png) |
| **Insights engine**: rule-based monsoon anomalies, rainfall trends (Theil–Sen + Mann–Kendall), AQI hotspots and census rankings, each with evidence and method. | ![Insights](docs/screenshots/insights.png) |
| **Dataset catalogue** with faceted search by category, state, district, years, format, source, frequency and integration status. | ![Datasets](docs/screenshots/datasets.png) |
| **Light & dark themes and responsive layouts** for desktop, tablet and phone. | ![Light theme](docs/screenshots/explore-light.jpg) ![Mobile](docs/screenshots/mobile.png) |

Also included: a ⌘K command palette with grouped, keyboard-navigable search; CSV/JSON export on every dataset and chart; an OpenAPI explorer; skeleton, empty and error states throughout; and `prefers-reduced-motion` support.

## Quick start

### Docker (everything)

```bash
git clone https://github.com/civicpulse/civicpulse.git && cd civicpulse
cp .env.example .env              # set POSTGRES_PASSWORD; other values are optional
docker compose up --build -d
open http://localhost:8080        # API docs: http://localhost:8080/api/docs
```

On first start the worker bootstraps an empty database from the real sources, in order: boundaries → Census 2011 → IMD rainfall → CPCB air quality. Follow it with `docker compose logs -f worker`. The IMD step downloads about 25 MB per year (`RAINFALL_YEARS`, default `2015-2025`). After that, air quality refreshes every hour.

> **Apple Silicon:** `postgis/postgis` publishes amd64 images, so Docker runs the database under emulation. It works, just more slowly. Set `POSTGIS_IMAGE` to use another PostGIS 3.4 image.

### Local development

Requirements: Python 3.12+, Node 20+, Docker (for PostGIS).

```bash
# 1. Database
docker run -d --name civicpulse-dev-db -e POSTGRES_USER=civicpulse -e POSTGRES_PASSWORD=civicpulse \
  -e POSTGRES_DB=civicpulse -p 5433:5432 postgis/postgis:16-3.4
docker run -d --name civicpulse-dev-redis -p 6380:6379 redis:7-alpine      # optional

# 2. Backend
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
alembic upgrade head
python -m app.cli bootstrap            # ingest every public source (~2 min with a warm cache)
uvicorn app.main:app --reload          # http://localhost:8000/api/docs
python -m ingestion.jobs.ingestion_worker   # optional: scheduler + queue worker

# 3. Frontend
cd ../frontend
npm ci
npm run dev                            # http://localhost:5173 (proxies /api to :8000)
```

### Environment variables

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | `postgresql+psycopg://civicpulse:civicpulse@localhost:5433/civicpulse` | PostgreSQL + PostGIS connection |
| `REDIS_URL` | `redis://localhost:6380/0` | Cache and rate limits. Leave empty to use in-memory |
| `CORS_ORIGINS` | `http://localhost:5173` | Comma-separated allowed origins |
| `RATE_LIMIT_PER_MINUTE` | `240` | Per-IP limit on public endpoints (`0` disables) |
| `ADMIN_TOKEN` | — | Bootstrap admin key for `POST /ingestion/*` (prefer `python -m app.cli create-api-key`) |
| `DATA_GOV_IN_API_KEY` | — | Enables the data.gov.in connector |
| `RAINFALL_YEARS` | `2015-2025` | IMD years to download (from 1901) |
| `UPLOAD_MAX_BYTES` | `10485760` | CSV upload size limit |
| `BOOTSTRAP_ON_START` | `false` (`true` in compose) | Worker ingests all sources into an empty database |
| `VITE_API_BASE` | `/api/v1` | Frontend build-time API base |
| `VITE_BASEMAP_TILEJSON` | `https://tiles.openfreemap.org/planet` | Base map tileset (OpenMapTiles schema). `none` disables it |
| `VITE_MAP_GLYPHS` | OpenFreeMap fonts | Label fonts for the map. `none` disables labels |

## Data sources

| Dataset | Publisher | Access | Licence | Refresh |
|---|---|---|---|---|
| Real-time AQI & pollutant sub-indices | Central Pollution Control Board | Public CAAQMS XML feed | Government Open Data License – India | Hourly |
| 0.25° gridded daily rainfall → district/state monthly, monsoon and annual totals | India Meteorological Department, Pune | Public NetCDF download | Open download, attribution (Pai et al. 2014) | Monthly check |
| Population, households, area, sex ratio, urbanisation (A-01) | Census of India 2011 (ORGI) | Public XLSX (NADA) | GoI open data, attribution | Static |
| State & district boundaries | DataMeet; Pathways/LGD via geoBoundaries | Public API | CC BY 2.5 IN; ODbL 1.0 | Static |
| data.gov.in OGD catalogue | NIC / MeitY | API, **needs free key** | GODL-India | Weekly (when enabled) |

Methods, validation results (for example, our 2024 all-India monsoon total of 942 mm against IMD's published 934.8 mm), boundary-change handling and the sources we evaluated but did not integrate are in **[docs/data.md](docs/data.md)**. The quality score is defined in **[docs/data-quality.md](docs/data-quality.md)**.

## API

Interactive docs: `/api/docs` (Swagger) and `/api/redoc`. Reading public data needs no key.

```bash
# Compare Mumbai and Pune (cities resolve to their district for rainfall and population, with a note)
curl "http://localhost:8000/api/v1/compare?regions=in-mh-city-mumbai,in-mh-city-pune&indicators=aqi,rainfall_annual,population_total"

# Monsoon rainfall history for Kerala
curl "http://localhost:8000/api/v1/regions/in-kl/series?indicator=rainfall_jjas"

# District choropleth values for a season
curl "http://localhost:8000/api/v1/explore/map?indicator=rainfall_jjas&level=district&period=2025-06-01T00:00:00Z"

# Dataset passport and CSV export
curl "http://localhost:8000/api/v1/datasets/imd-rainfall-gridded"
curl -OJ "http://localhost:8000/api/v1/export/csv?dataset=census-2011-population&indicator=sex_ratio"

# Map data: states in a bounding box, a full-resolution boundary, a district choropleth on a date, stations at a snapshot
curl "http://localhost:8000/api/v1/geo/states?bbox=72,15,80,22&geometry=none"
curl "http://localhost:8000/api/v1/geo/boundaries/in-mh-pune"
curl "http://localhost:8000/api/v1/geo/choropleth?indicator=rainfall_jjas&level=district&date=2020-09-30T00:00:00Z"
curl "http://localhost:8000/api/v1/geo/observations?indicator=aqi&bbox=76.8,28.4,77.4,28.9"
# Also: /geo/districts, /geo/indicators (mappable layers and their coverage), /geo/tiles/{state|district}/{z}/{x}/{y}.pbf

# Management (admin key)
python -m app.cli create-api-key "my laptop"
curl -X POST -H "X-API-Key: cp_…" -H "Content-Type: application/json" \
  -d '{"adapter":"cpcb-caaqms"}' http://localhost:8000/api/v1/ingestion/jobs
```

Region ids are readable slugs: `in` (India), `in-mh` (Maharashtra, ISO 3166-2), `in-mh-pune` (district), `in-mh-city-mumbai` (CPCB monitoring city).

## Architecture

```mermaid
flowchart LR
  S["CPCB · IMD · Census · geoBoundaries · data.gov.in"] --> W["Worker<br/>scheduler + Postgres job queue<br/>fetch → validate → normalise → upsert → version"]
  W --> DB[("PostgreSQL 16 + PostGIS")]
  API["FastAPI /api/v1"] --> DB
  API <--> R[("Redis")]
  WEB["React + MapLibre (nginx)"] --> API
```

| Layer | Stack |
|---|---|
| Frontend | React 19, TypeScript, Vite, Tailwind CSS v4, TanStack Query, MapLibre GL, Recharts, Motion, Lucide |
| Backend | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2, GeoAlchemy2, Alembic, structlog |
| Data | pandas, NumPy/SciPy (sparse grid aggregation, trend statistics), defusedxml, httpx |
| Storage | PostgreSQL 16 + PostGIS 3.4 (GiST + trigram indexes), Redis 7 |
| Ops | Docker Compose, nginx (CSP, SPA, API proxy), GitHub Actions |

```
backend/
  app/          api/v1 routers · core (config, db, cache, security, SSRF guard) · models · schemas · services (series, compare, insights, quality, search)
  ingestion/    base.py · registry.py · http.py · sources/ · validators/ · normalizers/ · jobs/ (runner, scheduler, worker)
  alembic/      migrations
  tests/        unit, SSRF, end-to-end pipeline and API tests (real PostGIS)
frontend/src/   pages · components/{layout,navigation,maps,charts,datasets,filters,tables,overlays,ui} · api · hooks · contexts · utils · animations
docs/           architecture · data · data-quality · design-system · operations · adr/
```

More detail: [docs/architecture.md](docs/architecture.md), [docs/design-system.md](docs/design-system.md), [docs/operations.md](docs/operations.md) and the [ADRs](docs/adr/).

## Testing

```bash
cd backend && ruff check app ingestion tests && pytest     # 78 tests against PostGIS (TEST_DATABASE_URL)
cd frontend && npx tsc -b && npm test && npx vite build    # 24 tests incl. axe-core accessibility checks
```

CI runs lint, a migration round-trip and drift check, both test suites, the production build and a Docker Compose smoke test on every pull request.

## Roadmap

- [ ] Historic daily city AQI from CPCB bulletins (back-fill beyond live polling)
- [ ] IMD 1991–2020 normals for true long-period-average departures
- [ ] District-level Census 2011 Primary Census Abstract (literacy, workers, SC/ST)
- [ ] Vector tiles (`ST_AsMVT`) for faster district maps
- [ ] Saved views and user accounts with personal API keys
- [ ] Optional AI summaries, strictly grounded in insight evidence and linked to sources
- [ ] Hindi and regional-language interface

## Contributing

Contributions are welcome, especially new source adapters. Read [CONTRIBUTING.md](CONTRIBUTING.md) (adding a source is usually one file plus tests), the [Code of Conduct](CODE_OF_CONDUCT.md) and the [Security policy](SECURITY.md).

## Licence & attribution

Code: [MIT](LICENSE). Data stays under its publishers' licences. Credit the source shown in each dataset's `attribution` field (CPCB, IMD, Census of India / ORGI, DataMeet, Pathways Data / LGD, geoBoundaries). Map boundaries are for visualisation and aggregation only and are not authoritative. CivicPulse is not affiliated with any government body.
