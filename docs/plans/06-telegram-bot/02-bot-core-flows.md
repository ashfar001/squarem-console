# 06/02 — Bot core: webhook, linking, menus, worker flows, approvals in chat

Plan folder: [`00-README.md`](00-README.md) · Model: Opus · Prerequisites: 06/01 · Parallel with: 06/03, 06/04

## Decisions you need
T1, T2, T3, T4, T5, T6, T7, T9, T10 (inbound dedupe, limits), T13 — run `grep -E '^\| (T1|T2|T3|T4|T5|T6|T7|T9|T10|T13) ' 00-README.md`.

## Read first
`docs/plans/06-telegram-bot/01-schema-approvals-api.md` `## Result` (models, `services.*` signatures), `backend/apps/telegram/{models,services}.py`, `backend/apps/appapi/{serializers,bootstrap}.py` (how hours, allocations and sessions are derived), `backend/apps/finance/services.py` (`decide_expense`), `backend/apps/projects/scoping.py`, `backend/apps/tracking/models.py`, `web/src/shared/utils.ts` (`parseRupees`-style rules mirrored in `backend/apps/finance`/`appapi/validators.py`).

## Scope (files you own)
`backend/apps/telegram/{client,webhook,dispatcher,linking,screens,flows,photos,formatting}.py`, `backend/apps/telegram/urls.py`, `backend/apps/telegram/tests_bot*.py`, `backend/apps/telegram/testing.py` (the `FakeTelegram` double).

