# 01/07 — Finance

Plan folder: 00-README.md · Model: Codex inherited · Prerequisites: 02 · Parallel with: 03–07 excluding self

## Decisions you need
Read applicable S1–S14 rows in 00-README.md.

## Read first
Read work/contracts.md when available; src/contracts and repository public exports; auth context public exports. Read only symbols needed.

## Scope (files you own)
src/features/finance/**, src/features/help/content/finance.md, tests/e2e/finance.spec.ts

## Tasks
Default routes.tsx renders finance overview with summary totals, monthly chart, project comparison admin-only or scoped manager view, tabs expenses/invoices/payments. Project filter and list search/export XLSX. Add expense form categories receipt image/PDF <=10MiB preview, invoice create/edit draft/send/cancel confirm, payment record with outstanding limit. INR/paise, invoice unique/date validation/status derivation including overdue and paid. Implement finance domain for effective historical rates, daily 8h overtime 1.5x, idle counted lunch excluded; split local midnight/rate boundaries, no double counting; missing rate warnings. Cost/invoiced/received/owed/overdue/profit/margin/budget per S10–S12. Managers never see rates/person labour. Add comprehensive meaningful domain tests and help. Real local persistence and polished UI.

## Done when
Own feature/domain tests pass; root typecheck/lint/build pass (unfinished parallel feature errors may be identified separately). Append ## Result with exact test commands and files changed. Reply STATUS: DONE or BLOCKED, checks and limitations. No commits. Do not touch other scopes.

## Result
STATUS: DONE. Implemented finance dashboard, aggregate labour/budget costs, six-month revenue/cost chart with text data, scoped project comparison, expense/invoice/payment tabs, persisted forms, receipt previews, invoice transitions and confirmations, XLSX export, query/project filtering and screen-user help.
Checks: `tools/verify-slice.sh src/features/finance/domain.test.ts` PASS typecheck, lint, production build, 10 domain tests. Browser spec authored at tests/e2e/finance.spec.ts; browser execution belongs to acceptance. Build warns about existing shared XLSX bundle size.
Files: src/features/finance/domain.ts, domain.test.ts, routes.tsx, style.css; src/features/help/content/finance.md; tests/e2e/finance.spec.ts. No shared/package changes.
Limitations: Local prototype only; no backend/payment/email or receipt upload integration. Historical rate/OT computation remains internal; manager UI/export includes aggregate labour only.
