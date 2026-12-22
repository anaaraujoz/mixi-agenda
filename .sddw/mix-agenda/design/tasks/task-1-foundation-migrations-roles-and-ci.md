# Task 1: Prepare the Neon Ohio Function, Postgres migrations, role isolation, shared contracts and CI

## Trace
- **FR-IDs:** FR-01, FR-11, FR-16, FR-17, FR-18, FR-19, FR-25, FR-27, FR-28, FR-29 *(+ §6 isolation, redaction & unbuffered ingress foundation)*
- **Depends on:** none
- **Design:** ../design.md
- **Requirements:** ../../requirements.md

## Files
- `neon.ts` — create
- `uv.lock` — create
- `deploy/neon/stage.py` — create
- `deploy/neon/roles.sql` — create
- `src/mixi/maintenance.py` — create
- `tests/test_neon_runtime.py` — create
- `src/mixi/shared/pt_br.py` — integrate existing localization helpers
- `pyproject.toml` — extend existing pytest configuration
- `.importlinter` — create
- `.github/workflows/ci.yml` — create
- `deploy/neon/README.md` — create the provisioning, environment, ingress verification and rollback runbook
- `alembic.ini` — create
- `alembic/env.py` — create
- `alembic/versions/001_create_core_and_planning_schema.py` — create
- `alembic/versions/002_create_economy_schema.py` — create
- `alembic/versions/003_configure_least_privilege_roles.py` — create
- `src/mixi/main.py` — create
- `src/mixi/shared/config.py` — create
- `src/mixi/shared/db.py` — create
- `src/mixi/shared/models.py` — create
- `src/mixi/shared/auth.py` — create
- `src/mixi/shared/errors.py` — create
- `src/mixi/shared/logging.py` — create
- `src/mixi/shared/idempotency.py` — create
- `src/mixi/shared/reward_events.py` — create
- `src/mixi/shared/planning_contracts.py` — create
- `src/mixi/shared/app_composition.py` — create
- `src/mixi/planning_core/models.py` — create
- `src/mixi/mascot_economy/models.py` — create
- `tests/conftest.py` — create
- `tests/test_migrations_and_roles.py` — create
- `tests/test_shared_security_and_isolation.py` — create
- `tests/shared/test_reward_event_contract.py` — create
- `tests/test_application_composition.py` — create

## Design References
- design.md §Neon Ohio deployment, §Scheduled work on Neon Functions, §Photo processing and release conditions
- design.md §Brazilian Portuguese at the API boundary
- design.md §Architecture (Backend Scope Note; Security, Privacy & Isolation Boundaries; Cross-Module Relay Worker)
- design.md §Data Models (§2 Schema `core.*`, §3 Schema `planning.*`, §4 Schema `economy.*` including `economy.idempotency_records`, §5 Key Indexes, Migrations & Rollback Strategy)
- design.md §Interface Contracts (Shared Cross-Cutting Contracts: Authentication, `ErrorEnvelope`, `Idempotency-Key` Contract)
- design.md §Design Decisions (Decision 2: FastAPI on Neon Functions and Neon Postgres, Decision 3: Modular Monolith with Schema/Role Isolation & Async Outbox, Decision 4: Photo Retention & Memory-Only Upload Handling)
- design.md §Verification & Full TDD Invariants (cross-user direct SQL reference rejection; economy outage during planning flow)

## Contracts (task-specific)

### Internal Interfaces
- `shared.db`:
  - `get_planning_session() -> AsyncIterator[AsyncSession]`: yields a session authenticated as `mixi_planning_role`.
  - `get_economy_session() -> AsyncIterator[AsyncSession]`: yields a session authenticated as `mixi_economy_role`.
  - `get_outbox_relay_session() -> AsyncIterator[AsyncSession]`: yields a session authenticated as `mixi_outbox_relay_role`.
  - Pre: role-specific DSNs loaded via `shared.config.Settings` (never falls back to migration superuser at runtime).
  - Post: session is closed and rolled back on unhandled exception.
- `shared.auth.verify_jwt_bearer(authorization: str | None) -> AuthenticatedPrincipal`:
  - Pre: Bearer token header present on protected `/api/v1/*` routes (excluded on signed provider webhooks under `/api/v1/webhooks/*`).
  - Post: returns `{ user_id: UUID }`; raises HTTP `401` exclusively for missing, malformed, invalid, or expired Mixi JWTs.
- `shared.errors.ErrorEnvelope`: Pydantic v2 model and FastAPI exception handlers returning `{ code, message, field_errors[], retryable, operation_id, recovery_actions[] }` with zero raw provider payloads, credentials, payment receipts, or journal text.
- `shared.logging.RedactingLogFilter`: strips request bodies, image bytes, extracted journal text, OAuth tokens, authorization headers, payment receipts, and raw provider responses from structured logs and trace attributes.
- `shared.idempotency`:
  - `compute_request_fingerprint(payload: Mapping[str, Any] | BaseModel) -> str`: canonical JSON SHA-256 hex digest.
  - `IdempotencyStatus`: `Literal["in_progress", "completed"]`.
