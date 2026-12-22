# Task 6: Implement durable sync operations, outbox emitter, executable SyncRecoveryWorker & operation endpoints

## Trace
- **FR-IDs:** FR-03, FR-06, FR-07, FR-10, FR-11, FR-12, FR-16, FR-18, FR-19
- **Depends on:** task-2
- **Design:** ../design.md
- **Requirements:** ../../requirements.md

## Files
- `src/mixi/planning_core/outbox.py` — create
- `src/mixi/planning_core/sync_operations.py` — create
- `src/mixi/planning_core/recovery_worker.py` — create
- `src/mixi/planning_core/sync_router.py` — create
- `tests/planning_core/test_sync_operations.py` — create
- `tests/planning_core/test_sync_operation_routes.py` — create
- `tests/planning_core/test_sync_recovery_worker.py` — create

## Design References
- design.md §Neon Ohio deployment, §Scheduled work on Neon Functions
- design.md §Architecture (Module 3: `SyncRecoveryWorker`; Cross-Module Relay Worker; Security, Privacy & Isolation Boundaries)
- design.md §Data Models (`planning.sync_operations`, `planning.sync_operation_items`, `planning.reward_outbox_events`)
- design.md §Interface Contracts (Shared Cross-Cutting Contracts: `Idempotency-Key` Contract; API Endpoints §1 sync operations; Internal Interfaces: `SyncRecoveryWorker`)
- design.md §Design Decisions (Decision 3: Modular Monolith & Async Outbox; Decision 6: Google Calendar Concurrency & Creation Safety; Decision 7: Google Tasks Date Mapping & Ambiguous Create Recovery; Decision 9: Planning Reward Qualification Timing & Timezone Guard)
- design.md §Verification & Full TDD Invariants (Calendar insert succeeds & worker crashes; Tasks insert succeeds & response drops; Google auth expires mid-batch; Scan draft expires during retry; Economy outage during planning flow)

## Contracts (task-specific)

### API Endpoints
- `GET /api/v1/sync-operations`: list outstanding and recent owned sync operations.
  - Output: `200 OK` `{ operations[] }`
  - Errors: `401`
- `GET /api/v1/sync-operations/{operation_id}`: inspect per-item statuses and recovery actions for an owned operation.
  - Output: `200 OK` `{ operation_id, operation_type, status, items[{ item_id, proposal_id, planner_entry_id, provider, status, action_required?, retryable, error_code? }], created_at, updated_at }`
  - Errors: `401`, `404 NOT_FOUND`
- `POST /api/v1/sync-operations/{operation_id}/retry`: safely retry non-succeeded items (reconciles `outcome_unknown` items instead of blind re-insert).
  - Input: `{ item_ids?: uuid[] }`
  - Output: `200 OK` or `202 Accepted` updated operation summary
  - Errors: `401`, `404 NOT_FOUND`, `409 NO_RETRYABLE_ITEMS`

### Internal Interfaces
- `planning_core.outbox.emit_reward_outbox_event(session: AsyncSession, event: SanitizedRewardEvent) -> bool`:
  - Inserts into `planning.reward_outbox_events` with `INSERT ... ON CONFLICT (source_dedup_key) DO NOTHING` using only sanitized `shared.reward_events.SanitizedRewardEvent` fields (zero journal content, titles, appointment dates, or photos).
  - Returns `True` if inserted, `False` if duplicate; never contacts `mascot_economy`.
- `SyncOperationStore`:
  - `claim_or_replay(session, user_id, operation_type, idempotency_key, request_payload, scan_session_id=None) -> ClaimResult`: enforces `(user_id, operation_type, idempotency_key)` + canonical SHA-256 request fingerprint (`409 IDEMPOTENCY_KEY_REUSED` on mismatch; `202` if executing; replay recorded snapshot if completed).
  - `persist_operation_items(session, operation_id, items: Sequence[NewSyncOperationItem]) -> list[SyncOperationItemRow]`: persists immutable `confirmed_payload`, frozen `confirmed_at` / `confirmed_timezone` / `confirmed_local_date`, `expected_entry_version`, `expected_external_etag`, and pre-persisted `client_calendar_event_id` before any external Google call.
  - `record_operation_response(session, operation_id, status, response_snapshot_json) -> None`.
- `SyncItemDispatcher.dispatch_item(item_id: UUID) -> ItemDispatchOutcome`: claims single item with lease, executes Google Calendar/Tasks gateway call, transitions `412` to `conflict`, token expiry to `blocked_auth` (never HTTP `401`), transient failure to `retryable_failure`, and ambiguous `tasks.insert` timeout to `outcome_unknown` (zero blind POST retry).
- `ScanConflictRefreshHandler` (Protocol): `on_calendar_conflict(session, item, remote_event_state) -> None` — injectable hook implemented by `scan_pipeline` in Task 7 so `planning_core` never imports `scan_pipeline`.
- `SyncRecoveryWorker`:
  - `process_due_items(batch_size: int = 50, lease_sec: int = 60) -> int`
  - `reconcile_unknown_outcomes(batch_size: int = 50) -> int`
  - Executable entry point (`python -m mixi.planning_core.recovery_worker`) honoring graceful shutdown, skipping `succeeded` items, recovering Calendar inserts via `client_calendar_event_id`, and executing conservative Tasks reconciliation without automatic re-insertion.

