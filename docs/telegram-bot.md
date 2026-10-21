# The SQUAREM Telegram bot

The bot lets your team use SQUAREM from their phones: see today's work and project limits, tick off tasks, start and end site visits, send expenses with a receipt photo, and (for managers and admins) approve expenses and visits. It is optional. Without a bot token everything else keeps working and the web console shows the Telegram page as "not configured".

One bot, English, all times in India time (IST). It only works in private chats, except the one group you choose for the evening summary. For the bot shown in your screenshot, set `TELEGRAM_BOT_USERNAME=Squarem_in_bot` after rotating its token. The username is public; the token is secret.

## Set it up

1. **Create or secure the bot.** The token in the screenshot shared for this project has been exposed. In @BotFather send `/revoke` for that bot before using it live, then keep the new token only in Coolify. If creating a new bot, in Telegram open **@BotFather**, send `/newbot`, give it the name `SQUAREM` and a user name that ends in `bot` (for example `squarem_yourcompany_bot`). BotFather replies with a **token** that looks like `123456:ABC...`. Treat it like a password.
2. **Make two random secrets.** Run this twice on any computer with Python 3 and keep the two results:

   ```sh
   python3 -c "import secrets; print(secrets.token_urlsafe(32))"
   ```

   The first is `TELEGRAM_WEBHOOK_SECRET`, the second is `TELEGRAM_WEBHOOK_PATH_SECRET`.
3. **Set the environment variables on the server** (Coolify: your Compose resource, **Environment Variables**; plain Docker: `deploy/.env`):

   | Variable | Value |
   | --- | --- |
   | `TELEGRAM_BOT_TOKEN` | the token from BotFather |
   | `TELEGRAM_BOT_USERNAME` | the bot's user name without `@` |
   | `TELEGRAM_WEBHOOK_SECRET` | secret number 1 |
   | `TELEGRAM_WEBHOOK_PATH_SECRET` | secret number 2 |
   | `TELEGRAM_RECEIPT_REQUIRED` | `0` (receipt photo optional) or `1` (required). Default `0`. |
   | `PUBLIC_BASE_URL` | `https://www.app.squarem.in`, no slash at the end |

4. **Redeploy** the existing app.squarem.in Compose resource so the `app` and the `scheduler` services restart with the new values. (The `scheduler` is a second container that sends queued messages every 10 seconds and the evening summaries. It must be running, or messages will wait.)
5. **Register the webhook.** Open a terminal in the `app` service (Coolify: the `app` service **Terminal**; Docker: `docker compose -f deploy/docker-compose.yml --env-file deploy/.env exec app sh`) and run:

   ```sh
   python manage.py telegram_set_webhook
   ```

   It prints `Webhook set: https://<your domain>/api/telegram/webhook/***` and the number of commands registered. The token is never printed. To switch the bot off again run it with `--delete`.
6. **Check the console.** Sign in as an administrator and open **Telegram** in the sidebar. It should say configured and **Webhook set: Yes**.
7. **Link the first account.** Open **People**, click **Link code** next to your own name. A code (and a `t.me` link) is shown once and works for 24 hours. Open the link on your phone and press **Start**, or send `/start CODE` to the bot. You get "Welcome" and the menu. Back in the console the **Telegram** column shows **Linked**.
8. **Link everyone else** the same way. Managers can generate codes for the workers on their own projects; admins for anyone.
9. Send a test message from the **Telegram** page ("Send test message") to confirm that messages reach your phone.

## What each person sees

Send `/menu` (or `/start`) at any time. Every screen is one message that changes in place, with a **Back to menu** button.

| Who | Menu |
| --- | --- |
| Everyone linked | **Today**, **My hours and limits**, **My tasks**, **Site visit**, **Add expense**, **My expenses**, **Help** |
| Managers also | **Approvals** (expenses and site visits waiting), **Team now**, **Alerts**, **Finance snapshot** (their projects) |
| Admins also | **Devices waiting**, and all projects instead of only their own |

