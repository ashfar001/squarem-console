# 04/02 — Finance schema, labour cost and summary API

Plan folder: [`00-README.md`](00-README.md) · Model: Opus · Prerequisites: none · Parallel with: 04/01

## Decisions you need
M2, M3, M4, M5, M6, M7 (summary, project finance, worker-rates only), M10, M11 — run `grep -E '^\| (M2|M3|M4|M5|M6|M7|M10|M11) ' 00-README.md`.

## Read first
`backend/apps/projects/{models,scoping,usage}.py` (`scoped_projects`, `used_seconds`), `backend/apps/tracking/models.py` (Heartbeat: `from_at`, `active_secs`, `overtime_secs`, session→worker/project), `backend/apps/accounts/permissions.py` (`IsAdminRole`, `IsStaffRole`), `backend/apps/tracking/views.py` (hours report style for date ranges), `backend/config/urls.py`, `backend/apps/accounts/management/commands/seed_demo.py`.

## Scope (files you own)
`backend/apps/finance/**` (new app `apps.finance`, label `finance`: `models.py`, `migrations/`, `services.py` (labour/totals), `serializers.py`, `views.py`, `permissions.py`, `tests.py`), `backend/apps/projects/models.py` (only `budget_paise`), `backend/apps/projects/migrations/**` (new migration), `backend/apps/projects/serializers.py` (expose `budget_paise`, writable for admin and scoped managers), `backend/config/settings.py` (INSTALLED_APPS, `OVERTIME_MULTIPLIER_PCT`, `MAX_RECEIPT_BYTES`), `backend/config/urls.py` (router entries for rates/summary/project-finance only, in a block marked `# finance core (02)`), `backend/apps/accounts/management/commands/seed_demo.py` (M10 additions).

## Tasks
1. **Models + migrations (M3):** `WorkerRate`, `Expense`, `Invoice`, `Payment`, `AuditLog` (fields per M3/M8), `Project.budget_paise`. Create all models now (slice 03 builds their endpoints). Constraints: positive-amount check constraints, unique `(worker, effective_from)`, unique invoice `number`.
2. **`services.py`:** `labour_cost(project_ids, date_from, date_to, by_worker=False)` per M4 (group heartbeats by (worker, local date), integer math with half-up rounding, rate lookup with history, overtime multiplier from settings, `missing_rate` collection); `project_totals(project, date_from, date_to)` and `portfolio_totals(user, ...)` per M5 using only integer paise; `effective_invoice_status(invoice, received, today)`; `by_month` series.
3. **Endpoints (M6/M7):** `GET /api/finance/summary`, `GET /api/projects/<id>/finance` (with `by_month`, `expenses_by_category`, admin-only `labour_by_worker` and `missing_rate_workers`; managers get `labour_incomplete` only), admin-only `worker-rates/` CRUD with `?worker=`. Scoping through `scoped_projects(request.user)`; out-of-scope project → 404; worker role → 403; range > 366 days → 400. Managers: strip every per-worker amount and any rate field.
4. **Seed (M10):** rates, budgets, 8 expenses (create the model rows directly; receipt png via a 1×1 PNG `ContentFile`), invoices 0001–0004 with payments so statuses paid/partial/overdue/sent/draft exist (use dates relative to today so `overdue` stays overdue), idempotent.
5. **Tests (M11):** labour: single rate, rate change mid-range, overtime multiplier, rounding, missing rate (cost 0 + flag), idle/breaks excluded; totals and each `status_effective`; permissions matrix admin / manager A / manager B / worker over summary, project finance and worker-rates (assert manager JSON contains no `hourly_paise`, `labour_by_worker`, `missing_rate_workers`); range validation.

## Done when
`cd backend && .venv/bin/python manage.py test` passes (existing 47+ tests stay green), `makemigrations --check` clean, `seed_demo` runs twice without duplicating. Append `## Result` with the exact response shapes.

## Result

