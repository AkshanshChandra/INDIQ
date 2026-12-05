# Contributing to CivicPulse

Thanks for helping make India's public data easier to use. Contributions of every size are welcome: a typo fix, a new data source, a better chart.

## Ground rules
1. **No invented data.** Every number must come from a cited source through an adapter or the CSV importer. Demo or sample data must be labelled as such and never shown as real.
2. **Provenance first.** New datasets declare publisher, source URL, licence, attribution, methodology and caveats.
3. **Explain substitutions.** If a value comes from a different geography or period than asked for, say so in the API response.
4. Be kind. See the [Code of Conduct](CODE_OF_CONDUCT.md).

## Development setup
```bash
docker run -d --name civicpulse-dev-db -e POSTGRES_USER=civicpulse -e POSTGRES_PASSWORD=civicpulse -e POSTGRES_DB=civicpulse -p 5433:5432 postgis/postgis:16-3.4
cd backend && python -m venv .venv && . .venv/bin/activate && pip install -e ".[dev]"
alembic upgrade head && python -m app.cli bootstrap     # ingests real data
uvicorn app.main:app --reload
cd ../frontend && npm ci && npm run dev                  # http://localhost:5173
```

## Adding a data source
1. Check access and licensing, and record the date you checked in `docs/data.md`.
2. Create `backend/ingestion/sources/<name>.py` subclassing `BaseAdapter`:
   * `source`, `datasets`, `indicators`: metadata as plain dicts (this feeds the Dataset Passport);
   * `fetch(ctx)`: download with `ingestion.http.fetch_bytes` (retries, pacing, size caps);
   * `transform(ctx, raw, report)`: return `{dataset_id: DataFrame}` with the standard record columns, recording issues in `report`;
   * `availability(settings)`: return `needs_credentials` if a key is missing;
   * optional `schedule` (APScheduler cron kwargs).
3. Register it in `ingestion/registry.py`.
4. Add tests with a small fixture in the source's real format. Never hit the network in tests.
5. Add plausible value bounds in `ingestion/validators/schema.py`.

## Checks before a pull request
```bash
cd backend && ruff check app ingestion tests && pytest
cd frontend && npx tsc -b && npm test && npx vite build
```
CI runs the same checks plus a migration check against PostGIS.

## Commit style
Small, focused commits with an imperative subject ("Add IMD district normals adapter"). Explain *why* in the body when it isn't obvious.
