# 02/02 — Backend scoping, live board, hours, alerts, files

Plan folder: [`00-README.md`](00-README.md) · Model: Sonnet · Prerequisites: 02/01 · Parallel with: 02/03

## Decisions you need
D1 (scoping), D4 (live), D5 (hours), D6 (alerts), D7 (files), D10 (tests, seed) — run `grep -E '^\| (D1|D4|D5|D6|D7|D10) ' 00-README.md`.

## Read first
`backend/apps/projects/{views,serializers,usage}.py`, `backend/apps/tracking/{views,agent_views}.py`, `backend/apps/files/{views,agent_views,models}.py`, `backend/config/urls.py`, `backend/apps/accounts/permissions.py`, `backend/apps/accounts/management/commands/seed_demo.py`. Models are done by 02/01 (`Project.managers`, `Heartbeat.overtime_secs`, `IsAdminRole`); do not edit models or migrations.

## Scope (files you own)
`backend/apps/projects/{views,serializers,usage}.py`, `backend/apps/tracking/{views,serializers_*}.py` (new files allowed), `backend/apps/files/{views,agent_views}.py`, `backend/apps/*/scoping.py` (new), `backend/apps/accounts/management/commands/seed_demo.py`, `backend/config/urls.py`, `backend/apps/{projects,tracking,files}/tests*.py`. (`backend/apps/accounts/**` is 02/01's; if scoping the workers/devices lists needs a change there, make it via a `scoping.py` helper you import, not by editing that app.)

## Tasks
1. **Scoping helpers** `backend/apps/projects/scoping.py`: `scoped_projects(user)`, `scoped_workers(user)` (workers assigned to scoped projects; admin → all), used by every staff viewset: projects, tasks, assignments, sessions, reports, events, files. Out-of-scope detail → 404 (queryset filtering). Admin-only writes: project create/delete, `managers` field, workers/devices (already admin-only from 01). Managers may edit tasks and assignments only on scoped projects (validate `project` in the body, 403 if outside).
2. **Live board** `GET /api/live` per D4 (new `LiveView`).
3. **Hours report** `GET /api/hours` and `GET /api/hours.csv` per D5, including 400 when `to-from > 92 days`, `break_secs` from `break_end` events (`data.secs`), `apps` excluding `overtime:` keys.
4. **Alerts** `GET /api/alerts` per D6.
5. **Files.** Staff `GET /api/files/versions/<id>/download` (scoped, `FileResponse` with original name). Agent `GET /agent/files/versions/<id>/download` (Bearer, assigned projects only). `ProjectFilesView.download_url` uses the agent endpoint. `MAX_UPLOAD_BYTES = 209715200`: `UploadBlobView` returns 413 above it. `static(MEDIA_URL)` only when `settings.DEBUG`; staff file serializer's `url` points to the staff download endpoint.
6. **Seed.** `seed_demo`: manager `manager1`/`manager1234` managing `P-001`; project `P-002` with its own worker `EMP002`/`1234`, not managed by `manager1`; a few heartbeats (normal + overtime), a `break_end` event, an `unclean_session` event and a daily report so every page has data.
7. **Tests.** Scoping matrix (admin / manager1 / other manager / worker) over projects, sessions, reports, events, files, live, hours, alerts; hours grouping + CSV + 92-day 400; live states (active/idle/offline using freezable timestamps); alerts kinds; download auth; 413.

## Done when
`cd backend && .venv/bin/python manage.py test` passes, `makemigrations --check` clean, `seed_demo` runs twice without error. Append `## Result`.

## Result
Done. `manage.py test`: 45 tests OK; `makemigrations --check` clean; `seed_demo` run twice without error.
- `apps/projects/scoping.py` (`scoped_projects`, `scoped_workers`, `project_in_scope`); projects/tasks/assignments/sessions/reports/events/files/dashboard are queryset-scoped (out of scope: 404). Projects use `IsAdminOrStaffReadOnly` and expose `managers`; tasks/assignments writes outside scope return 403.
- New `GET /api/live`, `/api/hours`, `/api/hours.csv`, `/api/alerts` in `apps/tracking/views.py`. Events carry no project, so break/alert project is resolved from the worker's session open at the event time (blank if none).
- Files: staff and agent `versions/<id>/download`, agent `download_url` rewritten, staff version `url` -> staff download (and `id` added), 413 over `MAX_UPLOAD_BYTES` (reads the raw stream, so Django's 2.5 MB `request.body` limit does not apply), `/media` served only when DEBUG, agent file listing limited to assigned projects, unknown upload id -> 404.
- Seed: `manager1`/`manager1234` managing P-001, P-002 with `EMP002`/1234, heartbeats (incl. overtime and an overrun on P-002), `break_end`, `unclean_session`, `admin_exit` events, daily reports.
- Not done (outside Scope): `/api/workers` and `/api/devices` lists are still unscoped for managers (accounts app, 01's); `scoped_workers` is ready to import there. Tests: `apps/projects/tests.py`, `apps/tracking/tests_reports.py`, `apps/files/tests.py`.
