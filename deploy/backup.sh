#!/usr/bin/env bash
# Nightly database backup, keeping 14 days. Cron (as the deploy user):
#   15 2 * * * cd /opt/indiq && ./deploy/backup.sh >> /var/log/indiq-backup.log 2>&1
set -euo pipefail
cd "$(dirname "$0")/.."
DEST=${BACKUP_DIR:-/var/backups/indiq}
mkdir -p "$DEST"
# shellcheck disable=SC1091
set -a; . deploy/.env; set +a
file="$DEST/indiq-$(date +%F).dump"
docker compose -f docker-compose.yml -f deploy/compose.prod.yml --env-file deploy/.env exec -T db \
  pg_dump -U "$POSTGRES_USER" -Fc "$POSTGRES_DB" > "$file"
find "$DEST" -name 'indiq-*.dump' -mtime +14 -delete
echo "$(date -Is) backup written: $file ($(du -h "$file" | cut -f1))"
