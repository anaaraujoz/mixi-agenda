# Task 5: Implement LiveStateFetcher, ReviewSessionService, draft TTL cleanup worker & scan review endpoints

## Trace
- **FR-IDs:** FR-01, FR-02, FR-04, FR-05, FR-06, FR-07, FR-09, FR-11, FR-12 *(+ §6 draft purge, consent & redaction)*
- **Depends on:** task-2, task-3, task-4
- **Design:** ../design.md
- **Requirements:** ../../requirements.md

## Files
- `src/mixi/scan_pipeline/scan_admission.py` — create
- `tests/scan_pipeline/test_scan_admission.py` — create
- `src/mixi/scan_pipeline/live_state_fetcher.py` — create
- `src/mixi/scan_pipeline/review_service.py` — create
- `src/mixi/scan_pipeline/draft_cleanup.py` — create
- `src/mixi/scan_pipeline/review_router.py` — create
- `tests/scan_pipeline/test_review_service.py` — create
- `tests/scan_pipeline/test_scan_review_routes.py` — create
- `tests/scan_pipeline/test_draft_cleanup.py` — create

## Design References
- design.md §Neon Ohio deployment, §Scheduled work on Neon Functions, §Photo processing and release conditions, §Model selection and cost controls
- design.md §Architecture (Module 1: `LiveStateFetcher`, `ReviewSessionService`, draft TTL cleanup; Data Flow §1)
- design.md §Data Models (`planning.scan_sessions`, `planning.scan_proposals`, `planning.spread_entries`)
- design.md §Interface Contracts (Shared Cross-Cutting Contracts; API Endpoints §1 review endpoints)
- design.md §Design Decisions (Decision 4: Photo Retention & Memory-Only Upload Handling; Decision 5: Stateless VLM + Deterministic Matcher)
- design.md §Verification & Full TDD Invariants (Scan draft expires during retry; Photo exceeding temp-file spool threshold)

## Contracts (task-specific)

### API Endpoints
- `POST /api/v1/scans/photo`: Stage 1 (`PhotoIngestGuard` + `VisionExtractor`) + Stage 2 (`LiveStateFetcher` + `ReconcileAndDiffEngine`), creating a `scan_sessions` review record with zero raw photo persistence.
  - Headers: optional `X-Scan-Request-Id` (resubmit the same ID to retrieve the existing session without re-extracting)
  - Input: memory-only streamed `multipart/form-data` (`image`: JPEG/WebP ≤ 8 MB, no FastAPI `UploadFile` disk spool; optional `spread_hint`)
  - Output: `201 Created` `{ scan_session_id, status: "review_ready" | "unreadable", session_review_revision, readability_status, spread, buckets: { ready[], missing_appointments[], uncertain_matches[], conflicts[] }, unchanged_count, summary_code }` (or `202 Accepted` `{ scan_session_id, status: "processing" }`)
  - Errors: `400 INVALID_IMAGE`, `401`, `403 CLOUD_CONSENT_REQUIRED`, `409 SESSION_EXPIRED | ALREADY_FINALIZED`, `413 IMAGE_TOO_LARGE`, `422 INVALID_SPREAD_HINT`, `502/504 UPSTREAM_UNAVAILABLE` (existing envelope, safe localized message, no automatic photo resend)
- `POST /api/v1/scans/extracted`: Stage 2 only (future Option 4 on-device VLM seam); validates untrusted `ExtractedPage` and forces `extractor_source = "on_device_vlm"` server-side.
  - Input: `ExtractedPage` JSON
  - Output: same `201 Created` review payload as `POST /api/v1/scans/photo`
  - Errors: `401`, `422 UNSUPPORTED_SCHEMA_VERSION | VALIDATION_ERROR`
- `GET /api/v1/scans/{session_id}`: resume or inspect an owned scan review session.
  - Output: `200 OK` `{ scan_session_id, status, session_review_revision, readability_status, spread, buckets, unchanged_count }`. For `processing` or `failed` before extraction, readability and spread are null and buckets empty. Clients must check status before interpreting the result.
  - Errors: `401`, `404 NOT_FOUND`