### Neon recovery pass (FR-03, FR-10–FR-12)

Expose a single bounded pass for the maintenance handler through `recovery_worker.py`. Use the same logic as the local CLI. Claim a limited set of due items using row locks with `SKIP LOCKED`, increment `attempt_count` as the lease generation, then commit. Check generation and state on completion. Keep remote timeouts below remaining lease and sweep deadlines. On interruption treat an expired in-flight write as ambiguous. Reconcile before sending again. Do not depend on process signals, in-memory timers or the invocation ID for exactly-once effects.

## Acceptance Criteria

### FR-03: One-tap confirmation of ready changes
**Failure path — Google sync or auth failure**
- **GIVEN** the user taps “Confirmar” on 2 ready changes while Google Calendar or Google Tasks is unreachable or authorization has expired.
- **WHEN** syncing fails for one or both items.
- **THEN** Mixi SHALL inform the user which items did not sync and keep them queued for retry (or prompt re-authentication).
- **AND** retrying SHALL NOT duplicate any item that already synced.

**Edge case — Accidental double-tap on “Confirmar”**
- **GIVEN** a batch confirmation is already in progress.
- **WHEN** the user taps “Confirmar” a second time before sync finishes.
- **THEN** Mixi SHALL ignore the duplicate tap.
- **AND** Mixi SHALL NOT create duplicate appointments or tasks.

### FR-10: Planning views and two-way task completion
**Failure path — Synchronization unavailable**
- **GIVEN** Google Tasks is temporarily unreachable.
- **WHEN** the user completes a task in Mixi.
- **THEN** Mixi SHALL preserve the local change and indicate that synchronization is pending.
- **AND** Mixi SHALL retry synchronization when connectivity is restored.

### FR-16: Unrestricted access to core planning features
**Failure path — Monetization services unavailable**
- **GIVEN** advertising or accessory store services are unavailable, but Google synchronization is operational.
- **WHEN** the user completes a task.
- **THEN** Mixi SHALL synchronize its completion without waiting for monetization services to recover.

### FR-19: Award credits exactly once per eligible activity
**Failure path — Synchronization retry**
- **GIVEN** a rewarded scan is retried after a synchronization interruption.
- **WHEN** the retry succeeds.
- **THEN** Mixi SHALL NOT award duplicate credits, even if the retry occurs after local midnight.
*(Backend producer scope: frozen `confirmed_at`, `confirmed_timezone`, and `confirmed_local_date` persist on `sync_operation_items` and flow unchanged into `reward_outbox_events` with `ON CONFLICT (source_dedup_key) DO NOTHING`.)*

**FR-03, FR-11 — Interrupted recovery on Neon**
- **GIVEN** a Function stops after a Google write and a later pass acquires the expired lease.
- **WHEN** a duplicate trigger and a late completion from the first pass arrive.
- **THEN** only the current lease owner can finalize. Existing Calendar IDs and conservative Tasks reconciliation prevent duplicate creation. A blocked authorization stays blocked.

## Done Criteria
- [ ] Run the same due-item and unknown-outcome paths through bounded passes with duplicate, missed and out-of-order schedule deliveries, real Postgres contention and a lost worker. Idle work exits immediately.
- [ ] Failing tests written first (Full TDD) in `tests/planning_core/test_sync_operations.py`, `tests/planning_core/test_sync_operation_routes.py`, and `tests/planning_core/test_sync_recovery_worker.py`.
- [ ] `sync_operations` and `sync_operation_items` persist atomically before external calls; same `Idempotency-Key` with same hash replays/returns `202`, different hash returns `409 IDEMPOTENCY_KEY_REUSED`, and distinct users may reuse the same key independently.
- [ ] Calendar insert succeeding remotely before a worker crash recovers via pre-persisted `client_calendar_event_id` with zero duplicate creation (TDD Invariant #6).
- [ ] Tasks insert timing out after potential remote write transitions to `outcome_unknown` with zero blind POST replay and executes bounded conservative reconciliation (TDD Invariant #7).
- [ ] Mid-batch Google auth expiry keeps already-completed items `succeeded` and transitions remaining items to `blocked_auth` (`GOOGLE_REAUTH_REQUIRED`, never HTTP `401`, TDD Invariant #11).
- [ ] Durable `sync_operation_items` remain recoverable and retryable after their originating `scan_sessions` draft expires and has `extracted_page_json` purged (TDD Invariant #12).
- [ ] `emit_reward_outbox_event` succeeds strictly inside `planning.*` even when the economy DB/service is offline (TDD Invariant #21) and never persists journal fields.
- [ ] All 3 HTTP endpoints registered via `sync_router` pass JWT auth, cross-user `404` isolation, and `409 NO_RETRYABLE_ITEMS` tests, and `SyncRecoveryWorker` runs via `python -m mixi.planning_core.recovery_worker` with PostgreSQL lease claiming/reclaiming verified.
- [ ] `pytest tests/planning_core/test_sync_operations.py tests/planning_core/test_sync_operation_routes.py tests/planning_core/test_sync_recovery_worker.py` exits 0.
