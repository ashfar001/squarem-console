# 01/05 — Files and reports

Plan folder: 00-README.md · Model: Codex inherited · Prerequisites: 02 · Parallel with: 03–07 excluding self

## Decisions you need
Read applicable S1–S14 rows in 00-README.md.

## Read first
Read work/contracts.md when available; src/contracts and repository public exports; auth context public exports. Read only symbols needed.

## Scope (files you own)
src/features/documents/**, public/demo-files/**, src/features/help/content/documents.md, tests/e2e/documents.spec.ts

## Tasks
Default routes.tsx renders /files and /daily-reports. Project/folder filters, file search, version drawer/modal with uploader/time/note/editing state and real fixture downloads; daily reports read-only with person/date/project filters, task statuses and notes/detail. Manager scope. Include fixture content clearly labelled demo. Add tests/help and polished CSS.

## Done when
Own feature/domain tests pass; root typecheck/lint/build pass (unfinished parallel feature errors may be identified separately). Append ## Result with exact test commands and files changed. Reply STATUS: DONE or BLOCKED, checks and limitations. No commits. Do not touch other scopes.

## Result
STATUS: DONE. Added src/features/documents/{routes.tsx,styles.css,model.ts,model.test.ts}, public/demo-files/revision-{1,2,3}.txt, src/features/help/content/documents.md, tests/e2e/documents.spec.ts. Implemented scoped searchable file browser, folder/project filters, revision history, real labelled fixture downloads, editing indicators, daily report filters and read-only task/note details; global project query and nested projectId supported.
Verification: `tools/verify-slice.sh src/features/documents/model.test.ts` PASS: typecheck, lint, build and domain tests (3 tests). Build reports existing bundle-size advisory. Browser spec authored for acceptance execution; no production backup or desktop integration claimed.
