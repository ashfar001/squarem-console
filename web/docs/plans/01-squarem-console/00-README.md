# 01 — SQUAREM office console

Master plan: `docs/PLAN.md` (to be registered after approval) · Builds on: none; empty workspace.

**Approved for local frontend implementation by the user. Plan 00 resolves to this plan’s 00-README.md.**

## Goal
- Give admins and project managers a simple, professional console for reviewing office activity, project delivery and finances.
- Design and implement every requested web area as a responsive, interactive prototype with representative data and testable business rules.
- Make role visibility, financial calculations, navigation and everyday workflows concrete enough to review before production integration.

## Brief
- **Users:** admins manage the whole company; managers manage assigned projects and their finances without access to individual cost rates. Workers use the PC agent, never the website.
- **In scope:** sign-in demonstration; live board; reports; alerts; projects, tasks, teams and folder templates; file versions; daily reports; sessions; people; devices; dated cost rates; expenses, invoices, payments and company finance overview; downloads; light/dark and mobile layouts.
- **Out of scope — later:** production authentication and authorization, database/backend, real PC agent and CAD integration, actual file backup or device control, payment processing, tax/GST accounting, deployment and third-party accounts. Prototype interfaces must not imply these systems are connected.
- **Builds on:** no repository, public APIs, migrations, agent definitions, verification script or earlier plans were found. Establish those needed for the prototype in slice 01.

## Main product areas
| Area | Purpose |
| --- | --- |
| Overview | Orient users with activity, budget, money owed and attention items. |
| Live board | See each visible worker's project/task, activity, lunch break and hours today. |
| Hours and sessions | Filter and chart tracked time; inspect individual session history; download reports. |
| Alerts | Review agent closure, unexpected session end and exceeded-allocation events. |
| Projects | Manage project identity, client, hour budgets, tasks, team allocations, managers and folder templates. |
| Files and daily reports | Browse version history and editing indicators; read workers' daily updates. |
| Finance | Review company/project totals and monthly trends; manage expenses, invoices and payments. |
| Administration | Manage people, device approval/blocking and dated cost rates. |

