# Task 2: Implement user settings, consent lifecycle, Google PKCE OAuth & Calendar/Tasks gateways

## Trace
- **FR-IDs:** FR-01, FR-03, FR-06, FR-07, FR-08, FR-09, FR-10, FR-11, FR-12 *(+ §6 OAuth & consent lifecycle)*
- **Depends on:** task-1
- **Design:** ../design.md
- **Requirements:** ../../requirements.md

## Files
- `src/mixi/planning_core/settings_service.py` — create
- `src/mixi/planning_core/settings_router.py` — create
- `src/mixi/google_integration/encryption.py` — create
- `src/mixi/google_integration/auth_service.py` — create
- `src/mixi/google_integration/calendar_gateway.py` — create
- `src/mixi/google_integration/tasks_gateway.py` — create
- `src/mixi/google_integration/router.py` — create
- `tests/planning_core/test_settings_service.py` — create
- `tests/planning_core/test_settings_routes.py` — create
- `tests/google_integration/test_google_auth_service.py` — create
- `tests/google_integration/test_oauth_routes.py` — create
- `tests/google_integration/test_calendar_gateway.py` — create
- `tests/google_integration/test_tasks_gateway.py` — create

## Design References
- design.md §Neon Ohio deployment, §Photo processing and release conditions
- design.md §Brazilian Portuguese at the API boundary
- design.md §Architecture (Module 2: `google_integration`; Module 3: `UserSettingsService`)
- design.md §Data Models (`core.users.timezone`, `planning.user_settings`, `planning.google_connections`, `planning.oauth_attempts`, `planning.planner_entries`)
- design.md §Interface Contracts (Shared Cross-Cutting Contracts; API Endpoints §2 settings & Google OAuth; Internal Interfaces: `GoogleCalendarGateway`, `GoogleTasksGateway`)
- design.md §Design Decisions (Decision 6: Google Calendar Concurrency & Creation Safety; Decision 7: Google Tasks Date Mapping & Ambiguous Create Recovery)
- design.md §Verification & Full TDD Invariants (Calendar edited between review & write; Tasks insert succeeds & response drops; Task date round-trip across UTC−03/UTC+14/DST; Task completed in Google client; Google auth expires mid-batch)

## Contracts (task-specific)

### API Endpoints
- `GET /api/v1/settings`: return account settings including validated IANA `timezone` from `core.users`, `default_appointment_reminder_minutes`, `daily_paper_reminder_time`, and `cloud_vision_consent` status/version/timestamps.
  - Output: `200 OK` `{ timezone, default_appointment_reminder_minutes, daily_paper_reminder_time, cloud_vision_consent: { active, version, granted_at, revoked_at } }`
  - Errors: `401` (invalid/expired Mixi JWT)
- `PATCH /api/v1/settings`: update IANA `timezone` (writes `core.users.timezone` + `updated_at`), `default_appointment_reminder_minutes` (`0..40320`), `daily_paper_reminder_time`, and explicit `cloud_vision_consent` grant/revoke.
  - Input: partial settings update with explicit clear-vs-omit semantics for nullable fields
  - Output: `200 OK` updated settings projection
  - Errors: `401`, `422 VALIDATION_ERROR` (`field_errors[]` for invalid IANA timezone or out-of-range reminder, missing or stale grant version)
- `POST /api/v1/google/oauth/start`: initiate PKCE `S256` OAuth2 flow with single-use expiring `state` persisted hashed in `planning.oauth_attempts`.
  - Input: `{ redirect_uri }`
  - Output: `200 OK` `{ authorization_url, expires_at }`
  - Errors: `401`, `422 VALIDATION_ERROR`
- `POST /api/v1/google/oauth/exchange`: validate/consume single-use `state`, exchange authorization code with encrypted PKCE `code_verifier`, envelope-encrypt tokens with `encryption_key_id`, and bind/verify `google_account_sub`.
  - Input: `{ code, state, redirect_uri }`
  - Output: `200 OK` `{ connection_id, status: "connected", account_changed: bool }`
  - Errors: `400 INVALID_STATE | OAUTH_EXCHANGE_FAILED`, `401`
