# 01/01 — Foundation

Plan folder: 00-README.md · Model: Codex inherited · Prerequisites: none · Parallel with: none

## Decisions you need
Read applicable S1–S14 rows in 00-README.md.

## Read first
Read work/contracts.md when available; src/contracts and repository public exports; auth context public exports. Read only symbols needed.

## Scope (files you own)
root configs, index.html, src/contracts/**, src/data/**, src/shared/**, tools/**, .agents/**

## Tasks
Create React TypeScript Vite app with npm scripts dev/build/typecheck/lint/test. Install dependencies. Build typed localStorage demo repository and realistic Indian construction consultancy seed data for projects, people, tasks, devices, sessions, files, reports, rates, invoices, expenses and payments. Include selectors, persistence/reset and useSyncExternalStore hook. Define shared contracts for all features. Shared components Button, Modal, Badge, EmptyState plus money/time/XLSX export helpers. Add meaningful domain tests and tools/verify-slice.sh accepting test filenames, running typecheck lint build and tests. Do not create feature code. Write work/contracts.md documenting exact exports and route props for workers. Create worker/checker instructions. Plan S1–S14 apply. Tools may require PATH to installed runtime; discover it. Keep dependencies reasonably minimal.

## Done when
Own feature/domain tests pass; root typecheck/lint/build pass (unfinished parallel feature errors may be identified separately). Append ## Result with exact test commands and files changed. Reply STATUS: DONE or BLOCKED, checks and limitations. No commits. Do not touch other scopes.

## Result
STATUS: DONE. Created React 19 / Vite 6 / TypeScript foundation, package/lockfile/configs, shared typed contracts, immutable observable local demo repository, realistic seeded records, scoped selectors, shared components and INR/time/XLSX helpers. Added tools/verify-slice.sh and tools/worker-instructions.md. Exact verification: `tools/verify-slice.sh src/data/repository.test.ts` — PASS typecheck, lint, build; 1 test file / 3 tests PASS. Root main.tsx is a minimal boot placeholder authorized by orchestrator; slice 02 owns replacement. `.agents` creation denied by sandbox, instructions placed under tools instead. Install required escalated network; no production connections. Node 26 emits harmless experimental localStorage warning in tests.
