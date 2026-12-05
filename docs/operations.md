# Operations

## Running in production
* Put the `web` container (nginx) behind TLS. It serves the SPA and proxies `/api`.
* Set strong `POSTGRES_PASSWORD`, set `ENVIRONMENT=production` (JSON logs) and restrict `CORS_ORIGINS`.
* Create admin keys with `docker compose exec api python -m app.cli create-api-key "ops"`. Only a SHA-256 hash is stored. Avoid `ADMIN_TOKEN` except for bootstrapping.
* Scale reads with more `api` replicas. Run one or more `worker`s; the queue is safe with several.

## Backups
```bash
# nightly logical backup (keep raw-file cache separately or re-fetch it)
docker compose exec -T db pg_dump -U civicpulse -Fc civicpulse > civicpulse-$(date +%F).dump
# restore into an empty database
docker compose exec -T db pg_restore -U civicpulse -d civicpulse --clean --if-exists < civicpulse-2026-12-05.dump
```
Raw source files are archived (gzip, content-addressed by SHA-256) in the `datacache` volume under `raw/<dataset>/`. Back it up too if you need to re-process past versions offline.

## Security notes
* Public endpoints are read-only and rate-limited per IP (fixed window in Redis; in-memory fallback).
* SQL is parameterised throughout. Dynamic `ORDER BY` columns come from allow-lists.
* Uploads: admin only, `.csv` plus a content-type allow-list, size cap (`UPLOAD_MAX_BYTES`), binary sniffing, UTF-8 only, ≤200k rows, a server-generated filename, never executed.
* Ingestion fetches only adapter-defined URLs. User-supplied URLs must use `app.core.net.safe_fetch`, which enforces https, a default port, public IPs only (checked per redirect hop) and a size cap.
* XML is parsed with `defusedxml` (no entity expansion or external entities).
* CSV exports neutralise spreadsheet formulas (`=`, `+`, `-`, `@` prefixes).
* Logs redact keys named like secrets. Request logs omit query strings.
* nginx sends CSP, `X-Frame-Options: DENY`, `nosniff` and a strict referrer policy.

## Useful commands
```bash
docker compose exec api python -m app.cli sources          # adapter availability
docker compose exec api python -m app.cli ingest cpcb-caaqms
docker compose exec api python -m app.cli ingest imd-gridded-rainfall --param years=1991-2025
docker compose exec api python -m app.cli insights
docker compose logs -f worker
```
