# 04/03 — Expenses, invoices, payments, receipts, CSV, audit API

Plan folder: [`00-README.md`](00-README.md) · Model: Sonnet · Prerequisites: 04/02 · Parallel with: 04/01, 04/04

## Decisions you need
M2, M3, M6, M7 (expenses, invoices, payments, receipt, CSV), M8 — run `grep -E '^\| (M2|M3|M6|M7|M8) ' 00-README.md`.

## Read first
`backend/apps/finance/{models,services,permissions,serializers,views}.py` (built by 04/02: models, `effective_invoice_status`, scoping helpers), `backend/apps/projects/scoping.py`, `backend/apps/files/views.py` (authenticated download pattern), `backend/config/urls.py` (the `# finance core (02)` block).

## Scope (files you own)
`backend/apps/finance/{views_records,serializers_records,filters,csv_export,audit,tests_records}.py` (new files only), `backend/config/urls.py` (only a block marked `# finance records (03)`).

## Tasks
1. **ViewSets** `expenses/`, `invoices/`, `payments/` (DRF ModelViewSet) with M6 scoping (queryset limited to `scoped_projects`; create/update with an out-of-scope `project` → 404; worker → 403) and filters from M7 (`project`, `from`, `to`, `category`, `status` using `status_effective`, `invoice`). Invoice serializer returns `received_paise`, `outstanding_paise`, `status_effective`, `payments` (nested read-only). Auto invoice number `SQ-<YYYY>-<NNNN>` when blank (M3).
2. **Rules (M8):** payment ≤ outstanding (400 `Payment exceeds outstanding`); payments on void invoice 409; void with payments 409; delete invoice with payments 409; only draft may change `amount_paise`/`project`; status transitions draft→sent→void, sent→void only (409 otherwise); `due_date ≥ issue_date` (400); amounts per M2 (400); dates not > 366 days ahead (400).
3. **Receipts:** `POST/PATCH expenses/` accept multipart `receipt` (pdf, png, jpg, jpeg, webp by extension and content-type; ≤ `MAX_RECEIPT_BYTES`, else 413); `GET expenses/<id>/receipt` streams with original filename, auth + scope; media is not publicly served outside DEBUG.
4. **Audit:** write an `AuditLog` row for every create/update/delete of expense, invoice, payment, worker rate and project budget (`summary` like `Invoice SQ-2026-0002 amount 250000 -> 300000 paise`); `GET finance/audit?project=` admin only, last 200, newest first.
5. **CSV:** `GET finance/export.csv?kind=expenses|invoices|payments|summary&from&to&project` per M7 (scoped, `text/csv`, `Content-Disposition` filename, header row, `*_paise` integer columns plus `*_rupees` with exactly 2 decimals computed by integer division, never floats; 400 on bad kind / range > 366 days).
6. **Tests (`tests_records.py`):** permissions matrix for each viewset, every 400/409/413 rule above, filters, status_effective on the list, receipt download scope, CSV content and scoping, audit rows written and admin-only read.

## Done when
`cd backend && .venv/bin/python manage.py test` passes, `makemigrations --check` clean. Append `## Result` with route list and sample payloads.

## Result

**Status: done.** `manage.py test` -> 120 tests OK (45 new in `apps/finance/tests_records.py`; 75 earlier stay green). `makemigrations --check` -> No changes detected (no new migrations). Not smoke-tested on :8010; covered by API-client tests.

### Files
New: `backend/apps/finance/{views_records,serializers_records,filters,csv_export,audit,tests_records}.py`. Edited: `backend/config/urls.py` (blocks marked `# finance records (03)`). Media is only served via `static()` when DEBUG; receipts are otherwise reachable only through the authenticated route.

### Routes (all `/api/`, staff token; worker 403, no token 401; out-of-scope rows/projects/parents 404)
- `GET|POST expenses/`, `GET|PATCH|PUT|DELETE expenses/<id>/`, `GET expenses/<id>/receipt` (no-slash and `/receipt/` both work; attachment, original basename, `nosniff`)
- `GET|POST invoices/`, `GET|PATCH|PUT|DELETE invoices/<id>/`
- `GET|POST payments/`, `GET|PATCH|PUT|DELETE payments/<id>/`
- `GET finance/audit?project=` (admin only, last 200, newest first)
- `GET finance/export.csv?kind=expenses|invoices|payments|summary&from&to&project`
Lists are plain JSON arrays (no pagination). Filters: expenses `project, from, to (date), category`; invoices `project, from, to (issue_date), status (status_effective: draft|sent|partial|overdue|paid|void)`; payments `project, invoice, from, to (date)`. Bad id/date/enum or span > 366 days -> 400; `?project=` out of scope -> 404.

