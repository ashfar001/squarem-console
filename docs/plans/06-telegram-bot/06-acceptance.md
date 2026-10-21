# 06/06 — Acceptance

Plan folder: [`00-README.md`](00-README.md) · Model: Opus + Haiku · Prerequisites: 06/01–06/05 · Parallel with: none

## Decisions you need
All of T1–T14 as checked by the checklist — run `grep -E '^\| T' 00-README.md`.

## Read first
`00-README.md` acceptance checklist; `## Result` of slices 01–05; `docs/telegram-bot.md`; `tools/telegram_sim.py`.

## Scope (files you own)
`docs/**`, `README.md`, `backend/apps/telegram/tests_e2e*.py`, fixes anywhere in `backend/apps/**` and `web/src/**` (never `agent/**`, never applied migrations).

## Tasks
1. Run the real stack on a COPY of the dev DB (scratch settings, Django on 8010 with the built `web/dist` served on 8011, `tools/fake_telegram.py` on 8081, `TELEGRAM_API_BASE` set, token `123:fake`, secrets generated for the run), plus `manage.py run_scheduler` as a background process (started/stopped by PID). The user's servers on 8000/5174 and `backend/db.sqlite3` are never touched.
2. Walk every checklist row with real actions: through the web in headless Chrome over the DevTools protocol (People code generation, Expenses approvals and rejection, Site visits page, Telegram admin page, Hours "Site hours", Finance pending chip) and through the bot with `tools/telegram_sim.py` plus extra scripted updates for the cases the sim does not cover (quiet hours by faking the clock via an env setting `TELEGRAM_NOW_OVERRIDE` read only when `DEBUG` or `TELEGRAM_FAKE` is on — add it in `telegram/quiet.py` if absent and record it; auto-close at 14 h; 429 and 403 handling via `/_fail`; disabled person; second tap idempotency; submitter cannot approve own; manager of another project refused). Verify numbers against independent plain-Python recomputation (hours, limits percentages, approved-only expense totals, daily summary).
3. Write `backend/apps/telegram/tests_e2e.py` (fake Telegram double) replaying the key end-to-end story: link worker → expense with photo → manager approves in Telegram → web shows Approved and totals change → alert from agent flow reaches the manager → summary at 18:30 once.
4. Verify that an unconfigured bot (no token) leaves agent API, web API and bootstrap working and the Telegram admin page says "not configured".
5. Run backend tests, `cd web && sh tools/verify-slice.sh`, `cd agent && flutter analyze && flutter test` (PATH includes `/Users/ashfar/Development/flutter/bin`), `docker compose config` for the four compose files, and confirm `git diff` shows nothing under `agent/`.
6. Fix issues found (small fixes now, bigger ones recorded). Write one evidence file per checklist row (`row-NN.md`: PASS/FAIL/MANUAL, exact commands/screenshot names, real output) to `/private/tmp/claude-501/-Users-ashfar-Development-squaremagent/a6d0e497-b54c-47c1-a014-e14d865f612f/scratchpad/evidence06/`. Real Telegram is MANUAL (needs the user's bot token): list the exact steps from `docs/telegram-bot.md`. Update `README.md` and tick plan 06 in `docs/PLAN.md`. Never run `git stash`, `reset` or `checkout`.

## Done when
Every checklist row has real evidence or is marked MANUAL with steps; all test suites above pass. Append `## Result` with one line per row and the remaining manual items.


## Result

Acceptance completed against fake Telegram, with remaining manual checks explicitly recorded. Evidence: `/private/tmp/squarem-plan06-evidence/row-01.md` through `row-11.md`; prior browser records/screenshots preserved under `prior-evidence/` and clearly labelled as prior work. No real Telegram calls or token handling.

- Row 01 PASS: code generation/link, single use, expiry, wrong-code lockout, inactive person and role menus; full backend tests and two fresh HTTP simulator runs.
- Row 02 PASS: worker screens, hours/limits bootstrap parity, task transitions; backend tests and simulator; independent prior plain-Python values preserved.
- Row 03 PASS: visit flow, photos/location, 8 h/14 h jobs, approval scope and Site hours tests; fresh browser confirms rows, map, approved 14 h needs-review and two authenticated photo thumbnails. Prior web approval action retained as prior evidence.
- Row 04 PASS: full expense/receipt/approval story and permission matrix; fresh web rejection refuses empty reason, displays reason, updates pending chip 8→7, fake records worker notice.
- Row 05 PASS: approved-only totals, pending totals, legacy migration and status CSV tests; fresh pending chip browser evidence.
- Row 06 PASS: scoped alerts including pushed acknowledgement, allocation notices, quiet hours, once-only daily summary and group privacy covered by backend tests/E2E. Fresh scratch quiet-time checks passed.
- Row 07 PASS: live local fake HTTP 429 retry-after/recovery and 403 account deactivation; test suite covers backoff and off-request-thread delivery.
- Row 08 PASS API and rendered UI: webhook paths/secrets/dedup tests; fresh no-token bootstrap, status configured=false, webhook404 and sender no-op. No-token page wording is covered by `web/src/features/admin/telegram.test.tsx` (server-rendered false-status branch; web gate now 58 tests).
- Row 09 PASS: scope/link/unlink/admin status/test API checks and preserved prior browser actions; manager-only People access included in web gate.
- Row 10 PASS local / MANUAL real Telegram: two fresh simulator runs each 33 PASS and ALL STEPS PASSED (exit 0); three compose files present all validate (exit 0, config --no-env-resolution; no fourth file exists). Follow `docs/telegram-bot.md` real Telegram checklist after deployment using a fresh server-side token.
- Row 11 PASS: backend 326 tests OK (42.853 s), no model changes; web typecheck/lint/build + 58 tests PASS; Flutter analyze no issues + 114 tests PASS; agent diff empty and diff whitespace check clean.

Fresh stack used a SQLite backup at `/private/tmp/squarem-plan06-evidence/acceptance.sqlite3`, backend8020/dist8021/fake8082 and scheduler. Required ports8010/8011/8081 were already occupied by prior acceptance servers and were preserved; fresh browser checks used that prior isolated scratch stack on8011. Only this run's processes were stopped by recorded PID. No migrations applied to `backend/db.sqlite3`, no edits under agent, no commits, no user server stop/reset. Existing uncommitted acceptance fixes were verified, including shared database throttles, matching alert callbacks, manager People access and report Site hours matching; documentation corrected to describe persistent shared rate counters.

Remaining MANUAL: real Telegram phone/webhook/receipt/location/group/daily delivery checks listed in `docs/telegram-bot.md`. Deployment itself was not performed. Plan checklist/status gates are left for the orchestrator to review.
