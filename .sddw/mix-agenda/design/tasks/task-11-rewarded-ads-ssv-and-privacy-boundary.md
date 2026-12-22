# Task 11: Implement AdRewardService, AdVerificationService, SSV webhook & FR-25 AdPrivacyBoundary

## Trace
- **FR-IDs:** FR-20, FR-21, FR-24, FR-25
- **Depends on:** task-10
- **Design:** ../design.md
- **Requirements:** ../../requirements.md

## Files
- `src/mixi/mascot_economy/ad_privacy_boundary.py` — create
- `src/mixi/mascot_economy/ad_service.py` — create
- `src/mixi/mascot_economy/ads_router.py` — create
- `tests/mascot_economy/test_ad_privacy_boundary.py` — create
- `tests/mascot_economy/test_rewarded_ads_and_ssv.py` — create

## Design References
- design.md §Architecture (Backend Scope Note; Module 4: `AdRewardService`, `AdVerificationService`, `AdPrivacyBoundary`; Data Flow §3 Rewarded Ad)
- design.md §Data Models (`economy.ad_reward_sessions`, `economy.credit_ledger`, `economy.credit_wallets`)
- design.md §Interface Contracts (API Endpoints §3 rewarded ads & SSV webhook; Internal Interfaces: `AdVerificationService.verify_ssv_callback`, `AdPrivacyBoundary`)
- design.md §Design Decisions (Decision 10: Accessory Unlock & Ad Verification Integrity)
- design.md §Verification & Full TDD Invariants (Forged client ad completion report; Duplicate verified SSV callback)

## Contracts (task-specific)

### API Endpoints
*(Note: sample ad reward amounts such as 3 or 2 credits are configurable test fixtures; commercial reward amount and daily ad cap remain open product decisions.)*
- `POST /api/v1/economy/ads/offers`: create an `offered` row in `economy.ad_reward_sessions` and return active ad offer terms with an opaque `session_id`.
  - Output: `200 OK` `{ session_id, offer_version, offered_credits, expires_at }`
  - Errors: `401`, `503 AD_OFFER_UNAVAILABLE`
- `POST /api/v1/economy/ads/sessions/{id}/opt-in`: record explicit user opt-in, locking `accepted_credits` and `accepted_offer_version` if terms remain current and unexpired.
  - Input: `{ expected_offer_version, expected_offered_credits }`
  - Output: `200 OK` `{ session_id, status: "opted_in", accepted_credits, accepted_offer_version }`
  - Errors: `401`, `404 NOT_FOUND`, `409 OFFER_CHANGED | OFFER_EXPIRED`
- `POST /api/v1/economy/ads/sessions/{id}/events`: record client playback lifecycle event (`playback_started | load_failed | cancelled | client_completed`). `load_failed` invalidates opt-in authorization; `cancelled` transitions to `cancelled`; `client_completed` transitions to `completed_pending_verify` only and **never grants credits**.
  - Input: `{ event: "playback_started" | "load_failed" | "cancelled" | "client_completed" }`
  - Output: `200 OK` `{ session_id, status, available_balance_unchanged: true }`
  - Errors: `401`, `404 NOT_FOUND`, `409 INVALID_STATE_TRANSITION`
- `GET /api/v1/economy/ads/sessions/{id}`: poll verified reward status for an owned session.
  - Output: `200 OK` `{ session_id, status, accepted_credits, credited: bool, available_balance }`
  - Errors: `401`, `404 NOT_FOUND`
- `GET /api/v1/webhooks/ads/{provider}/ssv`: cryptographically signature-verified server-side reward callback (no Mixi JWT; verifies provider signature, app/ad-unit binding, opaque session ID, and uniqueness).
  - Errors: `400 INVALID_SIGNATURE | INVALID_PAYLOAD`
- `POST /api/v1/webhooks/ads/{provider}/ssv`: same verified SSV contract for POST-based provider callbacks.
  - Errors: `400 INVALID_SIGNATURE | INVALID_PAYLOAD`

