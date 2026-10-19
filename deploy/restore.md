# Restore from a backup

Backups are written by `deploy/backup.sh` to `deploy/backups/` as a pair with the same stamp:
`YYYYmmdd-HHMM.dump` (PostgreSQL custom format) and `YYYYmmdd-HHMM.media.tar.gz` (uploaded files and receipts).

Run from the repository root on the server. Replace `STAMP` with the backup you want.

```sh
C="docker compose -f deploy/docker-compose.yml --env-file deploy/.env"
STAMP=20261019-0200

$C stop app web                                   # stop writers; db stays up

# 1. Database (replaces everything in it)
$C exec -T db sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --no-owner' < deploy/backups/$STAMP.dump

# 2. Media (uploaded files). The tarball holds a top-level "media/" folder.
$C run --rm --no-deps -T --user root app sh -c 'rm -rf /app/media/* && tar -C /app -xf - && chown -R app:app /app/media' < <(gunzip -c deploy/backups/$STAMP.media.tar.gz)

$C up -d                                          # start everything again; migrate runs on start
curl -s https://YOUR-DOMAIN/api/health
```

If your shell does not support `<( )`, run `gunzip -k deploy/backups/$STAMP.media.tar.gz` first and redirect the resulting `.tar` file into the command instead.

Test a restore on a spare machine before you need it.
