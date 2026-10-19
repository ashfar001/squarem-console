# SQUAREM frontend runbook

Use Node.js and npm. From the project folder run `npm install`, then `npm run dev -- --host 127.0.0.1 --port 5187 --strictPort`. Open `http://127.0.0.1:5187`. To produce static assets run `npm run build`; Vite writes `dist/`. Deployment is not configured.

Demo administrator: `admin`; project manager: `manager`. Both use `squarem123`. These are published fictional demo credentials. Worker accounts are rejected by the console. Sessions expire 12 hours after sign-in. Sign out to switch roles.

Data and theme persist in this browser's local storage. Open Help & information and choose Reset demo data to restore fictional seed records. The confirmation discards demo edits. Browsers have separate storage; this is not a shared database.

Run `tools/verify-slice.sh` for typecheck, lint, production build and domain tests. Run a particular domain spec by passing its file path. Browser test source is in `tests/e2e`; it was not executed during this handover. CUA smoke and visual evidence are documented in `docs/acceptance/README.md`.

The UI covers projects, activity, reports, files, administration and finance. INR calculations use integer paise; activity uses India report dates. Eight daily hours is the demo overtime threshold. Labour counts active plus idle, excludes lunch, and prices overtime at 1.5×. Missing rates make costs provisional. Invoice profit is invoiced less costs, not cash received less costs.

This build is a frontend prototype. Authentication and role filtering are demonstration logic, not a server security boundary. No real PCs, agent, CAD editor, backup service, database, payments, tax system or receipt upload is connected. File downloads are explicitly labelled sample revision notes. Do not enter actual secrets, employee records or financial data. Production readiness requires backend authorization, persistence, rate secrecy, integrations and operational testing.

Manual follow-up: validate the complete keyboard/screen-reader workflow; inspect downloaded XLSX contents; exercise all destructive and upload-preview forms; run the browser automation suite and multiple browsers; validate actual external integrations when built.
