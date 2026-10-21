# 06/03 — Notifications, outbox sender, scheduler, daily summaries

Plan folder: [`00-README.md`](00-README.md) · Model: Sonnet · Prerequisites: 06/01 · Parallel with: 06/02, 06/04

## Decisions you need
T8, T9, T10, T12, T13 — run `grep -E '^\| (T8|T9|T10|T12|T13) ' 00-README.md`.

## Read first
`docs/plans/06-telegram-bot/01-schema-approvals-api.md` `## Result` (models and `services.*`), `backend/apps/telegram/{models,services}.py`, `backend/apps/alerts/{models,services}.py` (`raise_alert`, `safe_raise_alert`), `backend/apps/tracking/{views,models}.py` (hours helpers), `backend/apps/finance/services.py` (portfolio and overdue), `backend/apps/accounts/management/commands/seed_history.py` (command style).

## Scope (files you own)
`backend/apps/telegram/{notify,summary,jobs,sender,quiet}.py`, `backend/apps/telegram/management/__init__.py`, `backend/apps/telegram/management/commands/{__init__,run_scheduler,send_pending_telegram,telegram_set_webhook}.py`, `backend/apps/alerts/services.py` (one call to `notify.on_alert(alert)` inside `safe_raise_alert` after creation, wrapped in try/except), `backend/apps/telegram/tests_notify*.py`. Do not edit `webhook/dispatcher/screens/flows/linking/client/photos.py` (slice 02 owns them); import `client.get_client()` and `formatting` helpers only if they exist, otherwise code against the interfaces in the plan and keep the import inside functions.

## Tasks
1. **`sender.py`:** `send_outbox_row(row)` (uses `client.get_client()`; success → `sent`; `TelegramError` 429 → `next_attempt_at += retry_after`; 403 → mark the account inactive, row `failed`; other errors → exponential backoff 30 s, 2 min, 10 min, 1 h, then 1 h up to 8 attempts, then `failed`), `send_due(limit=50)` (selects `queued` rows due, locks with `select_for_update(skip_locked=True)` where the DB supports it), `try_send_now(row_id)` for the immediate best-effort attempt (call via `transaction.on_commit`).
2. **`quiet.py`:** `in_quiet_hours(now)` (22:00–07:00 IST), `next_allowed(now, critical)`; non-critical messages get `next_attempt_at` = 07:00 IST; only `agent_admin_exit` alerts are critical.
3. **`notify.py` producers (all best effort, never raise, all use `services.enqueue` with `dedupe_key`):** `on_alert(alert)` → recipients by `recipients_for_project(alert.project, ['admin','manager'])` (admins only when no project) with the alert message and an inline **Acknowledge** button (`a:ack:<id>`), key `alert:<id>:<chat>`; `on_pending_created(kind, obj)` for pending expenses and site visits → project managers + admins, message with worker, project, category/purpose, amount or duration, and **Approve / Reject** buttons (`x:ap:<id>`, `x:rj:<id>`, `v:ap:<id>`, `v:rj:<id>`), key `pending:<kind>:<id>:<chat>`; `on_decision(kind, obj)` → submitter ("✅ approved by …" or "❌ rejected: reason"); `on_allocation(worker, project, percent)` at 80 % and 100 % once per worker, project, day (hook this from the agent heartbeat ack path in `tracking/agent_views.py` **only if** a tiny try/except call can be added without editing that file — otherwise expose `jobs.check_allocations()` and have the scheduler call it every 5 minutes, which is the required approach); `on_device_waiting(device)` → admins (called from `jobs.check_devices()` by the scheduler for devices pending > 0 and not yet notified, key `device:<id>:<chat>`); `on_visit_open_8h` reminder via `jobs.check_visits()` (also auto-closes visits open > 14 h using the 01 helper and notifies the worker and managers).
4. **`summary.py` + `jobs.py` (T8, T9):** `build_manager_summary(person, date)` (their scope: active/idle hours today per project, overtime, site-visit hours, pending approvals count, open alerts count, overdue invoices ₹ for their projects; admins see all projects), `build_worker_recap(person, date)`, `build_group_summary(date)` (project-level only: hours per project, overtime, pending approvals, invoiced/received/outstanding per project; no per-person rupee data), `jobs.daily_manager_summaries(now)` at 18:30 IST, `jobs.daily_worker_recaps(now)` at 18:45 IST (only `notify_daily` accounts), `jobs.group_summary(now)`; all idempotent through `dedupe_key='daily:<kind>:<date>:<chat>'`.
5. **Commands:** `run_scheduler` (loop: every 10 s `send_due`; every 60 s check the clock and run the daily jobs once per minute-window; every 5 min `check_allocations`, `check_devices`, `check_visits`; handles SIGTERM; `--once` runs one cycle and exits for tests; logs one line per cycle without secrets), `send_pending_telegram` (one `send_due` pass), `telegram_set_webhook` (reads `PUBLIC_BASE_URL`, `TELEGRAM_WEBHOOK_PATH_SECRET`, `TELEGRAM_WEBHOOK_SECRET`; calls `set_webhook` with `allowed_updates=['message','callback_query','my_chat_member']` and `set_my_commands`; records `TelegramSetting webhook_url`; prints the URL with the path secret masked and never the token; `--delete` removes the webhook).
6. **Tests (`tests_notify*.py`, fake Telegram):** recipients by role and project scope, dedupe on repeated calls, quiet hours (critical vs non-critical), backoff schedule and max attempts, 429 `retry_after`, 403 deactivates account, summary numbers vs fixtures (matching the web), idempotent daily runs, group summary has no per-person money, allocation 80 %/100 % once per day, auto-close at 14 h, scheduler `--once`, `telegram_set_webhook` with the fake (no token in output), outbox failure never raises into callers.

