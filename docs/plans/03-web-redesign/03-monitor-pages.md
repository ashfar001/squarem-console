# 03/03 — Monitor pages

Plan folder: [`00-README.md`](00-README.md) · Model: Sonnet · Prerequisites: 03/02 · Parallel with: 03/04 (disjoint pages)

## Decisions you need
F6 (status mapping, chart, states), F8, F9, F11 (BarChart props, stat strip, alerts badge) — run `grep -E '^\| (F6|F8|F9|F11) ' 00-README.md`.

## Read first
`web/src/ui/README.md` and `web/src/ui/index.ts` (component API), `docs/plans/03-web-redesign/design/reference.html` (Login, Live, Hours screens), current `web/src/pages/{Login,Dashboard,Live,Hours,Alerts}.tsx`, `web/src/api.ts` (types, `hours()`).

## Scope (files you own)
`web/src/pages/{Login,Dashboard,Live,Hours,Alerts}.tsx`.

## Tasks
1. Rebuild each page with `ui/` components and tokens only (no hard-coded colours or px spacing, no legacy classes): `PageHeader`, `Card`, `Table`, `Pill`, `Stat`, `Field`, `Button`, `Skeleton`, `EmptyState`, `ErrorBanner`.
2. **Login:** centered card per reference, labelled fields, inline error, loading button; same submit logic.
3. **Dashboard:** `Stat` tiles + link tile to Live; **Live:** state Pills per F6, on-break badge, overtime column, 15 s refresh unchanged, skeleton on first load only (no flicker on refresh); **Alerts:** Pill tone by kind per F6, relative time with absolute time in `title`; **Hours:** filters row, `BarChart` of active vs overtime hours per group above the table, `h:mm` formatting in the table, CSV button and 92-day error as `ErrorBanner`.
4. Loading / empty / error states on every page. Do not change request shapes, polling or download logic.

## Done when
`cd web && npm run build` passes; in the built-in browser (backend `seed_demo` on port 8010, you start/stop it by PID) screenshot each page at 1280 and 390 px, light and dark, into the evidence folder named in the dispatch; none overflows horizontally. Append `## Result`.

## Result

Status: done. Login, Dashboard, Live, Hours, Alerts rebuilt on `ui/` components; request shapes, 15 s polling and CSV download unchanged. Live: stat strip computed client-side, F6 state Pills, dashed info "on break" Pill, skeleton on first load only (useFetch keeps data on refresh). Alerts: F6 tones, absolute time in `title`. Hours: filters card, BarChart (active vs overtime, decimals) above an `h:mm` table with a total row, 92-day/API error as ErrorBanner with retry, CSV error as warn banner. Dashboard: Live board link tile + stats.
Files: `web/src/pages/{Login,Dashboard,Live,Hours,Alerts}.tsx`, new `web/src/pages/monitorFmt.ts` (`hm` h:mm, `dec`). Screenshots (5 pages x 1280/390 x light/dark, 0 px horizontal overflow) in the evidence03/slice03 folder.
Notes: Login sets inline `gridTemplateColumns:minmax(0,380px)` + card `width:100%` because `.auth-page` grid overflowed 10 px at 390 px (fix belongs in layout.css `.auth-page`). Hours filters use `<div className="card filters ui">` (no Card prop-free wrapper needed). The Live project code links to `/projects` (no per-code route). `Field` has no `required` prop although the ui README implies one (Projects.tsx errors on it) and icon names `devices/files/projects/reports` used by slice 04 do not exist (`device/file/folder/report`); these are slice 04 build errors.