- `PATCH /api/v1/scans/{session_id}/proposals/{proposal_id}`: edit or reclassify a draft proposal with explicit clear-vs-omit semantics and optimistic revision checks.
  - Input: `{ expected_revision }` + discriminated `AppointmentEdit` (`title`, `notes`, `starts_at`, `ends_at`, `time_zone`, `reminder_minutes` `0..40320`) or `TaskEdit` (`title`, `notes`, `due_date?`, `local_scheduled_time?`, `is_completed`)
  - Output: `200 OK` `{ proposal, revision, session_review_revision, bucket }`
  - Errors: `401`, `404 NOT_FOUND`, `409 STALE_REVISION | ALREADY_FINALIZED`, `422 VALIDATION_ERROR` (`field_errors[]`)
- `POST /api/v1/scans/{session_id}/proposals/{proposal_id}/discard`: discard a draft proposal without writing to Google.
  - Input: `{ expected_revision }`
  - Output: `200 OK` `{ proposal_id, review_status: "discarded", session_review_revision, remaining_ready_count }`
  - Errors: `401`, `404 NOT_FOUND`, `409 STALE_REVISION | ALREADY_FINALIZED`
- `POST /api/v1/scans/{session_id}/abandon`: abandon review session with zero writes and purge draft `extracted_page_json` (preserving any previously accepted `sync_operations`).
  - Output: `204 No Content`
  - Errors: `401`, `404 NOT_FOUND`

### Internal Interfaces
- `LiveStateFetcher.fetch_for_spread(user_id: UUID, spread: SpreadContext) -> LiveRemoteState`: pulls live Calendar events (with `etag` / `remote_state`), Google Tasks, pending quick notes, and in-flight `sync_operation_items`, gracefully flagging `remote_unavailable` on transient provider failure.
- `ReviewSessionService`: manages session creation (`request_id` resumability), `edit_proposal` (reclassification preserves compatible fields without mutating remote entries), `discard_proposal`, `abandon_session`, and `get_session`.
- `DraftCleanupWorker`:
  - `purge_expired_drafts(now: datetime | None = None, batch_size: int = 100) -> int`
  - Expose the same bounded purge to the Neon maintenance handler and local `python -m mixi.scan_pipeline.draft_cleanup`. Expired drafts are immediately inaccessible even when cleanup runs late. Null extraction JSON and remove unconfirmed proposal payloads and snapshots without deleting accepted work. Use `created_at` plus the fixed processing deadline to reclaim stale processing claims as failed. Respect `draft_expires_at` independently for reviews. Never schedule image reprocessing.

### Durable admission (FR-01, FR-11, §6)

1. Check auth, deployment gate and Task 2 consent before consuming upload bytes. Bind `X-Scan-Request-Id` to the authenticated user and a single logical scan. Look up any prior session before reading the stream. For an active owner return `202`, for a reusable result replay it, and for a failed or expired attempt require a new explicit capture. Do not return another tenant's session. A missing header cannot guarantee replay safety. Require a fresh ID for a new photo. Repeat POSTs use the terminal and in-progress response rules in the shared design.
2. Validate the new image in memory. Take a short transaction-scoped Postgres advisory lock for the project budget, recheck the ID and consent, enforce per-user and global limits, then insert the `processing` row in the same transaction. Commit before HTTP. Use the existing unique index as final race protection. A duplicate never spends again. Keep a server-generated session ID for uploads without a key.
3. For each UTC day and month, divide the approved ceiling by the worst-case price per scan and round down. Include any authorized fallback and maximum billed input/output tokens. Reserve that full bound for each admitted row even on failure, with no second debit on fallback. When all enabled models have verified zero price, skip division and enforce finite call limits. Reject any positive-cost path with no approved budget. Count all admitted `cloud_vlm` rows by UTC creation window, including failed attempts. Retain minimal claim metadata through the accounting and retry windows independently of draft purge. Keep the rate bound fixed for the window or suspend admission until reconciled. Partition the available budget across branches so a preview cannot spend the production allocation.
4. Give the extractor a request-local permit bound to that claim. Before **each** dispatch, recheck current consent, policy, remaining deadline, session state and allowed attempt number. No call may start after its authorization window closes. Recheck UTC day and month at dispatch. Only the claiming invocation holds the transient buffer. Reject expired claims and late responses with a conditional status update. Discard results after revocation. A lost response, eviction or denied call cannot enqueue another inference, fabricate proposals, mutate Google state or earn credits.
5. Enforce provider deadlines below the claim deadline. Map refusal, quota, unexpected provider errors and unavailable release evidence to safe unavailable responses. Preserve `403 CLOUD_CONSENT_REQUIRED` for absent, revoked or stale grants. Maintain the distinction between valid unreadable observations and failed processing. No remote photo lookup or new public endpoint.

