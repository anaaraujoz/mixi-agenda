# Task 7: Implement SyncCommitOrchestrator, individual exception resolution & scan reward emission

## Trace
- **FR-IDs:** FR-03, FR-04, FR-05, FR-06, FR-07, FR-09, FR-11, FR-12, FR-16, FR-18, FR-19
- **Depends on:** task-5, task-6
- **Design:** ../design.md
- **Requirements:** ../../requirements.md

## Files
- `src/mixi/scan_pipeline/sync_orchestrator.py` — create
- `src/mixi/scan_pipeline/commit_router.py` — create
- `tests/scan_pipeline/test_sync_commit_orchestrator.py` — create
- `tests/scan_pipeline/test_exception_resolution.py` — create
- `tests/scan_pipeline/test_scan_reward_emission.py` — create

## Design References
- design.md §Architecture (Module 1: `SyncCommitOrchestrator`; Data Flow §1)
- design.md §Data Models (`planning.scan_sessions`, `planning.scan_proposals`, `planning.spread_entries`, `planning.planner_entries`, `planning.pending_paper_notes`, `planning.sync_operations`, `planning.sync_operation_items`, `planning.reward_outbox_events`)
- design.md §Interface Contracts (API Endpoints §1 `confirm` & `exceptions/.../resolve`; Internal Interfaces: `SyncCommitOrchestrator`)
- design.md §Design Decisions (Decision 6: Google Calendar Concurrency & Creation Safety; Decision 7: Google Tasks Date Mapping; Decision 9: Planning Reward Qualification Timing & Timezone Guard)
- design.md §Verification & Full TDD Invariants (Repeated missing appointment; Rejected uncertain match -> `create_separately`; Calendar 412 without overwrite; Deleted Google event & paper edit; Concurrent confirms with distinct keys; Both rewards with retry after midnight)

## Contracts (task-specific)

### API Endpoints
- `POST /api/v1/scans/{session_id}/confirm`: one-tap batch confirmation strictly scoped to pending `ready` proposals only.
  - Headers: `Idempotency-Key` (required)
  - Input: `{ expected_session_review_revision, proposal_revisions: [{ proposal_id, revision }] }`
  - Output: `200 OK` (terminal) or `202 Accepted` (executing) `{ operation_id, status: "in_progress" | "succeeded" | "partial_failure" | "failed", items[], intervening_conflicts[] }`
  - Errors: `400 NO_READY_CHANGES` (zero external writes), `401`, `404 NOT_FOUND`, `409 STALE_REVISION | SESSION_EXPIRED | PROPOSAL_ALREADY_CLAIMED | IDEMPOTENCY_KEY_REUSED`
- `POST /api/v1/scans/{session_id}/exceptions/{proposal_id}/resolve`: individual exception resolution across all 6 discriminated `detection_kind` unions.
  - Headers: `Idempotency-Key` (required)
  - Input: `{ expected_revision }` + decision union:
    - `missing_appointment`: `keep | remove_missing`
    - `uncertain_entry_match`: `accept_match(candidate_entry_id) | create_separately(edited_payload) | discard`
    - `uncertain_note_match`: `confirm_written_down(candidate_note_id) | create_separately(edited_payload) | discard`
    - `conflict_present`: `use_paper | keep_google | custom_edit(edited_payload)` (sends `If-Match: reviewed_external_etag`)
    - `conflict_deleted`: `recreate(edited_payload?) | keep_deleted`
    - `remote_unavailable`: `refresh | defer`
  - Output: `200 OK` or `202 Accepted` operation result with updated `proposal` / `planner_entry`
  - Errors: `401`, `404 NOT_FOUND`, `409 STALE_REVISION | INTERVENING_CONFLICT | IDEMPOTENCY_KEY_REUSED`, `422 INVALID_DECISION | VALIDATION_ERROR`

### Internal Interfaces
- `SyncCommitOrchestrator.commit_batch(user_id, session_id, expected_session_review_revision, proposal_revisions, idempotency_key) -> SyncOperationResult`
  - Pre: verifies session ownership, active revision, `ready`-only proposal claim (`FOR UPDATE`), and idempotency hash via `SyncOperationStore`.
  - Post: dispatches only `ready` items; leaves `missing_appointment`, `uncertain_match`, and `conflict` untouched; emits `qualifying_scan` / `note_written_down` outbox events on the **first `succeeded` qualifying item** using frozen confirmation-day attribution; never blocks on `mascot_economy`.
- `SyncCommitOrchestrator.resolve_exception(user_id, session_id, proposal_id, expected_revision, decision, idempotency_key) -> SyncOperationResult`
  - Post: preserves `spread_entries.association_status = 'active'` on `missing_appointment: keep`, retires on `remove_missing`, preserves target entry on `create_separately`, retains tombstone on `keep_deleted`, refreshes `conflict` proposal on `412` without overwriting Google Calendar, and emits sanitized outbox reward when first qualifying item succeeds.
- `ScanConflictRefreshHandler` concrete implementation injected into `SyncRecoveryWorker` to refresh scan proposals when background Calendar `PATCH`/`DELETE` encounters HTTP `412`.

