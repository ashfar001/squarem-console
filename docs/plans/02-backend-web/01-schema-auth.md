# 02/01 — Backend schema and staff auth

Plan folder: [`00-README.md`](00-README.md) · Model: Opus · Prerequisites: none · Parallel with: 02/03

## Decisions you need
D1 (managers link, who edits what), D2 (staff token), D3 (overtime_secs) — run `grep -E '^\| (D1|D2|D3) ' 00-README.md`.

## Read first
`backend/apps/accounts/{models,auth,views,serializers,permissions}.py`, `backend/apps/projects/models.py`, `backend/apps/tracking/models.py` (Heartbeat), `backend/apps/tracking/agent_views.py` (HeartbeatsView), `backend/config/settings.py` (REST_FRAMEWORK, INSTALLED_APPS), `backend/config/urls.py` (auth routes only; slice 02 owns the rest).

## Scope (files you own)
`backend/apps/accounts/**`, `backend/apps/projects/models.py`, `backend/apps/projects/migrations/**`, `backend/apps/tracking/models.py`, `backend/apps/tracking/migrations/**`, `backend/config/settings.py`, `backend/apps/tracking/agent_views.py` (HeartbeatsView overtime ingest only), `backend/config/urls.py` (only the two `api/auth/*` lines).

## Tasks
1. **Managers link.** `Project.managers = ManyToManyField(Worker, blank=True, related_name='managed_projects', limit_choices_to={'role': 'manager'})`. Migration.
2. **StaffToken.** New model in `accounts`: `key` (pk, 40-hex default), `worker` FK, `created_at`, `expires_at` (default now + 12 h, set in `save`). Replace `StaffTokenAuthentication` so it reads `Authorization: Token <key>`, rejects expired/unknown with 401 `{"detail":"Token expired"}` / invalid. Remove `rest_framework.authtoken` from INSTALLED_APPS and use the new class as DRF default authentication. `StaffLoginView` creates a StaffToken and returns `{token, expires_at, user}`; non-staff roles get 401. Add `POST /api/auth/logout` (authenticated) → deletes the token, 204.
3. **Login throttle.** DRF `ScopedRateThrottle`, scope `login` = `10/min`, on `StaffLoginView` and `AgentLoginView` (429).
4. **Permission classes.** In `permissions.py` add `IsAdminRole` (role admin). Workers hitting `IsStaffRole` endpoints get 403.
5. **Accounts endpoints.** `WorkerViewSet` and `DeviceViewSet` become admin-only for writes; managers get read-only list of workers (scoping is slice 02's job — leave a `get_queryset` hook comment only if useful, do not implement).
6. **Overtime ingest.** `Heartbeat.overtime_secs = PositiveIntegerField(default=0)` + migration. In `HeartbeatsView`, compute it as the sum of `apps` values whose key starts with `overtime:`. `apps` stored unchanged. `sessions/start` ignores an extra `kind`.
7. **Tests.** `accounts/tests.py`: login success/failure/throttle, expiry (patch `expires_at` into the past → 401), logout, worker role → 403 on `/api/auth/me`. `tracking` test: heartbeat with `{"overtime:AutoCAD":300,"AutoCAD":0}` stores `overtime_secs=300` and does not change `my_used_seconds`. Keep existing `AgentFlowTest` green.

## Done when
`cd backend && .venv/bin/python manage.py test` passes (use a spare port, never `pkill`, for smoke runs); `makemigrations --check` clean; `seed_demo` still works (update it only to create a `StaffToken`-compatible admin if needed). Append `## Result`.

## Result
STATUS: DONE (not committed).

- **Managers link:** `Project.managers` M2M (`related_name='managed_projects'`, `limit_choices_to={'role': 'manager'}`), migration `projects/0002_project_managers`.
- **StaffToken:** `accounts.StaffToken(key 40-hex pk, worker, created_at, expires_at)`; `save()` sets `expires_at = now + 12 h` when empty; migration `accounts/0002_stafftoken`. `StaffTokenAuthentication` (now a `BaseAuthentication`) reads `Authorization: Token <key>`; unknown, deleted or expired → 401 `{"detail":"Token expired"}` (`authenticate_header` returns `Token` so DRF answers 401, not 403). `rest_framework.authtoken` removed from INSTALLED_APPS; default auth class is `apps.accounts.auth.StaffTokenAuthentication`. `StaffLoginView` returns `{token, expires_at, user}`; non-staff → 401. `POST /api/auth/logout` (`LogoutView`, IsStaffRole) deletes the token, 204.
- **Throttle:** `ScopedRateThrottle`, scope `login` = `10/min` (`DEFAULT_THROTTLE_RATES`), on `StaffLoginView` and `AgentLoginView`. Both views share the scope, so they share one per-IP budget.
- **Permissions:** `IsAdminRole` and `IsAdminOrStaffReadOnly` added to `accounts/permissions.py`. `WorkerViewSet`/`DeviceViewSet` use `IsAdminOrStaffReadOnly` (managers read, admins write). Manager scoping is left to slice 02 (comment on `WorkerViewSet`).
- **Overtime ingest:** `Heartbeat.overtime_secs` (migration `tracking/0002_heartbeat_overtime_secs`); `HeartbeatsView` sums `apps` values whose key starts with `overtime:`; `apps` stored unchanged. `sessions/start` already ignores `kind` (covered by a test).
- **Tests:** new `apps/accounts/tests.py` (11 tests: login success/failure/non-staff, staff and agent throttle 429, expired and unknown token 401 "Token expired", no token 401, logout, worker → 403, manager read-only vs admin write). `apps/tracking/tests.py`: `test_overtime_ingest` added; `cache.clear()` in `setUp` so throttle state doesn't leak between tests. `manage.py test` gives 15 tests, OK; `makemigrations --check` reports no changes.
- **Dev DB:** migrated; `seed_demo` still works and needed no changes (admin/admin1234 → login 200, me 200, logout 204, me after logout 401).