- `shared.reward_events`:
  - `SanitizedRewardEvent`: `{ event_id: UUID, user_id: UUID, reward_type: Literal["qualifying_scan", "note_written_down"], source_dedup_key: str, occurred_at: datetime, eligibility_timezone: str, local_calendar_date: date }` (`extra="forbid"`, rejects any journal/title/photo/date-of-appointment fields).
  - `RewardProcessingOutcome`: `Literal["credited", "cap_reached", "timezone_guard_skipped", "duplicate_ignored"]`.
- `shared.planning_contracts`: pure Pydantic v2 / dataclass representations (`SpreadEntryBaseline`, `PlannerEntrySnapshot`, `LiveRemoteEventSnapshot`, `LiveRemoteTaskSnapshot`, `LiveRemoteState`, `PendingPaperNoteSnapshot`, `InFlightOpSnapshot`, `UserSettingsSnapshot`) shared across `scan_pipeline` and `planning_core` without importing `google_integration` gateways.
- `shared.app_composition.compose_app(settings: Settings | None = None, enabled_routers: Sequence[str] | None = None) -> FastAPI`:
  - Declarative allowlisted loader for all 13 feature router modules (`settings_router`, `google_integration.router`, `review_router`, `sync_router`, `commit_router`, `capture_router`, `paper_notes_router`, `views_router`, `wallet_router`, `ads_router`, `purchases_router`, `accessories_router`, `mascot_router`), supporting phased startup when only a subset exists so parallel tracks never collide on `src/mixi/main.py`.

### Neon deployment contract (FR-01, FR-11, FR-16, FR-25, §6)

- `deploy/neon/stage.py` builds a clean allowlisted `build/neon/mixi/` directory from `src/mixi/`, package metadata, required resources and the locked production dependency graph. Resolve the `src` layout in the staged package and smoke-import `mixi.main:app`. Exclude tests, fixtures, mobile code, planning documents, credentials and workbooks. Configure `neon.ts` for that source, slug `mixi`, runtime `python314`, FastAPI and the explicit ASGI entrypoint. Commit no project secret.
- Bootstrap SQL roles with a separate provisioning identity. Create the migration owner before revision 001 and restricted login roles before 003 applies grants. Revision 001 supports pending scans with no readability result and indexes cloud session creation for admission counts. Test the state constraint on null readability. Use role-specific pooled secrets `MIXI_PLANNING_DSN`, `MIXI_ECONOMY_DSN`, `MIXI_RELAY_DSN` and a CI-only, direct `MIXI_MIGRATION_DSN`. Explicitly override injected owner URLs. Validate branch, expected role and TLS for each pool. Reject elevated identities and grants. An unavailable economy or relay pool disables its own work only. Disable SQL parameter logging.
- `mixi.maintenance` defines a separately tested, schema-hidden `POST /_internal/maintenance` handler with injected batch callables, registered by the deployment wrapper outside `compose_app()`. Default disabled. Test with fake callables before Tasks 5, 6 and 10. Task 14 wires the real workers. Include a default-off scan switch independent of Gateway availability. Keep other routers usable when inference is disabled.
- CI tests isolated Postgres locally and validates locked Linux arm64 packaging. A separate protected deployment check verifies the explicit Ohio project/branch ID, restricted environment overrides and native ingress behavior on synthetic data. Do not deploy or enable production triggers from unit tests.

## Acceptance Criteria

### FR-16: Unrestricted access to core planning features
**Happy path — Zero credits**
- **GIVEN** a new user has zero credits and has never interacted with the mascot.
- **WHEN** they use any planning functionality covered by FR-01–FR-12.
- **THEN** all planning features SHALL remain available without requiring mascot interaction, advertisements or credit spending.
*(Backend contract scope: foundation enforces schema/role separation and non-blocking module composition so zero-credit users can execute planning operations without economy dependencies.)*

**Failure path — Monetization services unavailable**
- **GIVEN** advertising or accessory store services are unavailable, but Google synchronization is operational.
- **WHEN** the user completes a task.
- **THEN** Mixi SHALL synchronize its completion without waiting for monetization services to recover.
*(Backend contract scope: verified at foundation layer via isolated `economy.*` DB role/DSN and zero synchronous imports from `mascot_economy` into planning modules.)*

