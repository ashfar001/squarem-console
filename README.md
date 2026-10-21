# ConsultAgent: Workstation Agent

Windows desktop agent for office PCs. It locks the PC until a worker signs in and picks an assigned project. It then tracks active time and apps per project and task, syncs project files, and collects the end-of-day report. Everything works offline, queued in SQLite.

| Folder       | What                                              |
|--------------|---------------------------------------------------|
| `agent/`     | Flutter Windows app (`ConsultAgent.exe`)          |
| `watchdog/`  | Dart console watchdog (phase 5)                   |
| `installer/` | Inno Setup script (phase 6)                       |

## Development

```sh
cd agent
flutter pub get
dart run build_runner build          # drift code generation
flutter analyze && flutter test      # runs on any OS
flutter run -d windows --dart-define=MOCK_API=true   # Windows only
```

Mock mode login: **EMP001 / 1234**. The mock simulates latency and roughly 15% network failures. You can tune these in `config.json` with `mock_latency_ms` and `mock_failure_rate`.

## How it works (plan 01)

The PC is never locked. The agent runs hidden and shows a window only when needed:

1. A CAD app starts (`acad.exe`, `Revit.exe`, `SketchUp.exe`) with no session running → a **project prompt** asks for sign-in, project and task. Choosing Start begins the timer, syncs the project folder and opens it. Excel and K-SMART in a browser are tracked but never trigger the prompt. *Not now* hides it; it returns after 5 minutes while CAD is still open.
2. A small always-on-top **timer bar** shows project, task, today's active time and hours left. Buttons: lunch break, upload, end work. When the cursor stays away for 3 seconds it slides up to a thin coloured strip at the top edge (green active, amber idle, grey offline); touch the strip with the cursor to bring it back.
3. **Lunch break:** 60 minutes a day, in up to 2 pieces, any time, always after a "Start your lunch break?" confirmation. The timer pauses and break time is never counted as work.
4. At **17:00** the session stops and asks whether to continue as **overtime**. Overtime is recorded separately and is never added to project time, locally or on the server (see the contract note).
5. **Upload** lists every file in the project folder grouped by subfolder; changed files are ticked and the file picker opens in that folder.
6. **End work** collects the day's report (what you did, task statuses, notes) and uploads every changed file as a new version (the daily backup). A summary follows.
7. If the agent was killed or the PC shut down mid-session, the session is closed at its last heartbeat and the report must be filed before the next session.

All time is written to SQLite first and synced when the network allows.

## Administrator exit

For urgent situations a super-admin can close the agent: press **Ctrl+Shift+F12** anywhere in Windows (the agent can be hidden), enter the admin password, and the agent saves any running session, tells the server (`admin_exit` event; wrong tries send `admin_exit_failed`) and quits. After 3 wrong tries it locks for 30 seconds. Closing the window or Alt+F4 does nothing.

The password is never stored. Generate the two config values on any machine with Dart:

```bash
cd agent && dart run tool/hash_admin_password.dart
```

Paste the printed `admin_exit_salt` and `admin_exit_hash` lines into `%ProgramData%\ConsultAgent\config.json`. With no hash set, real builds cannot be exited from the UI.

## Demo build

The automatic CI build on `main` uses the live API (`MOCK_API=false`). A manually dispatched demo build can select `mock_api=true`; then sign in with **EMP001 / 1234**. In demo builds the prompt also appears when **Notepad** or **Paint** starts, and once at launch, so it can be tried on a PC without CAD. Exit with **Ctrl+Shift+F12** and the demo admin password **admin1234** (accepted only in mock builds with no hash configured).

## Contract note

The API contract is unchanged. Breaks, overtime start, the work-day end and admin exits are sent as extra `type` values on `POST /agent/events`.

**Overtime on the wire.** The contract has no overtime field, so overtime heartbeats are sent with `active_secs: 0` and `idle_secs: 0`, and their seconds go in `apps` under keys prefixed `overtime:` (e.g. `overtime:AutoCAD: 300`). Project hours and daily active time on the server therefore never include overtime; the manager sees it in the app breakdown. A real `kind` field on `sessions/start` would be cleaner and is a one-line change in `SyncWorker` once the backend supports it.

**Browsers.** Chrome, Edge, Firefox, Brave, Opera and Internet Explorer are tracked by name in `apps` (a K-SMART window title still counts as K-SMART), so the manager can see when someone is on Chrome. Page titles and URLs are not recorded.

## Configuration

The config file is `%ProgramData%\ConsultAgent\config.json`. A sample is written on first run if the folder is writable. Keys:

