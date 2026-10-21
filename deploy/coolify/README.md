# Deploy SQUAREM on Coolify

Use a **Docker Compose** resource (not a plain "Application"): SQUAREM is four containers (database, Django app, scheduler for Telegram messages, web).

1. Coolify → your project → **+ New → Docker Compose** → **Private Repository (with Deploy Key)**.
   Repository `git@github.com:ashfar001/squarem-console.git`, branch `main`, your deploy key.
2. **Base Directory** `/deploy/coolify` · **Docker Compose Location** `/docker-compose.yml`.
3. **Environment Variables** (Coolify lists them from the compose file):

   | Variable | Value |
   | --- | --- |
   | `DJANGO_SECRET_KEY` | long random text, e.g. `python3 -c "import secrets; print(secrets.token_urlsafe(64))"` |
   | `ALLOWED_HOSTS` | your domain, e.g. `squarem.example.com` |
   | `CSRF_TRUSTED_ORIGINS` | `https://squarem.example.com` |
   | `POSTGRES_PASSWORD` | letters and digits only |
   | `ADMIN_USERNAME` / `ADMIN_PASSWORD` / `ADMIN_NAME` | first admin (password at least 10 characters) |

   **Telegram bot (optional)**, add these only when you want the bot (see `docs/telegram-bot.md`). The stack starts fine without them:

   | Variable | Value |
   | --- | --- |
   | `TELEGRAM_BOT_TOKEN` | token from @BotFather |
   | `TELEGRAM_BOT_USERNAME` | bot name without `@`, e.g. `squarem_bot` |
   | `TELEGRAM_WEBHOOK_SECRET` | random text, `python3 -c "import secrets; print(secrets.token_urlsafe(32))"` |
   | `TELEGRAM_WEBHOOK_PATH_SECRET` | a second random text, same command |
   | `TELEGRAM_RECEIPT_REQUIRED` | `1` to require a receipt photo, default `0` |
   | `PUBLIC_BASE_URL` | `https://squarem.example.com` |

   In Coolify these go in the same **Environment Variables** list of the Compose resource; they apply to both the `app` and the `scheduler` service. After saving, press **Redeploy**, then open the `app` service **Terminal** and run `python manage.py telegram_set_webhook`.

4. **Domains**: on the **web** service enter `https://squarem.example.com` (port 80 inside). Point the domain's DNS A record at the server.
5. **Deploy.** Open `https://<your domain>/api/health` (should show `{"status":"ok","db":true}`) and sign in with the admin you set.
6. The Windows agent only needs `api_base_url` = `https://<your domain>` (see `docs/agent-linking.md`).

The `scheduler` service has no domain and no port; it only sends queued Telegram messages and the daily summaries. If it shows as stopped, check its logs (`run_scheduler`).

Updates: push to `main`, press **Redeploy**. Data lives in the `pgdata` and `media` volumes; back them up from Coolify (Persistent Storage / Backups).
If you created a normal "Application" for this repository earlier, delete it: it cannot run this project.

## Using a database you created in Coolify
If you already made a PostgreSQL 16 database in Coolify (Database resource), use `/docker-compose.external-db.yml` as the **Docker Compose Location** instead:

1. Start the database (it must show **Running**).
2. In the Compose resource, switch **Connect To Predefined Network** ON (Settings / Advanced).
3. Set `DATABASE_URL` to the database's **Postgres URL (internal)** (open the database → copy the value, it looks like `postgres://postgres:PASSWORD@<database-uuid>:5432/postgres`).
4. Do not set `POSTGRES_PASSWORD` (not used in this file); the other variables are the same.
