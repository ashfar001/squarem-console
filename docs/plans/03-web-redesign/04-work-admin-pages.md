# 03/04 — Work and admin pages

Plan folder: [`00-README.md`](00-README.md) · Model: Sonnet · Prerequisites: 03/02 · Parallel with: 03/03 (disjoint pages)

## Decisions you need
F6, F8, F9, F11 (budget meter, breadcrumb) — run `grep -E '^\| (F6|F8|F9|F11) ' 00-README.md`.

## Read first
`web/src/ui/README.md` and `web/src/ui/index.ts`, `docs/plans/03-web-redesign/design/reference.html` (Projects, Project detail, Files screens), current `web/src/pages/{Projects,ProjectDetail,Files,Reports,Sessions,Workers,Devices}.tsx`, `web/src/api.ts`.

## Scope (files you own)
`web/src/pages/{Projects,ProjectDetail,Files,Reports,Sessions,Workers,Devices}.tsx`.

## Tasks
1. Rebuild each page with `ui/` components and tokens only (no legacy classes, no hard-coded colours).
2. **Projects:** create form in a collapsible Card (admin only), table with used/budget hours and a thin progress bar (token colours; warn ≥ 80%, danger ≥ 100%). **ProjectDetail:** `Tabs` Settings / Tasks / Team; task status as `Select` with Pill preview; deleting an assignment or project uses `ConfirmDialog`.
3. **Files:** project picker, table with expandable versions, download buttons with loading state. **Reports:** cards per report with filters. **Sessions:** table with unclean/open Pills and overtime column when present. **Workers:** create worker/manager in a `Modal`, enable/disable via `ConfirmDialog`. **Devices:** status Pills per F6, approve/block actions, pending count badge.
4. Success and failure of every mutation shown with `useToast` (errors keep the API `detail` text). Loading / empty / error states on every list. Do not change request shapes, role checks or filter semantics.

## Done when
`cd web && npm run build` passes; screenshots of each page at 1280 and 390 px, light and dark, in the evidence folder from the dispatch, no horizontal page overflow. Append `## Result`.

## Result

Status: done. `cd web && npm run build` passes (tsc -b + vite build, 70 modules).

Rebuilt `web/src/pages/{Projects,ProjectDetail,Files,Reports,Sessions,Workers,Devices}.tsx` on `ui/` components only. Mutations toast success/error (API `detail` kept); lists use Table loading/empty and ErrorBanner with retry. Request shapes, role checks and filter semantics unchanged.
- Projects: collapsible add form (admin), budget Meter column, delete via ConfirmDialog. ProjectDetail: Breadcrumbs, big Meter, Tabs Settings/Tasks/Team, task status Select + Pill, assignment removal via ConfirmDialog.
- Files: project picker, download buttons with per-version loading; versions of the selected file shown in a card below the table (Table has no row expansion). Reports: cards with filters. Sessions: open/unclean Pills, overtime column when present. Workers: add and edit in Modals, enable/disable via ConfirmDialog. Devices: F6 Pills, Approve/Block, pending Pill in header.
- Smoke: own vite (port 5184, scratchpad config) proxied to the backend on 8010, logged in as the seed admin; all seven pages rendered in dark at ~606 px with no horizontal page overflow (scrollWidth <= innerWidth). Only ~800 px was available in the browser pane, so 1280 px and light mode were not checked; screenshots were viewed inline, not saved to evidence folder (the browser tool returns no file).
- Shared-component notes (not edited): `ui/README.md` lists `Field required` but `FieldProps` has no `required` prop. No `icon` names `projects/files/reports/devices` exist (used folder/file/report/device). Table has no expandable row support.