`api_base_url`, `mock_api`, `company_name`, `idle_threshold_secs` (300), `poll_interval_secs` (5), `heartbeat_interval_secs` (60), `projects_root` (`D:\Projects`), `fallback_projects_root`, `data_dir`, `log_dir`, `mock_failure_rate`, `mock_latency_ms`, `break_allowance_secs` (3600), `break_max_pieces` (2), `workday_end` (`17:00`), `launch_poll_secs` (3), `prompt_retry_mins` (5), `max_upload_file_bytes` (200 MB).

The environment variable `MOCK_API=true` or `--dart-define=MOCK_API=true` forces mock mode.

Data is stored in `%ProgramData%\ConsultAgent\data\agent.sqlite` and logs in `%ProgramData%\ConsultAgent\logs`. Both fall back to `%LOCALAPPDATA%\ConsultAgent` when ProgramData isn't writable.

Deployment steps (standard user accounts, Group Policy, scheduled tasks) are added in phase 6.

## Backend and web (Django + React)

| Folder     | What                                                         |
|------------|--------------------------------------------------------------|
| `backend/` | Django + DRF: agent API (`/agent/*`) and manager API (`/api/*`) |
| `web/`     | React + Vite SQUAREM console on real data (`/api/app/`) |
| `deploy/`  | Docker Compose stack, Caddyfile, backup script (see [`deploy/README.md`](deploy/README.md)) |
| `tools/`   | `agent_sim.py`: replays the agent API against any server; `fake_telegram.py` + `telegram_sim.py`: local fake Telegram and bot conversations |

```sh
cd backend && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python manage.py migrate && .venv/bin/python manage.py seed_demo
.venv/bin/python manage.py seed_history       # dev only: 8 weeks of realistic work history so the charts have real shape (safe to re-run)
.venv/bin/python manage.py runserver          # http://127.0.0.1:8000
.venv/bin/python manage.py test

cd web && npm install && npm run dev          # http://127.0.0.1:5173; proxies /api and /agent to :8000 (API_PROXY=... to change)
cd web && sh tools/verify-slice.sh            # typecheck, lint, build, vitest
```

The console has no demo data, demo login or reset button: sign in with an admin or manager account of the backend you point it at. Workers cannot sign in to the web (401); they use the agent.

With no environment variables set the backend runs in development mode (`DEBUG` on, SQLite, `Asia/Kolkata`). To run it on a server with Docker and HTTPS, follow [`deploy/README.md`](deploy/README.md). To connect an office PC, follow [`docs/agent-linking.md`](docs/agent-linking.md); `python3 tools/agent_sim.py --help` tests the link without a PC.

### Accounts (after `seed_demo`)

| Who | Login | Sees |
| --- | --- | --- |
| Admin | web **admin / admin1234** | everything; manages workers, devices, projects and project managers |
| Manager | web **manager1 / manager1234** | only the projects they manage (`P-001`, `P-003`), their workers, sessions, alerts, reports, files and finance (no cost rates, devices or people administration) |
| Workers | agent **EMP001 / 1234** (on `P-001`), **EMP002 / 1234** (on `P-002`), device `demo-device` (pre-approved) | agent only; staff tokens for workers get 403 on `/api/*` |

New agent PCs register as *pending* and must be approved on the Devices page (admin).

### URLs

| URL | What |
| --- | --- |
| `/agent/*` | agent API (`Authorization: Bearer <token>` from `POST /agent/login`) |
| `/api/auth/login`, `/api/auth/logout`, `/api/auth/me` | staff login (`Authorization: Token <key>`, 12 h, no sliding; login throttled to 10/min per IP) |
| `/api/live` | live board: open sessions, `active` / `idle` / `offline` (no heartbeat for 3 min), break state |
| `/api/hours?from=&to=&group=day\|worker\|project`, `/api/hours.csv` | hours report (range up to 92 days); overtime and breaks shown apart from project time |
| `/api/alerts` | admin exits, unclean sessions, agent restarts, overruns |
| `/api/files/?project=`, `/api/files/versions/<id>/download` | file browser and authenticated download |
| `/admin/` | Django admin |

File uploads are stored under `backend/media/` via a PUT endpoint that stands in for presigned S3 URLs (cap 200 MB, 413 above). `/media/` is served only when `DEBUG` is on; otherwise files are reachable only through the authenticated download endpoints.

### Settings

Read from environment variables in `backend/config/settings.py`. With `DJANGO_ENV` unset the dev defaults apply; the Docker stack sets `DJANGO_ENV=production`.