Commands: `/menu /today /hours /tasks /visit /expense /expenses /help /unlink /cancel /notify on|off`, and for managers `/approvals /team /alerts /finance`, for admins `/devices`.

- **Hours and limits** shows this week and this month per project, hours used against the allocation, a warning from 80 % and a stop sign at 100 %. Overtime is shown separately and is not counted against limits.
- **Site visit**: pick project and purpose, optionally share your location or type the place, and tap **End visit** when done; add a note and up to 10 photos, then **Done**. The visit then waits for approval.
- **Add expense**: category, project, amount in rupees (for example `1250` or `1,250.50`), a short note, a receipt photo, then **Confirm**. It waits for approval.

## How approvals work

- Expenses and site visits sent from Telegram start as **pending**. Pending expenses do not count in finance totals until approved.
- Managers of the project and admins get a message with **Approve** and **Reject** buttons. Reject asks for a reason; the worker sees it.
- You can never approve your own submission. A manager can only decide items of their own projects. Workers cannot approve anything.
- The same decision can be made in the web console; whoever acts first wins and the other sees "Already approved by ...".
- The worker is told when the item is decided.

## Quiet hours, the evening summary and alerts

- Between 22:00 and 07:00 IST messages are held back and sent at 07:00. Only the "administrator exit" alert is sent immediately.
- 18:30 IST: every manager and admin gets a summary of their projects (hours, overtime, site-visit hours, pending approvals, open alerts, overdue invoices). 18:45: workers get a short recap of their day. Anyone can turn these off with `/notify off`.
- Alerts, new pending items, decisions, 80 % / 100 % project-limit warnings, devices waiting (admins), and a reminder for a site visit left open for 8 hours are sent as they happen. A visit left open for 14 hours is closed automatically and marked for review.

### Group chat (optional)

Add the bot to a Telegram group and, as a **linked admin**, send `/setgroup` in the group. From then on the group gets one project-level summary at 18:30 (hours, overtime, pending approvals, invoiced / received / outstanding per project). It never shows names or anyone's pay. `/unsetgroup` stops it. Anyone else's `/setgroup` is refused and all other group messages are ignored.

## Security notes

- The bot answers only in private chats (plus `/setgroup`). Unlinked chats get a short "ask your manager for a link code" message and nothing else.
- Telegram must send the header `X-Telegram-Bot-Api-Secret-Token` and the address contains the path secret; anything else gets a plain 404.
- Link codes are single use, valid for 24 hours, and stored only as a hash. Five wrong codes block that chat for one hour.
- **To remove access:** click **Unlink** next to the person on **People** (or they send `/unlink`). Disabling a person unlinks them too.
- **To rotate the token** (if it leaked): in BotFather send `/revoke`, pick the bot, copy the new token, replace `TELEGRAM_BOT_TOKEN`, redeploy, run `telegram_set_webhook` again. To rotate the secrets: generate new ones, redeploy, run `telegram_set_webhook` again.
- The token is never shown in the console, an API response or the logs.
- Wrong-code lockouts and the 30-messages-per-minute limit use expiring database counters shared by all app workers and survive app restarts.

## Troubleshooting