## Decisions (approved for frontend execution)
| # | Decision |
| --- | --- |
| S1 | **Delivery boundary.** Build a browser UI prototype with simulated agent data and local demo persistence. Clearly label demo mode. Real credentials, devices, uploads, backups and payments are outside this plan. |
| S2 | **Implementation.** React, TypeScript and Vite; React Router; CSS design tokens; Vitest for domain rules and Playwright for main browser flows; SheetJS for real `.xlsx` downloads. Pin compatible dependencies during setup. A typed repository interface isolates local data from future APIs. No API routes, HTTP status contract or database migrations in this plan. |
| S3 | **Access.** Roles are `admin`, `manager`, `worker`. Only admin/manager can enter the console. Admin sees all projects; managers see assigned projects across all screens, searches and exports. Company-wide comparison, People, Devices and Cost rates are admin-only. Managers may edit assigned project tasks/team and financial records, but not manager assignments or cost rates. Individual rates and person-level labour cost never enter manager-facing view models or exports; aggregate project labour is visible. Demo filtering is not a production security boundary. |
| S4 | **Sign-in.** Username/password demonstration uses published fictional credentials only. Reject invalid credentials, prevent worker console sign-in, expire sessions 12 hours after sign-in, clear session on logout, and preserve a safe intended internal route. Provide a demo role switch through logout/sign-in. Future production authentication must enforce the same rules server-side; no Clerk requirement is inferred from another project's skill examples. |
| S5 | **Navigation and design.** Desktop sidebar: Overview, Live board, Projects, Hours report, Sessions, Files, Daily reports, Alerts, Finance, then admin-only People, Devices, Cost rates. Project workspace tabs: Overview, Tasks, Team, Files, Daily reports, Finance, Settings. Mobile uses a labelled navigation drawer and stacked summaries. Black/white SQUAREM identity, square m mark and wordmark, restrained status colours with text/icons; theme follows system until explicitly chosen. |
| S6 | **Time and activity.** Store durations in integer seconds and timestamps in UTC; display/report dates in Asia/Kolkata. Date-only fields use `YYYY-MM-DD`. Refresh simulated live board every 15 seconds with last-updated/stale indicators. Activity is `active`, `idle`, `offline`; lunch is a separate flag. Proposed overtime threshold is eight worked hours per worker per local day; active plus idle count as worked, lunch does not. Split sessions at local midnight and effective-rate boundaries. Overtime is a subset of worked time, never added to it twice. |
| S7 | **Projects.** Unique code, name, client, total allocated seconds, money budget and exhaustion policy `warn`/`block`; tasks use `todo`, `in_progress`, `completed`, `blocked` and allocated seconds. Worker assignments have allocated seconds; projects have one or more managers and editable folder templates. Warn/block is shown as a simulated agent outcome only. Require nonnegative budgets/allocations and valid referenced people. Prevent removal of the final manager. |
| S8 | **Evidence screens.** Hours group by day/person/project with active, idle, overtime, break and top apps, chart and XLSX. Sessions show person/project/task/start/end/active/idle and unexpected-end flag. Alerts cover `agent_admin_exit`, `unexpected_session_end`, `allocation_exceeded`, with read/acknowledged state. Daily reports are read-only worker submissions with task statuses and manager notes. Files expose project/folder browse, immutable versions, uploader/time/note and editing indicators; downloads return labelled fixture files, never claim CAD backup integration. |
| S9 | **Administration.** People: create/disable worker and manager demo accounts; workers have employee ID and simulated PIN reset, managers have username. Never display or persist real secrets. Devices: `pending`, `approved`, `blocked`, with confirmation before blocking. Rates: worker, effective local date, positive hourly paise; reject duplicate effective dates; keep historical calculations effective-dated. Disable accounts instead of deleting history. Missing rates show an incomplete-cost warning and prevent presenting affected totals as final. |
| S10 | **Money arithmetic.** Use integer paise and format INR with `en-IN`, two decimals. Effective hourly rate applies to worked seconds; overtime rate is 1.5×. Calculate rational amounts and round half-up to paise per worker/project/local-day/rate segment, then sum. Expenses use date/category/amount/supplier/description and optional local JPG/PNG/PDF preview, maximum 10 MiB; categories are travel/software/printing/subcontractor/equipment/fees/other. No real receipt upload. |
| S11 | **Invoices and payments.** Invoice numbers unique across company; issue date, due date (not before issue), positive amount; states `draft`, `sent`, `partly_paid`, `overdue`, `paid`, `cancelled`. Draft can edit/send/cancel; sent unpaid can cancel with confirmation; invoices with payments cannot cancel. Sent invoice amounts cannot edit. Status derives from payment balance and local date, overdue taking precedence over partly paid. Payment has positive paise/date/method/reference; methods bank/cash/UPI/cheque. Reject payments over outstanding, on draft/cancelled invoices or future dates. No refunds or actual money movement. |
| S12 | **Finance definitions.** Total cost = labour + expenses. Total invoiced excludes draft/cancelled; received = valid payments; owed = invoiced − received; overdue = outstanding on invoices past due date. Profit = invoiced − total cost; margin = profit / invoiced, shown as unavailable when invoiced is zero. Budget used = total cost / money budget; zero budget shows unavailable plus cost amount. Monthly chart groups cost by work/expense date and invoiced by issue date. Outstanding and cash received remain separate. Every finance list supports filters and XLSX of visible filtered rows with the same role scope. |
| S13 | **Interaction quality.** Keyboard access, visible focus, labelled fields, accessible contrast, text alternatives for charts, loading/empty/error/retry states and validation messages. Confirmation names the record and consequence for delete/disable/block/cancel. Persist fictional edits/theme locally; provide reset demo data. Forms must either save and update totals or clearly explain why an action is unavailable. |
| S14 | **Execution and evidence.** Slice 01 creates `tools/verify-slice.sh`, root typecheck/lint/test commands and worker/checker instructions. Later slices own disjoint feature folders and their help topics (300–900 words each). Models below are skill intent labels; executing agents must use available model equivalents rather than nonexistent Sonnet/Opus/Haiku IDs. Keep browser evidence and test outputs; never mark production integration as passed. |

## Status
- [x] 01 — Foundation, contracts, demo repository and verification
- [x] 02 — Shell, sign-in, access views and appearance
- [x] 03 — Projects, tasks, team and folder templates
- [x] 04 — Live board, hours, sessions and alerts
- [x] 05 — Files and daily reports
- [x] 06 — People, devices and cost rates
- [x] 07 — Finance rules and financial screens
- [x] 08 — Acceptance, accessibility and handover evidence (partial verification; manual matrix in docs/acceptance/README.md)

