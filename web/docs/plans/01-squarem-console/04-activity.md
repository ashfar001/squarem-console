# 01/04 — Activity

Plan folder: 00-README.md · Model: Codex inherited · Prerequisites: 02 · Parallel with: 03–07 excluding self

## Decisions you need
Read applicable S1–S14 rows in 00-README.md.

## Read first
Read work/contracts.md when available; src/contracts and repository public exports; auth context public exports. Read only symbols needed.

## Scope (files you own)
src/features/activity/**, src/features/help/content/activity.md, tests/e2e/activity.spec.ts

## Tasks
Default routes.tsx uses pathname to render /live /hours /sessions /alerts. Build live worker board with 15s refresh and last updated, active/idle/offline/lunch states, today/overtime; hours report date/group filters chart/top apps/XLSX; sessions filters/detail and unexpected-end flags; alerts read/acknowledge. Respect project scope. Add tests and help. Use consistent polished shared shell styles, provide realistic content and working interactions.

## Done when
Own feature/domain tests pass; root typecheck/lint/build pass (unfinished parallel feature errors may be identified separately). Append ## Result with exact test commands and files changed. Reply STATUS: DONE or BLOCKED, checks and limitations. No commits. Do not touch other scopes.

## Result
STATUS: DONE
Files: src/features/activity/routes.tsx, styles.css, model.ts, model.test.ts; src/features/help/content/activity.md; tests/e2e/activity.spec.ts.
Checks: npm run typecheck PASS; npm run lint PASS; npm run test -- src/features/activity/model.test.ts PASS (5 tests). tools/verify-slice.sh src/features/activity/model.test.ts reached build, which fails only on the still-in-flight Projects slice importing its not-yet-created styles.css. Full gate must be repeated after that slice completes. Browser spec provided; browser execution pending acceptance.
Limitations: Simulated refresh timestamps only; live agent integration is outside prototype scope. Aggregate session durations spanning midnight are allocated proportionally because per-event timings are unavailable.

Follow-up correction: Live board card totals and overtime now use the current India date and midnight-split dailyWorked allocations. Historical sessions cannot contribute to today's values. Added regression test. `tools/verify-slice.sh src/features/activity/model.test.ts` PASS: typecheck, lint, build and 6 domain tests (all parallel dependencies now present).