| Variable | Default | Notes |
| --- | --- | --- |
| `DJANGO_ENV` | `dev` | `production` turns `DEBUG` off by default. |
| `DEBUG` | `1` in dev, `0` in production | When off: secure cookies, `X-Forwarded-Proto` trusted, HSTS 1 year, `/media/` not served. |
| `DJANGO_SECRET_KEY` | dev key only when `DEBUG` is on | Required when `DEBUG` is off; startup fails with a clear error without it. |
| `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS` | empty | Comma separated. |
| `DATABASE_URL` | SQLite `backend/db.sqlite3` | `postgres://user:pass@host:5432/db` in production. |
| `TIME_ZONE` | `Asia/Kolkata` | Day boundaries for hours and reports. |
| `MEDIA_ROOT` | `backend/media` | Uploaded files and receipts. |
| `ADMIN_USERNAME`, `ADMIN_PASSWORD`, `ADMIN_NAME` | none | Used by `manage.py bootstrap_admin` (creates or updates the admin; password at least 10 characters). |
| `api_base_url` | agent `config.json` | `https://<your domain>`; see [`docs/agent-linking.md`](docs/agent-linking.md). Real mode needs `mock_api: false`. |

`GET /api/health` returns `{"status":"ok","db":true}` (no sign-in) and is used for monitoring.

### Telegram bot (plan 06)

Workers, managers and admins can use SQUAREM from Telegram: today, hours and limits, tasks, site visits, expenses with a receipt photo, and approvals; managers get alerts and an 18:30 summary. One bot, English, times in IST. Without a token the bot is simply off. Setup, usage and troubleshooting are in [`docs/telegram-bot.md`](docs/telegram-bot.md).

Plan 06 automated acceptance passed: 326 backend tests, 58 web tests plus typecheck/lint/build, Flutter analysis and 115 tests, and two complete local fake Telegram replays. Real Telegram deployment/phone checks remain manual; see [acceptance results](docs/plans/06-telegram-bot/06-acceptance.md).

| Variable | Notes |
| --- | --- |
| `TELEGRAM_BOT_TOKEN` | From @BotFather. Empty = bot off. |
| `TELEGRAM_BOT_USERNAME` | Without `@`, for the link button on the People page. |
| `TELEGRAM_WEBHOOK_SECRET`, `TELEGRAM_WEBHOOK_PATH_SECRET` | Two random secrets (`python3 -c "import secrets; print(secrets.token_urlsafe(32))"`). |
| `TELEGRAM_RECEIPT_REQUIRED` | `1` requires a receipt photo for bot expenses. Default `0`. |
| `PUBLIC_BASE_URL` | `https://<your domain>`, used by `manage.py telegram_set_webhook`. |
| `TELEGRAM_API_BASE`, `TELEGRAM_FAKE` | Testing only: point the bot at `tools/fake_telegram.py`, or use the in-process double. |

Production runs a second process, `python manage.py run_scheduler` (the `scheduler` service in the compose files), which sends queued messages and the daily summaries.

### Web console API (plan 05)

The console talks only to `/api/app/` (token auth, 600 requests/min per user), which speaks the frontend's own shapes (`web/src/contracts/index.ts`: camelCase, string ids, paise, seconds):

| URL | What |
| --- | --- |
| `GET /api/app/bootstrap?from&to` | everything the console shows, scoped to the caller: people, projects, tasks, sessions (90 days, with active/idle/overtime/break seconds, activity, lunch, top app), alerts, files, daily reports, devices and rates (admin only), expenses, invoices, payments, and `finance` (totals and per-project rows with `byMonth`; managers get monthly labour totals, never per-worker figures) |
| `GET /api/app/finance?from&to` | the `finance` block alone for another range (at most 366 days); used by the Finance date picker |
| `POST/PUT projects`, `POST/PATCH tasks`, `POST/PATCH people`, `POST rates`, `PATCH devices/<id>` | admin writes (managers may edit their own projects and tasks) |
| `POST alerts/read`, `POST alerts/<id>/acknowledge` | alert state, persisted with who and when |
| `POST/PUT expenses` (optional receipt), `GET expenses/<id>/receipt`, `POST/PUT invoices`, `POST invoices/<id>/send`, `POST invoices/<id>/cancel`, `POST payments` | finance writes with the plan 04 rules (400 field errors, 409 business rules) |
| `POST files`, `GET files/versions/<id>/download` | upload a file or a new version (200 MB, allow-listed types); authenticated download |

