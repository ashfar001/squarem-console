# 02 — Backend, manager console and agent wiring

Master plan: [`../../PLAN.md`](../../PLAN.md) · Builds on: [01 CAD sessions](../01-cad-sessions/00-README.md) (agent contract, C10/C20), commit `714a083` (`backend/`, `web/` scaffold)

## Goal
- Managers see who is working on what right now, and report hours per day, worker and project, with overtime and breaks shown apart from project time.
- Managers see only their own projects; admins see everything and manage users, devices and project settings.
- Managers read daily reports, browse and download project files, and are alerted to admin exits, unclean sessions and overruns.
- The Flutter agent talks to the real backend (`HttpApiClient`) with the same behaviour as the mock.
- Out of scope (later): Docker / production deployment, S3 or multipart uploads, JWT, email notifications, Windows installer.

## Decisions (already made; do not revisit)
| # | Decision |
| --- | --- |
| D1 | **Roles and scoping.** `Worker.role` stays `admin`/`manager`/`worker`. Add `Project.managers` (M2M to `Worker`, managers only). Admin sees all. A manager sees: projects they manage, workers assigned to those projects, and the sessions, heartbeats, reports, events and files of those projects/workers. Outside that set every `/api/*` list omits the row and every detail returns 404. Only admins create/edit/delete workers, devices and projects, and edit `managers`; managers may edit tasks, assignments and task status inside their projects. Workers get 403 on `/api/*`. |
| D2 | **Staff auth.** Replace DRF `authtoken` with `StaffToken(key, worker, created_at, expires_at)`. Lifetime 12 h from login, no sliding. Header `Authorization: Token <key>`. `POST /api/auth/logout` deletes the token (204). Expired or deleted token → 401 `{"detail":"Token expired"}`; the web clears it and redirects to `/login`. Login is throttled to 10 attempts per minute per IP (DRF scope `login`, 429). |
| D3 | **Overtime and breaks on the server.** Extend `Heartbeat` with `overtime_secs` (int, default 0), filled at ingest as the sum of `apps` values whose key starts with `overtime:` (C20); `apps` is stored unchanged. Break seconds come from `AgentEvent type=break_end` with `data.secs`; no new break table. Project hours, `my_used_seconds` and overrun use `active_secs` only, so overtime and breaks never count (C9). `sessions/start` ignores an extra `kind` field if sent. |
| D4 | **Live board.** `GET /api/live` returns one row per open `WorkSession` in scope: `worker_id, worker_name, project_code, task_title, started_at, last_heartbeat_at, state, today_active_secs, today_overtime_secs, on_break`. `state` = `offline` if the last heartbeat is older than 3 min or none exists, else `idle` if its `idle_secs` > `active_secs`, else `active`. `on_break` = latest `break_start`/`break_end` event today is a `break_start`. Day boundaries use the server `TIME_ZONE`. |
| D5 | **Hours report.** `GET /api/hours?from=YYYY-MM-DD&to=YYYY-MM-DD&group=day\|worker\|project[&worker=&project=]` (to inclusive, max 92 days, 400 otherwise). Each row: the group key and label, `active_secs, idle_secs, overtime_secs, break_secs, apps` (merged map, `overtime:` keys excluded from `apps`). `GET /api/hours.csv` with the same query returns the rows as CSV (`text/csv`, header row, seconds as integers). |
| D6 | **Alerts.** `GET /api/alerts?limit=100` returns, newest first and in scope, items `{kind, at, worker_name, project_code, detail}` for events `admin_exit`, `admin_exit_failed`, `unclean_session`, `agent_restarted`, plus `overrun` items for assignments whose used seconds exceed `allocated_hours*3600` (dated at the last heartbeat). `kind` is the event type or `overrun`. |
| D7 | **Files.** Local disk storage stays (current PUT endpoint). Browsing: `GET /api/files?project=` (scoped, 404 when out of scope) with versions. Downloads go through `GET /api/files/versions/<id>/download` (requires staff token and scope, streams the blob with the original file name) so `/media` is no longer served publicly in production: `static()` for `MEDIA_URL` only when `DEBUG`. Agent downloads keep using `download_url`, which becomes `/agent/files/versions/<id>/download` authenticated by the agent Bearer token. Upload size cap `MAX_UPLOAD_BYTES` = 209715200 (413 above). |
| D8 | **Agent HTTP client.** `HttpApiClient` uses `dio` (new dependency), `baseUrl` from config `api_base_url`, JSON, 15 s connect / 60 s receive timeout, `Authorization: Bearer <token>` once set. Endpoints exactly as mounted in `backend/config/urls.py` under `/agent/`. Error mapping: connection/timeout/DNS → `ApiException.network()`; any HTTP response → `ApiException(message, statusCode)` with `detail` from the body when present; 401 sets `isUnauthorized`. Uploads: `requestUploadUrl` → PUT raw bytes to the returned `url` with `Content-Type: application/octet-stream` and no Authorization header → `confirmUpload`. `stopSession` posts to `sessions/<id>/stop`. Unit-tested with a dio `HttpClientAdapter` fake; the mock stays the default under `MOCK_API=true`. |
| D9 | **Web console.** React + Vite + TypeScript (existing `web/`), `react-router-dom`, no UI or state library. Pages: Login, Live board (auto-refresh every 15 s), Hours report (range, group by, CSV download), Alerts, Daily reports (filter by worker/date), Files (project picker, versions, download), Projects (+ detail with tasks, team, managers, overrun mode, folder template, main file), Workers, Devices. Admin-only links (Workers, Devices, project create/delete, managers) are hidden for managers; the server still enforces D1. A shared `api.ts` handles errors and 401. |
| D10 | **Tests and seed.** Backend: Django `TestCase` suites per app, including a scoping matrix (admin / manager A / manager B / worker against each list endpoint). `seed_demo` also creates manager `manager1` / `manager1234` managing `P-001`, a second project `P-002` not managed by them, and sample heartbeats/events so every web page has data. Web: `tsc -b` and `vite build` must pass; no new test runner. |