## Done when
`cd backend && .venv/bin/python manage.py test apps.telegram apps.alerts` and the full suite pass, `makemigrations --check` clean; `manage.py run_scheduler --once` runs on a COPY of the dev DB with `TELEGRAM_FAKE=1`. Append `## Result` with the producers table (event → recipients → dedupe key).

## Result
Status: DONE. `manage.py test`: 258 OK at last run (incl. 30 new in `apps/telegram/tests_notify.py`, all with a local stub client, no 02 files needed); `makemigrations --check` clean; `run_scheduler --once` and `telegram_set_webhook` ran on a COPY of the dev DB with `TELEGRAM_FAKE=1` (no server needed).

### Files
`apps/telegram/{quiet,sender,notify,summary,jobs}.py`, `management/commands/{run_scheduler,send_pending_telegram,telegram_set_webhook}.py`, one hook in `apps/alerts/services.py` (`safe_raise_alert` calls `notify.on_alert(alert)` after creation, try/except), `tests_notify.py`.

### Producers (event -> recipients -> dedupe key; `<chat>` = recipient chat id)
| Event | Recipients | Dedupe key | Notes |
|---|---|---|---|
| `notify.on_alert(alert)` (from `safe_raise_alert`) | project managers + admins (admins only if no project) | `alert:<id>:<chat>` | button `a:ack:<id>`; only `agent_admin_exit` is sent in quiet hours |
| `notify.on_pending_created('expense'/'site_visit', obj)` (slice 02 flows call it) | project managers + admins, never the submitter | `pending:<kind>:<id>:<chat>` | buttons `x:ap/x:rj:<id>` or `v:ap/v:rj:<id>` |
| `notify.on_decision(kind, obj)` (called by `decide_expense` / `decide_site_visit` after commit) | the submitter / worker | `decision:<kind>:<id>:<status>:<chat>` | "approved by …" / "rejected … Reason: …" |
| `jobs.check_allocations()` -> `notify.on_allocation(worker, project, 80/100)` | the worker | `alloc:<worker>:<project>:<date>:<pct>:<chat>` | all-time active hours vs assignment, like the heartbeat ack |
| `jobs.check_devices()` -> `on_device_waiting` | admins | `device:<id>:<chat>` | pending devices registered in the last 14 days |
| `jobs.check_visits()` -> `on_visit_open_8h` | the worker | `visit8h:<id>:<chat>` | open >= 8 h |
| `jobs.check_visits()` auto-close (> 14 h, via `services.close_stale_visits`) -> `on_visit_autoclosed` | worker + project managers/admins (with Approve/Reject) | `visitauto:<id>:<chat>`, `pending:site_visit:<id>:<chat>` | |
| `jobs.daily_manager_summaries(now)` 18:30 IST | linked admins/managers with `notify_daily` | `daily:manager:<date>:<chat>` | scope = `scoped_projects`; hours from `tracking.views.hours_rows` |
| `jobs.daily_worker_recaps(now)` 18:45 IST | linked workers with `notify_daily` | `daily:worker:<date>:<chat>` | |
| `jobs.group_summary(now)` 18:30 IST | `TelegramSetting group_chat_id` | `daily:group:<date>:<chat>` | project-level only, no names or cost |

### Behaviour notes
- `notify.send()` delays non-critical rows created in quiet hours (22:00-07:00 IST) to 07:00 IST inside the same transaction as the enqueue, so the after-commit immediate send sees it; `sender.try_send_now` ignores rows not yet due.
- Sender: success -> `sent`; 429 -> `next_attempt_at = now + retry_after` (attempts unchanged); 403 -> account `active=False`, row `failed`; other errors backoff 30 s, 2 min, 10 min, 1 h, 1 h ... failed on the 8th failure. `send_due` leases claimed rows for 120 s (`select_for_update(skip_locked)` where supported) and does nothing unless a token or `TELEGRAM_FAKE` is set.
- `run_scheduler`: send every 10 s, clock every 60 s (daily jobs run once per day per process from their time until 22:00 IST, so a restart after 18:30 catches up; dedupe keeps it safe), checks every 5 min, SIGTERM/SIGINT stop; `--once` runs one full cycle. `telegram_set_webhook [--delete]` masks the path secret, never prints the token, stores `TelegramSetting webhook_url`; commands come from `dispatcher.BOT_COMMANDS` if slice 02 defines it, else a built-in list of 4.
- `notify_daily=False` also skips the manager/admin summary (not only worker recaps). Overdue invoices use the finance totals rule (sent, past due, outstanding > 0). Heartbeat-path hook was not added (required `jobs.check_allocations()` approach used).
