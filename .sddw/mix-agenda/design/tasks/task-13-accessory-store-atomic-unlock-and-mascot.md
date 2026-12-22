# Task 13: Implement AccessoryStoreService, 9-step atomic unlock, owned collection & MascotProfileService

## Trace
- **FR-IDs:** FR-13, FR-14, FR-15, FR-17, FR-26, FR-27, FR-28, FR-29, FR-30
- **Depends on:** task-10
- **Design:** ../design.md
- **Requirements:** ../../requirements.md

## Files
- `src/mixi/mascot_economy/accessory_service.py` — create
- `src/mixi/mascot_economy/mascot_service.py` — create
- `src/mixi/mascot_economy/accessories_router.py` — create
- `src/mixi/mascot_economy/mascot_router.py` — create
- `src/mixi/mascot_economy/ledger_service.py` — modify (add 9-step wallet-locked `unlock_accessory` using `economy.idempotency_records`)
- `tests/mascot_economy/test_wallet_and_planning_rewards.py` — update (interface change)
- `tests/mascot_economy/test_accessory_store_and_unlock.py` — create
- `tests/mascot_economy/test_mascot_outfits.py` — create

## Design References
- design.md §Brazilian Portuguese at the API boundary
- design.md §Architecture (Backend Scope Note; Module 4: `MascotProfileService`, `CreditLedgerService`, `AccessoryStoreService`; Data Flow §3 Accessory Unlock)
- design.md §Data Models (`economy.credit_wallets`, `economy.credit_ledger`, `economy.idempotency_records`, `economy.accessories`, `economy.user_accessories`, `economy.mascot_outfits`)
- design.md §Interface Contracts (Shared Cross-Cutting Contracts: `Idempotency-Key`; API Endpoints §3 mascot & accessories; Internal Interfaces: `CreditLedgerService.unlock_accessory` 9-step protocol)
- design.md §Design Decisions (Decision 10: Accessory Unlock & Ad Verification Integrity)
- design.md §Verification & Full TDD Invariants (Concurrent unlocks exceeding balance; Owned accessory resubmitted after price rise)

## Contracts (task-specific)

### API Endpoints
*(Note: sample credit prices and balances such as 8, 30, 80, or 110 credits are configurable test fixtures; commercial accessory prices remain open product decisions.)*
- `GET /api/v1/economy/mascot`: return default appearance, equipped slots, artwork status metadata, and `outfit_revision`.
  - Output: `200 OK` `{ default_appearance, equipped_slots, artwork_status, outfit_revision }`
  - Errors: `401`
- `PATCH /api/v1/economy/mascot/outfit`: equip, replace same slot, remove single slot, or clear all owned accessories at zero credit cost.
  - Input: `{ expected_outfit_revision, set_slots?: { [slot]: accessory_id | null }, clear_all?: bool }`
  - Output: `200 OK` updated mascot state
  - Errors: `401`, `403 ACCESSORY_NOT_OWNED`, `409 STALE_OUTFIT_REVISION`, `422 INVALID_SLOT`
- `GET /api/v1/economy/accessories`: catalog + preview projection (`artwork`, `ownership_status`, `verified_price?`, `price_version?`, `balance_available`, `shortfall?`, `unlock_eligible`; unavailable price blocks unlock without hiding artwork).
  - Output: `200 OK` `{ items[], available_balance?, balance_available: bool }`
  - Errors: `401`
- `GET /api/v1/economy/accessories/owned`: durable owned collection served independently of catalog sale availability or pricing outages.
  - Output: `200 OK` `{ owned_items[] }` (empty list when nothing unlocked; includes retired accessories)
  - Errors: `401`
- `POST /api/v1/economy/accessories/{id}/unlock`: atomic 9-step wallet-locked ownership-first unlock with durable idempotency in `economy.idempotency_records`.
  - Headers: `Idempotency-Key` (required)
  - Input: `{ expected_price_version, expected_credit_price }`
  - Output: `200 OK` `{ accessory_id, owned: true, available_balance, already_owned: bool }`
  - Errors: `401`, `404 NOT_FOUND`, `409 PRICE_CHANGED | IDEMPOTENCY_KEY_REUSED` (revised price + verified shortfall if calculable), `422 INSUFFICIENT_BALANCE` (exact `shortfall`), `503 BALANCE_UNAVAILABLE` (no invented shortfall)

