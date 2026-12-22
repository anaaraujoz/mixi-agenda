# Task 14: Verify the Neon Ohio deployment, 47 public routes, scheduled recovery, privacy and cost

## Trace
- **FR-IDs:** FR-01, FR-02, FR-03, FR-04, FR-05, FR-06, FR-07, FR-08, FR-09, FR-10, FR-11, FR-12, FR-13, FR-14, FR-15, FR-16, FR-17, FR-18, FR-19, FR-20, FR-21, FR-22, FR-23, FR-24, FR-25, FR-26, FR-27, FR-28, FR-29, FR-30
- **Depends on:** task-7, task-8, task-9, task-11, task-12, task-13
- **Design:** ../design.md
- **Requirements:** ../../requirements.md

## Files
- `src/mixi/maintenance.py` — wire the three real worker passes
- `src/mixi/shared/app_composition.py` — connect optional post-commit relay wakeup through injected callbacks
- `tests/test_neon_runtime.py` — verify production composition with synthetic dependencies
- `deploy/neon/README.md` — record deployment, trigger, rollback and promotion checks
- `tests/integration/test_neon_delivery.py` — create
- `tests/integration/test_vision_release.py` — create
- `tests/integration/test_neon_cost_controls.py` — create
- `tests/integration/test_api_route_inventory.py` — create
- `tests/integration/test_worker_lifecycle.py` — create
- `tests/integration/test_e2e_scan_to_mascot_flow.py` — create
- `tests/integration/test_fault_isolation_and_privacy.py` — create

## Design References
- design.md §Neon Ohio deployment, §Scheduled work on Neon Functions, §Photo processing and release conditions, §Model selection and cost controls
- design.md §Brazilian Portuguese at the API boundary
- design.md §Architecture (Backend Scope Note; Security, Privacy & Isolation Boundaries; Data Flow §1–§3)
- design.md §Interface Contracts (API Endpoints §1–§3 across all 47 method/path combinations)
- design.md §Verification & Full TDD Invariants (all 23 invariants composed across module boundaries)

## Contracts (task-specific)

### Internal Interfaces
- Composed backend verification matrix:
  - Asserts `shared.app_composition.compose_app()` mounts all **13** feature router modules (`settings_router`, `google_integration.router`, `review_router`, `sync_router`, `commit_router`, `capture_router`, `paper_notes_router`, `views_router`, `wallet_router`, `ads_router`, `purchases_router`, `accessories_router`, `mascot_router`) covering all **47** HTTP method/path endpoints from `design.md §Interface Contracts`.
  - Exercises executable entry points of all **3** background workers (`mixi.scan_pipeline.draft_cleanup`, `mixi.planning_core.recovery_worker`, `mixi.outbox_relay.worker`) against real PostgreSQL with least-privilege roles.

### Neon promotion checks

- **Composition.** Mount the protected maintenance handler only in the Neon wrapper. Verify the route inventory independently of that handler. Configure the schedule initially disabled, bind the branch and trigger ID, then test a controlled synthetic delivery. Exercise each real worker with independent timeouts. Connect the best-effort wakeup from the composition root only. Loss of the wakeup must be harmless.
- **Deployment.** Rehearse packaging, migration, restricted pool checks, smoke tests and rollback on a synthetic Ohio branch. Check native and any configured custom origins for forged schedule headers, JWT bypass and signed webhook handling. Assert previews start with no live schedules, production secrets or external effects. Verify no owner credentials survive effective deployment overrides.
- **Release evidence.** Record date, branch, runtime, model and notice versions, terms review, processor regions, transfer review, no-training and retention evidence, ingress verification, benchmark results, price validity, budget caps, alert owner and rollback result. Store redacted references only. Keep unverified checks pending. Never substitute local mocks for hosted evidence.
- **Performance and cost.** Measure cold/warm p50 and p95 from Brazilian devices for reads, confirmations and scans. Separate upload, model and database time. Run synthetic load with bounded concurrency and mocked inference before any explicitly budgeted live synthetic run. Compare daily use at 10, 100 and 1,000 users, idle time, loss of free pricing and exhausted credits. Reconcile Launch and Gateway separately. Record any price or latency assumption that did not hold.

## Acceptance Criteria

### Cross-cutting E2E — Scan, edit, confirm, relay, unlock, equip & reload (FR-01, FR-02, FR-03, FR-19, FR-27, FR-14, FR-15)
- **GIVEN** a new user with zero credits, an active Google connection, cloud-processing consent, and a pending quick note “Ligar para a mãe na sexta.”
- **WHEN** they scan a planner photo containing an unchanged entry, a misread appointment, a completed task, and “Ligar para a mãe na sexta,” edit the misread entry, confirm ready changes, run `OutboxRelay`, unlock an affordable accessory, equip it, and reload `GET /api/v1/economy/mascot`.
- **THEN** only changed entries appear in review, edited values sync to Google Calendar/Tasks, “Ligar para a mãe na sexta” clears its pending reminder, exactly 10 planning credits post once, the accessory unlocks atomically, and the equipped outfit persists across reloads.

