# Task 9: Implement PlanningViewService, two-way task completion & incremental Google sync

## Trace
- **FR-IDs:** FR-10, FR-11, FR-12, FR-16
- **Depends on:** task-6
- **Design:** ../design.md
- **Requirements:** ../../requirements.md

## Files
- `src/mixi/planning_core/planning_view_service.py` — create
- `src/mixi/planning_core/views_router.py` — create
- `tests/planning_core/test_planning_views.py` — create
- `tests/planning_core/test_task_completion_sync.py` — create
- `tests/planning_core/test_incremental_google_sync.py` — create

## Design References
- design.md §Brazilian Portuguese at the API boundary
- design.md §Architecture (Module 3: `PlanningViewService`; Data Flow §2)
- design.md §Data Models (`planning.planner_entries`, `planning.google_connections`, `planning.sync_operations`, `planning.sync_operation_items`)
- design.md §Interface Contracts (API Endpoints §2 planning views, task completion, Google sync)
- design.md §Design Decisions (Decision 7: Google Tasks Date Mapping & Ambiguous Create Recovery)
- design.md §Verification & Full TDD Invariants (Task date round-trip across UTC−03/UTC+14/DST; Task completed in Google client; Economy outage during planning flow)

## Contracts (task-specific)

### API Endpoints
- `GET /api/v1/planning/daily?date=YYYY-MM-DD`: return timezone-bounded chronological appointments, tasks due on `date`, and `sync_pending_count`.
  - Output: `200 OK` `{ date, timezone, appointments[], tasks[], sync_pending_count }`
  - Errors: `401`, `422 VALIDATION_ERROR`
- `GET /api/v1/planning/weekly?start_date=YYYY-MM-DD`: return 7-day calendar window with entries grouped under each day.
  - Output: `200 OK` `{ start_date, end_date, timezone, days[] }`
  - Errors: `401`, `422 VALIDATION_ERROR`
- `GET /api/v1/planning/todos`: return categorized to-do list preserving `local_scheduled_time` and `sync_state` (with explicit local-only flag for timed tasks).
  - Output: `200 OK` `{ overdue[], upcoming[], undated[], completed[] }`
  - Errors: `401`
- `PUT /api/v1/tasks/{entry_id}/completion`: durable desired-state task completion or reopening syncing to Google Tasks via Task 6.
  - Headers: `Idempotency-Key` (required)
  - Input: `{ is_completed: bool }`
  - Output: `200 OK` or `202 Accepted` `{ entry_id, is_completed, sync_state, operation_id }`
  - Errors: `401`, `404 NOT_FOUND`, `409 IDEMPOTENCY_KEY_REUSED`
- `POST /api/v1/google/sync`: incremental pull from Google Calendar (`syncToken`) and Google Tasks (`showCompleted=true&showHidden=true`), never overwriting `local_scheduled_time` or Google `deadline`.
  - Output: `200 OK` `{ calendar_updated, tasks_updated, sync_status }`
  - Errors: `401`, `409 GOOGLE_REAUTH_REQUIRED`

### Internal Interfaces
- `PlanningViewService`:
  - `get_daily(user_id: UUID, target_date: date) -> DailyViewResponse`
  - `get_weekly(user_id: UUID, start_date: date) -> WeeklyViewResponse`
  - `get_todos(user_id: UUID) -> TodosViewResponse`
  - `set_task_completion(user_id: UUID, entry_id: UUID, is_completed: bool, idempotency_key: str) -> TaskCompletionResponse`: reuses Task 6 `SyncOperationStore` and `SyncItemDispatcher`; marks `sync_state = 'pending_push'` / `'sync_failed'` truthfully when Google Tasks is unreachable.
  - `sync_from_google(user_id: UUID) -> GooglePullSummary`: updates `calendar_sync_token` and `tasks_last_synced_at`, handles completions/reopenings idempotently without creating duplicates, preserves `local_scheduled_time`, never creates artificial Calendar events, and raises `GoogleReauthRequiredError` (`409 GOOGLE_REAUTH_REQUIRED`, never HTTP `401`) on expired/revoked Google tokens.

## Acceptance Criteria

