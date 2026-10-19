#!/bin/sh
# Database dump plus media tarball into deploy/backups/YYYYmmdd-HHMM.*; keeps the newest 14 of each.
# Run from anywhere:  sh deploy/backup.sh      (cron example in deploy/README.md)
set -eu

DIR=$(cd "$(dirname "$0")" && pwd)
COMPOSE="docker compose -f $DIR/docker-compose.yml --env-file $DIR/.env"
OUT="$DIR/backups"
STAMP=$(date +%Y%m%d-%H%M)
mkdir -p "$OUT"

# shellcheck disable=SC2086
$COMPOSE exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --format=custom' > "$OUT/$STAMP.dump"
# shellcheck disable=SC2086
$COMPOSE exec -T app tar -C /app -cf - media | gzip > "$OUT/$STAMP.media.tar.gz"

# Keep the newest 14 of each kind.
for pattern in '*.dump' '*.media.tar.gz'; do
  ls -1t "$OUT"/$pattern 2>/dev/null | tail -n +15 | while read -r old; do rm -f -- "$old"; done
done

echo "Backup written: $OUT/$STAMP.dump and $OUT/$STAMP.media.tar.gz"