### Internal Interfaces
- `AdPrivacyBoundary`:
  - `build_provider_payload(session: AdRewardSessionSnapshot) -> AllowlistedAdPayload`: returns strictly allowlisted opaque keys (`session_id`, `ad_unit_id`, `offer_version`); rejects any planning field or planning-derived metadata (including account timezone).
  - `sanitize_provider_diagnostic(raw_context: Mapping[str, Any]) -> dict[str, str]`: strips any non-allowlisted key before error/diagnostic dispatch.
- `AdSsvSignatureVerifier` (Protocol): `verify(provider: str, raw_query_or_body: bytes | Mapping[str, str], headers: Mapping[str, str]) -> VerifiedSsvEvent`
- `AdRewardService`: `create_offer`, `opt_in`, `record_lifecycle_event`, `get_session_status`.
- `AdVerificationService.verify_ssv_callback(provider, raw_query_or_body, headers) -> AdVerifyOutcome`: posts locked `accepted_credits` once via Task 10 `CreditLedgerService.post_confirmed_credit`, even if live offer rates dropped during playback and independently of the FR-18 planning daily cap.

## Acceptance Criteria

### FR-20: Optional rewarded advertisements
*(Illustrative 3-credit / 2-credit values below are configurable test fixtures.)*

**Happy path — Transparent reward offer**
- **GIVEN** an available advertisement offer worth 3 credits.
- **WHEN** the user views the earning options.
- **THEN** Mixi SHALL show that completing one ad earns 3 credits before playback.
- **AND** the advertisement SHALL begin only after the user chooses “Assistir ao anúncio”.
*(Backend contract scope: playback UI is client-dependent; backend returns offer with `session_id` and requires explicit `opt-in` before `playback_started`.)*

**Edge case — Declining an advertisement**
- **GIVEN** the user is presented with a rewarded advertisement offer.
- **WHEN** they dismiss it and return to the previous screen.
- **THEN** Mixi SHALL NOT start an ad or change their balance.

**Edge case — Changed reward amount**
- **GIVEN** the offer changes from 3 to 2 credits before playback.
- **WHEN** the original terms can no longer be honored.
- **THEN** Mixi SHALL display the revised amount and require a fresh opt-in before playback.

**Failure path — Advertisement unavailable**
- **GIVEN** the user chooses to watch an advertisement.
- **WHEN** it fails to load.
- **THEN** Mixi SHALL communicate its unavailability and allow the user to return to planning.
- **AND** Mixi SHALL NOT start playback later without a new opt-in.

### FR-21: Award advertisement credits exactly once
**Happy path — Successful advertisement completion**
- **GIVEN** the user has already earned both daily planning rewards.
- **WHEN** they complete an advertisement offering 3 credits and completion is confirmed.
- **THEN** Mixi SHALL increase their available balance from 10 to 13 credits independently of the planning cap.

**Edge case — Reward changes during playback**
- **GIVEN** the user starts the advertisement at the accepted 3-credit rate.
- **WHEN** the rate for new offers decreases to 2 credits during playback and completion is confirmed.
- **THEN** Mixi SHALL award the original 3 credits.

**Failure path — Duplicate completion confirmation**
- **GIVEN** the same advertisement completion has already been confirmed.
- **WHEN** Mixi receives a second confirmation for that completion.
- **THEN** the available balance SHALL remain at 13 credits.

**Failure path — Interrupted reward delivery**
- **GIVEN** the user finishes watching an advertisement and closes Mixi before confirmation.
- **WHEN** they reopen Mixi.
- **THEN** the available balance SHALL remain at 10 while confirmation is pending and rise to 13 once confirmed without another viewing.

### FR-24: No credits for invalid purchases or incomplete ads
**Happy path — Rewarded ad skipped or closed early**
- **GIVEN** a rewarded ad is playing.
- **WHEN** the user skips or closes it before completion.
- **THEN** Mixi SHALL NOT grant any credits and the available balance SHALL remain at 20 credits.

