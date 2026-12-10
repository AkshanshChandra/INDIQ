#!/usr/bin/env bash
# Nightly backup of the database and uploaded article images, keeping 14 days. Cron (as the deploy user):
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
# Article images live in the "media" volume, not in the database.
media="$DEST/indiq-media-$(date +%F).tar.gz"
docker compose -f docker-compose.yml -f deploy/compose.prod.yml --env-file deploy/.env exec -T api \
  tar -C /app/data -czf - media > "$media"
find "$DEST" \( -name 'indiq-*.dump' -o -name 'indiq-media-*.tar.gz' \) -mtime +14 -delete
echo "$(date -Is) backup written: $file ($(du -h "$file" | cut -f1)), $media ($(du -h "$media" | cut -f1))"
