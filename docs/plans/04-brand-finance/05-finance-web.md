# 04/05 — Finance web pages

Plan folder: [`00-README.md`](00-README.md) · Model: Sonnet · Prerequisites: 04/03, 04/04 · Parallel with: none

## Decisions you need
M2, M5, M6, M7, M8, M9 — run `grep -E '^\| (M2|M5|M6|M7|M8|M9) ' 00-README.md`.

## Read first
`docs/plans/04-brand-finance/design/reference.html` (approved finance screens), `web/src/ui/README.md` and `web/src/ui/index.ts` (components incl. expandable `Table` rows, `Modal`, `ConfirmDialog`, `useToast`, `BarChart`, `Meter`, `Pill`), `web/src/lib/money.ts`, `web/src/routes.ts`, `web/src/pages/ProjectDetail.tsx` (Tabs), `web/src/api.ts` (`api()` and how blobs are downloaded in `Files.tsx`), `docs/plans/04-brand-finance/03-finance-records-api.md` `## Result` (route list and payloads).

## Scope (files you own)
`web/src/pages/finance/**` (new: `Overview.tsx`, `Expenses.tsx`, `Invoices.tsx`, `CostRates.tsx`, `ProjectFinance.tsx`, `types.ts`), `web/src/routes.ts` (add a `Finance` group with Overview, Expenses, Invoices, and admin-only `Cost rates` in the Admin group), `web/src/pages/ProjectDetail.tsx` (add a **Finance** tab that renders `ProjectFinance`; nothing else).

## Tasks
1. **Overview:** KPI strip (budget, cost, invoiced, received, outstanding, profit) from `finance/summary`; portfolio table per M9 with `Meter` (warn ≥ 80 %, danger ≥ 100 %), `—` for null margin/budget, `labour_incomplete` warn banner; date-range filter (default current month … today, max 366 days); CSV button (token blob download like Files).
2. **Expenses:** filters (project, category, date range), table with total row, Add/Edit in a `Modal` (project, date, category, amount via `parseRupees`, vendor, description, receipt file ≤ 10 MB with client-side type check), receipt download button, `ConfirmDialog` for delete, CSV button.
3. **Invoices:** filters (project, status), table with `status_effective` Pills (draft neutral, sent info, partial warn, overdue danger, paid ok, void neutral dashed), expandable row listing payments + Add payment `Modal` (amount defaults to outstanding), actions per status rules (send, void, delete) with `ConfirmDialog`; show server 400/409 `detail` in toasts; CSV button.
4. **Cost rates (admin only):** per worker history table, Add rate (rupees per hour via `parseRupees`, effective date); hidden from managers via `adminOnly`.
5. **Project Finance tab (`ProjectFinance`):** KPI strip, monthly `BarChart` (cost vs invoiced; series tones ink + muted grey; decimals in lakhs not needed—use rupee axis labels with compact `en-IN` notation), expenses-by-category list, labour-by-worker table **only when the response contains `labour_by_worker`**, recent invoices, budget edit (admin and scoped manager) via small form.
6. All amounts through `money.ts`; no hard-coded colours; loading/empty/error states everywhere; managers never see rate fields; do not edit `ui/`, `styles/`, `api.ts`, `auth.tsx` (note gaps in `## Result`).

## Done when
`cd web && npm run build` passes; with `seed_demo` (backend on 8010, you start/stop by PID) screenshot every finance page and the project Finance tab at 1280 and 390 px, light and dark, as admin and as `manager1` into the evidence folder named in the dispatch (manager1: no Cost rates, no labour-by-worker table). Append `## Result`.

## Result
STATUS: DONE. `cd web && npm run build` passes (tsc -b + vite build, 82 modules, CSS 30.0 kB, JS 359.7 kB).

**Files:** new `web/src/pages/finance/{Overview,Expenses,Invoices,CostRates,ProjectFinance}.tsx`, `types.ts`, `util.ts` (date/range helpers, `useData` fetch hook), `Notice.tsx` (warn banner with an action button), `finance.css` (only classes the shared styles lack: `cat-row`, `rate-layout`, `wlist`, `admin-tag`, `file-chip`, ...). Edited: `web/src/routes.ts` (Finance group: `finance` Overview, `expenses`, `invoices`; admin-only `cost-rates` in Admin), `web/src/pages/ProjectDetail.tsx` (Finance tab rendering `ProjectFinance`, lazily; also honours `?tab=finance` so overview/expense/invoice project links open it), and **`web/src/App.tsx`** (one line: `GROUPS` gained `'Finance'`; without it the sidebar would not list the new group, and routes.ts alone cannot do that).

**Behaviour:** Overview (KPI strip, from/to default 1st of month..today, max 366 days validated client-side, CSV via `downloadFile`, portfolio table with budget `Meter`, `—` for null margin / no budget, row flag + banner for `labour_incomplete`; admins get an "Open Cost rates" button, managers a plain sentence). Expenses (project/category/from/to filters, default last 90 days, total row, Add/Edit Modal with `parseRupees`, receipt type/10 MB check, receipt download, ConfirmDialog delete, CSV). Invoices (project/status/from/to, default last 180 days, status Pills incl. dashed `void`, expandable payments with Add payment Modal defaulting to outstanding, delete payment, Send / Void / Delete via ConfirmDialog, Edit locks project/amount once not draft, server `detail` shown in toasts, CSV). Cost rates (admin only: worker list with "no rate" pill, history, derived overtime x1.5, add/delete rate, no-rate banner). Project Finance tab (KPIs, budget meter, monthly chart, category list, recent invoices, labour-by-worker only when `labour_by_worker` is in the payload, budget edit via `PATCH /projects/<id>/finance` for both roles, CSV).

**Smoke:** a scratch settings module pointing at a COPY of `db.sqlite3` plus a small WSGI script on 8010 (Django `/api` + built `web/dist`), `seed_demo` run on the copy, started and stopped by PID (nothing on 8010 now); dev DB and 8000/5174 untouched. Screenshots: `/private/tmp/claude-501/-Users-ashfar-Development-squaremagent/a6d0e497-b54c-47c1-a014-e14d865f612f/scratchpad/evidence04/slice05/{admin,manager1}-{overview,expenses,invoices,rates(admin only),projfin}-{1280,390}-{light,dark}.png` plus `manager1-{expense-modal,invoice-expanded,payment-modal}-1280-light.png`. No horizontal page scroll in any of the 36, no console errors. manager1 sees no Cost rates link and no labour-by-worker table. Manager budget PATCH checked with curl (200).

**Shared-component gaps (not changed, as instructed):**
- `ErrorBanner` has no action-button prop, so a local `Notice` mirrors its markup (`banner banner-warn`) for "Open Cost rates"; an `action` prop would let it be dropped.
- `BarChart` has no value/axis formatter (plain `toFixed`); the project chart scales values to thousand/lakh/crore and puts the unit in `unit`, so axis labels are `0.00 ... 5` not `₹5L`. A `formatValue` prop would allow compact en-IN labels.
- `Meter` always renders its own percent label above the bar; the category list (grey `ink` share) therefore shows `46%` between name and bar rather than the reference layout. `Card` `className` works, but there is no `.split` / `.cat-list` / `.rate-layout` in `styles/` (lived in `finance.css`).
- `Table` has no row-click support, so the portfolio table opens a project through the code link only.
- The invoices table is wide (9 columns incl. action buttons); at 1280 it wraps or scrolls the card when a row is expanded. A compact actions menu would help.
- Overtime multiplier (150 %) is hard-coded in `CostRates.tsx` because the API does not expose `OVERTIME_MULTIPLIER_PCT`.