## Acceptance Criteria

### FR-02: Adjust or discard scanned suggestions before syncing
**Edge case — All suggestions discarded**
- **GIVEN** a scan review has 2 proposed changes and the user discards both.
- **WHEN** no ready changes remain.
- **THEN** Mixi SHALL prevent batch confirmation and show that there are no changes to sync.
- **AND** Mixi SHALL NOT make any write requests to Google Calendar or Google Tasks.

### FR-03: One-tap confirmation of ready changes
**Happy path — One-tap batch sync**
- **GIVEN** a scan review has 3 ready changes: new appointment “Jantar sex. 19:00,” completed task “Fazer compras,” and a clear “Já anotei no papel” match for pending quick note “Dentista sex. 15:00.”
- **WHEN** the user taps “Confirmar” once.
- **THEN** Mixi SHALL create “Jantar sex. 19:00” in Google Calendar, mark “Fazer compras” complete in Google Tasks and Mixi, and mark “Dentista sex. 15:00” as written down (clearing its paper-sync reminder).
- **AND** Mixi SHALL show a confirmation summary of the synced changes.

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

### FR-04: Individual review of missing appointments
**Happy path — Kept safe during batch confirm, then resolved individually**
- **GIVEN** Monday’s scan synced “Dentista qui. 14:00,” and Wednesday’s rescan adds “Jantar sex. 19:00” while “Dentista qui. 14:00” is absent from the photo.
- **WHEN** the user taps “Confirmar” for the ready changes without resolving “Dentista qui. 14:00.”
- **THEN** “Jantar sex. 19:00” SHALL sync to Google Calendar and “Dentista qui. 14:00” SHALL remain intact in Google Calendar.
- **AND** when the user individually chooses “Remover” for “Dentista qui. 14:00,” Mixi SHALL remove it from Google Calendar (or leave it intact if they choose “Manter”).

**Failure path — Cropped photo hides a real appointment**
- **GIVEN** “Dentista qui. 14:00” sits near the page edge and Wednesday’s photo accidentally crops it out.
- **WHEN** Mixi flags “Dentista qui. 14:00” as missing and the user chooses “Manter” (or dismisses the review).
- **THEN** Mixi SHALL NOT delete or modify “Dentista qui. 14:00” in Google Calendar.

**Edge case — Still absent on a later rescan**
- **GIVEN** “Dentista qui. 14:00” remains synced in Google Calendar and is still absent on Thursday’s rescan of the same spread.
- **WHEN** Mixi processes Thursday’s rescan.
- **THEN** Mixi SHALL flag “Dentista qui. 14:00” for individual review again on that rescan.
- **AND** confirming other ready changes SHALL continue to leave it untouched unless explicitly removed.

### FR-05: Individual review of uncertain matches
**Happy path — Separated from batch confirm and resolved individually**
- **GIVEN** a scan detects a clear addition “Ioga sáb. 09:00” and an ambiguous line “Dr. 15h?” that may match an existing appointment “Dentista sex. 15:00.”
- **WHEN** the scan review opens and the user taps “Confirmar” on ready changes.
- **THEN** “Ioga sáb. 09:00” SHALL sync while “Dr. 15h?” SHALL remain in a separate individual-review section untouched.
- **AND** the user SHALL be able to individually confirm it as a match, adjust it into a new entry, or discard it.

**Failure path — Uncertain “Já anotei no papel” match keeps paper reminder active**
- **GIVEN** a pending quick note “Dentista sex. 15:00” exists and a scan shows an unclear line “Dent? 3” flagged as an uncertain match.
- **WHEN** the user confirms only the clear changes without approving that uncertain match.
- **THEN** Mixi SHALL NOT clear the “Já anotei no papel” status or stop paper-sync reminders for “Dentista sex. 15:00.”

**Edge case — Rejecting a false match to keep both entries**
- **GIVEN** Mixi flags scanned “Ligar para Sara” as an uncertain match for existing “Ligar para Sam.”
- **WHEN** the user rejects the match and chooses to add “Ligar para Sara” as a separate entry.
- **THEN** Mixi SHALL create “Ligar para Sara” without altering or merging “Ligar para Sam.”

### FR-06: Side-by-side conflict resolution
**Happy path — Side-by-side choice without blocking other changes**
- **GIVEN** Monday’s scan synced “Dentista qua. 14:00,” Google Calendar was updated to 16:00, and Wednesday’s rescan shows “Dentista qua. 15:00” alongside a clear new appointment “Jantar sex. 19:00.”
- **WHEN** the scan review opens and the user taps “Confirmar” on ready changes.
- **THEN** “Jantar sex. 19:00” SHALL sync while “Dentista” SHALL appear side by side (Papel: 15:00 vs. Google Agenda: 16:00) untouched in Google Calendar.
- **AND** when the user individually selects the paper time, keeps the calendar time, or enters a custom time, Mixi SHALL apply only that chosen version.