| What you see | Likely cause | What to do |
| --- | --- | --- |
| Opening the webhook address in a browser shows 404 | Normal: only Telegram's POST with the secret header is accepted. If Telegram also reports "404" in the webhook info, the path secret or `TELEGRAM_WEBHOOK_SECRET` differs from what was registered, or the token is empty | Make sure all four variables are set on the `app` service, redeploy, run `telegram_set_webhook` again. |
| The bot is silent | Webhook not registered; wrong `PUBLIC_BASE_URL` (must be public https); the app is down | Console **Telegram** page: is "Webhook set" Yes? Run `telegram_set_webhook`; open `https://<domain>/api/health`; check the `app` logs. |
| Bot replies to commands but notifications never arrive | The `scheduler` service is not running, or it is quiet hours (22:00-07:00) | Check the `scheduler` container is up and its logs show cycles; look at **Telegram** page outbox counts. |
| "That code is not valid" / "expired" / "already used" | Typo, older than 24 h, or used already. A newer code replaces the older one | Generate a fresh code on **People** and use it right away. |
| "Too many wrong codes ... blocked for 1 hour" | Five wrong codes from that chat | Wait an hour, then use a new code. Restarting the app does not clear the database-backed counter. |
| Telegram error 403 in the outbox / person stops getting messages | The person blocked the bot or deleted the chat; the account is then marked inactive | Ask them to open the bot and press Start (writing to the bot reactivates the chat). |
| Outbox shows **failed** rows | Telegram refused the message after 8 tries (bad chat, 403, network down for hours) | Open the **Telegram** page for the counts; read the `scheduler` logs; fix the cause; the next event creates a fresh message. |
| "This menu is out of date, open /menu" | An old button was tapped | Send `/menu`. |
| Expense photo rejected | Not a JPEG/PNG/WebP, or over 10 MB | Send it again as a photo. |

## Manual check with the real Telegram (do this once after deploying)

Needs a real bot token; this cannot be automated.

- [ ] BotFather created the bot; the token is stored only in the server environment.
- [ ] `telegram_set_webhook` printed "Webhook set" and the commands count; **Telegram** page shows configured and webhook set.
- [ ] Opening `https://<domain>/api/telegram/webhook/anything` in a browser shows 404.
- [ ] Link code for yourself (admin): the `t.me` link opens the bot and **Start** links you; People shows **Linked**.
- [ ] `/menu` shows the admin menu; the **/** command list in Telegram shows menu, today, hours, visit, expense, expenses, help, unlink.
- [ ] Link a worker's phone. Worker: **My hours and limits** matches the console for the same person and project.
- [ ] Worker: Add expense (Fuel, a project, 1250, note, a real receipt photo, Confirm). Admin/manager phone receives it with Approve and Reject within seconds.
- [ ] Admin taps Reject with a reason: the worker receives it with the reason; try Approve on a second one: the console shows the expense as approved, source Telegram.
- [ ] The worker tries to approve (opening an old button or the console) and cannot; a submitter cannot approve their own item.
- [ ] Worker: start a site visit with the location button, add a photo, end it; a manager approves it; the console shows the visit.
- [ ] Send the same tap twice quickly: the second answer says it was already decided.
- [ ] Wait for (or temporarily move) 18:30 IST: the summary arrives once, not twice, even after the `scheduler` is restarted.
- [ ] `/setgroup` in a test group as admin; group receives the evening summary with no names or rupee data per person; `/unsetgroup` stops it.
- [ ] Unlink the worker in People; the bot no longer answers them with the menu.
- [ ] Rotate the token with `/revoke`, update `TELEGRAM_BOT_TOKEN`, redeploy, rerun `telegram_set_webhook`; the bot works again.

## Testing without Telegram (developers)

Two small tools in `tools/` (Python standard library only) let you run complete conversations with no Telegram account:

```sh
python3 tools/fake_telegram.py --port 8081                      # a fake Bot API
# backend with TELEGRAM_API_BASE=http://127.0.0.1:8081, TELEGRAM_BOT_TOKEN=123:fake,
# TELEGRAM_WEBHOOK_SECRET=..., TELEGRAM_WEBHOOK_PATH_SECRET=...
python3 tools/telegram_sim.py --base-url http://127.0.0.1:8010 --fake-url http://127.0.0.1:8081 \
  --path-secret ... --secret ... --admin-user admin --admin-pass '...' --scenario all
```

The sim creates two test people (`tgsim-worker`, `tgsim-admin`), links fake chats to them, and prints PASS or FAIL per step. Use a copy of the database, not production.
