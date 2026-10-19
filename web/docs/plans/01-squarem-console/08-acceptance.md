# 01/08 — Acceptance

Plan folder: 00-README.md · Model: Codex inherited · Prerequisites: 03–07 · Parallel with: none

## Decisions you need
Read applicable S1–S14 rows in 00-README.md.

## Read first
Read work/contracts.md when available; src/contracts and repository public exports; auth context public exports. Read only symbols needed.

## Scope (files you own)
tests/acceptance/**, docs/acceptance/**, docs/runbook.md, src/features/help/content/overview.md

## Tasks
Act as slice-checker. Run all gates, inspect feature coverage, use available browser automation for desktop and mobile screenshots and core flows; discover tools if needed. Save evidence to work/acceptance and docs/acceptance with exact commands/results and screenshot paths. Do not repair implementation; report failures with owner. Verify permission views, invoice/payment limits, state persistence, navigation, themes, layouts. Cite existing test names and commands. Produce runbook with startup/demo credentials/backend limitations. Mark real agent integrations MANUAL. Return DONE only if required local frontend checks pass, list any remaining manual checks.

## Done when
Own feature/domain tests pass; root typecheck/lint/build pass (unfinished parallel feature errors may be identified separately). Append ## Result with exact test commands and files changed. Reply STATUS: DONE or BLOCKED, checks and limitations. No commits. Do not touch other scopes.

## Result
STATUS: DONE (local frontend gate and CUA smoke; broad manual checks remain explicitly open).

Executed `tools/verify-slice.sh > work/acceptance/gate.log 2>&1`: PASS typecheck, lint, build, 7 test files / 34 tests. Read named tests with `rg 'test\(|it\(' src --glob '*test*' --glob '*spec*'`. Browser verification used CUA IAB, desktop default viewport and phone 390×844, then reset. Screenshots: `outputs/desktop-finance.png`, `outputs/mobile-projects-dark.png`. Auth route fix rechecked; project edit persistence checked and fixture restored; manager guard, theme, drawer, invoice filter, overpayment rejection and fixture-download action checked. No implementation repairs by checker.

Files: `docs/acceptance/README.md`, `docs/acceptance/gate.log`, `docs/runbook.md`, `src/features/help/content/overview.md`, `work/acceptance/gate.log`. Playwright suite NOT RUN; full keyboard/screen-reader audit, broader UI matrix, downloaded XLSX payloads and production integrations remain MANUAL. Sentinel unavailable, no IDs claimed.