### Internal Interfaces
- `CreditLedgerService.unlock_accessory(session, user_id, accessory_id, expected_price_version, expected_credit_price, idempotency_key) -> UnlockResult`: executes exact 9-step protocol from `design.md §Interface Contracts` inside `run_wallet_locked_transaction`, recording fingerprint & durable response snapshot in `economy.idempotency_records` (replaying dropped responses; returning `409 IDEMPOTENCY_KEY_REUSED` on hash mismatch; returning `200 OK` `already_owned: true` even on a different key or after price rise or balance drop).
- `AccessoryStoreService`: `list_catalog_preview(session, user_id)`, `list_owned_collection(session, user_id)`.
- `MascotProfileService`: `get_mascot_profile(session, user_id)`, `update_outfit(session, user_id, expected_outfit_revision, set_slots, clear_all)` (composite FK `(user_id, accessory_id, slot)` DB-guarantees ownership and slot matching).

## Acceptance Criteria

### FR-13: Branded mascot visibility
**Happy path — First encounter**
- **GIVEN** a new user has never unlocked any accessories.
- **WHEN** they open the daily view.
- **THEN** Mixi SHALL display its branded mascot in its default appearance.
- **AND** the mascot SHALL be visible without requiring any purchase or interaction.
*(Backend contract scope: daily-view layout is client-dependent; `GET /api/v1/economy/mascot` returns `default_appearance` and empty `equipped_slots`.)*

**Happy path — Returning user**
- **GIVEN** the user has previously equipped accessories.
- **WHEN** they open the daily view.
- **THEN** Mixi SHALL display the mascot wearing their selected accessories.

**Failure path — Mascot artwork unavailable**
- **GIVEN** the mascot’s customized artwork fails to load.
- **WHEN** the user opens the daily view.
- **THEN** Mixi SHALL display a fallback appearance when available.
- **AND** the failure SHALL NOT prevent access to planning functionality.
*(Backend contract scope: API returns `artwork_status` metadata and equipped slot IDs without failing planning endpoints; fallback rendering is client-dependent.)*

**Edge case — Busy daily schedule**
- **GIVEN** the user has numerous appointments and tasks scheduled for today.
- **WHEN** they browse their daily schedule.
- **THEN** the mascot SHALL NOT obscure scheduling information, interactive controls or important notifications.
*(Backend contract scope: mobile layout placement is client-dependent; mascot endpoint remains decoupled from daily schedule endpoint.)*

**Edge case — Empty daily schedule**
- **GIVEN** the user has no appointments or tasks scheduled.
- **WHEN** they open the daily view.
- **THEN** the mascot SHALL remain visible.
*(Backend contract scope: `GET /api/v1/economy/mascot` returns mascot state independent of schedule contents.)*

### FR-14: Equip and remove owned accessories
**Happy path — Equip an accessory**
- **GIVEN** the user owns a hat.
- **WHEN** they equip it.
- **THEN** the mascot SHALL wear it in the daily view without spending additional credits.

**Happy path — Remove an accessory**
- **GIVEN** the mascot wears a hat and scarf.
- **WHEN** the user removes the hat.
- **THEN** the scarf SHALL remain equipped.
- **AND** the hat SHALL remain available for reuse.

**Edge case — Remove all accessories**
- **GIVEN** the mascot wears one accessory.
- **WHEN** the user removes it.
- **THEN** the mascot SHALL return to its default appearance.

**Failure path — Unowned accessory**
- **GIVEN** the user previews a locked accessory.
- **WHEN** they leave without unlocking it.
- **THEN** their equipped outfit and credit balance SHALL remain unchanged.

**Edge case — Replacing accessories of the same type**
- **GIVEN** the mascot already wears a hat.
- **WHEN** the user equips another owned hat.
- **THEN** the new hat SHALL replace the previous one.
- **AND** both hats SHALL remain owned.

