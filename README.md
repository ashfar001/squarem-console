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

The build from CI runs in mock mode (`MOCK_API=true`): sign in with **EMP001 / 1234**. In demo builds the prompt also appears when **Notepad** or **Paint** starts, and once at launch, so it can be tried on a PC without CAD. Exit with **Ctrl+Shift+F12** and the demo admin password **admin1234** (accepted only in mock builds with no hash configured).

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
| `web/`     | React + Vite manager console                                 |

```sh
cd backend && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python manage.py migrate && .venv/bin/python manage.py seed_demo
.venv/bin/python manage.py runserver          # http://127.0.0.1:8000
.venv/bin/python manage.py test

cd web && npm install && npm run dev          # http://localhost:5173, proxies /api to :8000
```

### Accounts (after `seed_demo`)

| Who | Login | Sees |
| --- | --- | --- |
| Admin | web **admin / admin1234** | everything; manages workers, devices, projects and project managers |
| Manager | web **manager1 / manager1234** | only `P-001` (the project they manage), its workers and their sessions, reports, events and files |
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

| Setting | Where | Notes |
| --- | --- | --- |
| `DEBUG` | `backend/config/settings.py` | `True` in the repo. Set `False` outside development: this also stops `/media/` being served. |
| `SECRET_KEY` | `backend/config/settings.py` | The repo value is an insecure development key; replace it for any shared server. |
| `ALLOWED_HOSTS` | `backend/config/settings.py` | Empty in the repo (localhost only while `DEBUG`). List the server host name(s) when `DEBUG` is off. |
| `CORS_ALLOWED_ORIGINS` | `backend/config/settings.py` | The Vite dev server origins. |
| `api_base_url` | agent `config.json` | Backend root the agent calls, e.g. `http://server:8000/` (the client appends `agent/...`). Real mode needs `mock_api: false` and no `MOCK_API=true` define. |

These Django settings are plain constants in `settings.py` today; they are not read from environment variables yet.

### Web console design

The console follows the approved reference `docs/plans/03-web-redesign/design/reference.html` (plan 03).

- **Tokens:** `web/src/styles/tokens.css` holds every colour, spacing (`--sp-1…8`), type (`--fs-xs…2xl`), radius and shadow variable, for light and dark. Dark applies under `prefers-color-scheme: dark` when `<html>` has no `data-theme`, or under `data-theme="dark"`. The theme toggle (System / Light / Dark) is in the user menu and is saved in `localStorage` (`consult_theme`).
- **Styles:** `web/src/styles/` has `base.css` (reset, focus ring, reduced motion), `components.css`, `shell.css` (sidebar, top bar, drawer) and `layout.css` (page layout helpers). Pages use no hard-coded colours or px spacing.
- **Components:** `web/src/ui/`, one file per component, exported from `web/src/ui/index.ts`. `web/src/ui/README.md` lists the props.
- **Adding a component:** create `web/src/ui/Name.tsx` with a named export that uses only tokens and class names. Put its CSS in `web/src/styles/components.css`, export it from `ui/index.ts` and add a line to `ui/README.md`. Do not add a UI, icon or chart package. Icons are inline SVGs in `ui/icons.tsx`.