## Status
- [x] 01 — Backend schema and staff auth
- [x] 02 — Backend scoping, live board, hours, alerts, files
- [x] 03 — Agent HttpApiClient
- [x] 04 — Web shell, auth, live board, hours, alerts
- [x] 05 — Web reports, files, projects, workers, devices
- [x] 06 — Acceptance (end-to-end agent → backend → web)

## Dependencies and parallel tracks
| Slice | Prerequisites | Parallel with | Model | Files touched |
| --- | --- | --- | --- | --- |
| 01 | none | 03 | Opus | `backend/apps/accounts/**`, `backend/apps/projects/models.py`, `backend/apps/projects/migrations/**`, `backend/apps/tracking/models.py`, `backend/apps/tracking/migrations/**`, `backend/config/settings.py`, `backend/apps/accounts/tests*` |
| 02 | 01 | 03 | Sonnet | `backend/apps/*/views.py`, `backend/apps/*/agent_views.py`, `backend/apps/*/serializers.py`, `backend/apps/*/scoping.py`, `backend/apps/files/**`, `backend/config/urls.py`, `backend/apps/*/management/**`, `backend/apps/*/tests*` (excluding `accounts/**` and `*/models.py`, `*/migrations/**`) |
| 03 | none | 01, 02, 04, 05 | Sonnet | `agent/lib/data/api/http_api_client.dart`, `agent/lib/app/providers.dart` (client selection only), `agent/pubspec.yaml` (dio only), `agent/test/data/http_api_client_test.dart` |
| 04 | 02 | 03 | Sonnet | `web/src/api.ts`, `web/src/auth.tsx`, `web/src/App.tsx`, `web/src/main.tsx`, `web/src/index.css`, `web/src/useFetch.ts`, `web/src/pages/{Login,Dashboard,Live,Hours,Alerts}.tsx` |
| 05 | 04 | 03 | Sonnet | `web/src/pages/{Projects,ProjectDetail,Workers,Devices,Sessions,Reports,Files}.tsx`, `web/src/routes.ts` (new) |
| 06 | all | none | Opus + Haiku | `docs/**`, `README.md`, `backend/apps/**/tests_e2e*`, `.github/workflows/**` |

**Rules for every slice:** work only in the Files touched globs; backend slices run `cd backend && .venv/bin/python manage.py test` and `makemigrations --check`; web slices run `cd web && npm run build`; agent slices run `flutter analyze && flutter test`; never edit generated or applied migrations, add new ones; do not run `pkill`/kill on ports you did not start (use a spare port such as 8010 for smoke tests); append `## Result` to your slice file when done.

## Acceptance checklist
- [x] Login as `manager1`: sees only `P-001`; `GET /api/projects/<P-002 id>/` returns 404; admin sees both.
- [x] A worker token or an expired staff token gets 403 / 401 on `/api/*`; logout invalidates the token.
- [x] Heartbeats with `overtime:AutoCAD` apps raise `overtime_secs`, not `my_used_seconds` or project hours.
- [x] Live board shows an open session as active, then offline after 3 min without heartbeats; shows break state.
- [x] Hours report groups by day/worker/project, honours the 92-day limit, and the CSV matches the table.
- [x] Alerts list admin exits, unclean sessions and overruns for the manager's scope only.
- [x] A file uploaded through the agent flow appears in the Files page and downloads through the authenticated endpoint; `/media` is not served when `DEBUG=False`.
- [ ] Agent in real mode (`api_base_url` → backend) logs in, starts a session, syncs heartbeats and events, uploads a file and submits a daily report against the dev backend. **MANUAL** — needs the Windows agent; steps in the evidence file row-08.
- [x] Web `npm run build` and backend and agent test suites are green.