### FR-10: Planning views and two-way task completion
**Happy path — Daily view**
- **GIVEN** the user has two appointments and three tasks scheduled for today.
- **WHEN** they open the daily view.
- **THEN** Mixi SHALL display today’s appointments in chronological order and today’s tasks with their completion status.

**Happy path — Weekly view**
- **GIVEN** the user has appointments and tasks distributed throughout the week.
- **WHEN** they open the weekly view.
- **THEN** Mixi SHALL display each entry under its corresponding day.
- **AND** the user SHALL be able to navigate between weeks and select a day to inspect it.

**Happy path — To-do list**
- **GIVEN** the user has overdue, upcoming, completed and undated tasks.
- **WHEN** they open the to-do list.
- **THEN** Mixi SHALL make all four categories accessible and visually distinguish completed tasks from outstanding ones.

**Happy path — Completion from Mixi**
- **GIVEN** “Fazer compras” is incomplete in both Mixi and Google Tasks.
- **WHEN** the user checks it off in Mixi.
- **THEN** Mixi SHALL reflect its completion across all relevant views and sync the completion to Google Tasks.

**Happy path — Completion from Google Tasks**
- **GIVEN** the user completes “Fazer compras” directly in Google Tasks.
- **WHEN** Mixi successfully synchronizes.
- **THEN** Mixi SHALL reflect its completion across all relevant views without creating a duplicate.

**Failure path — Synchronization unavailable**
- **GIVEN** Google Tasks is temporarily unreachable.
- **WHEN** the user completes a task in Mixi.
- **THEN** Mixi SHALL preserve the local change and indicate that synchronization is pending.
- **AND** Mixi SHALL retry synchronization when connectivity is restored.

**Edge case — Reopening a completed task**
- **GIVEN** a task is marked complete in both applications.
- **WHEN** the user marks it incomplete in either application.
- **THEN** the task SHALL return to incomplete status in both applications after successful synchronization.

**Edge case — Undated tasks**
- **GIVEN** a task has no assigned date.
- **WHEN** the user opens their planning views.
- **THEN** the task SHALL appear in the to-do list without being arbitrarily assigned to a calendar day.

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

### FR-16: Unrestricted access to core planning features
**Failure path — Monetization services unavailable**
- **GIVEN** advertising or accessory store services are unavailable, but Google synchronization is operational.
- **WHEN** the user completes a task.
- **THEN** Mixi SHALL synchronize its completion without waiting for monetization services to recover.

## Done Criteria
- [ ] Verify day membership for the same instant in Manaus and São Paulo. Date-only tasks remain on their original calendar day in both.
- [ ] Failing tests written first (Full TDD) in `tests/planning_core/test_planning_views.py`, `tests/planning_core/test_task_completion_sync.py`, and `tests/planning_core/test_incremental_google_sync.py`.
- [ ] Daily, weekly, and to-do views compute timezone-bounded groupings from `core.users.timezone`; chronological ordering is exact; undated tasks appear solely in `todos.undated[]` and never on calendar days.
- [ ] `PUT /api/v1/tasks/{entry_id}/completion` handles both completion and reopening via durable Task 6 `sync_operations`, truthfully returning `sync_state` (`pending_push`/`sync_failed`) when Google Tasks is unreachable and recovering cleanly on retry.
- [ ] `POST /api/v1/google/sync` pulls Calendar `syncToken` + Tasks (`showCompleted=true&showHidden=true`) to reflect remote completions and reopenings without duplicates (TDD Invariant #9).
- [ ] Date-only `due_date`, `local_scheduled_time`, and Google `deadline` round-trip intact across `UTC-03`, `UTC+14`, and DST boundaries (TDD Invariant #8), with zero artificial Calendar events created and zero suggestion that Google Tasks received `local_scheduled_time`.
- [ ] Expired/revoked Google credentials return `409 GOOGLE_REAUTH_REQUIRED` (never HTTP `401`).
- [ ] All 5 HTTP endpoints registered via `views_router` pass JWT auth, validation, and cross-user `404` isolation tests, and task completion succeeds while economy services are down (TDD Invariant #21).
- [ ] `pytest tests/planning_core/test_planning_views.py tests/planning_core/test_task_completion_sync.py tests/planning_core/test_incremental_google_sync.py` exits 0.