- `DELETE /api/v1/google/connection`: revoke provider tokens and transition connection `status` to `'revoked'`.
  - Output: `204 No Content`
  - Errors: `401`

### Internal Interfaces
- `UserSettingsService.get_settings(user_id: UUID) -> UserSettingsSnapshot` / `update_settings(user_id: UUID, patch: UserSettingsPatch) -> UserSettingsSnapshot`
  - Pre: valid user in `core.users`; `mixi_planning_role` session with column-scoped `UPDATE (timezone, updated_at)` on `core.users`.
  - Post: timezone changes persist immediately to `core.users.timezone` (visible to `mascot_economy` FR-18 read); cloud consent grant stores timestamp + version and revocation sets `cloud_vision_consent_revoked_at` (never implies AI model training consent).
- `TokenEnvelopeCipher.encrypt(plaintext: bytes) -> tuple[bytes, str]` / `decrypt(ciphertext: bytes, key_id: str) -> bytes`: envelope encryption with externally supplied key IDs.
- `GoogleAuthService.get_valid_access_token(user_id: UUID, connection_id: UUID, expected_account_sub: str | None = None) -> str`: refreshes expired tokens; raises `GoogleReauthRequiredError` (never HTTP `401`) on revocation, refresh failure, or mismatched `google_account_sub`.
- `GoogleCalendarGateway`: `list_window`, `get_event`, `create_event` (pre-persisted `client_calendar_event_id` + `extendedProperties.private.mixiItemId`), `update_event` (`If-Match` → `PreconditionFailedError` on `412`), `delete_event` (`If-Match` → `PreconditionFailedError` on `412`).
- `GoogleTasksGateway`: `list_tasks` (`showCompleted=true&showHidden=true`, pagination, `updated_min`), `create_task` (maps `due_date` → `YYYY-MM-DDT00:00:00.000Z`, omits `due` when undated, auto POST retries disabled), `patch_task` (partial update; never touches `deadline` or `local_scheduled_time`), `reconcile_ambiguous_create` (bounded non-inserting reconciliation).

### Versioned disclosure (§6, FR-01, FR-11)

Use the existing `planning.user_settings` fields. A grant is an explicit `cloud_vision_consent: {active: true, version}` for the notice actually presented. Reject missing or stale versions atomically. Never silently upgrade an existing grant when a model, destination or retention policy changes. The client must have the matching pt-BR notice before granting consent. Return `active: false` on mismatch. Preserve the recorded version and timestamp for audit. Allow `{active: false}` even on a stale client. Re-grant requires an explicit current version. A grant never clears a deployment block or authorizes local storage, provider retention beyond review, or training.

## Acceptance Criteria

### FR-07: Default and per-appointment alerts
**Happy path — Apply and override the default reminder**
- **GIVEN** the user has configured a default reminder of 30 minutes before appointments.
- **WHEN** a scan detects “Dentista sex. 15:00” and “Jantar sex. 19:00.”
- **THEN** Mixi SHALL display a 30-minute reminder for both appointments during review.
- **AND** if the user changes the “Dentista” reminder to 60 minutes, confirmation SHALL sync that reminder to Google Calendar while retaining the 30-minute reminder for “Jantar” and the user’s default setting.
*(Backend contract scope: settings persist/return default reminder and `GoogleCalendarGateway` transmits per-event `reminders.overrides` without altering the default.)*

**Failure path — Invalid reminder**
- **GIVEN** the user is editing an appointment reminder.
- **WHEN** they enter a negative reminder interval.
- **THEN** Mixi SHALL display a validation message and prevent saving the invalid interval.
- **AND** the previous valid reminder SHALL remain unchanged.

### FR-12: Google Tasks time-sync limitations
**Happy path — Task with a due date**
- **GIVEN** the user confirms a task “Fazer compras até sexta-feira.”
- **WHEN** Mixi synchronizes it with Google Tasks.
- **THEN** both applications SHALL display the same task title and due date.

**Happy path — Task with a specified time**
- **GIVEN** the user confirms “Entregar o trabalho sexta-feira às 17h.”
- **WHEN** Mixi synchronizes the task with Google Tasks.
- **THEN** Mixi SHALL preserve the specified time locally and synchronize the supported date information with Google Tasks.
- **AND** Mixi SHALL NOT suggest that Google Tasks has received the specified time.

