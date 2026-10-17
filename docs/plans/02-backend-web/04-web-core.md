# 02/04 — Web shell, auth, live board, hours, alerts

Plan folder: [`00-README.md`](00-README.md) · Model: Sonnet · Prerequisites: 02/02 · Parallel with: 02/03

## Decisions you need
D1 (admin-only links), D2 (logout, 401), D4, D5, D6, D9 — run `grep -E '^\| (D1|D2|D4|D5|D6|D9) ' 00-README.md`.

## Read first
`web/src/{api,auth,App,main,useFetch}.ts*`, `web/src/index.css`, `web/src/pages/{Login,Dashboard}.tsx`, and the response shapes in `backend/apps/tracking/views.py` (live/hours/alerts as built by 02/02).

## Scope (files you own)
`web/src/api.ts`, `web/src/auth.tsx`, `web/src/App.tsx`, `web/src/main.tsx`, `web/src/index.css`, `web/src/useFetch.ts`, `web/src/pages/{Login,Dashboard,Live,Hours,Alerts}.tsx`, `web/src/routes.ts` (new; owns the route/nav table that 02/05 extends — export an array `{path, label, adminOnly, element}`; include placeholder entries for `files` and keep existing page routes).

## Tasks
1. **Auth.** `api.ts` sends `Token <key>`; on 401 clears token and redirects to `/login`; `logout()` calls `POST /api/auth/logout` then clears. Store `expires_at`. Sign-out button in the shell calls it.
2. **Nav by role.** Build the sidebar from `routes.ts`; hide `adminOnly` entries for managers (Workers, Devices). Default route is Live board.
3. **Live board** page: table from `/api/live`, state pill (active/idle/offline), break badge, today active and overtime hours, auto refresh every 15 s (clear interval on unmount), empty state.
4. **Hours** page: from/to date inputs (default last 7 days), group-by select (day/worker/project), table with active/idle/overtime/break hours and a top-apps cell, "Download CSV" link built with the current query that fetches with the token and saves the blob. Show the 400 message for >92 days.
5. **Alerts** page: list from `/api/alerts` with kind pill and relative time.
6. **Dashboard**: keep, add a link tile to Live board.
7. Mobile-width layout stays usable (existing media query).

## Done when
`cd web && npm run build` passes (tsc -b included). Smoke: run backend on port 8010 with `seed_demo`, `curl` the three endpoints with a token; do not kill processes you did not start. Append `## Result`.

## Result
Done. `cd web && npm run build` passes (tsc -b + vite build). Smoke on port 8010 (own server, stopped by PID): manager1 token -> /api/live, /api/hours (200; >92 days -> 400 "range must not exceed 92 days"), /api/alerts all return seeded data; logout 204.
- `api.ts`: expires_at storage, `clearSession`, `logout()` (POST then clear), 401 -> clear + `/login`, `downloadFile` (token fetch + blob save), `relTime`, Live/Hours/Alert types.
- `auth.tsx` stores `expires_at`, logout calls the API. `routes.ts` (new): `{path,label,adminOnly,element,nav?}` table; Files is a placeholder entry for 02/05; Workers/Devices adminOnly. `App.tsx` builds sidebar and routes from it, hides adminOnly for non-admins (direct URL redirects to /live), index redirects to Live board; Dashboard moved to `/dashboard`.
- New pages Live (15 s refresh, cleared on unmount), Hours (range, group, top apps, CSV, 400 shown), Alerts. Dashboard has a Live board link tile. CSS additions appended to `index.css`.