### Payloads
Expense (create via JSON or multipart; `receipt` is write-only):
```json
POST {"project":1,"date":"2026-10-17","category":"travel","amount_paise":12345,"vendor":"Ola","description":""}
-> 201 {"id":9,"project":1,"project_code":"P-001","date":"2026-10-17","category":"travel","amount_paise":12345,
 "vendor":"Ola","description":"","has_receipt":false,"receipt_url":null,"receipt_name":null,
 "created_by_name":"Demo Manager","created_at":"..."}
```
With a receipt: `has_receipt:true, receipt_url:"/api/expenses/9/receipt", receipt_name:"taxi.png"`.

Invoice (`number` optional -> `SQ-<YYYY>-<NNNN>`, per issue year; `status` defaults draft, create as void -> 400):
```json
POST {"project":1,"issue_date":"2026-10-18","due_date":"2026-11-17","amount_paise":250000,"notes":""}
-> 201 {"id":6,"number":"SQ-2026-0006","project":1,"project_code":"P-001","issue_date":"2026-10-18",
 "due_date":"2026-11-17","amount_paise":250000,"status":"draft","status_effective":"draft","received_paise":0,
 "outstanding_paise":250000,"notes":"","payments":[],"created_at":"..."}
```
`payments[]` items: `{"id","date","amount_paise","method","reference"}`.

Payment:
```json
POST {"invoice":6,"date":"2026-10-18","amount_paise":100000,"method":"upi","reference":"U1"}
-> 201 {"id":4,"invoice":6,"invoice_number":"SQ-2026-0006","project":1,"date":"2026-10-18","amount_paise":100000,
 "method":"upi","reference":"U1","created_at":"..."}
```
Audit row: `{"id","at","action":"update","model":"Invoice","object_id":"6","user":1,"user_name":"...","project":1,"project_code":"P-001","summary":"Invoice SQ-2026-0006 amount 250000 -> 300000 paise"}`.

### Errors
400 `{"detail":"<first message>","errors":{...}}` for validation (amount outside 1..10^12 or non-integer, date > 366 days ahead, `due_date` before `issue_date`, duplicate number, bad type/extension/category/method, `Payment exceeds outstanding`, amount below already-received, payment moved to another invoice). 409 `{"detail"}` for bad status transition, amount/project change on a non-draft invoice, payment on a void invoice, voiding or deleting an invoice with payments. 413 `{"detail"}` for a receipt over `MAX_RECEIPT_BYTES`.

### CSV
`text/csv; charset=utf-8`, `Content-Disposition: attachment; filename="<kind>_<from>_<to>.csv"`; default range as in `parse_range`. Each `*_paise` column is followed by `*_rupees` (integer divmod, `-` sign kept). Columns: expenses `id,project_code,project_name,date,category,vendor,description,amount_paise,amount_rupees`; invoices `id,number,project_code,issue_date,due_date,status,status_effective,amount_(paise,rupees),received_*,outstanding_*,notes`; payments `id,invoice_number,project_code,date,method,reference,amount_*`; summary one row per scoped project with the 9 money keys (each paired with rupees) plus `margin_pct,budget_used_pct` (blank when null). No rate/per-worker columns. Free-text cells starting with `= + - @` get a leading `'`. Bad kind/range/project -> 400; out-of-scope `project` -> 404.

### Notes / decisions
- Invoice `due_date` is not subject to the 366-day-ahead limit (only `issue_date`), since due dates are naturally later.
- Replacing a receipt via PATCH, or deleting an expense, removes the old file from storage. Expense audit summaries use `Expense #<id> field old -> new` diffs; create summaries name category, amount and project code.
- Worker rate and budget audit rows (slice 02) share the same `finance/audit` endpoint.