**Failure path — External synchronization loses time information**
- **GIVEN** Mixi stores a task scheduled for Friday at 17:00.
- **WHEN** Google Tasks returns that task with only its date information.
- **THEN** Mixi SHALL NOT erase or overwrite the locally stored time.

**Edge case — No artificial appointments**
- **GIVEN** a task contains a specific time.
- **WHEN** Mixi synchronizes it.
- **THEN** Mixi SHALL NOT automatically create a Google Calendar appointment to compensate for Google Tasks’ limitations.

**Edge case — Undated tasks**
- **GIVEN** the user confirms a task without a date or time.
- **WHEN** Mixi synchronizes it.
- **THEN** the task SHALL remain undated in both applications.

### §6 OAuth Security & Consent Lifecycle
- **GIVEN** an OAuth `state` has already been consumed or has passed `expires_at`.
- **WHEN** `POST /api/v1/google/oauth/exchange` is called with that `state`.
- **THEN** Mixi SHALL reject the exchange with `400 INVALID_STATE` and leave existing connections unchanged.
- **GIVEN** a user reconnects Google OAuth using a different `google_account_sub` than their existing connection.
- **WHEN** token exchange completes.
- **THEN** Mixi SHALL return `account_changed: true` and prevent silently syncing queued operations belonging to the previous account.

**§6 — Changed disclosure**
- **GIVEN** an active grant for an older processing notice.
- **WHEN** the effective version changes and a stale client reads settings or resubmits that grant.
- **THEN** settings report inactive, a stale grant returns `422 VALIDATION_ERROR`, revocation still succeeds and unrelated settings remain intact.

## Done Criteria
- [ ] Test current and stale grants, no implicit consent on timezone edits, revocation and explicit re-grant in settings service and route tests. Never claim prior provider copies were recalled.
- [ ] Round-trip `America/Manaus` and `America/Sao_Paulo` settings, accented titles and date-only tasks without locale-based shifts.
- [ ] Failing tests written first (Full TDD) across all 6 test files before implementation.
- [ ] `PATCH /api/v1/settings` validates IANA timezones, updates `core.users.timezone` atomically (verified immediately readable by `mixi_economy_role`), rejects negative or `> 40320` reminder intervals leaving prior values intact, updates `daily_paper_reminder_time`, and records cloud-processing consent grant/revocation separately from AI model training.
- [ ] PKCE `S256` OAuth flow uses single-use expiring hashed `state`, encrypts `code_verifier` and access/refresh tokens with `encryption_key_id`, enforces `google_account_sub` binding, refreshes tokens, and revokes connections cleanly with zero token leakage in logs or `ErrorEnvelope`.
- [ ] Expired/revoked Google credentials raise `GoogleReauthRequiredError` (never HTTP `401`, TDD Invariant #11 foundation).
- [ ] `GoogleCalendarGateway` sends `If-Match` on `PATCH`/`DELETE`, converts HTTP `412` to `PreconditionFailedError` without silent ETag refresh (TDD Invariant #4), and persists/sends `client_calendar_event_id` + `extendedProperties.private.mixiItemId`.
- [ ] `GoogleTasksGateway` round-trips date-only `due` across `UTC-03`, `UTC+14`, and DST boundaries without shifting `due_date`, touching `deadline`, or clearing `local_scheduled_time` (TDD Invariant #8); pulls with `showCompleted=true&showHidden=true` (TDD Invariant #9); disables automatic POST retries on `tasks.insert` (TDD Invariant #7); and `reconcile_ambiguous_create` never auto-re-inserts.
- [ ] All 5 HTTP endpoints registered via `settings_router` and `google_integration.router` pass JWT auth, validation, and cross-user isolation tests.
- [ ] `pytest tests/planning_core/test_settings_service.py tests/planning_core/test_settings_routes.py tests/google_integration/test_google_auth_service.py tests/google_integration/test_oauth_routes.py tests/google_integration/test_calendar_gateway.py tests/google_integration/test_tasks_gateway.py` exits 0.
