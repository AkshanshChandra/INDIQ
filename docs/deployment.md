# Deploying INDIQ to indiq.co.in

INDIQ runs as one Docker Compose stack on a single Linux server. [Caddy](https://caddyserver.com) is the only public entry point: it obtains and renews HTTPS certificates from Let's Encrypt automatically and forwards traffic to the web container. PostgreSQL/PostGIS, Redis, the API and the worker are reachable only on the internal Docker network.

```
Internet ──443/80──▶ caddy ──▶ web (nginx: SPA + /api proxy) ──▶ api (FastAPI) ──▶ db (PostGIS), redis
                                                                worker (scheduled ingestion) ──▶ db
```

## 1. A server

| | Minimum | Recommended |
|---|---|---|
| OS | Ubuntu 22.04/24.04 LTS, **x86-64 (amd64)** | same |
| CPU / RAM | 2 vCPU / 4 GB | 4 vCPU / 8 GB |
| Disk | 40 GB SSD | 80 GB SSD (database, raw-file archive, backups) |

The PostGIS image is published for amd64, so choose an amd64 server, not ARM. A region in India (Mumbai or Bengaluru) gives the lowest latency for Indian users. Any provider works, because the stack is plain Docker.

Open ports 22, 80 and 443 only:
```bash
sudo ufw allow OpenSSH && sudo ufw allow 80/tcp && sudo ufw allow 443 && sudo ufw enable
```

Install Docker Engine with the Compose plugin ([official instructions](https://docs.docker.com/engine/install/ubuntu/)). Compose 2.24 or later is required for `!reset` in the production overlay.

## 2. DNS

In the control panel of the registrar where indiq.co.in was bought, create:

| Type | Name | Value | TTL |
|---|---|---|---|
| A | `@` (indiq.co.in) | the server's public IPv4 address | 300 |
| A | `www` | the same address | 300 |
| AAAA (optional) | `@` and `www` | the server's IPv6 address, only if it has one | 300 |

Remove any parking or forwarding records the registrar added. Check with `dig +short indiq.co.in` before continuing: Caddy can only obtain a certificate once the name resolves to the server.

## 3. Install

```bash
sudo mkdir -p /opt/indiq && sudo chown "$USER" /opt/indiq
git clone https://github.com/AkshanshChandra/civicpulse.git /opt/indiq
cd /opt/indiq
cp deploy/.env.example deploy/.env
nano deploy/.env        # ACME_EMAIL, POSTGRES_PASSWORD (openssl rand -base64 32 | tr -d '/+='), ADMIN_TOKEN (openssl rand -hex 32)
```

## 4. Data: restore the seed (recommended) or bootstrap

**Option A: restore a database dump (minutes).** Make it on the machine that already has the data:
```bash
docker exec civicpulse-dev-db pg_dump -U civicpulse -Fc civicpulse > deploy/indiq-seed.dump   # on your computer
scp deploy/indiq-seed.dump user@SERVER:/opt/indiq/deploy/
```
Then, on the server:
```bash
c="docker compose -f docker-compose.yml -f deploy/compose.prod.yml --env-file deploy/.env"
$c up -d db
$c exec -T db sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --no-owner' < deploy/indiq-seed.dump
```
The dump includes the NITI Aayog MPI data, which the server may not be able to download itself (see below). The worker sees a populated database and does not bootstrap.

**Option B: bootstrap from the sources (about an hour).** Skip the restore. On first start the worker ingests every source, about 300 MB of IMD rainfall files included. niti.gov.in refuses automated downloads (HTTP 403), so the `niti-mpi-2023` job fails. Save [the report](https://www.niti.gov.in/sites/default/files/2023-08/India-National-Multidimentional-Poverty-Index-2023.pdf) in a browser, copy it to the server, and run:
```bash
$c cp report.pdf worker:/app/data/cache/mpi-2023.pdf
$c exec worker python -m app.cli ingest niti-mpi-2023 --param file=/app/data/cache/mpi-2023.pdf
```

## 5. Start

```bash
./deploy/deploy.sh
```
The script checks `deploy/.env`, builds the images, starts the stack and waits until `https://indiq.co.in/api/v1/health` answers. The first certificate takes a few seconds once DNS points at the server.

Check:
- https://indiq.co.in (and https://www.indiq.co.in, which redirects)
- https://indiq.co.in/api/docs
- `$c ps` (all services `healthy` or `running`) and `$c logs -f worker`

## 6. Operate

| Task | Command (from /opt/indiq) |
|---|---|
| Deploy a new version | `git pull && ./deploy/deploy.sh` (migrations run automatically) |
| Logs | `$c logs -f api` / `worker` / `caddy` |
| Run an ingestion now | `$c exec worker python -m app.cli ingest mospi-nas` |
| Create an admin API key | `$c exec api python -m app.cli create-api-key "ops"` |
| Nightly backups | `crontab -e` → `15 2 * * * cd /opt/indiq && ./deploy/backup.sh >> /var/log/indiq-backup.log 2>&1` (keeps 14 days in `/var/backups/indiq`; copy them off the server too) |
| Restore a backup | see step 4, option A |

Scheduled ingestion runs in the worker: CPCB hourly, IMD monthly, and MoSPI checks monthly.

## Notes

- **Secrets** live only in `deploy/.env` (git-ignored). Use a strong `POSTGRES_PASSWORD`; the database is not exposed outside Docker.
- **Base map tiles** come from OpenFreeMap's public service. If it is unavailable the map still works without the base layer.
- **Social previews** use absolute URLs to `https://indiq.co.in` (`frontend/index.html`). Change them if the domain changes.
- The API sets `Cache-Control: public, max-age=60` on reads, so new data can take a minute to appear in browsers.
