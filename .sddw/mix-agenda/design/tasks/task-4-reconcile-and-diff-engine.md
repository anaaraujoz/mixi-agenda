# Task 4: Build deterministic 3-way ReconcileAndDiffEngine & PageSpreadTracker

## Trace
- **FR-IDs:** FR-01, FR-04, FR-05, FR-06, FR-07, FR-09, FR-11, FR-12
- **Depends on:** task-3
- **Design:** ../design.md
- **Requirements:** ../../requirements.md

## Files
- `scripts/evaluate_vision.py` — add offline review scoring against the Task 3 manifest
- `src/mixi/scan_pipeline/spread_tracker.py` — create
- `src/mixi/scan_pipeline/reconcile_engine.py` — create
- `tests/scan_pipeline/test_spread_tracker.py` — create
- `tests/scan_pipeline/test_reconcile_engine.py` — create

## Design References
- design.md §Model selection and cost controls
- design.md §Brazilian Portuguese at the API boundary
- design.md §Architecture (Module 1: `PageSpreadTracker`, `ReconcileAndDiffEngine`; Data Flow §1 Stage 2)
- design.md §Data Models (`planning.planner_spreads`, `planning.spread_entries`, `planning.planner_entries`, `planning.pending_paper_notes`, `planning.scan_proposals`)
- design.md §Interface Contracts (Internal Interfaces: `ReconcileAndDiffEngine.reconcile`)
- design.md §Design Decisions (Decision 5: Stateless VLM + Deterministic Matcher)
- design.md §Verification & Full TDD Invariants (One entry across daily & weekly spreads; Missing appointment kept across two rescans; Deleted Google event edited on paper; Equivalent `cloud_vlm` & `on_device_vlm` `ExtractedPage` fixtures)

## Contracts (task-specific)

### Internal Interfaces
- `PageSpreadTracker.resolve_spread_and_history(session: AsyncSession, user_id: UUID, spread_hint: SpreadHint, reference_date: date) -> SpreadContext`:
  - Pre: `mixi_planning_role` session; valid `spread_hint` (`daily | weekly | unknown`).
  - Post: resolves/creates candidate `planner_spreads` identity (`daily:YYYY-MM-DD` / `weekly:YYYY-Www`) and returns all `active` `spread_entries` baselines for that spread without duplicating shared `planner_entries` across daily and weekly spreads.
- `ReconcileAndDiffEngine.reconcile(extracted: ExtractedPage, spread_history: list[SpreadEntryBaseline], known_remote_entries: list[PlannerEntrySnapshot], live_remote_state: LiveRemoteState, pending_notes: list[PendingPaperNoteSnapshot], in_flight_ops: list[InFlightOpSnapshot], settings: UserSettingsSnapshot) -> ReconciliationResult`:
  - Pre: pure deterministic function consuming only `scan_pipeline.schemas` and `shared.planning_contracts` DTOs (zero imports of `google_integration` gateways).
  - Post:
    - `unreadable` returns empty buckets and zero missing-item flags.
    - Otherwise partitions results into `omitted_unchanged`, `ready`, `missing_appointments`, `uncertain_matches`, and `conflicts`.
    - Enforces FR-07 4-tier reminder precedence: explicit user edit > explicit handwritten reminder > preserved custom reminder (`user_override` / `remote_calendar`) > `settings.default_appointment_reminder_minutes`.
    - Suppresses duplicate proposals matching `in_flight_ops`.
    - Never converts `cross_out_mark = "present"` into direct deletion or timed tasks into appointments.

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

**Edge case — Edited on paper after being deleted in Google Calendar**
- **GIVEN** “Dentista qua. 14:00” was deleted in Google Calendar, and a rescan shows it moved to 15:00 on paper.
- **WHEN** Mixi compares the scan against Google Calendar.
- **THEN** Mixi SHALL flag a side-by-side conflict (Papel: qua. 15:00 vs. Google Agenda: Excluído).
- **AND** let the user individually choose whether to recreate it at 15:00 or keep it deleted.