**Status: done.** `manage.py test` → 75 tests OK (27 new in `apps/finance/tests.py`, the 48 existing stay green). `makemigrations --check` → No changes detected. New migrations `finance/0001_initial.py`, `projects/0003_project_budget_paise.py`, applied to the dev DB `backend/db.sqlite3` with `migrate`. `seed_demo` was run twice on a **copy** of the dev DB (3 rates, 8 expenses, 5 invoices, 2 payments both times) and smoke-tested on :8010; the dev DB itself was migrated but not re-seeded (run `manage.py seed_demo` to get finance demo data).

### Files
- `backend/apps/finance/` — `apps.py`, `models.py` (WorkerRate, Expense, Invoice, Payment, AuditLog), `migrations/0001_initial.py`, `services.py`, `permissions.py`, `serializers.py`, `views.py`, `tests.py`
- `backend/apps/projects/models.py` (`budget_paise` BigInt default 0), `migrations/0003_project_budget_paise.py`, `serializers.py` (`budget_paise` read/write, 0 … 10^12)
- `backend/config/settings.py` (`apps.finance`, `OVERTIME_MULTIPLIER_PCT = 150`, `MAX_RECEIPT_BYTES = 10485760`), `backend/config/urls.py` (`# finance core (02)` blocks)
- `backend/apps/accounts/management/commands/seed_demo.py` (`_finance`)

### Schema notes
- All FKs `on_delete=CASCADE` (project → expenses/invoices, invoice → payments); the M8 409 rules belong in the API layer (slice 03). `created_by`/`AuditLog.user` are `SET_NULL`.
- Check constraints `amount_paise > 0` on Expense/Invoice/Payment and `hourly_paise > 0` on WorkerRate; unique `(worker, effective_from)`; `Invoice.number` unique. `Expense.receipt` uploads to `receipts/%Y/%m/`.
- `AuditLog(user, action create|update|delete, model, object_id, project FK nullable, at, summary)` — `project` added so `finance/audit?project=` can filter. Helper `services.audit(user, action, obj, summary, project)` writes a row; slice 03 should reuse it. 02 already audits worker-rate create/update/delete and budget changes via the finance PATCH.

### Services (`apps/finance/services.py`)
- `labour_cost(project_ids, date_from, date_to, by_worker=False)` → `{project_id: {labour_paise, labour_incomplete, missing_rate_workers:[{id,name}], by_month:{'YYYY-MM': paise}, by_worker?:[{worker_id,name,hours_secs,overtime_secs,labour_paise}]}}`. Heartbeats are selected by local `from_at` date and grouped by (project, worker, local date); cost is `rhu(active×rate/3600) + rhu(overtime×rate×PCT/360000)`. Idle seconds and break events never count.
- `effective_invoice_status(invoice, received, today=None)`, `invoice_received(ids)`, `project_totals(project, from, to, today=None, admin=False)`, `portfolio_totals(user, from, to, today=None)`, `parse_range(params)` / `BadRange`, `round_half_up_div`, `pct`, `months_between`, `audit`.
- **Range semantics:** expenses by `date`, invoices by `issue_date` (void excluded), and `received` = every payment on those invoices (no date cutoff, so it matches `status_effective`). In `by_month`, received is grouped by payment date. `overdue` uses today, not `to`. `margin_pct` and `budget_used_pct` are floats rounded half-up to 1 decimal (null when the denominator is 0). Portfolio `totals.budget_used_pct` counts only projects that have a budget.
- **Default range** when `from`/`to` are omitted: the 1st of the month 11 months back through today (12 months for `by_month`). If only one bound is given, the other is filled in to a span of at most 366 days. Inclusive span > 366 days, `to < from`, or a bad date → 400 `{"detail": ...}`.

### Endpoints and exact shapes
Every route here: worker role → 403, no/invalid token → 401.

