# 02/03 — Agent HttpApiClient

Plan folder: [`00-README.md`](00-README.md) · Model: Sonnet · Prerequisites: none · Parallel with: 02/01, 02/02, 02/04, 02/05

## Decisions you need
D8 — run `grep -E '^\| D8 ' 00-README.md`.

## Read first
`agent/lib/data/api/{api_client,http_api_client,mock_api_client}.dart`, `agent/lib/data/models/*.dart` (fromJson/toJson), `agent/lib/app/providers.dart` (where the client is chosen), `agent/lib/config/app_config.dart` (`apiBaseUrl`, `mockApi`), `backend/config/urls.py` (the `agent` list: authoritative paths).

## Scope (files you own)
`agent/lib/data/api/http_api_client.dart`, `agent/lib/app/providers.dart` (client selection only), `agent/pubspec.yaml` (add `dio` only), `agent/test/data/http_api_client_test.dart`.

## Tasks
1. Add `dio` to pubspec; `flutter pub get`.
2. Implement every `ApiClient` method with dio. Paths (no leading slash duplicates; `baseUrl` is the server root): `POST /agent/devices/register {device_id,pc_name}` → `{status}`; `POST /agent/login {employee_id,pin,device_id}`; `GET /agent/my-projects`; `POST /agent/sessions/start {client_id,project_id,task_id,started_at}` → `{session_id}`; `POST /agent/sessions/heartbeats` body = JSON list of `Heartbeat.toJson()`; `POST /agent/sessions/<id>/stop {ended_at,unclean}`; `GET /agent/projects/<id>/files`; `POST /agent/files/<id>/checkout|checkin`; `POST /agent/files/upload-url {client_id,project_id,path,size}`; `POST /agent/files/confirm {upload_id,note}`; `POST /agent/tasks/complete {client_id,task_id,note}`; `POST /agent/daily-report`; `GET /agent/my-hours/today`; `POST /agent/events` body = JSON list of `AgentEvent.toJson()`. Timestamps via `isoUtc`.
3. Token setter adds `Authorization: Bearer`. Error mapping per D8 (network → `ApiException.network()`, response → `ApiException(detail, statusCode)`).
4. `uploadBytes`-style helper: the existing uploader PUTs to `UploadTarget.url` — check `lib/services/uploader.dart` and, if it uses a separate dio/HTTP call, leave it; do not edit `services/**`. Download of `download_url` is also outside this slice unless already routed through ApiClient.
5. In `providers.dart` choose `MockApiClient` when `config.mockApi` else `HttpApiClient(baseUrl: config.apiBaseUrl)`; do not change anything else.
6. Tests with a fake dio `HttpClientAdapter`: login success, 401 → `isUnauthorized`, connection error → `isNetwork`, heartbeat list body shape, `startSession` returns `session_id`, stop path.

## Done when
`cd agent && flutter analyze && flutter test` passes (existing tests green). Append `## Result`.

## Result
- `agent/lib/data/api/http_api_client.dart`: full dio implementation of every `ApiClient` method (paths per task 2, `isoUtc` timestamps, Bearer via token setter, 15 s connect / 60 s receive, no-response -> `ApiException.network()`, HTTP error -> `ApiException(detail, statusCode)`). Optional `Dio` constructor arg for tests; base URL gets a trailing slash so relative `agent/...` paths join correctly.
- `agent/test/data/http_api_client_test.dart`: 7 tests (login, Bearer header, 401, network error, startSession, heartbeat list body, stop path) using a fake `HttpClientAdapter`.
- `pubspec.yaml` already had `dio`; `providers.dart` already chose Mock vs Http by `config.mockApi`, so neither needed changes. Uploader (`services/**`) untouched.
- `flutter analyze`: no issues. `flutter test`: 114 passed.
