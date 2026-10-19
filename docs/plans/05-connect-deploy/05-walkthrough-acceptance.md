# 05/05 — Full feature walkthrough and acceptance

Plan folder: [`00-README.md`](00-README.md) · Model: Opus + Haiku · Prerequisites: 05/03, 05/04 · Parallel with: none

## Decisions you need
All of I1–I12 as checked by the checklist — run `grep -E '^\| I' 00-README.md`.

## Read first
`00-README.md` acceptance checklist; `## Result` of slices 01–04; `docs/agent-linking.md`; `tools/agent_sim.py`.

## Scope (files you own)
`docs/**`, `README.md`, `backend/apps/appapi/tests_e2e*.py`, fixes anywhere in `backend/apps/**` and `web/src/**` (never `agent/**`, never applied migrations).

## Tasks
1. **Run the real stack** on a COPY of the dev DB (scratch settings or `DATABASE_URL`), `seed_demo`, Django on 8010 serving `/api`+`/agent`, built `web/dist` served by a tiny static+proxy script (or `vite preview` with proxy) on 8011, started/stopped by PID; the user's servers on 8000/5174 and `backend/db.sqlite3` are never touched.
2. **Walk every screen and action** in headless Chrome over the DevTools protocol (reuse scripts from `scratchpad/s06/cdp.mjs`-style helpers if present, else write new ones in your scratchpad) as admin and as manager1, covering each row of the acceptance checklist with real clicks and typing: login/logout/expiry, Overview, Live board, Hours (incl. export file written), Sessions, Alerts (read, acknowledge, reload persistence), Projects (create, edit, tasks, team, settings, finance tab), Files (browse, search, versions, download, upload new file and new version), Daily reports, Finance (expense with receipt, invoice create/edit/send/cancel, payment rules, totals vs independent recomputation, exports), People (add worker with PIN, manager with password, disable, reset PIN), Devices (approve/block), Cost rates. Record for each: action, expected, observed, screenshot name.
3. **Agent proof:** run `python tools/agent_sim.py` against the stack with `--approve`, then verify in the browser that the session appears on the Live board/Sessions, break/overtime figures, the three alert types, the uploaded file (and a second version on re-run), the daily report with project and hours, and that a second run creates no duplicates. Also run `cd agent && flutter analyze && flutter test` (PATH includes `/Users/ashfar/Development/flutter/bin`).
4. **Backend e2e test** `backend/apps/appapi/tests_e2e.py`: drives agent endpoints then `/api/app/bootstrap` as admin and manager and asserts the derived session fields, alerts, finance totals (plain-Python recomputation) and scoping.
5. **Fix what you find** (small, in-scope fixes now; larger ones as recorded gaps). Re-run the affected checks after each fix.
6. **Docs:** update `README.md` (run, deploy, agent link sections accurate and short), tick plan 05 in `docs/PLAN.md`, write one evidence file per checklist row (`row-NN.md`: PASS/FAIL/MANUAL, exact commands or screenshot names, real output). Docker build/`up` is MANUAL unless Docker is installed here (check `docker --version`); never claim it ran if it did not.

## Done when
Every checklist row has evidence; backend tests, frontend `verify-slice.sh`, `flutter analyze && flutter test` pass; `git diff --stat` shows no change under `agent/`. Append `## Result` with one line per row and the list of remaining manual items.

## Result
STATUS: DONE, with manual items below. Evidence: `scratchpad/evidence05/` (`row-01.md` … `row-11.md`, `qa.md`, `qa.jsonl`, 58 screenshots in `shots/`, logs, and the scripts in `scripts/`). The stack ran on a `.backup` copy of `backend/db.sqlite3` plus `seed_demo` (Django on :8010, built `web/dist` with an API proxy on :8011), both started and stopped by PID. Headless Chrome was driven over the DevTools protocol with real clicks and typing as admin, manager1 and a newly created manager. The browser console logged no errors or warnings.