**Failure path — Rewarded ad fails or is interrupted**
- **GIVEN** a rewarded ad fails or is interrupted before completion.
- **WHEN** the user returns to Mixi without completing the ad.
- **THEN** Mixi SHALL NOT grant any credits and the available balance SHALL remain at 20 credits.

### FR-25: Ad privacy boundary
**Happy path — Ad offer loading and request isolation**
- **GIVEN** the user has planner photos, notes, appointments and tasks in Mixi.
- **WHEN** Mixi loads a rewarded ad offer or sends an ad request after the user chooses “Assistir ao anúncio”.
- **THEN** any communication with an advertising provider SHALL NOT include planner photos, note contents, appointments, tasks, or any titles, dates, counts, reminders or targeting signals derived from them.

**Happy path — Completion and verification isolation**
- **GIVEN** the user completes a rewarded ad.
- **WHEN** Mixi exchanges completion or reward-verification information with an advertising provider.
- **THEN** that exchange SHALL NOT include planner photos, note contents, appointments, tasks or data derived from them.

**Failure path — Error and diagnostic isolation**
- **GIVEN** a rewarded ad fails to load, play or confirm.
- **WHEN** any error or diagnostic information is sent to an advertising provider.
- **THEN** that information SHALL NOT include planner photos, note contents, appointments, tasks or data derived from them.

**Edge case — Unconfirmed scans and cross-session isolation**
- **GIVEN** the user photographs a planner page (including an unreadable, discarded or unconfirmed scan) or drafts and saves a quick note.
- **WHEN** they view an ad offer or opt into a rewarded ad in the same or a later session.
- **THEN** Mixi SHALL NOT share those photos, note contents, appointments, tasks or data derived from them with advertising providers.

**Edge case — Planning without ad opt-in or after ad dismissal**
- **GIVEN** the user never opts into a rewarded ad or returns to planning after an offer is dismissed or an ad fails.
- **WHEN** they photograph a planner page, edit appointments or tasks, or save a quick note.
- **THEN** Mixi SHALL NOT send planner photos, note contents, appointments, tasks or data derived from them to any advertising provider.

## Done Criteria
- [ ] Failing tests written first (Full TDD) in `tests/mascot_economy/test_ad_privacy_boundary.py` and `tests/mascot_economy/test_rewarded_ads_and_ssv.py`.
- [ ] `POST /api/v1/economy/ads/offers` persists an `offered` row and returns `{ session_id, offer_version, offered_credits, expires_at }`.
- [ ] Opt-in locks `accepted_credits` and `accepted_offer_version`, rejects stale/expired terms with `409 OFFER_CHANGED | OFFER_EXPIRED`, and `load_failed` invalidates authorization requiring a fresh opt-in.
- [ ] `client_completed`, `cancelled`, and forged client completion calls grant zero credits (TDD Invariant #15); balance remains unchanged until verified SSV callback succeeds.
- [ ] `GET` and `POST /api/v1/webhooks/ads/{provider}/ssv` reject bad signatures (`400 INVALID_SIGNATURE`), award locked `accepted_credits` even if live rates fell during playback and beyond the 10-credit daily planning cap, and deduplicate duplicate callbacks via `provider_completion_id` (TDD Invariant #16 ads).
- [ ] `AdPrivacyBoundary` tests assert zero planner photos, note text, appointments, tasks, timezone, or derived metadata in provider payloads, SSV exchanges, or diagnostics, and `lint-imports` confirms zero imports from planning modules.
- [ ] All 6 HTTP endpoints registered via `ads_router` pass auth/webhook/isolation tests.
- [ ] `pytest tests/mascot_economy/test_ad_privacy_boundary.py tests/mascot_economy/test_rewarded_ads_and_ssv.py` exits 0.
