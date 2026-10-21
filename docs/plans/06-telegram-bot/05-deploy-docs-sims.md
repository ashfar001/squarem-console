# 06/05 — Deployment, docs and Telegram simulators

Plan folder: [`00-README.md`](00-README.md) · Model: Sonnet · Prerequisites: 06/02, 06/03 · Parallel with: none

## Decisions you need
T1, T12, T14 — run `grep -E '^\| (T1|T12|T14) ' 00-README.md`.

## Read first
`deploy/docker-compose.yml`, `deploy/coolify/docker-compose.yml`, `deploy/coolify/docker-compose.external-db.yml`, `deploy/.env.example`, `deploy/coolify/README.md`, `deploy/README.md`, `docs/agent-linking.md` (doc style), `tools/agent_sim.py` (simulator style), `backend/apps/telegram/{webhook,client,testing}.py` and the `## Result` sections of slices 02 and 03.

## Scope (files you own)
`deploy/**`, `docs/telegram-bot.md`, `tools/fake_telegram.py`, `tools/telegram_sim.py`, `README.md`.

## Tasks
1. **Compose (T12):** add a `scheduler` service to all three compose files: same build as `app`, `restart: unless-stopped`, command `python manage.py run_scheduler`, same environment and DB as `app` (copy the variables; for the external-db file use the same `DATABASE_URL`), no ports, `depends_on` the database/app as `app` does, no healthcheck needed. Add `TELEGRAM_BOT_TOKEN`, `TELEGRAM_BOT_USERNAME`, `TELEGRAM_WEBHOOK_SECRET`, `TELEGRAM_WEBHOOK_PATH_SECRET`, `TELEGRAM_RECEIPT_REQUIRED` (default `0`) and `PUBLIC_BASE_URL` to the `app` and `scheduler` environments as **optional** (`${VAR:-}`), so the stack still starts without them. Validate with `docker compose -f <file> config` using sample values (these four files must all validate); do not build or run images.
2. **Env docs:** update `deploy/.env.example` and `deploy/coolify/README.md` with the new variables, how to generate the two secrets (`python3 -c "import secrets; print(secrets.token_urlsafe(32))"`), and where in Coolify to add them.
3. **`docs/telegram-bot.md` (plain language, numbered):** create the bot in @BotFather (`/newbot`, name `SQUAREM`, username ending `bot`), copy the token, set the env variables on the server, redeploy, run `python manage.py telegram_set_webhook` (Coolify: the `app` service **Terminal**), check the **Telegram** admin page shows webhook set, generate a link code on the People page and link a first account, what workers/managers/admins see (the menu table from T3), how approvals work, quiet hours and the 18:30 summary, group setup with `/setgroup`, security notes (private chats only, revoke by unlink, rotate token with BotFather `/revoke`), troubleshooting table (webhook 404, bot silent, "link code invalid", 403 blocked, outbox failed rows), and a **manual real-Telegram test checklist** for the user.
4. **`tools/fake_telegram.py`** (stdlib `http.server`): a local fake Telegram Bot API on a port you pass (`--port 8081`), implementing `/bot<token>/sendMessage`, `editMessageText`, `answerCallbackQuery`, `sendPhoto`, `getFile`, `deleteMessage`, `setWebhook`, `setMyCommands` and `/file/bot<token>/<path>`; keeps an in-memory log you can read at `GET /_log` (JSON) and clear with `POST /_reset`; serves a tiny PNG for any file id; can simulate errors with `POST /_fail {"method":"sendMessage","status":429,"retry_after":2,"count":1}`. The backend uses it when `TELEGRAM_API_BASE=http://127.0.0.1:8081` (add this optional setting read in `client.py`'s base URL — **if `client.py` does not already read it, add only that one setting read in a way that is a no-op by default and note it in `## Result`**; slice 02 owns that file otherwise).
5. **`tools/telegram_sim.py`** (stdlib): drives full conversations by POSTing Telegram-shaped updates to `<base>/api/telegram/webhook/<path_secret>` with the secret header, reading the replies from `fake_telegram.py`'s log; scenarios `link`, `worker`, `visit`, `expense`, `approval`, `all`; prints one PASS/FAIL line per step, exits non-zero on the first failure, never prints secrets; arguments `--base-url`, `--fake-url`, `--path-secret`, `--secret`, `--admin-user/--admin-pass` (to create a person, generate the link code via the API, and approve things), idempotent on re-run.
6. **README:** add a short Telegram section (what it is, link to `docs/telegram-bot.md`, the env variables).

## Done when
All four compose files validate with `docker compose config`; `python -m py_compile tools/fake_telegram.py tools/telegram_sim.py` passes; with the backend on a COPY of the dev DB (port 8010, `TELEGRAM_FAKE` **off**, `TELEGRAM_API_BASE` pointing at the fake on 8081, token `123:fake`) `tools/telegram_sim.py --scenario all` passes twice (second run no duplicates). Both servers started/stopped by PID. Append `## Result` with the commands you ran and the PASS lines.

## Result
Status: DONE.

### Files
`deploy/docker-compose.yml`, `deploy/coolify/docker-compose.yml`, `deploy/coolify/docker-compose.external-db.yml` (new `scheduler` service + optional Telegram variables on `app` and `scheduler`), `deploy/.env.example`, `deploy/README.md`, `deploy/coolify/README.md`, `docs/telegram-bot.md` (new), `tools/fake_telegram.py` (new), `tools/telegram_sim.py` (new), `README.md` (Telegram section, tools row).

### Decisions and notes
- **`TELEGRAM_API_BASE`: no backend change.** `backend/apps/telegram/client.py` already reads it (`TelegramClient.base = TELEGRAM_API_BASE or https://api.telegram.org`, used for both `/bot<token>/<method>` and `/file/bot<token>/<path>`), so I added nothing and no extra test.
- `scheduler`: same build and environment as `app` (the external-db file reuses `DATABASE_URL`), `command: python manage.py run_scheduler`, `restart: unless-stopped`, no ports, no healthcheck, media volume mounted, `depends_on` db healthy (where there is a db) and `app` healthy (so migrations are done first). Telegram variables are `${VAR:-}` (`TELEGRAM_RECEIPT_REQUIRED` defaults `0`), so the stack validates and starts without them.
- The per-process LocMem limitation (wrong-code lockout, 30 updates/min) is documented in `docs/telegram-bot.md` (Security notes).
- The sim waits to the next minute and resends once if the bot stays silent (the bot drops updates over 30/min/chat silently; a previous run in the same minute counts). A back-to-back second run therefore takes about 1-2 minutes longer. During quiet hours (22:00-07:00 IST) notification-to-other-chat steps print `SKIPPED` instead of failing.
- **Bug found in another slice (not fixed, out of scope):** `notify.on_alert` builds the Acknowledge button as `a:ack:<alert id>` (slice 03) but the dispatcher handles `al:<alert id>` (slice 02, `screens.alerts_screen` uses `al:`); `a:ack:` falls through to "This menu is out of date". Fix: change `notify.py` to `al:<id>` (or add `a:ack` to the dispatcher). Also `docs/telegram-bot.md` does not mention the button, so it needs no change.

### Commands run and results
```
docker compose -f <file> config   (sample env values; deploy/docker-compose.yml with a temporary deploy-like dir because it needs deploy/.env)
  deploy/docker-compose.yml                         PASS (scheduler present, run_scheduler, token "" when unset, 1:x when set)
  deploy/coolify/docker-compose.yml                 PASS (also validates with no TELEGRAM_* set)
  deploy/coolify/docker-compose.external-db.yml     PASS (also validates with no TELEGRAM_* set)
python3 -m py_compile tools/fake_telegram.py tools/telegram_sim.py     PASS
sqlite3 backend/db.sqlite3 ".backup <scratchpad>/sim.sqlite3"; manage.py migrate; manage.py seed_demo   (on the COPY; backend/db.sqlite3 untouched, mtime unchanged)
python3 tools/fake_telegram.py --port 8081 &     (stopped by PID)
DATABASE_URL=sqlite:///<copy> MEDIA_ROOT=<scratchpad>/media TELEGRAM_BOT_TOKEN=123:fake TELEGRAM_API_BASE=http://127.0.0.1:8081 \
  TELEGRAM_WEBHOOK_SECRET=... TELEGRAM_WEBHOOK_PATH_SECRET=... (TELEGRAM_FAKE unset) manage.py runserver 8010 --noreload &   (stopped by PID)
python3 tools/telegram_sim.py --base-url http://127.0.0.1:8010 --fake-url http://127.0.0.1:8081 --path-secret ... --secret ... \
  --admin-user admin --admin-pass ... --scenario all        (run twice in a row)
```
Both runs: 33 PASS lines, `ALL STEPS PASSED`, exit 0. Second run: `PASS sim people and project assignment (worker exists, admin exists, on P-001)`, `PASS console shows both sim people linked once` (still exactly 2 `tgsim-*` people and 2 telegram accounts in the DB). Steps (each run):
```
PASS unlinked chat gets the link instructions / wrong link code is refused / webhook rejects bad secrets (3 bad requests -> 404)
PASS worker links with a code (code works once) / admin links and sees the admin menu / console shows both sim people linked once / repeated update is ignored
PASS worker menu (7 buttons) / worker screen m:today, m:hours, m:tasks, m:exp, m:help / worker cannot open approvals / unknown button is answered politely
PASS worker starts and ends a site visit (visit N pending, 1 photo) / visit has its note and photo / admin is told about the pending visit
PASS worker adds an expense with a receipt photo (expense N pending, 125050 paise) / receipt photo is attached / admin is told about the pending expense / expense stays pending until decided
PASS worker submits two expenses and a visit / worker cannot approve / admin sees the approvals list / admin approves an expense in the bot (worker told)
PASS second tap changes nothing / admin rejects an expense with a reason (worker told with the reason) / admin approves a site visit / console shows the decision
```
Scenarios `worker` and `approval` also pass on their own. Servers on 8010 and 8081 stopped by PID; user dev servers on 8000/5174 not touched.
