# Task 8: Implement QuickCaptureService, PaperReminderService & paper-sync reminder endpoints

## Trace
- **FR-IDs:** FR-07, FR-08, FR-09, FR-11, FR-12, FR-16, FR-18, FR-19
- **Depends on:** task-6
- **Design:** ../design.md
- **Requirements:** ../../requirements.md

## Files
- `src/mixi/planning_core/pt_br.py` — integrate existing localization helpers
- `src/mixi/planning_core/quick_capture_service.py` — create
- `src/mixi/planning_core/paper_reminder_service.py` — create
- `src/mixi/planning_core/capture_router.py` — create
- `src/mixi/planning_core/paper_notes_router.py` — create
- `tests/planning_core/test_quick_capture.py` — create
- `tests/planning_core/test_paper_reminders.py` — create
- `tests/planning_core/test_capture_and_paper_routes.py` — create

## Design References
- design.md §Brazilian Portuguese at the API boundary
- design.md §Architecture (Backend Scope Note; Module 3: `QuickCaptureService`, `PaperReminderService`; Data Flow §2)
- design.md §Data Models (`planning.planner_entries`, `planning.pending_paper_notes`, `planning.sync_operations`, `planning.sync_operation_items`, `planning.reward_outbox_events`)
- design.md §Interface Contracts (API Endpoints §2 quick capture & paper reminders)
- design.md §Design Decisions (Decision 8: Paper-Sync Reminder Scheduling: Device-Local OS Notifications; Decision 9: Planning Reward Qualification Timing)

## Contracts (task-specific)

### API Endpoints
- `POST /api/v1/quick-capture/parse`: ephemerally parse natural-language text or client-transcribed voice transcript into an editable draft with zero DB or Google writes and zero invented dates.
  - Input: `{ text, capture_source: "text" | "voice_transcript", locale: "pt-BR", reference_time, timezone }`
  - Output: `200 OK` `{ parsed: bool, draft?: AppointmentDraft | TaskDraft, failure_reason? }`
  - Errors: `401`, `422 VALIDATION_ERROR`
- `POST /api/v1/quick-capture/confirm`: atomically persist `planner_entries`, `pending_paper_notes(status='pending')`, and durable `sync_operations`/`sync_operation_items` reusing Task 6.
  - Headers: `Idempotency-Key` (required)
  - Input: `{ draft: AppointmentDraft | TaskDraft }`
  - Output: `201 Created` `{ planner_entry, pending_paper_note, operation_id, sync_status }`
  - Errors: `401`, `409 IDEMPOTENCY_KEY_REUSED`, `422 VALIDATION_ERROR`
- `GET /api/v1/paper-notes/pending`: return authoritative snapshot of pending paper-sync notes and daily reminder config for client device-local OS notification scheduling.
  - Output: `200 OK` `{ daily_reminder_time, timezone, notes[] }`
  - Errors: `401`
- `PUT /api/v1/paper-notes/{note_id}/reminder`: create or replace a one-shot per-note reminder override without changing the daily reminder setting.
  - Input: `{ reminder_override_at }`
  - Output: `200 OK` updated note
  - Errors: `401`, `404 NOT_FOUND`, `422 VALIDATION_ERROR`
- `DELETE /api/v1/paper-notes/{note_id}/reminder`: clear per-note override so the note reverts to the daily reminder schedule.
  - Output: `200 OK` updated note
  - Errors: `401`, `404 NOT_FOUND`
- `POST /api/v1/paper-notes/{note_id}/written-down`: manually confirm physical transcription, leave linked digital entry intact, and emit sanitized `note_written_down` outbox event.
  - Headers: `Idempotency-Key` (required)
  - Output: `200 OK` `{ note_id, status: "written_down", written_down_via: "manual" }`
  - Errors: `401`, `404 NOT_FOUND`

