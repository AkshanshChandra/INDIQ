# Architecture

CivicPulse is a small set of services around one PostgreSQL + PostGIS database.

```mermaid
flowchart LR
  subgraph Sources["Official sources"]
    CPCB["CPCB CAAQMS feed<br/>(XML, hourly)"]
    IMD["IMD Pune 0.25° grids<br/>(NetCDF, yearly)"]
    CEN["Census of India NADA<br/>(XLSX, A-01)"]
    GB["geoBoundaries<br/>(GeoJSON)"]
    OGD["data.gov.in OGD API<br/>(needs key)"]
  end
  subgraph Worker["ingestion worker"]
    SCH["APScheduler<br/>cron per adapter"] --> Q[("ingestion_jobs<br/>queue")]
    Q --> RUN["runner: fetch → validate →<br/>normalise → dedupe → upsert →<br/>version → quality → insights"]
  end
  Sources --> RUN
  RUN --> DB[("PostgreSQL 16<br/>+ PostGIS 3.4")]
  API["FastAPI /api/v1"] --> DB
  API <--> R[("Redis<br/>cache + rate limit")]
  WEB["React SPA (nginx)"] -->|/api proxy| API
```

## Components

| Component | Tech | Responsibility |
|---|---|---|
| `backend/app` | FastAPI, Pydantic v2, SQLAlchemy 2, GeoAlchemy2 | Versioned REST API, OpenAPI docs, auth for management endpoints, caching, rate limiting, structured logs |
| `backend/ingestion` | pandas, numpy/scipy, defusedxml, httpx | Source adapters, validators, normalisers, job runner, scheduler, worker |
| `backend/alembic` | Alembic | Schema migrations (PostGIS + pg_trgm extensions, spatial and trigram indexes) |
| `frontend` | React 19, TypeScript, Vite, Tailwind v4, TanStack Query, MapLibre GL, Recharts, Motion | Landing page and the application (overview, map, catalogue, comparisons, insights, API docs) |
| `db` | PostgreSQL 16 + PostGIS 3.4 | All data, geometry, provenance and the job queue |
| `redis` | Redis 7 | Response cache and fixed-window rate-limit counters (optional; the API falls back to memory) |

## Data model

```mermaid
erDiagram
  dataset_sources ||--o{ datasets : publishes
  datasets ||--o{ indicators : defines
  datasets ||--o{ dataset_versions : "is versioned by"
  ingestion_jobs ||--o{ dataset_versions : creates
  ingestion_jobs ||--o{ ingestion_logs : writes
  indicators ||--o{ dataset_records : measures
  regions ||--o{ dataset_records : "located in"
  monitoring_stations ||--o{ dataset_records : "observed at"
  regions ||--o| geographic_boundaries : "has polygon"
  regions ||--o{ regions : parent
  regions ||--o{ monitoring_stations : contains
  indicators ||--o{ insights : about
  users ||--o{ api_keys : owns
```

* **regions**: `country`, `state`, `district`, `city` (monitoring-network cities without polygons) and `former_state` (2011 entities whose territory is now split). Ids are readable slugs: `in`, `in-mh`, `in-mh-pune`, `in-mh-city-mumbai`.
* **dataset_records**: one row per *(indicator, region or station, period, granularity)*, enforced by a `NULLS NOT DISTINCT` unique constraint, so re-ingestion is idempotent. Values are typed columns; JSONB holds only per-row extras such as the AQI predominant pollutant.
* **dataset_versions**: one row per ingestion that changed a dataset, with the raw-file SHA-256, an archive path, insert/update counts and the full validation report. An unchanged checksum creates no version.
* **geographic_boundaries**: original geometry (`geom`, GiST-indexed) plus a web-simplified copy (`geom_web`).

## Ingestion pipeline

Every adapter subclasses `ingestion.base.BaseAdapter` and declares its source, datasets and indicators as data. The shared `run()`:

1. upserts catalogue metadata (so the Dataset Passport is always in sync with code);
2. checks availability (missing credentials → job `skipped`, source marked `needs_credentials`);
3. `fetch()`: allow-listed URLs only, retries with exponential backoff on 429/5xx/timeouts, per-host pacing, size caps;
4. `transform()`: adapter-specific normalisation into a standard record frame;
5. schema, temporal and geographic validation, counting every rejection by reason;
6. within-batch de-duplication;
7. bulk upsert through `COPY` into a temp table and `INSERT … ON CONFLICT DO UPDATE … WHERE value IS DISTINCT FROM …`;
8. a version row, refreshed coverage stats and quality score, and ingestion logs.

After every successful job the API cache is invalidated and insights are regenerated.

The job queue is a Postgres table claimed with `FOR UPDATE SKIP LOCKED`, so several workers can run without a separate broker. Failed jobs retry up to three times with backoff and keep their error and traceback in `ingestion_logs`.

## Request path

`nginx (SPA + /api proxy) → FastAPI middleware (request id, rate limit, security headers, timing log) → router → service → SQL`.
Expensive, slow-changing responses (GeoJSON boundaries, vector tiles, map values, overview stats) are cached in Redis and invalidated after ingestion. Boundary payloads and tiles are cached for a day, observation payloads for minutes.

The map draws state and district polygons from PostGIS-generated vector tiles (`ST_AsMVT`), so only the visible area is fetched, and full-resolution geometry is used only from z7. Station points are fetched per viewport from z6 and clustered on the client. Label points and a selected region's full-resolution outline are loaded lazily. See [ADR 0005](adr/0005-basemap-without-borders.md) for the base map.

See also [ADRs](adr/) for the main decisions.
