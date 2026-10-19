# 05/03 — Frontend data layer and screens on the real API

Plan folder: [`00-README.md`](00-README.md) · Model: Sonnet · Prerequisites: 05/02 · Parallel with: 05/04

## Decisions you need
I1, I2, I3, I6, I7, I8 — run `grep -E '^\| (I1|I2|I3|I6|I7|I8) ' 00-README.md`.

## Read first
`web/src/data/{repository.ts,seed.ts,index.ts}`, `web/src/contracts/index.ts`, `web/src/features/auth/{session.ts,context.tsx}`, `web/src/app/App.tsx` (Login, Shell, Overview; long lines: use python slices), every `repository.update(` call (grep) in `web/src/features/*/routes.tsx` and `web/src/app/App.tsx`, `web/src/features/finance/domain.ts` and `activity/model.ts`, the finished endpoint list and sample payloads in `docs/plans/05-connect-deploy/02-app-api.md` `## Result`.

## Scope (files you own)
`web/src/**` (new `web/src/api/{client.ts,store.ts,actions.ts,types.ts}`; edits to data, auth, app, features, shared), `web/index.html`, `web/vite.config.ts` (add dev proxy `/api` and `/agent` to `http://127.0.0.1:8000`, overridable by `API_PROXY` env), `web/package.json` (no new runtime deps), `web/tools/verify-slice.sh` if the test set changes.

## Tasks
1. **Client + store (I8):** `client.ts` (fetch wrapper with token header, JSON/multipart, `ApiError{status,detail,errors}`, 401 → clear session and navigate to `/login`), `store.ts` exposing `useWorkspace()` (`data`, `loading`, `error`, `refresh()`), loaded by `GET /api/app/bootstrap`, 15 s polling only while a Live/Alerts/Sessions screen is mounted, `visibleProjects/scopedData` kept as thin pass-throughs so features compile, `actions.ts` with one async function per I3 endpoint returning the saved entity. Remove `repository`, `createSeed`, `squarem-demo-v1`, and the demo-state localStorage code (keep `seed.ts` only as a test fixture under `web/src/test/` if tests need it).
2. **Auth (I7):** Login posts to `/api/auth/login`; `squarem-session` stores `{token,expiresAt,user}`; context validates expiry locally and the server on boot via bootstrap; logout calls the API; remove prefilled credentials, "Explore demo workspace", "Reset demo data" and the demo notice text ("Local demo", "Fictional data…"); show server error text on bad credentials.
3. **Screens:** replace every `repository.update(...)` with the matching action + `refresh()`; show `saving` state and the server's `detail`/field errors inline in the existing style; add the loading mark (existing Loader) while the first bootstrap loads, and a full-page retry banner on failure. Replace `labourSegments`/`financeTotals` use with `data.finance` (project totals, `labourIncomplete`, no per-worker labour for managers), remove the 8h/day overtime math (use `session.overtimeSeconds`), replace `TODAY` with `data.today`, make the Overview week chart from real sessions (last 7 days active vs idle), the sidebar Alerts badge from unread alerts, "Outstanding" from `finance.totals.outstanding`. Keep validators for instant feedback.
4. **Files and receipts:** Files page gets "Upload file" (admin/manager; folder select, name, note, file ≤ 200 MB) calling `POST files`; version download uses an authenticated blob fetch (`Authorization` header) and saves with the original name; expense receipts upload as multipart, "View receipt" opens an authenticated blob URL (revoke after use); remove base64/data-URL storage.
5. **People/Devices/Rates:** People form includes password (admin/manager) or PIN (worker), employee id auto-number, reset password/PIN action; Devices shows owner/os/ip/last seen from the API; Rates append-only with history.
6. **Tests:** replace `repository.test.ts` with store/client tests using a mocked `fetch` (401 handling, error mapping, bootstrap load, action then refresh); adapt `*.test.ts` that depended on the demo seed to a small fixture in the new shape; remove tests for deleted client-side overtime/labour logic and add tests for the server-fed paths. `sh tools/verify-slice.sh` passes (typecheck, lint, build, vitest).

