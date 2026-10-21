# ConsultAgent: master plan

Windows workstation agent (Flutter, `agent/`) for a construction consultancy. Backend is built separately; the agent runs against the contract in the root README and a mock API.

## Module execution order

| NN | Plan | Summary |
| --- | --- | --- |
| 00 | (built) Phase 1 scaffold | Config, drift DB v1, models, MockApiClient, login, project select. See git history. |
| 01 | [CAD-triggered sessions](plans/01-cad-sessions/00-README.md) | Prompt on CAD launch, timer, lunch break, 5 PM cut-off + overtime, files, backup, end of day; builds on 00 |
| 02 | (built) [Backend, manager console and agent wiring](plans/02-backend-web/00-README.md) | Role-scoped manager API (live board, hours, alerts, files), React console, Flutter HttpApiClient; requires 01. Accepted 2026-10-17; agent real-mode run on Windows still manual |
| 03 | (built) [Web console redesign](plans/03-web-redesign/00-README.md) | Design reference in the side canvas, design system + restyled React console; requires 02. Accepted 2026-10-18; checks on real phones and screen readers are still manual |
| 04 | (built) [SQUAREM brand and project finance](plans/04-brand-finance/00-README.md) | Monochrome SQUAREM branding with logo; per-project budget, labour cost from hours x worker rates, expenses, invoices and payments, margin; role-scoped; requires 02, 03. Accepted 2026-10-18; checks on real phones, screen readers and a human design review against the reference are still manual |
| 05 | (built) [Connect frontend to backend, deploy, link agent](plans/05-connect-deploy/00-README.md) | /api/app API over the Django models, SQUAREM frontend on real data, Docker/Caddy deployment, agent link doc and simulator, full feature walkthrough; requires 02, 04. Accepted 2026-10-19; `compose up` with HTTPS on a real server, the backup script against live containers, the agent on a real Windows PC against the deployed domain, and phone/screen-reader checks are still manual |
| 06 | (built) [Telegram bot](plans/06-telegram-bot/00-README.md) | Worker/manager/admin Telegram bot: linking, menus, hours and limits, site visits, expenses with receipts and approvals, alerts and daily summaries, web approvals; requires 04, 05. Automated acceptance passed; real Telegram phone/webhook checks remain manual; agent ZIP UX integrated afterward and tested separately |