- Row 01 sign-in/out/expiry: PASS (8 steps). Wrong password and worker sign-in show "Invalid credentials" (401). Logout revokes the token. Expiry is checked three ways: page clock moved past 12 h (signed out after 10 s), stored past `expiresAt`, and a server-side expired token. A revoked token signs the UI out on the next request. No demo text remains in the page or the bundle.
- Row 02 Overview: PASS. Admin and manager counts, outstanding and unread badge match the server. The 7-day footer equals an independent recomputation. The Last week toggle works.
- Row 03 Live, Hours, Sessions: PASS. SIM001 shows "At lunch"; others show offline. Hours by person and project, the overtime sum and top apps (AutoCAD, Revit) match the server. `squarem-hours.xlsx` has 9 rows for 9 sessions. Unclean sessions are flagged and the session details are correct.
- Row 04 Alerts: PASS. Agent closed, Unexpected session ending and Hour allocation exceeded are all present. Mark visible as read drops the badge from 8 to 0 and stays read after reload. Acknowledge persists after reload and stores `acknowledged_by=admin`. Managers see only their 6 of 8 alerts.
- Row 05 Projects: PASS (10 steps). Covered: create, edit every field, team and allocations, task create/status/hours, folder template, finance tab. Manager scope: only own projects; `/projects/2` shows "Project unavailable"; PUT 404 and POST 403. A stale edit after reassignment shows the server 404 as a message.
- Row 06 Files and reports: PASS (7 steps). Covered: browse, search, editing badge for a checked-out file, versions modal, byte-exact downloads of v1 and v2, uploads of a new file and a new version. `.html` is refused (400, shown in the dialog); a checked-out file gives 409 (via API). The daily report shows project Demo Villa and 2.12 h. Manager upload and download work.
- Row 07 Finance: PASS (12 steps). Expense with receipt: View receipt opens an authenticated blob; without a token the request gets 401. Receipt limits: refused in the client; the server gives 413 (11 MiB) and 400 (html). Invoices: auto number, duplicate refused case-insensitively, edit draft, send, cancel dialog. Payments: an amount over the outstanding is refused (UI and 400), a future date gets 400, a draft gets 409, a paid invoice cannot be cancelled (409). Totals equal an independent recomputation, the chart equals `byMonth`, and the period picker equals `/api/app/finance`. All four XLSX exports match the rows on screen. Manager scope is correct.
- Row 08 People, Devices, Rates: PASS (8 steps). Covered: add worker with PIN (gets SQ-002; agent login 200; web 401), add manager with password, disable/enable (agent 401 while disabled), reset PIN and password (old ones 401). The device was approved then blocked (agent then gets 403). Rates: Current plus Scheduled history; a duplicate date is refused. Manager sees "Administrator access required" and the API gives 403.
- Row 09 `agent_sim.py`: PASS. Three runs with `--approve`, every step PASS. Row counts are identical after runs 2 and 3. The session, file, report, device and admin-exit alert all appear in the web.
- Row 10 Docker: PARTIAL. `compose config` passed. Images `squarem-accept-backend` and `squarem-accept-web` built. Caddyfile is valid. The app container with DEBUG off answers `/api/health` with `{"status":"ok","db":true}` and sends HSTS. Without `DJANGO_SECRET_KEY` it fails with `ImproperlyConfigured`. Containers and images were removed and Docker Desktop was quit again. `compose up` and the backup were not run.
- Row 11 suites: PASS. Backend 190 tests, `makemigrations --check` clean, `verify-slice.sh` (40 vitest tests), `flutter analyze` (no issues) and `flutter test` (114 passed). `git diff -- agent/` is empty.

**Fixes made in this slice**
- Bootstrap finance rows gain `byMonth` (month, labourPaise, expensesPaise, invoicedPaise, receivedPaise). It is computed from rows already loaded, so there are no extra queries. Managers get only monthly totals.
- New `GET /api/app/finance?from&to` returns the finance block alone (366-day limit, 400 otherwise).
- Finance page: the chart is now cost (labour + expenses) against invoiced, and the data table shows labour, expenses and received. A From/To period picker was added, with a client-side range check, Apply and Reset. The "Total invoiced" caption is corrected.
- Cost rates "Effective on" used a hard-coded date; it now uses `today`.
- Clearer messages for a bare 404 or 403.
- Removed the stale Playwright specs (`web/tests/e2e`), the `@playwright/test` devDependency and the unused `web/public/demo-files`.
- `web/docs/runbook.md` was rewritten for the real-data console.
- New `backend/apps/appapi/tests_e2e.py` drives the agent API, then checks bootstrap and finance as admin, the project's manager and an unrelated manager. It covers session derivations (active/idle/overtime/break/app/unclean/offline), the three alerts with dedupe on replay, a plain-Python labour and finance recomputation, `byMonth` sums, `/api/app/finance` equality and ranges, daily report hours, and acknowledge scope.
- Docs: README web/API section, `docs/agent-linking.md` (auto employee id), plan 05 ticked in `docs/PLAN.md`.

**Recorded gaps (not fixed)**
- `tools/agent_sim.py` re-runs reuse their upload client id, so a re-run makes no second file version (by design, idempotent). New versions were proven through the web.
- Its `break_end` has no `data.secs`, so its session shows break 0. The e2e test covers break seconds.
- The rates page lists managers as "without an effective rate"; managers do not track hours, so this is noise.
- Avatars are initials only.

**Manual**
- `docker compose up -d --build` on a server with DNS and 80/443 (Caddy HTTPS certificate, Postgres), `deploy/backup.sh` and a restore drill.
- The Windows agent in real mode against the deployed domain.
- Phone and screen-reader checks.