### FR-15: Restore the last equipped outfit
**Happy path — Persistent customization**
- **GIVEN** the user equips a hat and scarf.
- **WHEN** they close and reopen Mixi.
- **THEN** the mascot SHALL appear wearing both accessories without further action.

**Happy path — Most recent outfit**
- **GIVEN** the user replaces a red hat with a blue one and removes the scarf.
- **WHEN** they reopen Mixi.
- **THEN** the mascot SHALL wear only the blue hat.

**Edge case — Intentionally empty outfit**
- **GIVEN** the user removes all accessories.
- **WHEN** they reopen Mixi.
- **THEN** the mascot SHALL retain its default appearance.
- **AND** previously owned accessories SHALL remain in the collection.

**Failure path — Temporarily unavailable artwork**
- **GIVEN** an equipped accessory fails to load when Mixi opens.
- **WHEN** the user reopens Mixi after the artwork becomes available.
- **THEN** the accessory SHALL reappear without requiring the user to equip it again.

### FR-26: Accessory preview
**Happy path — Preview a locked accessory**
- **GIVEN** a locked hat costing 80 credits.
- **WHEN** the user previews it in the collection.
- **THEN** Mixi SHALL show the mascot wearing the hat with the 80-credit price visible alongside the preview.

**Happy path — Preview an owned accessory**
- **GIVEN** the user owns a scarf.
- **WHEN** they preview it in the collection.
- **THEN** Mixi SHALL show the mascot wearing the scarf and indicate alongside the preview that it is owned without showing an unlock price.

**Edge case — Switch between accessories during preview**
- **GIVEN** the user is previewing a locked hat costing 80 credits.
- **WHEN** they select an owned scarf to preview instead.
- **THEN** both the mascot preview and the status alongside it SHALL update to show the scarf as owned.

**Edge case — Exit preview without equipping**
- **GIVEN** the mascot wears a red hat.
- **WHEN** the user previews an owned blue hat and leaves without equipping it.
- **THEN** the red hat SHALL remain equipped and the available balance SHALL remain unchanged.

**Failure path — Price unavailable during preview**
- **GIVEN** Mixi cannot verify the current price of a locked accessory.
- **WHEN** the user previews it.
- **THEN** Mixi SHALL show the accessory on the mascot, indicate that its price is unavailable and prevent unlocking until verification succeeds.

