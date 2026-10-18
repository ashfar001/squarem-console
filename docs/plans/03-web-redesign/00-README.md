# 03 — Web console redesign

Master plan: [`../../PLAN.md`](../../PLAN.md) · Builds on: [02 Backend, web and agent wiring](../02-backend-web/00-README.md) (all `web/src` pages, routes and API shapes)

## Goal
- Managers and admins get a polished, consistent console: one design language, light and dark, usable on a phone.
- The design is drawn first in the side canvas (an Artifact page) and approved by the user; the React pages are then built to match it.
- Behaviour, routes, roles and API calls stay exactly as plan 02 left them.

## Decisions (already made; do not revisit)
| # | Decision |
| --- | --- |
| F1 | **Reference in the side canvas.** Slice 01 produces `docs/plans/03-web-redesign/design/reference.html`, one self-contained HTML file (inline CSS and SVG, no external scripts or fonts) with: design tokens, a component sheet (every F4 component in all states), and these screens in light and dark at desktop 1280 px and phone 390 px: Login, Live board, Hours, Projects list, Project detail, Files. `/run-plan` publishes it with the Artifact tool and **stops for the user's approval** before slices 02–05 start; change requests go back to slice 01. |
| F2 | **Scope.** `web/` only. No backend, API, route or permission changes and no new pages. Every existing page in `web/src/routes.ts` is restyled. |
| F3 | **Tokens.** `web/src/styles/tokens.css` defines CSS variables: colour roles (`--bg --surface --surface-2 --border --text --text-muted --accent --accent-text --danger --warn --ok`, each with a `-soft` tint), 4 px spacing scale `--sp-1…--sp-8`, type scale `--fs-xs…--fs-2xl`, radii `--r-sm/md/lg`, shadows `--shadow-1/2`. Dark values apply under `@media (prefers-color-scheme: dark)` when `<html>` has no `data-theme`, and under `[data-theme="dark"]`; `[data-theme="light"]` forces light. A theme toggle (system / light / dark) in the shell persists to `localStorage` inside try/catch and works if storage throws. |
| F4 | **Components** in `web/src/ui/` (one file each, named exports, no UI library): `Button` (primary / secondary / ghost / danger, sizes sm/md, loading), `Input`, `Select`, `Field` (label + hint + error), `Card`, `PageHeader` (title, subtitle, actions), `Table` (sticky header, row hover, caption, empty and loading states), `Pill` (tone: ok / warn / danger / neutral / info), `Tabs`, `Modal` (focus trap, Esc closes, returns focus), `ConfirmDialog`, `Toast` + `useToast`, `EmptyState`, `Skeleton`, `Stat` (number + label + trend text), `BarChart` (inline SVG, props `{data:{label,value}[], unit}`), `ErrorBanner`. Barrel export `web/src/ui/index.ts`. |
| F5 | **Shell.** Sidebar 240 px, collapsible to 64 px (icons only, tooltip labels); collapsed state remembered like the theme. At ≤ 760 px the sidebar becomes a top bar with a drawer. Sidebar groups: Monitor (Live, Hours, Alerts), Work (Projects, Files, Reports, Sessions), Admin (Workers, Devices; hidden for managers exactly as `routes.ts` `adminOnly` does today). User menu: name, role pill, theme toggle, Sign out (calls the existing `logout`). |
| F6 | **Data display.** Status mapping is fixed: live state active=ok, idle=warn, offline=neutral; device approved=ok, pending=warn, blocked=danger; alert kinds admin_exit and admin_exit_failed=danger, unclean_session and overrun=warn, agent_restarted=neutral. Hours are shown as `h:mm` in tables and decimals only in charts. Hours page gets a `BarChart` of active vs overtime hours per group above its table. Every list page shows Skeleton while loading, EmptyState when empty, ErrorBanner on failure, and keeps its existing filters and CSV download. |
| F7 | **Icons and fonts.** About 20 inline SVG icons in `web/src/ui/icons.tsx` (24 px grid, `currentColor`, `aria-hidden`). System font stack only; no web fonts, no icon or chart packages. |
| F8 | **Accessibility.** WCAG AA contrast for text and pills in both themes, visible 2 px focus ring on every interactive element, form controls always labelled, tables have captions, toasts use `aria-live="polite"`, modals trap focus, `prefers-reduced-motion` disables transitions. Touch targets ≥ 40 px at ≤ 760 px. |
| F9 | **Behaviour frozen.** Auth, 401 redirect, token handling, role hiding, the 15 s Live refresh, CSV download, admin-only controls and all request shapes in `web/src/api.ts` are unchanged. Pages keep their file names and exports under `web/src/pages/`. |
| F10 | **Verification.** `cd web && npm run build` passes. Visual QA with the built-in browser against seeded data (`seed_demo`, backend on port 8010, `npm run dev` proxy target adjusted by env var only): screenshots of every route at 1280, 768 and 390 px in light and dark, saved under the scratchpad evidence folder, compared with the approved reference. No new test runner or dependency may be added. |
| F11 | **Design review answers (approved reference).** (a) `--border-soft` is added to the F3 token list. (b) `BarChart` props are `{series:{name,tone:'accent'|'warn'}[], data:{label,values:number[]}[], unit}` so grouped bars (active + overtime) work; values are drawn to one shared scale. (c) Dashboard stays a route (`/dashboard`, reachable from a Live board link) but is not in the sidebar groups. (d) Add token `--danger-text` (#ffffff light, equals `--bg` dark) used by the danger button label. (e) Approved additions that only use data the API already returns: Live board stat strip (computed client-side from `/api/live` rows), project budget meter with an "over budget" Pill at ≥ 100%, a breadcrumb on Project detail, and an Alerts count badge in the sidebar (count of `/api/alerts?limit=100`, shown as `99+` above 99, refreshed every 60 s and on route change; hidden when 0 or when the request fails). (f) Overtime series uses chart token `--chart-warn` (light #b86e00, dark #efb456), checked ≥ 3:1 against `--surface`. The source of truth for every value is `design/reference.html`. |

## Status
- [x] 01 — Design reference in the side canvas
- [x] 02 — Design system foundation and app shell
- [x] 03 — Monitor pages (Login, Dashboard, Live, Hours, Alerts)
- [x] 04 — Work and admin pages (Projects, Project detail, Files, Reports, Sessions, Workers, Devices) (gated while 03/03 in flight; Files shows versions in a card, not inline rows, because Table has no expandable rows)
- [x] 05 — Polish and acceptance (Files now uses expandable Table rows; see 05 Result for known gaps)

## Dependencies and parallel tracks
| Slice | Prerequisites | Parallel with | Model | Files touched |
| --- | --- | --- | --- | --- |
| 01 | none (ends with user approval) | none | Opus | `docs/plans/03-web-redesign/design/**` |
| 02 | 01 approved | none | Sonnet | `web/src/styles/**`, `web/src/ui/**`, `web/src/index.css`, `web/src/App.tsx`, `web/src/main.tsx`, `web/src/routes.ts` (nav metadata only: add `icon`, `group`) |
| 03 | 02 | 04 | Sonnet | `web/src/pages/{Login,Dashboard,Live,Hours,Alerts}.tsx` |
| 04 | 02 | 03 | Sonnet | `web/src/pages/{Projects,ProjectDetail,Files,Reports,Sessions,Workers,Devices}.tsx` |
| 05 | 03, 04 | none | Opus + Haiku | `web/src/**` (fixes only), `docs/**`, `README.md` |

**Rules for every slice:** work only in the Files touched globs; use only tokens and components from F3/F4 (no hard-coded colours or px spacing outside `styles/` and `ui/`); no new npm packages; keep `npm run build` green; do not change `web/src/api.ts` or `web/src/auth.tsx`; smoke servers on port 8010 only and never kill processes you did not start; append `## Result` to your slice file.

## Acceptance checklist
- [x] The reference page was published in the side canvas and the user approved it before implementation.
- [x] All routes in `routes.ts` render with the new shell, tokens and components; no page still uses the old `index.css` classes.
- [x] Light, dark and system theme work and survive reload; the toggle works when `localStorage` throws. (Known gap: if *every* storage call throws, frozen `auth.tsx`/`api.ts` crash the app before the shell renders.)
- [x] At 390 px every page is usable with no horizontal page scroll (tables scroll inside their card) and the drawer navigation works. (Headless Chrome; real phones MANUAL.)
- [x] Sidebar groups and admin-only hiding match F5; collapsing and the user menu work.
- [x] Live, Hours, Alerts, Projects, Workers, Devices and Files show loading, empty and error states.
- [x] Hours page shows the bar chart and CSV download still works.
- [x] Keyboard-only run: tab order, visible focus, modal focus trap and Esc work on ConfirmDialog and Modal.
- [x] Screenshots of every route at 1280 / 768 / 390 in light and dark exist and match the reference; `npm run build` is green; `git diff` shows no change under `backend/`, `agent/`, `web/src/api.ts` or `web/src/auth.tsx`.