## Done when
`cd web && sh tools/verify-slice.sh` passes. Smoke against the real API: backend on a COPY of the dev DB with `seed_demo` on port 8010 (you start/stop it by PID), `API_PROXY=http://127.0.0.1:8010 npx vite --port 5190 --strictPort`, sign in as admin and manager1 in headless Chrome (or the built-in browser), open every route once with no console errors and no demo-store keys in `localStorage`; save screenshots to the evidence folder named in the dispatch. Append `## Result` (list every `repository.update` replaced and anything not wired).

## Result
STATUS: DONE. `cd web && sh tools/verify-slice.sh` passes: typecheck, lint, build, 37 vitest tests in 7 files. Smoke on a copy of the dev DB with `seed_demo` (backend :8010, vite :5190 via `API_PROXY`), both stopped by PID: admin and manager1 signed in, every route opened with no console errors, and `localStorage` held only `squarem-session` (plus the theme key when set). Screenshots are in `scratchpad/evidence05/slice03/`.

**New:** `web/src/api/{client,store,actions,types,index}.ts` and `web/src/test/fixture.ts`. `vite.config.ts` proxies `/api` and `/agent` to `API_PROXY` (default `http://127.0.0.1:8000`).
**Removed:** `web/src/data/*` (repository, seed, `squarem-demo-v1`, `uid`).
**Auth:** `AuthProvider` logs in against `/api/auth/login`, stores `{token, expiresAt, user}`, validates the session by bootstrap on boot, and signs out on 401, on expiry (checked every 10 s) and on logout (calls the API). Login has no prefilled credentials, demo button, reset or demo notice.
**Store:** `useWorkspace()` / `useData()` read `/api/app/bootstrap`. `usePolling()` re-reads every 15 s, only while Live/Sessions/Hours/Alerts is mounted. First-load failure shows a full-page retry banner. `visibleProjects` and `scopedData` are pass-throughs.

**`repository.update` calls replaced** (each now `await actions.x(...)` then `refreshWorkspace()`, button disabled while saving, server `detail` and field errors shown inline):
- Projects: save project, create project, team and allocations, folder template (`PUT` / `POST projects`), task create (`POST tasks`), task status and hours (`PATCH tasks`, hours commit on blur).
- Finance: expense create (JSON, or multipart with a receipt), invoice create and edit, invoice send, invoice cancel, payment.
- Activity: mark visible as read (`alerts/read`), acknowledge (`alerts/<id>/acknowledge`).
- Admin: add person, enable/disable person, reset PIN (workers) or password (managers) through `PATCH people`, add rate, approve/block device.

**Other changes:**
- Overview: the week chart is built from sessions (7 days active vs idle, This week / Last week). Outstanding comes from `finance.totals`. Date comes from `data.today`. The sidebar Alerts badge shows unread alerts. "New project" is admin only.
- Overtime is `session.overtimeSeconds` only. The client 8 h/day math (`labourSegments`, `TODAY`) is gone, and finance totals are summed from `data.finance.projects`. The finance monthly chart now shows invoiced vs expenses, since labour is not available by month.
- Files: Upload file (admin and manager; project, folder, name, note, file ≤ 200 MB checked client-side). Version download is an authenticated blob fetch saved under the server file name. Receipts upload as multipart. View receipt opens an authenticated blob URL and revokes it after 60 s. No base64 storage.
- People: password (manager, min 8) or PIN (worker, 4–8 digits), employee id optional and auto-numbered, reset action. Invoice number is optional (server auto-numbers). Devices show owner, OS, IP and last seen with time.
- Help content and copy no longer mention demo data.

**Not wired / notes**
- Avatars: initials-colour avatars only. The `avatar` URL is not rendered.
- `web/tests/e2e/*.spec.ts` (Playwright, not run by verify-slice) still assume the old demo login and are stale. They are outside this slice's `src/**` scope and need a rewrite against a live backend.
- The finance month chart shows expenses only (no per-month labour), and there is no date-range picker, so finance uses the server default range (FY start to today).
- Worker-only fields (daily-report creation) stay agent-only, as decided in I3.
