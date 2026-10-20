# Deploy SQUAREM on Coolify

Use a **Docker Compose** resource (not a plain "Application"): SQUAREM is three containers (database, Django app, web).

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

4. **Domains**: on the **web** service enter `https://squarem.example.com` (port 80 inside). Point the domain's DNS A record at the server.
5. **Deploy.** Open `https://<your domain>/api/health` (should show `{"status":"ok","db":true}`) and sign in with the admin you set.
6. The Windows agent only needs `api_base_url` = `https://<your domain>` (see `docs/agent-linking.md`).

Updates: push to `main`, press **Redeploy**. Data lives in the `pgdata` and `media` volumes; back them up from Coolify (Persistent Storage / Backups).
If you created a normal "Application" for this repository earlier, delete it: it cannot run this project.
