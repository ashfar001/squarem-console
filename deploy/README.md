# Deploying SQUAREM on a VPS (Docker)

Three containers: `db` (PostgreSQL 16), `app` (Django + gunicorn) and `web` (Caddy: serves the console, proxies `/api`, `/agent`, `/admin`, gets the HTTPS certificate). The agent and the console use the same address.

All commands run from the repository root.

## 1. Server prerequisites

- A Linux VPS (1 vCPU / 2 GB RAM is enough to start) with Docker Engine and the Docker Compose plugin (`docker compose version`).
- A domain name, for example `squarem.example.com`.
- Open ports **80** and **443** (TCP) in the firewall and in the provider's network rules. Do not publish 5432 or 8000: the compose file does not, keep it that way. Example with ufw: `ufw allow OpenSSH && ufw allow 80,443/tcp && ufw enable`.

## 2. DNS

Create an `A` record (and `AAAA` if the server has IPv6) for the domain pointing to the server's public IP. Wait until `dig +short squarem.example.com` returns it. Caddy cannot get a certificate before that.

## 3. First start

```sh
git clone <repository> squaremagent && cd squaremagent
cp deploy/.env.example deploy/.env
nano deploy/.env        # DOMAIN, DJANGO_SECRET_KEY, ALLOWED_HOSTS, CSRF_TRUSTED_ORIGINS, POSTGRES_PASSWORD, ADMIN_*
docker compose -f deploy/docker-compose.yml --env-file deploy/.env up -d --build
```

Generate the secret key with `python3 -c "import secrets; print(secrets.token_urlsafe(64))"`. The app refuses to start without it.

A second container, `scheduler`, runs `python manage.py run_scheduler` (Telegram messages and daily summaries). It needs no ports. The Telegram variables in `deploy/.env` are optional; see `docs/telegram-bot.md`.

The `app` container runs `migrate`, then `bootstrap_admin`, then gunicorn. Production starts empty: no demo data.

## 4. First admin

The admin is created from `ADMIN_USERNAME`, `ADMIN_PASSWORD` (at least 10 characters) and `ADMIN_NAME` in `deploy/.env` on every start (it is created or updated, never duplicated). Open `https://<your domain>` and sign in. To create or reset one by hand:

```sh
docker compose -f deploy/docker-compose.yml --env-file deploy/.env exec app python manage.py bootstrap_admin --username admin --name "Admin"   # add --password '...' or set ADMIN_PASSWORD
```

Then link the office PCs: see [`docs/agent-linking.md`](../docs/agent-linking.md).

## 5. Health check

`curl -s https://<your domain>/api/health` returns `{"status":"ok","db":true}`. It needs no sign-in. `docker compose ... ps` shows the `app` health state as well.

## 6. Update

```sh
git pull
docker compose -f deploy/docker-compose.yml --env-file deploy/.env up -d --build
```

Migrations run automatically on start. Take a backup first (below).

## 7. Logs

```sh
docker compose -f deploy/docker-compose.yml --env-file deploy/.env logs -f app    # or web, db
```

## 8. Backup and restore

```sh
sh deploy/backup.sh
```

writes `deploy/backups/YYYYmmdd-HHMM.dump` (database) and `.media.tar.gz` (uploaded files) and keeps the newest 14 of each. Run it nightly with cron, for example `0 2 * * * cd /srv/squaremagent && sh deploy/backup.sh >> deploy/backups/backup.log 2>&1`, and copy `deploy/backups/` off the server. Restore steps are in [`restore.md`](restore.md).

## Notes

- `deploy/.env` holds secrets: keep it out of git (`deploy/.gitignore` already does) and readable only by you (`chmod 600`).
- Volumes: `pgdata` (database), `media` (uploads), `caddy_data` (certificates). Do not run `down -v` unless you mean to delete them.
- Uploaded files are served only through the authenticated download endpoints; `/media/` is not exposed.
- Local trial: set `DOMAIN=localhost`, `ALLOWED_HOSTS=localhost`, `CSRF_TRUSTED_ORIGINS=https://localhost`; Caddy uses its own local certificate.
