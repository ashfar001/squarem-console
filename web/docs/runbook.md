# SQUAREM frontend runbook

The console reads and writes real data through the Django backend (`/api/app/`, plan 05). There is no browser demo store, demo login or reset button any more.

**Development.** Start the backend first (`cd backend && .venv/bin/python manage.py runserver 8000`), then `npm install` and `npm run dev -- --port 5174`. Vite proxies `/api` and `/agent` to `http://127.0.0.1:8000`; set `API_PROXY=http://127.0.0.1:<port>` to point at another backend. Sign in with an admin or manager account that exists in that backend (`manage.py seed_demo` creates development accounts; `manage.py bootstrap_admin` creates the first admin in production). Worker accounts cannot sign in. Sessions end 12 hours after sign-in, on logout, or on any 401.

**Build.** `npm run build` writes `dist/`. Production serves it from Caddy (`web/Dockerfile`, `deploy/`), which also proxies `/api`, `/agent`, `/admin` and `/static` to the backend.

**Checks.** `sh tools/verify-slice.sh` runs typecheck, lint, build and the vitest suite. There is no Playwright suite: the end-to-end walkthrough is done by driving headless Chrome over the DevTools protocol against a real backend (see `docs/plans/05-connect-deploy/05-walkthrough-acceptance.md`).

**Rules the UI relies on.** Money is integer paise; time is seconds. Labour cost, overtime and finance totals come from the server (`finance` in the bootstrap, or `GET /api/app/finance?from&to` for another range of at most 366 days); the browser never recomputes them. Exports (XLSX) are built client-side from the loaded rows.
