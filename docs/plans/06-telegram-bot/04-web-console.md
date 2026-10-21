# 06/04 — Web console: expense approvals, site visits, People and Telegram pages

Plan folder: [`00-README.md`](00-README.md) · Model: Sonnet · Prerequisites: 06/01 · Parallel with: 06/02, 06/03

## Decisions you need
T5, T7, T11 — run `grep -E '^\| (T5|T7|T11) ' 00-README.md`. UI conventions: plan 03/04 (`web/src/ui/README.md`) and the existing SQUAREM console in `web/src`.

## Read first
`docs/plans/06-telegram-bot/01-schema-approvals-api.md` `## Result` (payload samples), `web/src/contracts/index.ts`, `web/src/api/{client,actions,store,types}.ts`, `web/src/app/App.tsx` (nav and route table; long lines, print with python slices), `web/src/features/finance/routes.tsx` (Expenses tab), `web/src/features/admin/routes.tsx` (People), `web/src/features/activity/routes.tsx` (Hours table), `web/src/shared/components.tsx`.

## Scope (files you own)
`web/src/**` (new `web/src/features/visits/{routes.tsx,model.ts,styles.css,model.test.ts}`, `web/src/features/admin/telegram.tsx`; edits to contracts, api, app nav and routes, finance expenses, admin People, activity Hours), `web/tools/verify-slice.sh` only if the test list changes.

## Tasks
1. **Contracts and API layer:** extend `Expense` with `status`, `source`, `submittedBy`, `submittedByName`, `decidedBy`, `decidedAt`, `rejectReason`; add `SiteVisit`, `SiteVisitPhoto`, `TelegramStatus` types and `Workspace.siteVisits`/`telegram`; person gets `telegram`; actions: `approveExpense`, `rejectExpense`, `approveVisit`, `rejectVisit`, `createTelegramCode`, `unlinkTelegram`, `sendTelegramTest`, `downloadVisitPhoto` (authenticated blob), per the sample payloads.
2. **Expenses (T7):** add Status pill (Pending warn, Approved ok, Rejected danger), a status filter (All/Pending/Approved/Rejected, default All), a "Telegram" badge for `source='telegram'`, "Submitted by" column, Approve and Reject buttons for admins and managers of that project (Reject opens a small dialog with a required reason; buttons hidden for the submitter and for workers; errors from the server shown inline); Finance overview gets a "Pending approval ₹X (N)" chip linking to the Pending filter; the expense export includes status and submitter.
3. **Site visits (T5, T11):** new **Site visits** page in the Work group (admin/manager): filters (worker, project, status, date range), table (worker, project, purpose, start–end, duration, place/map link `https://www.google.com/maps?q=<lat>,<lng>`, status pill, photos count), details drawer/modal with notes and photo thumbnails (authenticated fetch), Approve/Reject (reason required), `needs_review` badge; XLSX export like the other pages. Hours report table gets a "Site hours" column from the new `site_secs` field.
4. **People (T2, T11):** Telegram column per person (`Linked @name · last seen` / `Not linked`), **Generate link code** button (dialog shows the code and the t.me link once with Copy buttons and the expiry; closing hides it permanently), **Unlink** with confirm; visible to admins for everyone and managers for their workers.
5. **Telegram admin page (T11):** admin-only page under Admin: bot configured (yes/no, plain text), bot username, webhook set (yes/no), group linked, outbox counts queued/sent/failed, **Send test message** button (disabled with a hint if the admin's own account is not linked), clear "not configured" state explaining the env vars (no secrets displayed).
6. **Tests and polish:** vitest for the new models/filters/permission helpers and API actions with mocked fetch; typecheck, lint and build clean; loading, empty and error states on the new pages; light and dark; mobile layout; sidebar badge for pending approvals (expenses + visits) for managers/admins.

## Done when
`cd web && sh tools/verify-slice.sh` passes. Smoke: backend on a COPY of the dev DB (`seed_demo`, run the slice 01 migrations) on port 8010 and vite on 5190 with `API_PROXY`, both started/stopped by PID; with headless Chrome sign in as admin and manager1 and screenshot the new/changed pages (Expenses with statuses, Site visits, People with the code dialog, Telegram page) at 1280 and 390 px, light and dark, into `/private/tmp/claude-501/-Users-ashfar-Development-squaremagent/a6d0e497-b54c-47c1-a014-e14d865f612f/scratchpad/evidence06/slice04/`. Append `## Result`.

## Result
Status: DONE. `cd web && sh tools/verify-slice.sh`: typecheck, lint, build clean; vitest 56 tests in 8 files pass (new: `features/visits/model.test.ts` 10, plan 06 actions in `api/api.test.ts` 5, pending totals in `finance/domain.test.ts` 1).

- Contracts/API: `Expense` approval fields (`ExpenseInput` for creates), `SiteVisit`, `SiteVisitPhoto`, `TelegramStatus`, `TelegramCode`, `Person.telegram`, `Workspace.siteVisits/telegram`, finance rows `pendingExpensesPaise/Count`. Actions `approveExpense`, `rejectExpense`, `approveVisit`, `rejectVisit` (return entity + `already`), `createTelegramCode`, `unlinkTelegram` (new `del` client helper), `sendTelegramTest`, `downloadVisitPhoto` (token blob).
- Expenses (Finance tab): status pill, status filter (All/Pending/Approved/Rejected, default All, pending count), Telegram badge, Submitted by, Approve/Reject (reject dialog `shared/decision.tsx`, required reason, server errors inline; buttons only where `canDecide`: admin, or manager of the project, never the submitter), "Pending approval ₹X (N)" chip on the finance page (range aware, click opens the Pending filter), XLSX export adds status/source/submitter/decider/reason, new categories in the form, expense totals labelled approved.
- Site visits page `/site-visits` (nav group "Work", admin and manager): filters (search, worker, project, status, dates), table, detail modal with notes and authenticated photo thumbnails (click opens full image), map link, needs-review badge, approve/reject, XLSX export, stat cards. Sidebar badges: pending visits on Site visits, pending expenses on Finance (only counts what the viewer can decide).
- People: Telegram column, Generate link code dialog (code and t.me link once, Copy buttons, expiry; closing discards it), Unlink with confirm.
- Telegram admin page `/telegram` (Administration): configured/username/webhook/group/outbox, Send test message (disabled with a hint when the admin is not linked), not-configured explanation listing env var names only.
- Hours: each row of the Hours breakdown shows "Site hours" and the header the total.
- Evidence: 56 screenshots (admin and manager1, 1280 and 390 px, light and dark) in `scratchpad/evidence06/slice04/`; zero console errors. Smoke ran on a DB copy (8010) with vite on 5190, stopped by PID.

Not wired / notes:
- Hours "Site hours" is computed from bootstrap `siteVisits` (approved, last 90 days or open/pending) per the selected grouping and filters, because the web Hours page is built from bootstrap sessions, not `/api/hours`; the JSON `site_secs` field is therefore not consumed.
- Site visits filtering is client-side over the bootstrap window (90 days); no `/site-visits` query calls from the web.
- People and Telegram pages stay admin-only in the console (existing `adminOnly` route guard), so managers do not reach the People page; `canManageTelegram` implements the manager-for-own-workers rule for when that page opens up.
- The Overview "On your radar" panel is unchanged.