**Failure path — User leaves conflict unresolved**
- **GIVEN** a conflict is displayed between paper (15:00) and Google Calendar (16:00).
- **WHEN** the user closes the review without choosing a version.
- **THEN** Mixi SHALL NOT overwrite the Google Calendar event (16:00).

**Edge case — Edited on paper after being deleted in Google Calendar**
- **GIVEN** “Dentista qua. 14:00” was deleted in Google Calendar, and a rescan shows it moved to 15:00 on paper.
- **WHEN** Mixi compares the scan against Google Calendar.
- **THEN** Mixi SHALL flag a side-by-side conflict (Papel: qua. 15:00 vs. Google Agenda: Excluído).
- **AND** let the user individually choose whether to recreate it at 15:00 or keep it deleted.

### FR-09: Paper-sync reminders and per-note overrides
**Happy path — Confirmation through scanning**
- **GIVEN** a pending note has been written into the physical planner.
- **WHEN** the user confirms its “Já anotei no papel” match during scan review.
- **THEN** Mixi SHALL remove it from the pending list and stop its paper-sync reminders without creating a duplicate entry.

### FR-11: Safe synchronization and user control
**Edge case — Unresolved exceptions during batch confirmation**
- **GIVEN** a scan contains ready changes, a missing appointment, an uncertain match and a conflicting appointment.
- **WHEN** the user confirms all ready changes.
- **THEN** Mixi SHALL synchronize only the ready changes.
- **AND** Mixi SHALL NOT delete, overwrite, merge or otherwise modify unresolved entries.

**Edge case — Digital changes during scan review**
- **GIVEN** the user is reviewing a proposed appointment update.
- **WHEN** someone modifies that appointment in Google Calendar before the user confirms the scan.
- **THEN** Mixi SHALL detect the intervening change and flag it for individual conflict resolution.
- **AND** Mixi SHALL NOT silently overwrite the newer digital information.

### FR-16: Unrestricted access to core planning features
**Happy path — Uninterrupted scan confirmation**
- **GIVEN** a scan contains ready changes.
- **WHEN** the user taps “Confirmar”.
- **THEN** Mixi SHALL begin synchronization without an intervening reward prompt, advertisement or purchase screen.

### FR-19: Award credits exactly once per eligible activity
**Happy path — Both rewards in one scan**
- **GIVEN** neither daily reward has been earned today.
- **WHEN** the user confirms a scan that updates a task and marks a pending quick note as written down.
- **THEN** Mixi SHALL add exactly 10 credits.
*(Backend producer scope: emits one `qualifying_scan` and one `note_written_down` sanitized outbox event; credit ledger posting is handled by Task 10.)*

**Edge case — Unchanged rescan**
- **GIVEN** neither daily reward has been earned today.
- **WHEN** the user rescans an unchanged page with no new paper matches.
- **THEN** Mixi SHALL award zero credits and leave both rewards available.

**Failure path — Synchronization retry**
- **GIVEN** a rewarded scan is retried after a synchronization interruption.
- **WHEN** the retry succeeds.
- **THEN** Mixi SHALL NOT award duplicate credits, even if the retry occurs after local midnight.

## Done Criteria
- [ ] Failing tests written first (Full TDD) in `tests/scan_pipeline/test_sync_commit_orchestrator.py`, `tests/scan_pipeline/test_exception_resolution.py`, and `tests/scan_pipeline/test_scan_reward_emission.py`.
- [ ] Batch confirm strictly processes pending `ready` proposals only and returns `400 NO_READY_CHANGES` with zero Google writes when all suggestions are discarded.
- [ ] Two concurrent confirms for the same session with distinct `Idempotency-Key`s claim only one operation and reject the second with `409 PROPOSAL_ALREADY_CLAIMED` against real PostgreSQL (TDD Invariant #10).
- [ ] Calendar `If-Match` returning HTTP `412` leaves the remote event untouched and returns a refreshed `conflict` proposal in `intervening_conflicts[]` (TDD Invariant #4); `ScanConflictRefreshHandler` handles background `412` refreshes.
- [ ] FR-04 `keep` preserves `spread_entries.association_status = 'active'` (TDD Invariant #2) and `remove_missing` deletes via `If-Match` and retires the association; FR-05 `create_separately` leaves the existing entry untouched (TDD Invariant #3) and uncertain note matches keep paper reminders pending; FR-06 `conflict_deleted` supports `recreate` and `keep_deleted` with tombstone (TDD Invariant #5).
- [ ] `qualifying_scan` and `note_written_down` sanitized outbox events emit on the **first `succeeded` qualifying item** (never before Google confirms success, zero emission on unchanged/failed-only scans), preserving frozen `confirmed_local_date` on post-midnight retries (TDD Invariant #13 producer side) and never waiting on `mascot_economy`.
- [ ] Both HTTP endpoints registered via `commit_router` pass JWT auth, idempotency, and cross-user `404` tests.
- [ ] `pytest tests/scan_pipeline/test_sync_commit_orchestrator.py tests/scan_pipeline/test_exception_resolution.py tests/scan_pipeline/test_scan_reward_emission.py` exits 0.
