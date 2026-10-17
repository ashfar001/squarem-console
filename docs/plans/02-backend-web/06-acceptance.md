# 02/06 — Acceptance

Plan folder: [`00-README.md`](00-README.md) · Model: Opus + Haiku · Prerequisites: 02/01–02/05 · Parallel with: none

## Decisions you need
All of D1–D10 as checked by the checklist — run `grep -E '^\| D' 00-README.md`.

## Read first
`00-README.md` acceptance checklist; `backend/config/urls.py`; `README.md` (Backend and web section).

## Scope (files you own)
`docs/**`, `README.md`, `backend/apps/**/tests_e2e*`, `.github/workflows/**`.

## Tasks
1. Add `backend/apps/tracking/tests_e2e.py` replaying the agent contract end to end (register → approve → login → start → heartbeats incl. overtime → events → upload via PUT+confirm → daily report → stop) then asserting as `manager1` through `/api/live`, `/api/hours`, `/api/alerts`, `/api/files` and as the other manager that the data is invisible.
2. For each checklist row write evidence (command + output) to the evidence dir; mark rows needing a browser or the Windows agent as MANUAL (agent real-mode run, web visual check).
3. Update `README.md` (accounts, URLs, env settings: `DEBUG`, `SECRET_KEY`, `ALLOWED_HOSTS`, `api_base_url`) and tick the plan in `docs/PLAN.md`.

## Done when
Backend tests (incl. e2e), `npm run build` and `flutter analyze && flutter test` pass; evidence file per row exists. Append `## Result`.

## Result
Done 2026-10-17. Nothing committed.

- **E2E test:** `backend/apps/tracking/tests_e2e.py` (`AgentToManagerE2ETest.test_agent_flow_visible_to_manager1_only`, clock pinned to 12:00 UTC). It runs register → pending login refused → admin approves → login → start (extra `kind`) → normal and overtime heartbeats → break/admin_exit events → upload-url, PUT and confirm → daily report. Then, as `manager1`, it checks `/api/live`, `/api/hours` (+csv), `/api/alerts` (admin_exit + overrun), `/api/files` and the authenticated download. As `manager2` the same endpoints return empty or 404. After stop, the session leaves the live board.
- **Gates:** backend `manage.py test` ran 48 tests, OK; `makemigrations --check` found no changes. `npm run build` passes (tsc -b + vite). Agent: `flutter analyze` found no issues, and `flutter test` passed all 114 tests.
- **Live check:** curl against my own `runserver 127.0.0.1:8010` (DEBUG=False, scratch DB + `seed_demo`, scratch media), stopped by PID. A DEBUG=True contrast server ran on 8011, also stopped by PID.
- **Checklist:** rows 1–7 and 9 PASS. Row 8 (agent real mode on Windows) is MANUAL; the steps are in its evidence file. Evidence: one `row-NN.md` per row in the session scratchpad `evidence/` dir.
- **Docs:** README backend section now has accounts, URLs and settings (`DEBUG`, `SECRET_KEY`, `ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`, `api_base_url`). `docs/PLAN.md` marks 02 as built.
- **Findings (not fixed, out of this slice's scope):**
  1. `DEBUG`, `SECRET_KEY` and `ALLOWED_HOSTS` are hard-coded constants in `backend/config/settings.py`, not read from the environment. The README says so instead of documenting env vars that don't exist.
  2. The hours range check is `(to - from).days > 92`, so 93 inclusive calendar days are accepted. That matches `test_range_validation`, but under a strict reading of D5 it's off by one.
  3. Dart `HttpApiClient` tests don't cover `sendEvents`, the upload PUT/confirm sequence or the daily report.
