# 01/02 — Shell and sign-in

Plan folder: 00-README.md · Model: Codex inherited · Prerequisites: 01 · Parallel with: none

## Decisions you need
Read applicable S1–S14 rows in 00-README.md.

## Read first
Read work/contracts.md when available; src/contracts and repository public exports; auth context public exports. Read only symbols needed.

## Scope (files you own)
src/app/**, src/features/auth/**, src/styles/**, src/main.tsx, tests/e2e/auth.spec.ts

## Tasks
Build polished responsive shell, login and dashboard overview. Read frontend-design skill. Create memorable black sidebar with square m mark, SQUAREM wordmark, small consultancy descriptor, grouped navigation, account footer; white main workspace with breadcrumb/header, date control, theme toggle, project/activity/finance summaries and visual charts. Refined graphite, gray, fine borders, green status only, generous balanced spacing. Global reusable styles for tables, cards, forms, modals and page headers support other workers. Implement role session with 12h expiry and protected admin navigation; demo admin/manager credentials visible on login. Overview default after login, support direct demo preview via obvious entry action. Register lazy routes for all features using stable default exports routes.tsx; activity routes include /live,/hours,/sessions,/alerts, documents /files,/daily-reports, admin /people,/devices,/rates, finance /finance, projects /projects and /projects/:id. Missing modules during this slice must not break build: create app-owned feature loader using import.meta.glob and placeholders, with completed modules loaded later. Export auth hook useAuth from src/features/auth/context.tsx returning user, login, logout; document exact shape in work/contracts.md. Add route error handling, mobile drawer, keyboard focus, theme and reset demo data. Meaningful auth unit tests.

## Done when
Own feature/domain tests pass; root typecheck/lint/build pass (unfinished parallel feature errors may be identified separately). Append ## Result with exact test commands and files changed. Reply STATUS: DONE or BLOCKED, checks and limitations. No commits. Do not touch other scopes.

## Result
STATUS: DONE. Built shell, overview, auth provider and session rules, responsive sidebar/drawer, demo login, admin route protection, role-aware overview, theme persistence, help/reset panel, project search/XLSX and lazy feature routes. Design: architectural graphite sidebar, white workspace, Manrope headings and restrained green statuses; dashboard uses quiet fine borders and differentiated chart/table hierarchy.
Files: src/app/App.tsx, src/features/auth/context.tsx, src/features/auth/session.ts, src/features/auth/session.test.ts, src/styles/global.css, src/main.tsx, tests/e2e/auth.spec.ts; documented owner-authorized contract append in work/contracts.md.
Verification: `bash tools/verify-slice.sh src/features/auth/session.test.ts` PASS (typecheck, lint, production build, 4 auth domain tests). Playwright spec provided; browser gate deferred to acceptance/config owner. Vite warns main XLSX-inclusive bundle exceeds 500kB. Session fixed expiry, disabled/worker rejection, unsafe redirect rejection covered. Dashboard chart is labelled illustrative demo; external authentication remains MANUAL production gap.
