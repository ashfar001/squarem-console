# 01/06 — Administration

Plan folder: 00-README.md · Model: Codex inherited · Prerequisites: 02 · Parallel with: 03–07 excluding self

## Decisions you need
Read applicable S1–S14 rows in 00-README.md.

## Read first
Read work/contracts.md when available; src/contracts and repository public exports; auth context public exports. Read only symbols needed.

## Scope (files you own)
src/features/admin/**, src/features/help/content/admin.md, tests/e2e/admin.spec.ts

## Tasks
Default routes.tsx renders /people /devices /rates. Admin-only full guard. People search/create worker or manager/disable confirmation and simulated PIN reset. Device pending approve/block confirmation. Rates list historical effective dates/add rate validation/duplicate guard/missing-rate warning. Persist changes through repository. Add meaningful tests and help. Polished UI consistent with shell.

## Done when
Own feature/domain tests pass; root typecheck/lint/build pass (unfinished parallel feature errors may be identified separately). Append ## Result with exact test commands and files changed. Reply STATUS: DONE or BLOCKED, checks and limitations. No commits. Do not touch other scopes.

## Result
STATUS: DONE
- Added src/features/admin/routes.tsx, admin.css, model.ts, model.test.ts; src/features/help/content/admin.md; tests/e2e/admin.spec.ts.
- Admin guard; persisted people creation, duplicate validation and enable/disable confirmation; explicit simulated PIN preview; device approve/block confirmations; rate history and duplicate/effective-date validation with missing rate notice.
- `tools/verify-slice.sh src/features/admin/model.test.ts`: PASS typecheck, lint, production build and 4 tests. Production build has existing large chunk advisory. Browser smoke spec authored; browser execution deferred to acceptance.