Labour cost, overtime and finance totals are computed only on the server. Every write adds an audit log row. Out-of-scope ids answer 404, admin-only endpoints answer 403 to managers.

The full walkthrough (both roles, every screen and write action in headless Chrome, `tools/agent_sim.py` against the stack, Docker image builds) is recorded in [`docs/plans/05-connect-deploy/05-walkthrough-acceptance.md`](docs/plans/05-connect-deploy/05-walkthrough-acceptance.md).

### Finance (plan 04)

Every project has a money view: budget, labour cost from tracked hours, expenses, client invoices and payments, profit and outstanding amounts. Console pages: **Finance → Overview (with a from/to period picker), Expenses, Invoices, Payments**, **Administration → Cost rates** (admin only) and the **Finance** tab on a project.

| Role | Finance access |
| --- | --- |
| Admin | everything, including worker cost rates, per-worker labour amounts, the audit log (`/api/finance/audit`) |
| Manager | only projects they manage (others give 404): totals, monthly labour as one number, expenses, invoices, payments, budget; never rates, per-worker amounts or `missing_rate_workers` |
| Worker | 403 on every finance route |

- **Money:** integer paise everywhere (`*_paise` fields, `BigIntegerField`), INR only, 1 … 10^12 paise per amount (budget may be 0 = no budget). The web formats paise in `web/src/shared/utils.ts` (`money` → `₹1,23,456.00`, `compactMoney` → `₹1.2L`) and never does money arithmetic in floats.
- **Rates:** `WorkerRate(worker, hourly_paise, effective_from)`; the rate used for a day is the latest one with `effective_from` ≤ that day. Overtime costs `OVERTIME_MULTIPLIER_PCT` (150) % of the rate; `/api/worker-rates/` rows include `overtime_multiplier_pct` and `overtime_hourly_paise` for display.
- **Labour cost** is computed on read: per worker and local day, `round_half_up(active_secs/3600 × rate) + round_half_up(overtime_secs/3600 × rate × 1.5)`. Idle and breaks never cost. A worker-day with no rate costs 0 and sets `labour_incomplete` (admins see who in `missing_rate_workers` and a banner linking to Cost rates).
- **Definitions:** cost = labour + expenses; invoiced = non-void invoices (by issue date); received = payments on them; outstanding = invoiced − received; overdue = outstanding of `sent` invoices past due; profit = invoiced − cost; margin % = profit / invoiced (blank when nothing invoiced); budget used % = cost / budget (blank without a budget).
- **Invoices:** number `SQ-<YYYY>-<NNNN>` when left blank. Stored status `draft → sent → void` (no way back); shown status `status_effective` adds `partial`, `overdue` and `paid`. A payment may not exceed the outstanding amount; void invoices take no payments; an invoice with payments cannot be voided or deleted; only drafts may change amount or project.
- **Receipts:** pdf / png / jpg / jpeg / webp up to `MAX_RECEIPT_BYTES` (10 MB, 413 above); downloaded only through `GET /api/expenses/<id>/receipt` (token + scope).
- **CSV:** `GET /api/finance/export.csv?kind=expenses|invoices|payments|summary&from&to&project` (scoped; each `*_paise` column is followed by a `*_rupees` column; no rate or per-worker columns). Ranges (`from`/`to`) are at most 366 days.

| Finance URL | What |
| --- | --- |
| `/api/finance/summary?from&to` | portfolio totals and one row per scoped project |
| `/api/projects/<id>/finance?from&to` (GET, PATCH `budget_paise`) | project totals, `by_month`, `expenses_by_category`; admin also `labour_by_worker` |
| `/api/expenses/`, `/api/invoices/`, `/api/payments/` | CRUD with filters (`project`, `from`, `to`, `category`, `status`, `invoice`) |
| `/api/worker-rates/?worker=` | admin-only rate CRUD |
| `/api/finance/export.csv`, `/api/finance/audit?project=` | CSV export; audit log (admin) |

`seed_demo` also adds finance demo data: EMP001 Rs 850/h from 2026-01-01 and Rs 950/h from 2026-10-01, EMP002 Rs 1,100/h; budgets P-001 Rs 12,00,000 and P-002 Rs 20,00,000; 8 expenses (one with a receipt); invoices `SQ-2026-0001` (paid), `-0002` (partial), `-0003` (overdue), `-0004` (draft), `-0005` (sent). Sign in as **admin** to see everything or **manager1** to see `P-001` only. Re-running it does not duplicate rows.