### FR-07: Default and per-appointment alerts
**Happy path — Apply and override the default reminder**
- **GIVEN** the user has configured a default reminder of 30 minutes before appointments.
- **WHEN** a scan detects “Dentista sex. 15:00” and “Jantar sex. 19:00.”
- **THEN** Mixi SHALL display a 30-minute reminder for both appointments during review.
- **AND** if the user changes the “Dentista” reminder to 60 minutes, confirmation SHALL sync that reminder to Google Calendar while retaining the 30-minute reminder for “Jantar” and the user’s default setting.

**Edge case — Explicit handwritten reminder**
- **GIVEN** the default reminder is 30 minutes and the planner reads “Dentista sex. 15h — lembrar 2h antes.”
- **WHEN** Mixi interprets the entry.
- **THEN** Mixi SHALL propose a two-hour reminder instead of the default.
- **AND** the user SHALL be able to adjust it before confirmation.

**Edge case — Existing custom reminder**
- **GIVEN** an appointment already has a custom 60-minute reminder.
- **WHEN** a rescan changes only its appointment time.
- **THEN** Mixi SHALL preserve the custom reminder unless the user explicitly changes it.

### FR-09: Paper-sync reminders and per-note overrides
**Happy path — Confirmation through scanning**
- **GIVEN** a pending note has been written into the physical planner.
- **WHEN** the user confirms its “Já anotei no papel” match during scan review.
- **THEN** Mixi SHALL remove it from the pending list and stop its paper-sync reminders without creating a duplicate entry.
*(Matcher scope: produces clear `written_down_match` in `ready` or `uncertain_note_match` in `uncertain_match` without creating a duplicate addition proposal.)*

### FR-11: Safe synchronization and user control
**Edge case — Repeated scans**
- **GIVEN** a planner page has already been successfully synchronized.
- **WHEN** the user scans the same unchanged page multiple times.
- **THEN** Mixi SHALL NOT create duplicate tasks or appointments.

### FR-12: Google Tasks time-sync limitations
**Happy path — Task with a specified time**
- **GIVEN** the user confirms “Entregar o trabalho sexta-feira às 17h.”
- **WHEN** Mixi synchronizes the task with Google Tasks.
- **THEN** Mixi SHALL preserve the specified time locally and synchronize the supported date information with Google Tasks.
- **AND** Mixi SHALL NOT suggest that Google Tasks has received the specified time.

**Edge case — No artificial appointments**
- **GIVEN** a task contains a specific time.
- **WHEN** Mixi synchronizes it.
- **THEN** Mixi SHALL NOT automatically create a Google Calendar appointment to compensate for Google Tasks’ limitations.

## Done Criteria
- [ ] Write failing cases in `tests/scan_pipeline/test_reconcile_engine.py` using the synthetic pt-BR observations from Task 3. Compare actual and expected buckets and report false-ready counts per candidate. Ensure unclear dates and matches stay out of batch confirmation. Equivalent observations from different models must give identical results without contacting the Gateway.
- [ ] A rescan with canonically equivalent accented characters is unchanged. Different names remain distinct and ambiguous dates stay outside ready changes.
- [ ] Failing tests written first (Full TDD) in `tests/scan_pipeline/test_spread_tracker.py` and `tests/scan_pipeline/test_reconcile_engine.py`.
- [ ] Same appointment appearing on both daily and weekly spreads links to 1 `planner_entries` row and 2 active `spread_entries` rows (TDD Invariant #1).
- [ ] Missing appointment kept across two rescans is re-flagged in `missing_appointments` on both rescans (TDD Invariant #2 matcher behavior).
- [ ] Deleted Google Calendar event edited on paper produces `conflict_deleted` with `reviewed_remote_state = "deleted"` (TDD Invariant #5 matcher behavior).
- [ ] Equivalent `cloud_vlm` and `on_device_vlm` `ExtractedPage` fixtures yield byte-for-byte identical `ReconciliationResult` bucket assignments (TDD Invariant #23).
- [ ] FR-07 4-tier reminder precedence (explicit edit > handwritten > preserved custom > default) verified across all combinations.
- [ ] `cross_out_mark = "present"` never emits direct delete proposals, `in_flight_ops` suppresses duplicate proposals, `remote_unavailable` is surfaced in its own detection kind, and `reconcile_engine.py` has zero imports from `google_integration`.
- [ ] `pytest tests/scan_pipeline/test_spread_tracker.py tests/scan_pipeline/test_reconcile_engine.py` exits 0.