## Tasks
1. **`client.py`:** `TelegramClient` (stdlib `urllib`, 10 s timeout, methods `send_message`, `edit_message`, `answer_callback`, `send_photo`, `get_file`, `download_file`, `delete_message`, `set_webhook`, `set_my_commands`) reading `TELEGRAM_BOT_TOKEN`; errors raise `TelegramError(status, description, retry_after)`; the token never appears in logs or exceptions (mask it). `get_client()` returns the real client, or the `FakeTelegram` when `settings.TELEGRAM_FAKE` is true (tests set it) — `FakeTelegram` records every call in a list and can serve fake files.
2. **`webhook.py` + `urls.py`:** `POST webhook/<path_secret>` verifies `TELEGRAM_WEBHOOK_PATH_SECRET` and header `X-Telegram-Bot-Api-Secret-Token` (constant-time compare; mismatch or bot not configured → 404 `{}`), parses JSON, de-duplicates `update_id` via `TelegramUpdate` (duplicate → 200 no-op), applies the 30 messages/min per chat limit, hands the update to the dispatcher inside try/except (always answers 200 so Telegram does not retry forever; logs a sanitized error).
3. **`dispatcher.py`:** routes `message` (commands, text, photo, location, contact ignored) and `callback_query` for private chats; `/setgroup` and `/unsetgroup` in groups for linked admins (stores `TelegramSetting group_chat_id`; confirm in the group); everything else in groups ignored. Unlinked chat: only `/start <code>`, `/start`, `/help` work ("Ask your manager for a link code"); linked chat: loads person, checks `is_active` (else unlink and tell), updates `last_seen_at`. Conversation state in `TelegramConversation`; `/cancel` clears it; expired state (> 30 min) is dropped.
4. **`linking.py`:** `/start <code>` → `consume_link_code` → welcome message with name, role and employee id, then the menu; wrong code counter (5/hour/chat → ignore 1 h with a clear message); `/unlink` asks confirm then unlinks.
5. **`screens.py` (T3, T4):** pure functions returning `(html_text, inline_keyboard)` for: main menu by role, **Today**, **My hours and limits** (week and month per project, used/allocated hours, percent, remaining, ⚠ at 80 %, ⛔ at 100 %, overtime separate; numbers must equal the web's `/api/app/bootstrap` values), **My tasks** (open tasks assigned to the worker with status buttons `todo→in_progress→completed`, never backwards; writes via the same service the web uses and an audit row), **My expenses** (last 10 with status and reject reason), **Help**, and for managers/admins **Approvals** (pending expenses and site visits in scope, 5 per page with ◀ ▶), **Team now** (who is active/idle/offline now per project), **Alerts** (open alerts in scope with an Acknowledge button using `alerts.services.acknowledge`), **Finance snapshot** (their projects: budget used %, invoiced, received, outstanding; managers only their projects), admin **Devices waiting** (approve/block buttons using the same rules as the web). All dynamic text HTML-escaped; Indian rupee formatting (`₹1,23,456.00`) via a helper in `formatting.py`; lists capped so a message stays < 4000 chars.
6. **`flows.py` (T5, T6, T7):** step machines driven by callbacks and text: **Site visit** (Start: project → purpose → location or Skip → open; End: optional note, photos (collect `photo` messages up to 10), `Done` button → pending; one open visit; shows duration), **Add expense** (category → project → amount with the plan 04 rupee parsing and the ₹5,00,000 bot limit → optional note (`Skip`) → optional photo (`Skip`, or required when `TELEGRAM_RECEIPT_REQUIRED=1`) → summary → Confirm/Cancel → `Expense(status='pending', source='telegram', submitted_by=worker)`), **Approve/Reject** callbacks `x:ap:<id>`, `x:rj:<id>` (reject then asks for a reason text) and `v:ap:<id>`, `v:rj:<id>` for visits, calling `decide_expense` / `decide_site_visit`; the decision message edits the original ("✅ Approved by <name>"), tells the worker (via `enqueue`), and is idempotent. After a new pending expense or visit is created, call `notify.on_pending_created(kind, obj)` **if the module exists** (slice 03 provides it; guard with `try: from . import notify`) so this slice has no hard dependency.
7. **`photos.py`:** downloads the largest Telegram photo via `get_file`/`download_file`, validates JPEG/PNG/WebP magic bytes and ≤ 10 MB, returns a `ContentFile`; failures give the user a friendly retry message.
8. **Tests (`tests_bot*.py`, no network, `TELEGRAM_FAKE=True`):** full conversations through the webhook for: link success/expired/reused/wrong-code lockout, unlinked and disabled users, each worker screen against known fixture numbers, task status change (and backwards refused), site visit start→end→pending→approve/reject, expense happy path with photo, amount errors (0, negative, too many decimals, over limit), cancel, resubmission, approvals by admin/manager/other-project manager/submitter/worker (403-style replies), idempotent second tap, reject reason flow, group `/setgroup` by admin and refusal for others, webhook secret checks, duplicate `update_id`, rate limit.

## Done when
`cd backend && .venv/bin/python manage.py test apps.telegram` and the full suite pass, `makemigrations --check` clean. Smoke: with `TELEGRAM_FAKE` a scripted conversation (use the Django test client) prints the bot replies for link, menu, hours, expense and approval into `## Result`. Append `## Result` with the callback-data table.

## Result
Status: DONE. `manage.py test apps.telegram`: 98 tests OK (63 new in `tests_bot.py` + `tests_bot_flows.py`, plus slice 03's); full suite `manage.py test`: 321 OK; `makemigrations --check` clean (no model changes in this slice). No network in any test (`TELEGRAM_FAKE=True`).

### Files
`backend/apps/telegram/`: `client.py` (stdlib `TelegramClient`, `TelegramError(status, description, retry_after)`, token masked, `get_client()`, `BOT_COMMANDS` for setMyCommands), `testing.py` (`FakeTelegram` + update builders `message_update`, `callback_update`, `photo_update`, `location_update`), `webhook.py`, `urls.py` (`POST /api/telegram/webhook/<path_secret>`), `dispatcher.py` (`handle_update`, `Ctx`), `linking.py`, `screens.py`, `flows.py`, `photos.py`, `formatting.py` (`esc`, `rupees` → `₹1,23,456.00`, `parse_rupees`, `hm`, `hours`, `keyboard`, `fit`), tests `tests_bot.py`, `tests_bot_flows.py`.

### Behaviour notes
- `TELEGRAM_FAKE` is read from `settings.TELEGRAM_FAKE` **or** env `TELEGRAM_FAKE=1` (settings.py is outside this slice). The fake is process-wide (`testing.fake_telegram()`), records `(method, params)`, serves files via `serve_file(file_id, bytes)`, and `fail_next(method, exc)` injects errors.
- Webhook: no token, wrong path secret, wrong/missing `X-Telegram-Bot-Api-Secret-Token`, or non-POST → 404 `{}` (only a cache counter `tg:webhook:rejected`). Duplicate `update_id` → 200 no-op (`TelegramUpdate`, pruned after 7 days). Rate limit: 30 updates/min/chat (cache), extra updates dropped silently. Dispatcher errors are logged as type + masked message; always 200.
- Replies to the person talking to the bot go straight through the client (screens edit the tapped message in place); messages to *other* people go through `services.enqueue`. After a new pending expense/visit the bot calls `notify.on_pending_created(kind, obj)` (06/03) when present. Decision notices to the worker come from `decide_*` → `notify.on_decision`; only if that function is missing does the bot enqueue its own message (dedupe `decision:<kind>:<id>:<status>:<chat>`).
- Linking: `/start <code>` (or the bare 8-char code); 5 failed codes per chat in an hour → chat ignored for 1 h (cache keys `tg:wrong:<chat>`, `tg:lock:<chat>`). Disabled person → unlinked and told. A chat deactivated by the sender after a 403 is reactivated when the user writes again. `/notify on|off` toggles `notify_daily`.
- Hours screen: week (Mon) and month per project from heartbeats `active_secs`; limit used = all-time active seconds (same as `projects.usage.used_seconds`, the agent and the bootstrap sessions), allocated = `Assignment.allocated_hours`; percent floored; ⚠ ≥ 80 %, ⛔ ≥ 100 %; overtime shown separately. A test pins these to `/api/app/bootstrap` values.
- Tasks: only the next step (`todo/blocked → in_progress → completed`), written with `appapi.validators.validate_task` + `AuditLog` diff (same as the web PATCH).
- Expense flow: receipt photo is saved under `receipts/YYYY/MM/` when received and attached on Confirm (deleted on Cancel / `/cancel` / expiry). `TELEGRAM_RECEIPT_REQUIRED=1` removes the Skip button. Bot projects = the person's assignments (plus managed projects for managers), not completed.
- Site visit: one open visit (DB constraint); `ended_at` = time of tapping **End visit** (capped at 14 h); note text and up to 10 photos (captions append to notes); location via reply keyboard `request_location`, a typed place name, or Skip.
- Group: `/setgroup` / `/unsetgroup` by a linked admin store `TelegramSetting group_chat_id` (audited); others get "Only a linked SQUAREM admin can do this."; all other group messages are ignored.
- Conversation state expires after 30 min; `/cancel`, `/menu` or opening any screen clears it.

### Callback data
| Data | Who | Action |
| --- | --- | --- |
| `m:menu` | all linked | main menu (also clears any step) |
| `m:today`, `m:hours`, `m:tasks`, `m:visit`, `m:exp`, `m:help` | all linked | Today, My hours and limits, My tasks, Site visit home, My expenses, Help |
| `m:addx` | all linked | start Add expense |
| `m:appr`, `m:team`, `m:alerts`, `m:fin` | manager, admin | Approvals (page 0), Team now, Alerts, Finance snapshot |
| `m:dev` | admin | Devices waiting |
| `ap:<page>` | manager, admin | Approvals page (5 per page, ◀ ▶) |
| `x:ap:<id>[:<page>]`, `x:rj:<id>[:<page>]` | manager of project, admin (never submitter) | approve / reject (asks reason) an expense; with `<page>` the approvals list is re-rendered, without it the message becomes the single decided item |
| `v:ap:<id>[:<page>]`, `v:rj:<id>[:<page>]` | same | approve / reject a site visit |
| `t:<task_id>:ip`, `t:<task_id>:c` | assignee | task → in progress / completed (forward only) |
| `al:<alert_id>` | manager, admin (scoped) | acknowledge alert (`alerts.services.acknowledge` + audit) |
| `d:ap:<id>`, `d:bl:<id>` | admin | approve / block device (same as web PATCH + audit) |
| `vs:start`, `vs:p:<project_id>`, `vs:u:<purpose>`, `vs:skip` | worker | start visit: project, purpose (`survey/site_review/meeting/other`), skip location |
| `vs:end`, `vs:done` | worker | end visit (then note/photos), finish → pending |
| `xe:c:<category>`, `xe:p:<project_id>`, `xe:skip`, `xe:ok`, `xe:no` | worker | expense: category, project, skip note/photo, confirm, cancel |
| `c:cancel` | all linked | cancel the running step |
| `u:yes`, `u:no` | all linked | confirm / abort `/unlink` |
Anything else, or a step tapped out of order → callback answer "This menu is out of date, open /menu". Commands: `/start [code]`, `/menu`, `/today`, `/hours`, `/tasks`, `/visit`, `/expense`, `/expenses`, `/help`, `/unlink`, `/cancel`, `/notify on|off`, managers `/approvals` `/team` `/alerts` `/finance`, admins `/devices`.

### Smoke (Django test client, `TELEGRAM_FAKE=1`, copy of the dev DB in the scratchpad; dev DB untouched)
```
--- link ---
✅ Welcome, Demo Worker! This chat is now linked to your SQUAREM account (Worker · employee id EMP001).
--- menu ---
SQUAREM · Demo Worker (Worker)
Choose an option:
buttons: ['m:today', 'm:hours', 'm:tasks', 'm:visit', 'm:addx', 'm:exp', 'm:help']
--- hours ---
My hours and limits
P-001 Demo Villa
This week 9.9 h · This month 81.4 h
Limit: 231.3 h of 352.0 h (65%) · 120.7 h left
P-003 Lakeview School
This week 0.0 h · This month 0.0 h
Limit: 0.0 h of 40.0 h (0%) · 40.0 h left
Overtime (not counted in limits): week 1h 15m · month 6h 15m
--- amount 0 ---
⚠ The amount must be more than zero.
--- expense summary ---
💸 Check your expense
Category: Fuel
Project: P-001 Demo Villa
Amount: ₹1,250.50
Date: 21 Oct 2026
Note: Diesel for site genset
Receipt: 📎 attached
buttons: ['xe:ok', 'xe:no']
--- expense submitted ---
✅ Expense submitted for approval: ₹1,250.50 · Fuel · P-001.
--- manager approvals ---
Approvals · 1 waiting
1. 💸 Expense #9 · ₹1,250.50 · Fuel · P-001 · Demo Worker · 21 Oct 2026
   “Diesel for site genset”
   📎 receipt attached (see the web console)
buttons: ['x:ap:9:0', 'x:rj:9:0', 'm:menu']
--- manager approved (single item) ---
... ✅ Approved by Manager One
second tap answer: Already approved by Manager One
expense status: approved decided_by: manager1 source: telegram receipt: True
```
