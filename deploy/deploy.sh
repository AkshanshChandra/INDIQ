#!/usr/bin/env bash
# Build and (re)start INDIQ on the server. Run from the repository root:  ./deploy/deploy.sh
set -euo pipefail
cd "$(dirname "$0")/.."

[ -f deploy/.env ] || { echo "deploy/.env is missing: cp deploy/.env.example deploy/.env and fill it in." >&2; exit 1; }
# shellcheck disable=SC1091
set -a; . deploy/.env; set +a
for v in DOMAIN ACME_EMAIL POSTGRES_PASSWORD ADMIN_TOKEN; do
  [ -n "${!v:-}" ] || { echo "Set $v in deploy/.env" >&2; exit 1; }
done
[ "$POSTGRES_PASSWORD" != "change-me" ] || { echo "Choose a real POSTGRES_PASSWORD" >&2; exit 1; }

compose() { docker compose -f docker-compose.yml -f deploy/compose.prod.yml --env-file deploy/.env "$@"; }

git pull --ff-only || echo "(not pulling: no upstream or local changes)"
compose build
compose up -d
compose ps
echo
echo "Waiting for https://$DOMAIN/api/v1/health ..."
for _ in $(seq 1 30); do
  if curl -fsS "https://$DOMAIN/api/v1/health" >/dev/null 2>&1; then curl -fsS "https://$DOMAIN/api/v1/health"; echo; exit 0; fi
  sleep 5
done
echo "Not reachable over HTTPS yet. Check DNS (A records for $DOMAIN and www.$DOMAIN) and: docker compose logs caddy" >&2
exit 1