### FR-25: Ad privacy boundary
**Happy path — Ad offer loading and request isolation**
- **GIVEN** the user has planner photos, notes, appointments and tasks in Mixi.
- **WHEN** Mixi loads a rewarded ad offer or sends an ad request after the user chooses “Assistir ao anúncio”.
- **THEN** any communication with an advertising provider SHALL NOT include planner photos, note contents, appointments, tasks, or any titles, dates, counts, reminders or targeting signals derived from them.
*(Backend contract scope: foundation enforces `mixi_economy_role` zero privileges on `planning.*`, `.importlinter` boundary checks in CI, and strict `SanitizedRewardEvent` allowlist with `extra="forbid"`.)*

### §6 Security, Tenant Isolation, Redaction & Transient Upload Foundation
**Invariant — Cross-user direct SQL reference rejection**
- **GIVEN** two distinct users exist in `core.users` and each owns rows across `planning.*` and `economy.*`.
- **WHEN** direct SQL attempts to insert or update a row referencing another user's `planner_entry_id`, `spread_id`, `google_connection_id`, `scan_session_id`, `operation_id`, `ledger_entry_id`, or `accessory_id` ownership record.
- **THEN** PostgreSQL composite tenant foreign keys SHALL reject the write.

**§6 — Sensitive log redaction**
- **GIVEN** an error or log record contains an OAuth token, JWT, payment receipt, raw image bytes, or extracted journal text.
- **WHEN** the record passes through `RedactingLogFilter` or `ErrorEnvelope` serialization.
- **THEN** none of the sensitive values SHALL appear in the emitted log or HTTP error body.

**§6 — Function deployment safeguards**
- **GIVEN** a synthetic preview deployment with an injected owner URL or the wrong branch.
- **WHEN** the deployment check runs.
- **THEN** it blocks promotion and prints no connection strings. Valid branch-specific credentials pass the SQL privilege matrix.
- **GIVEN** ingress retention or disk buffering has not been verified.
- **WHEN** an upload arrives.
- **THEN** the photo path remains disabled before application body reads, with no provider call. Non-scan planning stays available.

## Done Criteria
- [ ] Write failing `tests/test_neon_runtime.py` cases first. Reject wrong branch, owner DSNs (pooled and direct), admin membership, unauthorized trigger delivery and leaked bundle files. Test lifespan reconnect, cancellation and an unavailable optional pool.
- [ ] Verify the Python 3.14 package imports on Linux arm64 and boots without gateway credentials. No worker loops, schema migrations or real network calls during import.
- [ ] Serialize pt-BR summaries and field errors via `shared/pt_br.py`, including a safe unknown-code fallback. Assert machine codes and recovery actions stay stable.
- [ ] Failing tests written first (Full TDD) in `tests/test_migrations_and_roles.py`, `tests/test_shared_security_and_isolation.py`, `tests/shared/test_reward_event_contract.py`, and `tests/test_application_composition.py` before implementation.
- [ ] `alembic upgrade head` creates all 22 tables (1 `core`, 12 `planning`, 9 `economy` including `economy.idempotency_records`), composite tenant FKs, partial unique indexes, `CHECK` constraints, and key indexes listed in `design.md §Data Models`.
- [ ] `alembic downgrade base` cleanly reverses `003 -> 002 -> 001` and re-upgrades cleanly against real PostgreSQL.
- [ ] Role privilege assertions pass against real PostgreSQL: `mixi_economy_role` `SELECT` on `planning.*` fails with permission error; `mixi_planning_role` `SELECT` on `economy.*` fails; `mixi_planning_role` can read `core.users` and `UPDATE (timezone, updated_at)` on `core.users` but cannot update `status`/`deleted_at`; `mixi_economy_role` can read `core.users.timezone` and cannot update `core.users`; `mixi_outbox_relay_role` can only access `planning.reward_outbox_events` and cannot read entries, notes, proposals, or Google tokens.
- [ ] Cross-user direct SQL inserts/updates fail via composite tenant foreign keys (TDD Invariant #20), and `planning` session setup succeeds when economy DSN is unreachable (TDD Invariant #21 foundation).
- [ ] `SanitizedRewardEvent` rejects unknown/journal fields and `ErrorEnvelope` / `RedactingLogFilter` strip tokens, receipts, image bytes, and journal text.
- [ ] `.github/workflows/ci.yml` runs `lint-imports`, `pytest` and the runtime packaging check. The runbook distinguishes local app evidence from hosted ingress evidence and blocks enabling real scans on missing evidence.
- [ ] `lint-imports` passes with `.importlinter` forbidding `mascot_economy` from importing `scan_pipeline`, `google_integration`, or `planning_core` directly or transitively.
- [ ] `pytest tests/test_migrations_and_roles.py tests/test_shared_security_and_isolation.py tests/shared/test_reward_event_contract.py tests/test_application_composition.py` exits 0.
- [ ] `src/mixi/main.py` exposes `app = compose_app()` using the declarative router registry with zero duplicate route errors.