## Dependencies and parallel tracks
| Slice | Prerequisites | Parallel with | Model | Files touched |
| --- | --- | --- | --- | --- |
| 01 Foundation | none | none | Codex inherited | root config/lockfile, `index.html`, `src/contracts/**`, `src/data/**`, `src/shared/**`, `tools/**`, `.agents/**` |
| 02 Shell/auth | 01 | none | Codex inherited | `src/app/**`, `src/features/auth/**`, `src/styles/**`, `src/main.tsx`, `tests/e2e/auth.spec.ts` |
| 03 Projects | 02 | 04, 05, 06, 07 | Codex inherited | `src/features/projects/**`, `src/features/help/content/projects.md`, `tests/e2e/projects.spec.ts` |
| 04 Activity | 02 | 03, 05, 06, 07 | Codex inherited | `src/features/activity/**`, `src/features/help/content/activity.md`, `tests/e2e/activity.spec.ts` |
| 05 Files/reports | 02 | 03, 04, 06, 07 | Codex inherited | `src/features/documents/**`, `public/demo-files/**`, `src/features/help/content/documents.md`, `tests/e2e/documents.spec.ts` |
| 06 Admin | 02 | 03, 04, 05, 07 | Codex inherited | `src/features/admin/**`, `src/features/help/content/admin.md`, `tests/e2e/admin.spec.ts` |
| 07 Finance | 02 | 03, 04, 05, 06 | Codex inherited | `src/features/finance/**`, `src/features/help/content/finance.md`, `tests/e2e/finance.spec.ts` |
| 08 Acceptance | 03–07 | none | Codex checker | `tests/acceptance/**`, `docs/acceptance/**`, `docs/runbook.md`, `src/features/help/content/overview.md` |

**Rules for every slice:** Maximum three workers in flight. No schema slices are planned. Slice 01 owns stable shared types/repository interfaces, seed scenarios, exports, time/money primitives and XLSX adapter; slice 02 owns lazy route registration and project tab shell using fixed module exports. Parallel features must not edit these owners' files: contract changes require a plan update first. Features expose `routes.tsx` and consume shared contracts; tests reset repository state independently. Feature unit tests stay within owned folders. No shared files are exempted from overlap checks. Acceptance reports issues and evidence; repairs return to the owning slice. Do not commit unless asked.

## Acceptance checklist
- [x] 02: Admin/manager sign-in, worker rejection, logout and fixed 12-hour expiry behave as specified; mobile navigation and both themes work.
- [ ] 03–07: A manager cannot view another project's records or exports, admin screens or individual rates through any feature view model.
- [ ] 03: Project/task/team edits persist; budgets, statuses, final-manager rule and folder template preview validate correctly.
- [ ] 04: Live board refreshes at 15-second intervals and distinguishes activity/lunch; hours group/filter/chart/export correctly; alerts and unexpected sessions are visible.
- [ ] 05: File versions download fixture content with correct metadata; editing indicators and read-only daily reports work within project scope.
- [ ] 06: Account disable, device approval/block and dated rate changes work without deleting history; missing rates are flagged.
- [x] 07: Historical rate, midnight, idle/break and 1.5× overtime cases produce expected labour paise without double counting.
- [ ] 07: Expense validation/preview, invoice transitions, overdue precedence and payment limit work; cancellation confirmation is required.
- [ ] 07: Totals, monthly chart and company comparison follow S12, including zero denominators and incomplete-cost warnings; all finance lists export filtered rows with Indian rupee formatting.
- [ ] 03–07: Each feature demonstrates loading, empty, error/retry, validation and destructive confirmations where applicable, with a screen-user help topic.
- [ ] 08: Automated typecheck/lint/domain/browser gates pass; desktop and phone visual evidence is reviewed for clipping, keyboard access and theme contrast.
- [x] 08: Handover explicitly separates simulated behaviour from production gaps; external systems requiring accounts remain MANUAL, not passed.

## Product assumptions for this frontend
1. User requested frontend execution; production backend and real PC-agent integration remain later work.
2. Demo uses eight-hour daily overtime, active plus idle and excluding breaks; confirm actual office policy before production.
3. Demo allows manager financial editing on assigned projects and uses invoiced-minus-cost profit; confirm actual office accounting policy before production.

## Proposed future architecture rule
When production integration is planned, add an explicit rule to the project's architecture instructions: “Enforce project authorization and rate secrecy server-side; worker PIN/device credentials are distinct from human web sessions; never return individual cost rates to manager clients.” No `AGENTS.md` is created or changed at this checkpoint.

## Checkpoint verification
Eight proposed slices; 03–07 have pairwise-disjoint ownership and depend only on the foundation/shell. Acceptance rows map to named slice owners above. Slice-file validation and execution registration are deferred until approval, as required by the write-plan skill.

## Execution closeout
All seven implementation slices passed coordinator gates; acceptance evidence reviewed. Final automated gate: typecheck/lint/build PASS; 7 files, 34 tests PASS. CUA browser smoke PASS for sign-in return, role guard, project persistence, invoice search, overpayment rejection, file version controls and mobile/themes. Unticked broad acceptance rows are partial verification and remain manual as documented, not claims of production readiness. Playwright suite was not executed. Sentinel unavailable; known issues to record are listed in docs/acceptance/README.md. No commits made.
