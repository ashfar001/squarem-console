# 05/02 — `/api/app/` read and write API

Plan folder: [`00-README.md`](00-README.md) · Model: Opus · Prerequisites: 05/01 · Parallel with: none

## Decisions you need
I1, I2, I3, I5, I6, I12 — run `grep -E '^\| (I1|I2|I3|I5|I6|I12) ' 00-README.md`. Also plan 04 M2, M5, M6, M8 (money rules, definitions, permissions, business rules): `grep -E '^\| (M2|M5|M6|M8) ' ../04-brand-finance/00-README.md`.

## Read first
`web/src/contracts/index.ts` (the exact target shapes), `web/src/features/{projects/domain.ts,finance/domain.ts,admin/model.ts}` (validators to mirror; long lines: print with python slices), `backend/apps/finance/{services.py,views_records.py,serializers_records.py}` (labour, totals, invoice status), `backend/apps/projects/scoping.py`, `backend/apps/tracking/views.py` (live/hours helpers), `backend/apps/files/{models.py,views.py}`.

## Scope (files you own)
`backend/apps/appapi/**` (new app `apps.appapi`: `serializers.py`, `bootstrap.py`, `views.py`, `validators.py`, `urls.py`, `tests*.py`), `backend/config/urls.py` (one block `# app api (05)`), `backend/config/settings.py` (INSTALLED_APPS and `DEFAULT_THROTTLE_RATES['app']='600/min'` only).

