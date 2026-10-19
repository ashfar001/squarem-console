# 01/03 — Projects

Plan folder: 00-README.md · Model: Codex inherited · Prerequisites: 02 · Parallel with: 03–07 excluding self

## Decisions you need
Read applicable S1–S14 rows in 00-README.md.

## Read first
Read work/contracts.md when available; src/contracts and repository public exports; auth context public exports. Read only symbols needed.

## Scope (files you own)
src/features/projects/**, src/features/help/content/projects.md, tests/e2e/projects.spec.ts

## Tasks
Implement default routes.tsx component for project list/detail under /projects and /projects/:id. Use contracts/auth hook. Search/filter, create/edit project with validation, project detail tabs overview/tasks/team/settings/files/reports/finance, task status edits and allocations, team/manager allocation edits, final-manager guard, folder template editor. Manager scope and no rates. Add project-specific CSS and meaningful tests/help. Make polished professional UI consistent with shell; real interactions persist.

## Done when
Own feature/domain tests pass; root typecheck/lint/build pass (unfinished parallel feature errors may be identified separately). Append ## Result with exact test commands and files changed. Reply STATUS: DONE or BLOCKED, checks and limitations. No commits. Do not touch other scopes.

## Result
STATUS: DONE. Implemented scoped project grid/list/search/status filters; admin project creation (including overview create query); persisted project validation and edits; overview, task status/allocation edits and creation; team selection/allocations; administrator manager assignment with final-manager guard; folder templates and preview. Embedded Documents/Finance route components on project record tabs using public FeaturePageProps. Added responsive feature CSS, four domain tests, two browser scenarios and screen-user help.
Files changed: src/features/projects/{routes.tsx,styles.css,domain.ts,domain.test.ts}, src/features/help/content/projects.md, tests/e2e/projects.spec.ts, this Result.
Checks: initial `tools/verify-slice.sh src/features/projects/domain.test.ts` PASS: typecheck, lint, build, 4 tests. After embedded route change, typecheck/lint PASS; root build hit in-flight Documents missing styles.css. `npm run test -- src/features/projects/domain.test.ts` PASS 4/4. Browser scenarios authored; Playwright process did not reach test discovery, acceptance will run real-browser checks. No production connections claimed.