### Cross-cutting E2E — Quick capture to scan “Já anotei no papel” clearing (FR-08, FR-09, FR-03, FR-19)
- **GIVEN** a user captures an appointment by text and a task by `voice_transcript` via quick capture.
- **WHEN** they confirm both, inspect `GET /api/v1/paper-notes/pending`, scan a page clearly matching one note, confirm the match, and run `OutboxRelay`.
- **THEN** the confirmed note leaves pending status without duplicating its Google Calendar/Tasks entry, the unconfirmed note remains pending, and exactly 5 `note_written_down` credits post once.

### FR-16: Economy outage during planning flow & delayed recovery
- **GIVEN** the `economy` database role/service is unreachable while Google Calendar and Google Tasks are operational.
- **WHEN** the user completes a task, confirms a qualifying scan, and marks a pending quick note “Já anotei no papel”.
- **THEN** every planning operation SHALL succeed undisturbed with zero blocking error, and once `economy` recovers and `OutboxRelay` runs, each eligible reward SHALL credit exactly once attributed to its original `local_calendar_date`.

### FR-25 & §6: Full-flow privacy, ad isolation & zero-leakage audit
- **GIVEN** planner photos, notes, appointments, tasks, OAuth tokens, JWTs, and payment receipts traverse the full scan, quick capture, ad offer/SSV, and purchase flows.
- **WHEN** captured logs, `ErrorEnvelope` payloads, ad provider payloads, and SSV callbacks are inspected.
- **THEN** zero journal text, planner photo bytes, OAuth tokens, payment receipts, or planning-derived metadata SHALL leak to logs, diagnostics, or advertising providers.

**FR-03, FR-11, FR-16, FR-19 and §6 — Delivery and privacy failure**
- **GIVEN** a caller outside Neon supplies a fake delivery header or another branch's trigger.
- **WHEN** it reaches the operational path.
- **THEN** no worker or database action starts. A real duplicate schedule cannot duplicate writes or rewards, even if the economy is unavailable.
- **GIVEN** provider retention may exceed review, ingress is unverified, consent is stale, or the account has exhausted Gateway access.
- **WHEN** the client attempts a scan.
- **THEN** no new photo reaches a provider. The client receives an actionable pt-BR error. Quick notes, existing schedules and unrelated sync remain available.

## Done Criteria
- [ ] Start with failing delivery, vision release and cost-control integration tests. Run all three new suites plus the existing 23 invariants. Test schedule authentication separately from the 47 public operations.
- [ ] Inject sentinel content into app, trigger, Gateway and provider error paths. Inspect sanitized logs and response history. Demonstrate blocked activation under missing evidence and a working rollback on an isolated branch.
- [ ] Require recorded, passing hosted checks before real scans. Validate deployment with synthetic inputs up to 8 MB plus multipart overhead, verify the configured paid-call ceiling under concurrency and confirm that disabling inference leaves other planning routes operational.
- [ ] Exercise pt-BR scan, voice transcript and text fixtures end to end, preserving accents, ISO dates, localized error summaries and machine codes.
- [ ] `tests/integration/test_api_route_inventory.py` passes asserting all 13 feature router modules and all 47 HTTP method/path combinations from `design.md §Interface Contracts` are mounted on `compose_app()` with zero duplicates or missing paths.
- [ ] `tests/integration/test_worker_lifecycle.py` executes `DraftCleanupWorker`, `SyncRecoveryWorker`, and `OutboxRelay` entry points against real PostgreSQL under least-privilege roles (`mixi_planning_role`, `mixi_outbox_relay_role`, `mixi_economy_role`) verifying graceful shutdown, lease recovery, and draft purge safety.
- [ ] `tests/integration/test_e2e_scan_to_mascot_flow.py` passes full end-to-end happy and exception flows (including Task 4/7/8/9/10/11/12/13 cross-module handoffs and equivalent `cloud_vlm` vs. `on_device_vlm` parity).
- [ ] `tests/integration/test_fault_isolation_and_privacy.py` verifies FR-16 (full planning succeeds during simulated `economy` outage; rewards deliver once after recovery), FR-25 (zero planning data or derived metadata in ad/SSV/diagnostic payloads), and §6 log/error redaction.
- [ ] `lint-imports` exits 0 confirming module isolation boundaries.
- [ ] Full `pytest` suite across unit, DB, route, worker, and integration tests exits 0 with all 23 invariants from `design.md §Verification & Full TDD Invariants` covered.