`GET /api/finance/summary?from=YYYY-MM-DD&to=YYYY-MM-DD` (admin + manager, scoped):
```json
{"from":"2025-11-01","to":"2026-10-18",
 "totals":{"budget_paise":320000000,"labour_paise":523750,"expenses_paise":22809950,"cost_paise":23333700,
   "invoiced_paise":128000000,"received_paise":40000000,"outstanding_paise":88000000,"overdue_paise":40000000,
   "profit_paise":104666300,"margin_pct":81.8,"budget_used_pct":7.3,"labour_incomplete":false},
 "projects":[{"id":1,"code":"P-001","name":"Demo Villa","client":"Acme","budget_paise":120000000,
   "labour_paise":166250,"expenses_paise":5210000,"cost_paise":5376250,"invoiced_paise":55000000,
   "received_paise":40000000,"outstanding_paise":15000000,"overdue_paise":0,"profit_paise":49623750,
   "margin_pct":90.2,"budget_used_pct":4.5,"labour_incomplete":false}, ...]}
```

`GET /api/projects/<id>/finance?from&to` (out-of-scope or unknown → 404). Admin response (from seed, 2026-09-01…2026-10-18):
```json
{"id":1,"code":"P-001","name":"Demo Villa","client":"Acme","budget_paise":120000000,"labour_paise":166250,
 "expenses_paise":3710000,"cost_paise":3876250,"invoiced_paise":25000000,"received_paise":10000000,
 "outstanding_paise":15000000,"overdue_paise":0,"profit_paise":21123750,"margin_pct":84.5,"budget_used_pct":3.2,
 "labour_incomplete":false,"from":"2026-09-01","to":"2026-10-18",
 "by_month":[{"month":"2026-09","labour_paise":0,"expenses_paise":860000,"invoiced_paise":25000000,"received_paise":0},
             {"month":"2026-10","labour_paise":166250,"expenses_paise":2850000,"invoiced_paise":0,"received_paise":10000000}],
 "expenses_by_category":[{"category":"software","amount_paise":2400000},{"category":"printing","amount_paise":860000},
                         {"category":"travel","amount_paise":450000}],
 "labour_by_worker":[{"worker_id":2,"name":"Demo Worker","hours_secs":4500,"overtime_secs":1200,"labour_paise":166250}],
 "missing_rate_workers":[]}
```
`by_month` lists every month in the range, including months with all zeros. `expenses_by_category` lists only non-zero categories, largest first. The manager response is the same without `labour_by_worker` and `missing_rate_workers`; `permissions.strip_for_role` also removes any `hourly_paise`/`rate`/`rates` key.

`PATCH /api/projects/<id>/finance` `{"budget_paise": int ≥ 0}` → `{"id":1,"budget_paise":2000000}` for admin or a scoped manager (managers cannot PATCH `/api/projects/<id>/`, which stays admin-write only). Out of scope → 404; negative/float/> 10^12 → 400 `{"detail","errors"}`. Writes an AuditLog row. Admin can also PATCH `budget_paise` on `/api/projects/<id>/`, and `budget_paise` is now in every project payload.

`/api/worker-rates/` (admin only; managers and workers 403), ModelViewSet without pagination, `?worker=<id>`:
```json
[{"id":2,"worker":2,"worker_name":"Demo Worker","hourly_paise":95000,"effective_from":"2026-10-01","created_at":"2026-10-18T10:12:15.677504Z"}, ...]
```
POST/PATCH body `{worker, hourly_paise (1…10^12 int), effective_from}`. A duplicate `(worker, effective_from)` or a bad amount → 400 `{"detail":"...","errors":{...}}`; DELETE → 204.

### Seed (M10)
Rates EMP001 85000 from 2026-01-01 and 95000 from 2026-10-01; EMP002 110000 from 2026-01-01. Budgets P-001 120,000,000 and P-002 200,000,000, set only when the budget is 0. 8 expenses across all 7 categories (the "Site visit taxi" one has a 1×1 PNG receipt). Invoices `SQ-2026-0001` paid, `-0002` partial, `-0003` overdue, `-0004` draft, plus **`-0005` sent**, which was added because 4 invoices cannot show all 5 statuses. Dates are relative to today. Idempotent via get_or_create keys: invoice number, payment reference `<number>-PAYn`, and expense (project, description).
