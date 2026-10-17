# 02/05 — Web reports, files, projects, workers, devices

Plan folder: [`00-README.md`](00-README.md) · Model: Sonnet · Prerequisites: 02/04 · Parallel with: 02/03

## Decisions you need
D1, D7, D9 — run `grep -E '^\| (D1|D7|D9) ' 00-README.md`.

## Read first
`web/src/routes.ts` (owned by 02/04; you only change the entries listed below), `web/src/api.ts`, existing `web/src/pages/{Projects,ProjectDetail,Workers,Devices,Sessions,Reports}.tsx`, and `backend/apps/files/views.py`.

## Scope (files you own)
`web/src/pages/{Projects,ProjectDetail,Workers,Devices,Sessions,Reports,Files}.tsx`, `web/src/routes.ts` (only: replace the Files placeholder element).

## Tasks
1. **Files** page: project picker (from `/api/projects/`), table of files with latest version/size/checked-out-by, expandable versions list, download button using the token (blob fetch of `/api/files/versions/<id>/download`).
2. **Projects**: create form and delete are admin-only (read role from `useAuth`); list shows managers and used/budget hours.
3. **ProjectDetail**: add overrun mode select, main file, folder template (one subfolder per line) and — admin only — a managers multi-select; save via PATCH `/api/projects/<id>/`. Keep tasks/team editing for managers on their projects.
4. **Workers**: admin-only page: list/create/disable as now, plus create manager (role select, username + password for managers; PIN for workers) and edit name/PIN reset.
5. **Devices**: unchanged behaviour; show an "awaiting approval" count badge.
6. **Reports**: filters worker/date range, show task status changes and notes; **Sessions**: filter by worker/project and show overtime hours column when the API returns it, `unclean` badge.
7. Show API errors (including 403/404 detail) inline instead of failing silently.

## Done when
`cd web && npm run build` passes. Append `## Result`.

## Result
Done. `cd web && npm run build` passes (tsc -b + vite build). Not smoke-tested against a running backend.
- New `Files.tsx` (project picker, versions list, blob download via `downloadFile`); `routes.ts` Files placeholder replaced (unused Placeholder removed).
- Projects: create/delete admin-only, managers + used/budget columns. ProjectDetail: settings form (overrun mode, main file, folder template, admin-only managers multi-select) via PATCH; inline errors on all mutations.
- Workers: admin-only guard, manager/worker create (password vs PIN), edit name/PIN/password reset. Devices: awaiting-approval badge. Sessions: worker/project filters, `unclean` pill, overtime column shown only when API returns `overtime_secs` (it does not yet). Reports: worker filter + client-side date range, task status/notes.
- Caveats: `api.ts` is out of scope, so `managers`/`folder_template`/`main_file` types are declared locally. Manager names fall back to `#id` for a manager viewer because `/workers/` is scoped to workers.
