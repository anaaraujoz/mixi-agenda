# Task 10: Build isolated CreditLedgerService (wallet, confirmed-posting API & planning rewards) & executable OutboxRelay worker

## Trace
- **FR-IDs:** FR-16, FR-17, FR-18, FR-19, FR-25
- **Depends on:** task-1
- **Design:** ../design.md
- **Requirements:** ../../requirements.md

## Files
- `src/mixi/mascot_economy/schemas.py` — create
- `src/mixi/mascot_economy/ledger_service.py` — create
- `src/mixi/mascot_economy/wallet_router.py` — create
- `src/mixi/outbox_relay/worker.py` — create
- `tests/mascot_economy/test_wallet_and_planning_rewards.py` — create
- `tests/mascot_economy/test_wallet_routes.py` — create
- `tests/outbox_relay/test_outbox_relay.py` — create

## Design References
- design.md §Neon Ohio deployment, §Scheduled work on Neon Functions
- design.md §Architecture (Module 4: `CreditLedgerService`; Cross-Module Relay Worker: `OutboxRelay`; Security, Privacy & Isolation Boundaries; Data Flow §3)
- design.md §Data Models (`core.users.timezone`, `economy.credit_wallets`, `economy.credit_ledger`, `economy.processed_reward_events`, `economy.idempotency_records`, `planning.reward_outbox_events`)
- design.md §Interface Contracts (API Endpoints §3 wallet & rewards; Internal Interfaces: `OutboxRelay`, `CreditLedgerService.consume_reward_event`)
- design.md §Design Decisions (Decision 3: Modular Monolith with Schema/Role Isolation & Async Outbox; Decision 9: Planning Reward Qualification Timing & Timezone Guard)
- design.md §Verification & Full TDD Invariants (Qualifying scan earns both rewards & retried after midnight; Backward timezone change after earning today's cap)

## Contracts (task-specific)

### API Endpoints
- `GET /api/v1/economy/wallet`: return confirmed available credit balance only (excludes pending ad/purchase rewards).
  - Output: `200 OK` `{ available_balance: int }` (explicit `0` when zero)
  - Errors: `401`, `503 BALANCE_UNAVAILABLE`
- `GET /api/v1/economy/rewards/planning`: return published FR-18 planning reward rules, daily progress computed in `core.users.timezone` (works on first use before any reward history and immediately after a timezone change), and next local midnight reset timestamp.
  - Output: `200 OK` `{ scan_reward: { amount: 5, earned_today: bool }, written_down_reward: { amount: 5, earned_today: bool }, daily_total_earned: int, daily_cap: 10, timezone: str, next_reset_at: datetime }`
  - Errors: `401`, `503 PROGRESS_UNAVAILABLE`

### Internal Interfaces
- `CreditLedgerService`:
  - `get_wallet(session: AsyncSession, user_id: UUID) -> WalletProjection`
  - `get_planning_reward_status(session: AsyncSession, user_id: UUID, now: datetime | None = None) -> PlanningRewardStatus`
  - `consume_reward_event(session: AsyncSession, event: SanitizedRewardEvent) -> RewardProcessingOutcome`: locks `credit_wallets` row (`FOR UPDATE`), checks `processed_reward_events`, enforces partial unique cap + monotonic `event.local_calendar_date > MAX(local_calendar_date)` per daily reward type (allowing distinct same-day activity if unclaimed), posts confirmed 5-credit ledger entry + wallet increment + `processed_reward_events` row atomically.
  - `post_confirmed_credit(session: AsyncSession, *, user_id: UUID, idempotency_key: str, entry_type: Literal["reward_ad", "purchase"], amount: int, reference_id: str) -> LedgerPostingResult`: stable reusable helper consumed by Tasks 11 and 12 (never double-posts on duplicate key).
  - `run_wallet_locked_transaction(session: AsyncSession, user_id: UUID, fn: Callable[[WalletLockContext], Awaitable[T]]) -> T`: stable row-locking (`FOR UPDATE`) transaction helper reused by Task 13.
- `OutboxRelay`:
  - `RelayClaim(event: SanitizedRewardEvent, generation: int)` stays inside the relay. Increment `attempt_count` on claim and use it as the generation. Only the event crosses into economy. Ignore acknowledgements and releases unless the lease is active and the generation matches.
  - `claim_batch(relay_session: AsyncSession, limit: int = 50, lease_sec: int = 60) -> list[RelayClaim]`
  - `acknowledge(relay_session: AsyncSession, event_id: UUID, generation: int) -> None`
  - `release_failed(relay_session: AsyncSession, event_id: UUID, generation: int, backoff_sec: int) -> None`
  - `reclaim_expired_leases(relay_session: AsyncSession) -> int`
  - `run_once(batch_size: int = 50) -> int`: uses **separate** DB sessions (`mixi_outbox_relay_role` for claiming/acknowledging `planning.reward_outbox_events`; `mixi_economy_role` for `consume_reward_event`); acknowledges only after economy transaction commits, including zero-credit outcomes (`cap_reached`, `timezone_guard_skipped`, `duplicate_ignored`).
  - Executable entry point (`python -m mixi.outbox_relay.worker`) honoring graceful shutdown.

### Scheduled and immediate relay (FR-16, FR-18–FR-19, FR-25)

Expose `run_once` for bounded invocation by the composition root after commit and by the scheduled recovery pass. Reuse the same claim logic for the local CLI. Claim with short row locks and `SKIP LOCKED`, commit before delivery, and fence acknowledgement or release by current generation. Use the original confirmation day regardless of trigger time. A failed wakeup leaves the event durable and never fails the user's operation. No AI credentials, billing signals or planner text in reward payloads.

## Acceptance Criteria

### FR-17: Available credit balance
**Happy path — Balance visibility**
- **GIVEN** the user has 120 available credits.
- **WHEN** they preview an accessory costing 80 credits.
- **THEN** Mixi SHALL display their 120-credit balance alongside the 80-credit price before confirmation.
*(Backend wallet scope: `GET /api/v1/economy/wallet` returns confirmed balance `120`; accessory preview projection is handled in Task 13.)*

**Edge case — Zero balance**
- **GIVEN** the user has zero available credits.
- **WHEN** they preview a locked accessory.
- **THEN** Mixi SHALL explicitly display “0 créditos” as the balance.

**Edge case — Pending rewards**
- **GIVEN** the user has 120 available credits and a pending 20-credit reward.
- **WHEN** they preview an accessory.
- **THEN** Mixi SHALL display 120 available credits until the reward is confirmed.
- **AND** subsequent previews SHALL display 140 credits after confirmation, assuming no other transactions.

**Failure path — Balance unavailable**
- **GIVEN** Mixi cannot verify the current credit balance.
- **WHEN** the user previews a locked accessory.
- **THEN** Mixi SHALL indicate that the balance is unavailable and prevent spending until verification succeeds.

### FR-18: Activity rewards and earning limits
**Happy path — Reward transparency**
- **GIVEN** the user has earned no credits today.
- **WHEN** they open the earning rules before participating.
- **THEN** Mixi SHALL display eligible activities, reward amounts, daily limits and reset times.

**Happy path — Partial progress**
- **GIVEN** the user has earned today’s scan reward.
- **WHEN** they check their progress.
- **THEN** Mixi SHALL show the scan reward as earned and the paper reminder reward as still available if unclaimed.

**Edge case — Daily limit reached**
- **GIVEN** the user has earned both daily rewards.
- **WHEN** they check their progress.
- **THEN** Mixi SHALL display 10 of 10 planning credits earned and the next reset time.
- **AND** normal planning functionality SHALL remain available.

**Failure path — Reward status unavailable**
- **GIVEN** Mixi cannot verify reward progress.
- **WHEN** the user checks the earning rules.
- **THEN** Mixi SHALL indicate that progress is unavailable without promising unverified rewards.

### FR-19: Award credits exactly once per eligible activity
**Happy path — Both rewards in one scan**
- **GIVEN** neither daily reward has been earned today.
- **WHEN** the user confirms a scan that updates a task and marks a pending quick note as written down.
- **THEN** Mixi SHALL add exactly 10 credits.

**Happy path — Multiple entries**
- **GIVEN** neither daily reward has been earned today.
- **WHEN** the user manually marks two pending notes as written down and later confirms a scan adding three appointments.
- **THEN** Mixi SHALL award 5 credits for the first note and 5 for the scan, totaling 10.

**Edge case — Unchanged rescan**
- **GIVEN** neither daily reward has been earned today.
- **WHEN** the user rescans an unchanged page with no new paper matches.
- **THEN** Mixi SHALL award zero credits and leave both rewards available.

**Failure path — Synchronization retry**
- **GIVEN** a rewarded scan is retried after a synchronization interruption.
- **WHEN** the retry succeeds.
- **THEN** Mixi SHALL NOT award duplicate credits, even if the retry occurs after local midnight.

**Edge case — Daily reset**
- **GIVEN** both rewards were earned yesterday.
- **WHEN** the user confirms a new qualifying scan after local midnight with no paper matches.
- **THEN** Mixi SHALL award 5 credits and leave the new day’s paper reward available.

### FR-25: Ad privacy boundary
**Happy path — Completion and verification isolation**
- **GIVEN** the user completes a rewarded ad.
- **WHEN** Mixi exchanges completion or reward-verification information with an advertising provider.
- **THEN** that exchange SHALL NOT include planner photos, note contents, appointments, tasks or data derived from them.
*(Relay boundary scope: `OutboxRelay` operates under `mixi_outbox_relay_role` and passes only `SanitizedRewardEvent` opaque metadata into `mascot_economy`.)*

**FR-16, FR-19 — Acknowledgement interrupted**
- **GIVEN** the economy transaction commits but the Function is evicted before acknowledgement.
- **WHEN** scheduled recovery overlaps a post-commit relay pass.
- **THEN** replay acknowledges the existing result once without another grant. A late lease owner cannot release the new claim or change its retry time.

## Done Criteria
- [ ] Test lost wakeup, retry after local midnight, duplicate delivery, post-commit crash and independent relay/economy sessions. Confirm no synchronous economy dependency or always-on polling.
- [ ] Failing tests written first (Full TDD) in `tests/mascot_economy/test_wallet_and_planning_rewards.py`, `tests/mascot_economy/test_wallet_routes.py`, and `tests/outbox_relay/test_outbox_relay.py`.
- [ ] `GET /api/v1/economy/wallet` returns explicit `0` when zero, excludes unconfirmed rewards, and returns `503 BALANCE_UNAVAILABLE` on DB/verification failure.
- [ ] `GET /api/v1/economy/rewards/planning` reads account timezone from `core.users.timezone` (verified both on first-use with zero ledger history and immediately after timezone change via `core.users`), calculates exact `next_reset_at`, and returns `503 PROGRESS_UNAVAILABLE` on failure.
- [ ] `consume_reward_event` awards exactly 5 credits per qualifying activity (max 10/day), attributes post-midnight retries to original `local_calendar_date` (TDD Invariant #13), blocks backward timezone-hopping resets via monotonic `MAX(local_calendar_date)` guard (TDD Invariant #14), and records zero-credit outcomes in `processed_reward_events`.
- [ ] `post_confirmed_credit` and `run_wallet_locked_transaction` provide stable, tested interfaces for Tasks 11–13.
- [ ] `OutboxRelay` (`python -m mixi.outbox_relay.worker`) runs claim/ack with `mixi_outbox_relay_role` and consumption with `mixi_economy_role`, acknowledges only after economy commit (including zero-credit duplicates), applies exponential backoff on failure, and reclaims expired leases after worker crash.
- [ ] Both HTTP endpoints registered via `wallet_router` pass JWT auth tests, and `lint-imports` confirms zero `mascot_economy` imports from planning modules.
- [ ] `pytest tests/mascot_economy/test_wallet_and_planning_rewards.py tests/mascot_economy/test_wallet_routes.py tests/outbox_relay/test_outbox_relay.py` exits 0.