**Failure path — Preview artwork fails to load**
- **GIVEN** an accessory’s artwork fails to load.
- **WHEN** the user selects it for preview.
- **THEN** Mixi SHALL indicate that the preview is unavailable, show its credit price or ownership status when available and SHALL NOT show another accessory in its place.
*(Backend contract scope: API flags artwork status without substituting another accessory's asset URL; fallback UI is client-dependent.)*

### FR-27: Atomic accessory unlock
**Happy path — Unlock an affordable accessory**
- **GIVEN** the user has 20 credits and previews a locked hat priced at 8 credits.
- **WHEN** they confirm the unlock.
- **THEN** Mixi SHALL add the hat to their collection as an owned accessory and reduce the available balance to 12 credits in one transaction.

**Edge case — Unlock with exact balance**
- **GIVEN** the user has 8 credits and previews a locked scarf priced at 8 credits.
- **WHEN** they confirm the unlock.
- **THEN** Mixi SHALL grant ownership of the scarf and reduce the available balance to 0 credits in one transaction.

**Failure path — Transaction fails or cannot be verified**
- **GIVEN** the user has 20 credits and confirms the unlock of a locked hat priced at 8 credits.
- **WHEN** the transaction fails or cannot be verified.
- **THEN** Mixi SHALL report that the unlock failed, the hat SHALL remain locked and the available balance SHALL remain at 20 credits.

**Failure path — App closes mid-transaction**
- **GIVEN** the user has 20 credits and confirms the unlock of a locked hat priced at 8 credits.
- **WHEN** Mixi closes during the transaction and the user reopens it.
- **THEN** Mixi SHALL recover with either an owned hat and 12 credits or a locked hat and 20 credits.

**Edge case — Price changes before confirmation**
- **GIVEN** the user has 20 credits and previews a locked hat priced at 8 credits.
- **WHEN** the price changes to 10 credits before confirmation and the user attempts to confirm while the 8-credit price is no longer available.
- **THEN** Mixi SHALL NOT grant ownership or deduct credits, SHALL show the revised 10-credit price and SHALL require explicit confirmation before completing the unlock.

### FR-28: Owned accessory protection
**Happy path — Rapid double-tap on unlock**
- **GIVEN** the user has 100 credits and previews a locked hat costing 30 credits.
- **WHEN** they tap to confirm the unlock twice in quick succession.
- **THEN** Mixi SHALL grant ownership of the hat and deduct 30 credits only once, leaving an available balance of 70 credits.

**Failure path — Retry after dropped confirmation**
- **GIVEN** an unlock of a 30-credit hat succeeded and reduced the available balance from 100 to 70 credits, but the connection dropped before the user saw confirmation.
- **WHEN** they retry the unlock immediately or after reopening Mixi.
- **THEN** Mixi SHALL show the hat as owned and SHALL NOT deduct credits again, leaving the available balance at 70 credits.

**Edge case — Re-submitted unlock from stale screen or after price change**
- **GIVEN** the user already owns a 30-credit hat (whether equipped or unequipped) and has 70 credits.
- **WHEN** an unlock for that hat is submitted again from a stale screen or after its price changes.
- **THEN** Mixi SHALL NOT deduct any credits, SHALL leave the available balance at 70 credits and SHALL keep the hat owned.

**Edge case — Retry owned accessory with balance below its price**
- **GIVEN** the user already owns a 30-credit hat and now has 10 available credits.
- **WHEN** they retry or submit an unlock for that hat again.
- **THEN** Mixi SHALL recognize the hat as owned, SHALL NOT report an insufficient-balance shortfall and SHALL leave the available balance at 10 credits.

### FR-29: Insufficient balance handling
**Happy path — Show shortfall and block unlock**
- **GIVEN** 50 available credits.
- **WHEN** the user previews or attempts to unlock a locked accessory costing 80 credits.
- **THEN** Mixi SHALL show that 30 more credits are needed, prevent the unlock, leave the available balance at 50 credits and keep the accessory locked.

**Edge case — Zero available credits**
- **GIVEN** zero available credits.
- **WHEN** the user previews or attempts to unlock a locked accessory costing 80 credits.
- **THEN** Mixi SHALL show that 80 more credits are needed, prevent the unlock, leave the available balance at 0 credits and keep the accessory locked.

**Edge case — Pending unconfirmed rewards excluded**
- **GIVEN** 50 available credits and a pending 40-credit reward.
- **WHEN** the user previews or attempts to unlock a locked accessory costing 80 credits.
- **THEN** Mixi SHALL show that 30 more credits are needed, prevent the unlock, leave the available balance at 50 credits and keep the accessory locked.

**Edge case — Balance drops below price before confirmation**
- **GIVEN** the user previews a locked accessory costing 80 credits with 100 available credits.
- **WHEN** the available balance falls to 79 credits before confirmation and the user confirms.
- **THEN** Mixi SHALL show that 1 more credit is needed, leave the available balance at 79 credits and keep the accessory locked.

**Edge case — Price increases above balance before confirmation**
- **GIVEN** the user previews a locked accessory costing 80 credits with 100 available credits.
- **WHEN** the accessory price increases to 110 credits before confirmation and the user attempts to confirm.
- **THEN** Mixi SHALL NOT complete the unlock, SHALL show the revised 110-credit price and that 10 more credits are needed, leave the available balance at 100 credits and keep the accessory locked.

**Failure path — Balance unavailable at confirmation**
- **GIVEN** the available balance covered the accessory price at preview.
- **WHEN** Mixi cannot verify the current balance at confirmation.
- **THEN** Mixi SHALL indicate that the balance is unavailable and SHALL NOT show an unverified shortfall, deduct credits or grant ownership.

### FR-30: Persistent accessory collection
**Happy path — Browse equipped and unequipped owned accessories after reopening**
- **GIVEN** the user unlocks a hat and scarf and equips only the hat.
- **WHEN** they close and reopen Mixi and browse their collection.
- **THEN** both the hat and scarf SHALL appear as owned without requiring another unlock.

**Edge case — Previewed locked item excluded from owned collection**
- **GIVEN** the user owns a hat and previews a locked scarf without unlocking it.
- **WHEN** they close and reopen Mixi and browse their collection.
- **THEN** Mixi SHALL show the hat as owned and SHALL NOT list the scarf as owned.

**Edge case — Empty collection state**
- **GIVEN** the user has not unlocked any accessories.
- **WHEN** they reopen Mixi and browse their collection.
- **THEN** Mixi SHALL show an empty collection state and SHALL NOT list locked accessories as owned.

**Failure path — Artwork fails to load for one owned item**
- **GIVEN** the user owns a hat and scarf and the hat’s artwork temporarily fails to load.
- **WHEN** they reopen Mixi and browse their collection.
- **THEN** the hat SHALL remain identifiable as owned and the scarf SHALL remain available to browse.

**Failure path — Accessory store temporarily unavailable**
- **GIVEN** the user owns a hat and scarf and the accessory store is temporarily unavailable when they reopen Mixi.
- **WHEN** they browse their collection.
- **THEN** Mixi SHALL NOT show the hat or scarf as unowned while the store is unavailable, and both accessories SHALL appear as owned once the store becomes available without requiring another unlock.

## Done Criteria
- [ ] Return the same pt-BR `display_name` (e.g. “Chapéu azul”) for catalog and owned projections while preserving identity and ownership.
- [ ] Failing tests written first (Full TDD) in `tests/mascot_economy/test_accessory_store_and_unlock.py` and `tests/mascot_economy/test_mascot_outfits.py`, and `tests/mascot_economy/test_wallet_and_planning_rewards.py` updated to verify unchanged wallet-locking/posting behavior alongside the new `unlock_accessory` method.
- [ ] Exact 9-step wallet-locked (`FOR UPDATE`) ownership-first unlock protocol passes against real PostgreSQL: concurrent unlocks exceeding balance never produce negative balance or partial ownership (TDD Invariant #18).
- [ ] Resubmitting an owned accessory (same or different `Idempotency-Key`, after price rise, or with balance below price) returns `200 OK` `{ owned: true, already_owned: true }` with zero debit and zero shortfall (TDD Invariant #19).
- [ ] Same `Idempotency-Key` with a different request hash returns `409 IDEMPOTENCY_KEY_REUSED`; dropped response replays durably from `economy.idempotency_records`; stale price returns `409 PRICE_CHANGED` with revised price + verified shortfall if calculable; insufficient balance returns `422 INSUFFICIENT_BALANCE` with exact `shortfall` excluding pending rewards; unverified balance returns `503 BALANCE_UNAVAILABLE` with no invented shortfall.
- [ ] `GET /api/v1/economy/accessories` handles preview status, unavailable price (`unlock_eligible: false`), and artwork failures without substituting another accessory; `GET /api/v1/economy/accessories/owned` remains available when catalog pricing or sale availability is unavailable (including retired accessories).
- [ ] `PATCH /api/v1/economy/mascot/outfit` enforces owned-only slots (`403 ACCESSORY_NOT_OWNED`), `409 STALE_OUTFIT_REVISION`, `422 INVALID_SLOT`, zero credit cost, same-slot replacement, clear-all persistence, and reloads identically on `GET /api/v1/economy/mascot`.
- [ ] All 5 HTTP endpoints registered via `accessories_router` and `mascot_router` pass JWT auth and cross-user isolation tests.
- [ ] `pytest tests/mascot_economy/test_wallet_and_planning_rewards.py tests/mascot_economy/test_accessory_store_and_unlock.py tests/mascot_economy/test_mascot_outfits.py` exits 0.
