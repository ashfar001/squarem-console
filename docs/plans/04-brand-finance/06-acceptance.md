# 04/06 — Acceptance

Plan folder: [`00-README.md`](00-README.md) · Model: Opus + Haiku · Prerequisites: 04/01–04/05 · Parallel with: none

## Decisions you need
All of M1–M12 as checked by the checklist — run `grep -E '^\| M' 00-README.md`.

## Read first
`00-README.md` acceptance checklist; `## Result` of slices 02–05; `README.md` (backend and web sections).

## Scope (files you own)
`docs/**`, `README.md`, `backend/apps/finance/tests_e2e.py`, `web/src/**` (fixes only; not `api.ts` or `auth.tsx`), `backend/apps/finance/**` (fixes only).

## Tasks
1. Write `backend/apps/finance/tests_e2e.py`: seed-like fixtures, then through the HTTP API as admin, manager A, manager B and a worker: the full flow (set rates → heartbeats incl. overtime → add expense with receipt → create/send invoice → partial payment → overdue/paid transitions) and assert totals equal an **independent plain-Python recomputation** inside the test; assert scoping and that manager payloads never contain `hourly_paise`, `labour_by_worker`, `missing_rate_workers`.
2. Write one evidence file per checklist row (`row-NN.md`: PASS/FAIL/MANUAL, exact command or screenshot names, real output). Visual QA: every new/changed route at 1280/768/390, light and dark, as admin and `manager1`, via the built-in browser or headless Chrome against `seed_demo` (backend on 8010, start/stop by PID, never pkill); keyboard run on the Add expense and Add payment modals; theme toggle with `localStorage` throwing for the theme key. Check logos in both themes, favicon present in `index.html`.
3. Fix issues found (web/src fixes only within the finance/brand code; record anything larger as a known gap). Verify `git diff --stat` shows no change under `agent/`, and that `npm run build`, backend tests and `flutter analyze && flutter test` (PATH includes `/Users/ashfar/Development/flutter/bin`) are green.
4. Update `README.md` (Finance section: roles, rates, definitions, CSV, seed accounts) and mark plan 04 built in `docs/PLAN.md`.

## Done when
All checklist rows have evidence; rows needing real devices or a human eye are MANUAL. Append `## Result`.

## Result

**STATUS: DONE** — rows 1–8 and 10 PASS; row 9 PASS for everything automatable, with a human design review against the reference, real phones and screen readers left MANUAL. Evidence: `/private/tmp/claude-501/-Users-ashfar-Development-squaremagent/a6d0e497-b54c-47c1-a014-e14d865f612f/scratchpad/evidence04/row-01.md … row-10.md`, plus logs and 126 screenshots in `evidence04/acceptance/`.

**Verification:** `manage.py test` gives 121 tests OK (1 new e2e test). `makemigrations --check` reports no changes. `npm run build` passes. `flutter analyze` reports no issues, and `flutter test` passes all 114 tests. `git diff --stat -- agent/` is empty.

**Smoke environment:** the server ran on 127.0.0.1:8010 using `scratchpad/s06/s06_settings.py`, with a `sqlite3 .backup` copy of `backend/db.sqlite3` plus `seed_demo` on that copy. It served `/api` and `web/dist` and was started and stopped by PID. The dev DB and the user's 8000/5174 servers were not touched; the 8000 runserver auto-reloaded on the backend source edits. The copy DB also got 3 extra heartbeats and a worker with no rate, so the 2026-10-01 rate change and the `labour_incomplete` path could be checked.

### What was added
- `backend/apps/finance/tests_e2e.py` covers the whole flow over HTTP: agent login, sessions and heartbeats with overtime; admin rates; manager budget; expenses with a receipt upload/download and the 400/413 rules; invoices going create → send → partial → overdue → paid, plus void; the M8 409/400 rejections; scoping for admin, manager A, manager B and a worker; key scans on the manager payloads; all four CSV kinds; and a late rate that clears `labour_incomplete`. It checks every total against a plain-Python recomputation (`fractions`/`decimal`, without importing `services`). A mutation check confirmed it fails when the overtime multiplier is wrong.
- Scratch scripts, not in the repo: `recompute_seed.py` (seed DB recomputation vs API), `api_checks.py`, `qa06.mjs` (grid, brand, states, loading, keyboard, theme, incomplete), `ui06.mjs`, `inv06.mjs`, `rates06.mjs`.

### Fixes made
- **Known gaps from 05, fixed:**
  - `BarChart` has a `formatValue` prop, and `money.ts` has `formatPaiseCompact`. The project chart axis now reads `₹1L … ₹5L` in place of scaled plain numbers.
  - `Meter` has a `hideNum` prop; the category list uses it.
  - `Table` has an `onRowClick` prop that ignores clicks on links and buttons. Clicking an Overview row now opens `/projects/<id>?tab=finance`.
  - `ErrorBanner` has an `action` prop; `finance/Notice.tsx` is now a thin wrapper over it.
  - The overtime multiplier is no longer hard-coded. `/api/worker-rates/` rows now carry `overtime_multiplier_pct` and `overtime_hourly_paise`, which `CostRates.tsx` uses. The shape assertion in `tests.py` was updated to match.
  - Invoice action buttons wrapped and were clipped at 1280. Actions now stay on one line, and Number + project and Issued + due are two-line cells. The table fits at 1280; at 768 the card scrolls horizontally inside itself, with no page scroll.
- **Found by this QA:**
  - At 768 px the 6-column KPI strips overlapped. Between 761 and 1180 px they now use 3 columns (`styles/components.css`).
  - The dark-theme logo image had `alt=""`, so the visible logo had no accessible name in dark mode. Both images now carry `alt="SQUAREM"`.
- **Docs:** `README.md` has a Finance section (roles, money, rates, labour formula, definitions, invoices, receipts, CSV, URLs, seed data) and a note on the SQUAREM look. `docs/PLAN.md` marks plan 04 as built. `web/src/ui/README.md` documents the new props.

### Remaining known gaps (recorded, not fixed)
- At 768 px the wide tables (Overview, Invoices) scroll inside their card. This is acceptable per `ui/README.md` but not ideal on tablets.
- At 390 px the monthly chart is legible only as a shape: the 12-month SVG is scaled down and the value labels are tiny. A phone variant (fewer months or a horizontal layout) would help.
- Zero-value labels (`₹0`) appear above empty months in the project chart.
- The seed's own heartbeats all fall after 2026-10-01, so `seed_demo` alone never exercises the rate change. The e2e test and the extra heartbeats on the copy DB cover it.
- MANUAL: a human design review against the approved reference, real iOS/Android phones, and screen readers.