## Acceptance Criteria

### FR-01: Diff-only scan review
**Happy path — Rescan with mixed changes**
- **GIVEN** Monday’s weekly spread is synced with “Reunião da equipe ter. 10:00,” “Dentista qui. 14:00,” and task “Fazer compras,” plus a pending quick note “Ligar para a mãe na sexta.”
- **WHEN** the user rescans the page on Wednesday with “Reunião da equipe” unchanged, “Dentista” moved to 15:00, “Fazer compras” checked off, “Jantar sex. 19:00” added, and “Ligar para a mãe na sexta” written on the page.
- **THEN** the review list SHALL show only those 4 changes (updated “Dentista”, completed “Fazer compras”, new “Jantar”, and a clear “Já anotei no papel” match for “Ligar para a mãe”).
- **AND** unchanged “Reunião da equipe ter. 10:00” SHALL NOT appear in the confirmation list.

**Failure path — Unreadable photo**
- **GIVEN** the user photographs a blurry, dark, or blank page with no legible planner entries.
- **WHEN** Mixi processes the scan.
- **THEN** Mixi SHALL inform the user that no entries could be read and offer to retake the photo.
- **AND** Mixi SHALL NOT propose fabricated entries or modify any existing synced data.

**Edge case — Rescan with zero changes**
- **GIVEN** the user rescans a planner page whose entries match what is already synced.
- **WHEN** Mixi compares the scan against synced entries.
- **THEN** Mixi SHALL show a “Nenhuma alteração encontrada” message.
- **AND** Mixi SHALL NOT list unchanged entries as new changes.

### FR-02: Adjust or discard scanned suggestions before syncing
**Happy path — Edit misread details and change item type**
- **GIVEN** a scan review proposes appointment “Dentista sex. 18:00” (misread from 15:00) and classifies “Comprar leite” as an appointment instead of a task.
- **WHEN** the user edits “Dentista” to 15:00 with note “Levar radiografias” and switches “Comprar leite” from appointment to task due Friday.
- **THEN** the review list SHALL display the updated values immediately.
- **AND** upon confirmation, Mixi SHALL sync the user’s edited details (“Dentista sex. 15:00” with note to Google Calendar; “Comprar leite” due Friday to Google Tasks) instead of the original misread suggestions.

**Happy path — Discard an unwanted or false suggestion**
- **GIVEN** a scan review lists a false detection “Desenho de café” alongside valid changes.
- **WHEN** the user discards “Desenho de café” during review.
- **THEN** “Desenho de café” SHALL be removed from the pending changes list.
- **AND** confirming the scan SHALL NOT write “Desenho de café” to Google Calendar or Google Tasks.

**Failure path — Invalid edit**
- **GIVEN** the user is editing a proposed appointment during scan review.
- **WHEN** the user clears the title or sets an end time earlier than the start time and attempts to save.
- **THEN** Mixi SHALL show an inline validation message and block saving the invalid edit.
- **AND** Mixi SHALL NOT sync that item until corrected or discarded.

**Edge case — All suggestions discarded**
- **GIVEN** a scan review has 2 proposed changes and the user discards both.
- **WHEN** no ready changes remain.
- **THEN** Mixi SHALL prevent batch confirmation and show that there are no changes to sync.
- **AND** Mixi SHALL NOT make any write requests to Google Calendar or Google Tasks.

### FR-07: Default and per-appointment alerts
**Happy path — Apply and override the default reminder**
- **GIVEN** the user has configured a default reminder of 30 minutes before appointments.
- **WHEN** a scan detects “Dentista sex. 15:00” and “Jantar sex. 19:00.”
- **THEN** Mixi SHALL display a 30-minute reminder for both appointments during review.
- **AND** if the user changes the “Dentista” reminder to 60 minutes, confirmation SHALL sync that reminder to Google Calendar while retaining the 30-minute reminder for “Jantar” and the user’s default setting.