### Internal Interfaces
- `QuickCaptureService.parse_draft(user_id: UUID, request: QuickCaptureParseRequest) -> QuickCaptureParseResult`: pulls `default_appointment_reminder_minutes` from settings, never invents missing dates/deadlines, never coerces timed tasks into appointments, returns `parsed=False` with safe `failure_reason` for unintelligible input.
- `QuickCaptureService.confirm_capture(user_id: UUID, draft: AppointmentDraft | TaskDraft, idempotency_key: str) -> QuickCaptureConfirmResult`: reuses Task 6 `SyncOperationStore` and `SyncItemDispatcher`.
- `PaperReminderService`: `list_pending(user_id)`, `set_note_override(user_id, note_id, override_at)`, `clear_note_override(user_id, note_id)`, `mark_written_down_manual(user_id, note_id, idempotency_key)`.

## Acceptance Criteria

### FR-08: Text and voice quick capture with editability
**Happy path — Natural-language text capture**
- **GIVEN** the user is away from their physical planner.
- **WHEN** they type “Dentista na próxima sexta-feira às 15h.”
- **THEN** Mixi SHALL propose an appointment with the interpreted title, date, time and default reminder.
- **AND** upon confirmation, Mixi SHALL sync it to Google Calendar and mark it as pending physical transcription.

**Happy path — Voice capture**
- **GIVEN** the user activates voice capture.
- **WHEN** they say “Fazer compras até sábado.”
- **THEN** Mixi SHALL propose a task titled “Fazer compras” due Saturday.
- **AND** upon confirmation, Mixi SHALL save it to Mixi and Google Tasks and mark it as pending physical transcription.
*(Backend contract scope: audio recording/speech-to-text UI is client-dependent; backend verifies `capture_source: "voice_transcript"` parsing and confirmation contract.)*

**Happy path — Correcting a misinterpretation**
- **GIVEN** Mixi interprets “Ligar para Maria” as “Ligar para Marina” and incorrectly classifies it as an appointment.
- **WHEN** the user corrects the name and switches the entry to a task.
- **THEN** Mixi SHALL display the corrected information before saving.
- **AND** only the corrected task SHALL be synced.

**Failure path — Unintelligible voice input**
- **GIVEN** background noise prevents reliable transcription.
- **WHEN** Mixi cannot identify a meaningful entry.
- **THEN** Mixi SHALL offer to retry recording or enter the note manually.
- **AND** Mixi SHALL NOT create an entry without confirmation.
*(Backend contract scope: returns `parsed: false` with safe `failure_reason` and zero DB/Google writes; retry/manual UI prompt is client-dependent.)*

**Edge case — Missing scheduling information**
- **GIVEN** the user enters “Comprar presente de aniversário para a mãe” without specifying a date.
- **WHEN** Mixi interprets the input.
- **THEN** Mixi SHALL allow the user to save it as an undated task or manually assign a date.
- **AND** Mixi SHALL NOT invent a deadline.

### FR-09: Paper-sync reminders and per-note overrides
**Happy path — Daily reminder**
- **GIVEN** the user has configured their daily paper-sync reminder for 20:00 and has three pending notes.
- **WHEN** the clock reaches 20:00.
- **THEN** Mixi SHALL send a single notification indicating that three notes are waiting to be written down.
- **AND** tapping the notification SHALL open the pending notes list.
*(Backend contract scope: per Design Decision 8, `GET /api/v1/paper-notes/pending` serves the authoritative 3-note snapshot and `daily_reminder_time`; OS notification delivery and tap navigation are client-dependent.)*

**Happy path — Individual reminder override**
- **GIVEN** the daily reminder is set for 20:00.
- **WHEN** the user sets a specific reminder for “Dentista” at 18:00.
- **THEN** Mixi SHALL remind the user about that note at 18:00.
- **AND** the remaining notes SHALL retain their usual reminder time.
*(Backend contract scope: `PUT .../reminder` stores `reminder_override_at` for only that note while leaving `daily_reminder_time` and sibling notes unchanged.)*

**Happy path — Manual confirmation**
- **GIVEN** three notes are pending physical transcription.
- **WHEN** the user marks two as “Já anotei no papel”.
- **THEN** Mixi SHALL remove those two from the pending list and stop their paper-sync reminders.
- **AND** their corresponding digital tasks and appointments SHALL remain unchanged.