## Tasks
1. **Serializers (frontend shape):** one function per entity producing exactly the `contracts` shape: person (`initials` from name, `employeeId`, `enabled`, `avatar` URL or null), project (`allocatedSeconds` = total_hours×3600 rounded, `exhaustionPolicy` warn/block, `managerIds`, `memberIds`, `allocations` {personId: seconds}, `folders` = folder_template, `status`, dates ISO, `progress`, `color`), task, session (I6: sums, `overtimeSeconds`, `breakSeconds`, `lunch`, `activity`, `app`, `unexpectedEnd`, 90-day window), alert, file (folder/name split on the last `/` of path, `type` from extension, `size` display string like `2.4 MB`, `updatedAt`, `editingBy` = checked-out worker id, `versions` newest first with `url` = `/api/app/files/versions/<id>/download`), dailyReport (`taskIds`, `hours` = that worker's active hours on that date and project), device (`personId`, `name`=pc_name, `os`, `ip`, `lastSeen`), rate, expense (`supplier`, `receipt` = receipt URL or null), invoice (`state` draft/sent/cancelled, `description`=notes), payment (`UPI` etc.).
2. **`GET /api/app/bootstrap` (I2):** scoped via `scoped_projects/scoped_workers`; managers get `rates=[]`, `devices=[]`, no admins in `people`, and a `finance` block without per-worker data; admins get everything; `finance` from plan 04 services (`from` = start of the current financial year 1 April, `to` = today, overridable with `?from&to`). Add `user` (the caller in person shape) and `now`/`today`. Query efficiently (prefetch; target < 25 queries and < 400 ms on the seed).
3. **Writes (I3):** implement every endpoint listed in I3 with the validators mirroring the frontend ones (project: unique code case-insensitive, ≥1 manager with role manager, members role worker, due ≥ start, unique non-empty folders, allocations only for members; task: status enum, allocation ≥ 0, assignee must be a member; person: unique username/email/employeeId (auto `SQ-NNN`), role in admin/manager/worker, password required for admin/manager, PIN 4–8 digits for worker, admin only; rate: unique (person,date), > 0, workers only, admin only; device status approved/blocked, admin only; alerts read/acknowledge; expenses/invoices/payments reuse plan 04 rules and services; invoice `cancel` only without payments, `send` only from draft). Files upload: `POST files` multipart (`project`,`folder`,`name`,`note`,`file`) creates `ProjectFile`/next `FileVersion`, max 200 MB (413), scope-checked; download streams with the original name. Receipts: max 10 MB, types per plan 04. Every write calls `finance.services.audit` (extend its `model` names as needed without changing its signature).
4. **Permissions:** admin all; manager only their projects' data (out of scope → 404; manager attempts on people-admin, rates, devices → 403); worker role → 403 everywhere; unauthenticated → 401. Apply the `app` throttle scope to the views.
5. **Tests:** per endpoint: success, validation 400 (field errors map), 404 out-of-scope, 403 role, 409 business rules; bootstrap shape test comparing key sets with `web/src/contracts/index.ts` field names (parse the TS interfaces in the test with a small regex); enum mappings (warn/allow, cancelled/void, UPI/upi); session derivations with controlled heartbeats/events (active/idle/offline, lunch, break seconds, overtime seconds, top app); managers never receive `hourly`/rates or per-worker labour; query-count budget; file and receipt upload/download scope.

## Done when
`cd backend && .venv/bin/python manage.py test` passes (existing tests untouched and green), `makemigrations --check` clean. Smoke: on a COPY of the dev DB with `seed_demo`, `curl` login then `GET /api/app/bootstrap` as admin and as manager1 on port 8010 and paste the top-level keys and counts into `## Result`. Append `## Result` with the endpoint list and one sample payload per entity.

## Result
STATUS: DONE. `manage.py test`: 184 tests OK (139 existing + 45 new in `apps/appapi/tests.py`). `makemigrations --check` is clean because the new app has no models. Smoke test on :8010 used a `.backup` copy of the dev DB after `seed_demo`. `backend/db.sqlite3` was not touched.

**Files.** New app `backend/apps/appapi/`:
- `serializers.py`: the frontend shapes and enum maps.
- `bootstrap.py`: the read model.
- `scope.py`: caller scoping.
- `validators.py`: server copies of the frontend validators.
- `views.py`, `urls.py`, `tests.py`.

`config/urls.py` gains the `# app api (05)` block. `config/settings.py` gains `apps.appapi` and the `'app': '600/min'` throttle rate.

**Endpoints** (all under `/api/app/`; token auth; `app` throttle scope)

Read:
- `GET bootstrap?from&to`: the read model.

Admin only (a manager gets 403):
- `POST projects`
- `POST people`, `PATCH people/<id>`
- `POST rates`
- `PATCH devices/<id>`

Admin, or a manager within their own projects:
- `PUT projects/<id>`
- `POST tasks`, `PATCH tasks/<id>`
- `POST alerts/read` (`{ids}` or `{all:true}`), `POST alerts/<id>/acknowledge`
- `POST expenses`, `PUT expenses/<id>` (JSON or multipart with an optional `receipt`), `GET expenses/<id>/receipt`
- `POST invoices`, `PUT invoices/<id>`, `POST invoices/<id>/send`, `POST invoices/<id>/cancel`
- `POST payments`
- `POST files`: multipart with `project`, `folder`, `name`, `note`, `file`. Answers 201 for a new file and 200 for a new version.
- `GET files/versions/<id>/download`

Status codes:
- 400 `{"detail", "errors": {field: message}}`
- 401 unauthenticated
- 403 for the worker role (every endpoint) and for managers on admin-only endpoints
- 404 out of scope
- 409 business rule
- 413 file over 200 MB or receipt over 10 MB

Every write adds an `AuditLog` row through `finance.services.audit`, with model `Project`, `Task`, `Worker`, `WorkerRate`, `Device`, `Alert`, `Expense`, `Invoice`, `Payment` or `FileVersion`.

**Choices worth knowing** (for slice 03)
- **Managers on `PUT projects/<id>`:** they must send `managerIds` unchanged, or they get 403. Members must be workers the manager can already see in bootstrap.
- **Members and allocations:** a member missing from `allocations` keeps the allocation they already have, and a new member starts at 0. Removing a member clears that member as assignee on the project's tasks.
- **People in bootstrap for managers:** the workers on their projects, the managers of those projects, and the manager themself. Admins are never included.
- **Alerts and daily reports for managers:** those whose project is in scope, plus those with no project whose worker is in scope.
- **Daily reports:** not limited to 90 days. `hours` = that worker's active seconds that day on the report's project (all projects when the project is null) ÷ 3600, rounded to 2 decimals.
- **`lunch`:** set only on open sessions, when the worker's latest break event today is `break_start`.
- **Session `activity`:** `offline` when the session has no heartbeats.
- **People rules:**
  - Admin and manager passwords must be at least 8 characters. Worker PINs are 4–8 digits.
  - Workers cannot have a password, and staff cannot have a PIN.
  - Username, role and employeeId cannot be changed.
  - An admin cannot disable their own account (409).
- **Invoices:**
  - `number` is unique case-insensitively. A blank number is auto-numbered by the plan 04 serializer.
  - `send` works only from draft; otherwise 409.
  - `cancel` answers 409 when the invoice has payments or is already cancelled.
- **Payments:**
  - `method` accepts only `bank`, `cash`, `UPI` or `cheque`. The stored value `other` passes through unchanged on output.
  - A draft invoice answers 409 "Only sent invoices accept payments"; a void invoice also answers 409.
  - A future date answers 400. An amount over the outstanding balance answers 400 (`Payment exceeds outstanding`).
- **File uploads:**
  - `folder` must be `''` (only when the project has no folders), one of the project's folders, or a subfolder of one.
  - Extensions must be on an allow-list (CAD, BIM, office, image, pdf, zip, video). Content types must be in the application, image, text/plain, text/csv, model or mp4/mov families; html, svg, js and exe types are blocked.
  - A file checked out by someone else answers 409.
- **Bootstrap `finance`:** computed by `bootstrap.portfolio()`, which is plan 04 `portfolio_totals` over the already-loaded projects. A test pins the two as equal.
- **Query budget:** bootstrap uses 24 queries or fewer including auth (asserted < 25 in tests), about 8 ms on the seed.
- **Avatars:** `avatar` is `Worker.avatar.url` under `/media/`. Production does not serve `/media` (I9), so a token-protected avatar route may be needed later.

**Smoke (copy of the dev DB, seed_demo, :8010)**
```
admin    HTTP 200 0.008s  {now, today, user, people: 4, projects: 4, tasks: 8, sessions: 4, alerts: 4, files: 0, dailyReports: 2, devices: 2, rates: 3, expenses: 8, invoices: 5, payments: 2, finance}
         finance 2026-04-01..2026-10-19 totals: labourPaise 523750, expensesPaise 22809950, invoicedPaise 128000000, receivedPaise 40000000, overduePaise 40000000, marginPct 81.8
manager1 HTTP 200 0.008s  {now, today, user, people: 2, projects: 2, tasks: 5, sessions: 2, alerts: 2, files: 0, dailyReports: 1, devices: 0, rates: 0, expenses: 4, invoices: 2, payments: 2, finance}
         finance totals: labourPaise 166250, expensesPaise 5210000, invoicedPaise 55000000, marginPct 90.2
POST files (pdf) -> 201; GET files/versions/1/download -> 200, Content-Disposition: attachment; filename="plan.pdf"
```

**Sample payloads** (from the seeded copy)
```json
{"person":  {"id":"1","name":"Admin","role":"admin","email":"","username":"admin","employeeId":"","designation":"Principal Architect","initials":"AD","color":"#16A34A","enabled":true,"avatar":null},
 "project": {"id":"1","code":"P-001","name":"Demo Villa","client":"Acme","location":"Bengaluru, Karnataka","type":"Residential","status":"active","description":"Four-bedroom villa with courtyard and terrace garden.","allocatedSeconds":720000,"budgetPaise":120000000,"exhaustionPolicy":"warn","managerIds":["3"],"memberIds":["2"],"allocations":{"2":288000},"folders":[],"startDate":"2026-08-20","dueDate":"2027-01-17","progress":45,"color":"#2563EB"},
 "task":    {"id":"1","projectId":"1","name":"Floor plans","status":"todo","allocatedSeconds":72000,"assigneeId":"2","dueDate":"2026-12-06"},
 "session": {"id":"505df48c-8761-4c52-a0ac-61db80b342c6","personId":"2","projectId":"1","taskId":"1","start":"2026-10-17T17:15:48Z","end":null,"activeSeconds":900,"idleSeconds":60,"overtimeSeconds":1200,"breakSeconds":600,"activity":"active","lunch":false,"unexpectedEnd":false,"app":"AutoCAD"},
 "alert":   {"id":"4","projectId":"2","personId":"4","type":"allocation_exceeded","message":"Second Worker exceeded the allocation on P-002","createdAt":"2026-10-19T11:44:45Z","read":false,"acknowledged":false},
 "file":    {"id":"1f3d0c26-9466-43c9-9da0-c5a3d9a4a711","projectId":"1","folder":"","name":"plan.pdf","type":"pdf","size":"10 B","updatedAt":"2026-10-19T11:48:31Z","uploaderId":"1","editingBy":null,"versions":[{"id":"1","number":1,"uploaderId":"1","createdAt":"2026-10-19T11:48:31Z","note":"First issue","size":"10 B","url":"/api/app/files/versions/1/download"}]},
 "dailyReport": {"id":"2","projectId":"2","personId":"4","date":"2026-10-17","summary":"Worked on layouts","taskIds":["4"],"notes":"No blockers","hours":0.0},
 "device":  {"id":"2","personId":"4","name":"SQUAREM-WS-02","os":"Windows 10 Pro","lastSeen":"2026-10-19T11:44:45Z","ip":"192.168.1.102","status":"approved"},
 "rate":    {"id":"2","personId":"2","effectiveDate":"2026-10-01","hourlyPaise":95000},
 "expense": {"id":"1","projectId":"1","date":"2026-10-13","category":"travel","amountPaise":450000,"supplier":"Uber","description":"Site visit taxi","receipt":"/api/app/expenses/1/receipt"},
 "invoice": {"id":"4","projectId":"2","number":"SQ-2026-0004","issueDate":"2026-10-16","dueDate":"2026-11-15","amountPaise":15000000,"state":"draft","description":""},
 "payment": {"id":"2","invoiceId":"2","date":"2026-10-13","amountPaise":10000000,"method":"UPI","reference":"SQ-2026-0002-PAY1"},
 "finance.projects[0]": {"id":"1","code":"P-001","name":"Demo Villa","client":"Acme","budgetPaise":120000000,"labourPaise":166250,"expensesPaise":5210000,"costPaise":5376250,"invoicedPaise":55000000,"receivedPaise":40000000,"outstandingPaise":15000000,"overduePaise":0,"profitPaise":49623750,"marginPct":90.2,"budgetUsedPct":4.5,"labourIncomplete":false}}
```