**Failure path — Invalid reminder**
- **GIVEN** the user is editing an appointment reminder.
- **WHEN** they enter a negative reminder interval.
- **THEN** Mixi SHALL display a validation message and prevent saving the invalid interval.
- **AND** the previous valid reminder SHALL remain unchanged.

### FR-11: Safe synchronization and user control
**Happy path — Explicit confirmation**
- **GIVEN** a scan produces five proposed changes.
- **WHEN** the user reviews and edits suggestions without confirming them.
- **THEN** Mixi SHALL NOT write any changes to Google Calendar or Google Tasks.
- **AND** all proposed changes SHALL remain editable until confirmation.

**Failure path — Abandoned scan review**
- **GIVEN** the user has reviewed and edited several suggestions.
- **WHEN** they exit the review without confirming.
- **THEN** Mixi SHALL NOT modify any existing digital entries or create new ones.
- **AND** pending paper-sync reminders SHALL remain unchanged.

**Failure path — Discarding an incorrectly detected update**
- **GIVEN** Mixi incorrectly interprets a handwritten entry as an update to an existing appointment.
- **WHEN** the user discards that suggestion and confirms the remaining changes.
- **THEN** Mixi SHALL preserve the original appointment without modification.

**FR-01, FR-11 and §6 — Retry and quota race**
- **GIVEN** two Function invocations and one remaining scan allowance.
- **WHEN** the same account submits concurrently with the same request ID or two different IDs.
- **THEN** at most one new session can spend the allowance. A replay of the winning ID returns its status, never a second dispatch. An unrelated caller cannot read it.
- **WHEN** the owner is evicted after sending and before committing a result.
- **THEN** recovery terminates the stale session without another transmission, fabricated missing items, sync effects or rewards.

## Done Criteria
- [ ] Write red-first `tests/scan_pipeline/test_scan_admission.py` cases with independent database sessions. Cover concurrent claims, no-ID behavior, UTC rollover, disabled fallback, revocation, expired results, cancellation and budget limits under retries.
- [ ] Test immediate TTL denial, delayed and repeated trigger delivery, partial confirmation and deterministic purge of unconfirmed text. Verify surviving operations can still recover with no raw photo.
- [ ] Failing tests written first (Full TDD) in `tests/scan_pipeline/test_review_service.py`, `tests/scan_pipeline/test_scan_review_routes.py`, and `tests/scan_pipeline/test_draft_cleanup.py`.
- [ ] All 6 review HTTP endpoints pass JWT auth, cross-user `404` isolation, and `ErrorEnvelope` validation tests (including `field_errors[]` for blank title, `ends_at < starts_at`, and negative reminder).
- [ ] `POST /api/v1/scans/photo` streams directly via `request.stream()` / `PhotoIngestGuard` (no FastAPI `UploadFile` disk spooling), verifies active cloud consent (`403 CLOUD_CONSENT_REQUIRED` when revoked), and supports `X-Scan-Request-Id` resumability.
- [ ] `POST /api/v1/scans/extracted` forces `extractor_source = "on_device_vlm"` server-side and rejects forged IDs, buckets, reward flags, or unsupported schema versions with `422`.
- [ ] `PATCH .../proposals/{id}` enforces `expected_revision` (`409 STALE_REVISION`), explicit clear-vs-omit semantics, and safe appointment↔task reclassification without modifying existing remote entries.
- [ ] `POST .../abandon` and executable `DraftCleanupWorker` (`python -m mixi.scan_pipeline.draft_cleanup`) purge `extracted_page_json` while leaving accepted `sync_operation_items` intact (TDD Invariant #12 prep) and emitting zero journal text in logs.
- [ ] Zero write requests are issued to Google Calendar or Google Tasks during photo upload, extracted ingest, edit, discard, or abandon.
- [ ] `pytest tests/scan_pipeline/test_review_service.py tests/scan_pipeline/test_scan_review_routes.py tests/scan_pipeline/test_draft_cleanup.py` exits 0.
