# 05/01 — Schema additions, alerts and agent hooks

Plan folder: [`00-README.md`](00-README.md) · Model: Opus · Prerequisites: none · Parallel with: none

## Decisions you need
I4 (schema), I5 (alerts), I6 (session derivations later), I12 (audit) — run `grep -E '^\| (I4|I5|I6|I12) ' 00-README.md`.

## Read first
`backend/apps/accounts/{models,views}.py` (Worker, Device, RegisterDeviceView, AgentLoginView), `backend/apps/projects/models.py`, `backend/apps/tracking/{models,agent_views}.py` (StopSessionView, HeartbeatsView overrun ack, EventsView, DailyReportView), `backend/apps/finance/services.py` (`audit`), `backend/config/settings.py` (INSTALLED_APPS), `backend/apps/accounts/management/commands/seed_demo.py`.

## Scope (files you own)
`backend/apps/accounts/{models.py,migrations/**,views.py (register/login only),tests*.py}`, `backend/apps/projects/{models.py,migrations/**}`, `backend/apps/tracking/{models.py,migrations/**,agent_views.py,tests*.py}`, `backend/apps/alerts/**` (new app `apps.alerts`, label `alerts`: models, migrations, services, tests), `backend/config/settings.py` (INSTALLED_APPS line only), `backend/apps/accounts/management/commands/seed_demo.py`.

## Tasks
1. **Fields + migrations (I4):** `Worker.designation/color/avatar`; `Device.worker/os/ip`; `Project.location/type/description/start_date/due_date/progress/color/status` (data migration: `active=True`→`status='active'`, `False`→`'completed'`; keep `Project.active` as a read-only property `status != 'completed'` and make every existing queryset that filters `active=True` use `status='active'` — grep `active` in `backend/apps/**/*.py` and fix all, including agent `my-projects`; keep the legacy serializer field `active` read-compatible); `Task.assignee/due_date`; `DailyReport.project`. `Worker.color` default is assigned in `save()` from a fixed 8-colour palette by `id % 8` when blank.
2. **Agent hooks:** `devices/register` stores optional `os` and the request IP (`X-Forwarded-For` first hop when present, else `REMOTE_ADDR`); `AgentLoginView` sets `device.worker = worker`; `DailyReportView` sets `project` from payload `project_id` if sent and valid, else the project of the worker's latest session that day (date-only, server tz), else null. Keep payloads backward compatible (all new inputs optional).
3. **Alert model + service (I5):** new app `apps.alerts` with `Alert` per I4/I5 and `alerts.services.raise_alert(type, worker, project, message, key)` using `get_or_create(dedupe_key=key)`. Call it from: `EventsView` for `admin_exit` (message `"<name> closed the agent with the admin password"`) and `unclean_session`; `StopSessionView` when `unclean`; `HeartbeatsView` when the computed ack has `overrun` (message `"<name> exceeded the allocation on <code>"`). Alert creation must never break the agent request (wrap in try/except that logs). Existing `/api/alerts` keeps its output.
4. **Seed:** extend `seed_demo` (idempotent) so every new field has realistic data (Indian studio: locations like Bengaluru/Pune/Mumbai, types Residential/Commercial/Institutional, designations, colours, dates, progress, device os/ip, task assignees and due dates, project statuses incl. one on_hold and one completed, daily reports with project) and creates alerts through the service for the existing seeded events.
5. **Tests:** migration sanity (project status data migration), agent register/login/report hooks, alert creation and dedupe for each of the three types, `active` property behaviour, agent `my-projects` still lists only active projects, all earlier tests green.

## Done when
`cd backend && .venv/bin/python manage.py test` passes (all 121+ existing tests plus new), `makemigrations --check` clean, `seed_demo` runs twice without duplicates (run it on a COPY of the dev DB for smoke checks, not on `backend/db.sqlite3`). Append `## Result` listing migrations and changed behaviours.

## Result
STATUS: DONE. `manage.py test`: 139 tests OK (121 existing + 18 new in `apps/alerts/tests.py`); `makemigrations --check` clean; `seed_demo` run twice on a copy of the dev DB with identical counts (4 alerts, 4 projects, 8 tasks, 2 devices); smoke on :8010 against the copy passed. Migrations then applied to `backend/db.sqlite3` (no seed or reset).

**Migrations**
- `accounts/0003_worker_profile_device_owner`: `Worker.designation/color/avatar`, `Device.worker/os/ip`; RunPython fills blank worker colours from the palette.
- `projects/0004_project_status_details_task_assignee`: `Project.status/location/type/description/start_date/due_date/progress/color`, `Task.assignee/due_date`; RunPython maps `active=True` to `'active'` and `False` to `'completed'` (reversible), then drops the `active` column.
- `tracking/0003_dailyreport_project`: `DailyReport.project`.
- `alerts/0001_initial`: the `Alert` model (new app `apps.alerts`, registered in INSTALLED_APPS).

**Changed behaviour**
- `Project.active` is now a read-only property (`status != 'completed'`), so the `active` serializer field still reads. Writes to `active` are ignored. Agent `my-projects` and the dashboard's project count filter on `status='active'`. The dashboard change is a one-line edit in `tracking/views.py`, which is outside this slice's scope but had to change because the old filter would break.
- `Worker.save()` assigns `color = PALETTE[id % 8]` when it is blank.
- `Worker.avatar` is a `FileField` limited to image extensions and 1 MB. It is not an `ImageField` because Pillow is not a dependency.
- `devices/register` stores the optional `os` and the client IP (first hop of `X-Forwarded-For`, else `REMOTE_ADDR`). `agent/login` sets `device.worker`.
- `daily-report` sets `project` from `project_id` when it exists and the worker is assigned to it. Otherwise it uses the project of the worker's latest session started that day (server tz), else null.
- Alerts are raised through `alerts.services.raise_alert` (`get_or_create` on `dedupe_key`). Agent paths call them through `safe_raise_alert`, which uses a savepoint and logs failures:
  - `admin_exit` event: `exit:<client_id>`.
  - `unclean_session` event: `unclean:<session id>` when `data.session` matches a session (agent local id = `client_id`), else `unclean:ev:<client_id>`.
  - Unclean stop: `unclean:<session id>`.
  - Heartbeat overrun: `over:<w>:<p>:<date>`.
- `alerts.services.acknowledge(alert, user)` is available for slice 02. `/api/alerts` output is unchanged.
- Seed adds designations, project details, P-003 (on hold) and P-004 (completed), task assignees and due dates, a second device, device os/ip/worker, report projects, and alerts for the seeded events and sessions.