**Happy path — Confirmation through scanning**
- **GIVEN** a pending note has been written into the physical planner.
- **WHEN** the user confirms its “Já anotei no papel” match during scan review.
- **THEN** Mixi SHALL remove it from the pending list and stop its paper-sync reminders without creating a duplicate entry.
*(Cross-task note: scan-triggered clearing runs in Task 7; this task verifies `GET /api/v1/paper-notes/pending` excludes notes marked `written_down` via either `'manual'` or `'scan'`.)*

**Failure path — Notification permissions denied**
- **GIVEN** the user has disabled notification permissions.
- **WHEN** they configure a paper-sync reminder.
- **THEN** Mixi SHALL explain that notifications are unavailable and offer a way to enable them.
- **AND** pending notes SHALL remain accessible within the app.
*(Backend contract scope: permission UI is device-local/client-dependent; backend keeps pending notes and reminder preferences readable and editable regardless of client notification permissions.)*

**Edge case — Ignored reminder**
- **GIVEN** the user dismisses a reminder without confirming any notes.
- **WHEN** the next scheduled daily reminder occurs.
- **THEN** Mixi SHALL include all remaining pending notes.
- **AND** dismissing a notification SHALL NOT mark any note as written down.
*(Backend contract scope: only explicit `written-down` confirmation changes `pending_paper_notes.status`.)*

**Edge case — No pending notes**
- **GIVEN** all notes have been confirmed as written down.
- **WHEN** the scheduled reminder time arrives.
- **THEN** Mixi SHALL NOT send a paper-sync notification.
*(Backend contract scope: `GET /api/v1/paper-notes/pending` returns `notes: []`; OS notification suppression is client-dependent.)*

### FR-16: Unrestricted access to core planning features
**Edge case — Abandoned advertisement or purchase**
- **GIVEN** the user closes a rewarded advertisement prematurely or cancels a purchase.
- **WHEN** they return to planning.
- **THEN** they SHALL be able to save quick notes and configure reminders without completing either action.

### FR-19: Award credits exactly once per eligible activity
**Happy path — Multiple entries**
- **GIVEN** neither daily reward has been earned today.
- **WHEN** the user manually marks two pending notes as written down and later confirms a scan adding three appointments.
- **THEN** Mixi SHALL award 5 credits for the first note and 5 for the scan, totaling 10.
*(Backend producer scope: manual `written-down` emits sanitized `note_written_down` outbox events with distinct `source_dedup_key`; daily cap enforcement happens in Task 10.)*

## Done Criteria
- [ ] Call the pt-BR parser for both capture sources. Test “amanhã” at 03:30 UTC across São Paulo and Manaus, date-only tasks and correction of impossible dates without writes.
- [ ] Failing tests written first (Full TDD) in `tests/planning_core/test_quick_capture.py`, `tests/planning_core/test_paper_reminders.py`, and `tests/planning_core/test_capture_and_paper_routes.py`.
- [ ] `POST /api/v1/quick-capture/parse` performs zero DB/Google writes, proposes configured default reminder for appointments, never invents missing dates/deadlines, preserves timed tasks as tasks, and returns `parsed: false` with safe `failure_reason` for unintelligible text/voice transcripts.
- [ ] `POST /api/v1/quick-capture/confirm` requires `Idempotency-Key` and atomically creates `planner_entries` + `pending_paper_notes(status='pending')` + Task 6 `sync_operations`/`sync_operation_items`.
- [ ] `GET /api/v1/paper-notes/pending` reflects `daily_reminder_time`, `core.users.timezone`, and only `status = 'pending'` notes (`notes: []` when empty).
- [ ] `PUT` and `DELETE /api/v1/paper-notes/{note_id}/reminder` set, replace, and clear one-shot `reminder_override_at` without modifying `daily_reminder_time` or sibling notes.
- [ ] `POST /api/v1/paper-notes/{note_id}/written-down` is idempotent, leaves linked `planner_entries` untouched, clears pending status (`written_down_via = 'manual'`), and emits a sanitized `note_written_down` outbox event even when `economy` is unreachable.
- [ ] All 6 HTTP endpoints registered via `capture_router` and `paper_notes_router` pass JWT auth and cross-user `404` isolation tests.
- [ ] `pytest tests/planning_core/test_quick_capture.py tests/planning_core/test_paper_reminders.py tests/planning_core/test_capture_and_paper_routes.py` exits 0.
