# Task 12: Implement PurchaseVerificationService, terms/balance revalidation, store verification & billing webhooks

## Trace
- **FR-IDs:** FR-22, FR-23, FR-24 *(+ §6 unverifiable balance/price prohibition)*
- **Depends on:** task-10
- **Design:** ../design.md
- **Requirements:** ../../requirements.md

## Files
- `src/mixi/mascot_economy/store_verifiers.py` — create
- `src/mixi/mascot_economy/purchase_service.py` — create
- `src/mixi/mascot_economy/purchases_router.py` — create
- `tests/mascot_economy/test_credit_purchases_and_webhooks.py` — create

## Design References
- design.md §Brazilian Portuguese at the API boundary
- design.md §Architecture (Backend Scope Note; Module 4: `PurchaseVerificationService`; Data Flow §3 Credit Purchase)
- design.md §Data Models (`economy.credit_purchases`, `economy.credit_ledger`, `economy.credit_wallets`)
- design.md §Interface Contracts (API Endpoints §3 credit purchases & billing webhook; Internal Interfaces: `PurchaseVerificationService.verify_and_grant`)
- design.md §Verification & Full TDD Invariants (Duplicate verified store webhook; Purchase interrupted after authorization)

## Contracts (task-specific)

### API Endpoints
*(Note: illustrative package quantities and prices such as 100 credits / R$ 4,99 or 250 credits / R$ 9,99 are configurable test fixtures; commercial package sizes and prices remain open product decisions.)*
- `GET /api/v1/economy/purchases/packages`: list active credit packages with verified price, currency, and `terms_version`.
  - Output: `200 OK` `{ packages[{ package_id, credit_quantity, price_amount_minor, currency, terms_version }] }`
  - Errors: `401`, `503 PRICING_UNAVAILABLE`
- `POST /api/v1/economy/purchases/intents`: create a durable `previewed` purchase intent capturing reviewed terms and expiry without authorizing payment.
  - Input: `{ package_id, store_platform, expected_terms_version, expected_credit_quantity, expected_price_amount_minor, expected_currency }`
  - Output: `201 Created` `{ intent_id, status: "previewed", package_id, credit_quantity, price_amount_minor, currency, terms_version, intent_expires_at }`
  - Errors: `401`, `409 TERMS_CHANGED`, `503 PRICING_UNAVAILABLE`
- `POST /api/v1/economy/purchases/intents/{id}/authorize`: revalidate current package terms AND verify wallet availability before store checkout (per §6).
  - Input: `{ expected_terms_version, expected_price_amount_minor, expected_currency }`
  - Output: `200 OK` `{ intent_id, status: "authorized_pending_verify", authorized_at }`
  - Errors: `401`, `404 NOT_FOUND`, `409 TERMS_CHANGED`, `503 PRICING_UNAVAILABLE | BALANCE_UNAVAILABLE`
- `POST /api/v1/economy/purchases/verify`: verify client-submitted store receipt/token server-side against Apple App Store / Google Play and grant once per distinct verified `PURCHASED` transaction.
  - Input: `{ intent_id?, store_platform, receipt_or_token }`
  - Output: `200 OK` `{ status, purchase_id?, credited: bool, available_balance }`
  - Errors: `401`, `422 INVALID_RECEIPT`, `503 STORE_UNAVAILABLE`
- `POST /api/v1/economy/purchases/restore`: restore interrupted or pending verified `PURCHASED` transactions without charging again.
  - Input: `{ store_platform, receipts_or_tokens[] }`
  - Output: `200 OK` `{ restored_count, available_balance, purchases[] }`
  - Errors: `401`, `503 STORE_UNAVAILABLE`
- `GET /api/v1/economy/purchases/intents/{id}`: fetch purchase verification state for an owned intent.
  - Output: `200 OK` `{ intent_id, status, credit_quantity, price_amount_minor, currency, credited: bool }`
  - Errors: `401`, `404 NOT_FOUND`
- `POST /api/v1/webhooks/billing/{store}`: signed App Store / Google Play billing notification handler (no Mixi JWT).
  - Errors: `400 INVALID_SIGNATURE | INVALID_PAYLOAD`

### Internal Interfaces
- `StoreBillingVerifier` (Protocol) + `AppleAppStoreVerifier` & `GooglePlayVerifier`: verify signatures/receipts server-side, returning `{ store_platform, store_environment, store_product_id, store_transaction_id, account_binding_id, purchase_state: "PURCHASED" | "PENDING" | "CANCELLED" | "DECLINED" }`.
- `PurchaseVerificationService`:
  - `list_packages()`, `create_intent(...)`, `authorize_intent(...)` (checks both pricing source and `CreditLedgerService.get_wallet` availability per §6), `verify_and_grant(user_id, store_platform, receipt_or_token)`, `restore_purchases(user_id, store_platform, receipts_or_tokens)`, `handle_billing_webhook(store, raw_body, headers)`.
  - Posts credits strictly via Task 10 `CreditLedgerService.post_confirmed_credit`, enforcing `UNIQUE (store_platform, store_environment, store_transaction_id)` and excluding raw payment receipts from logs and `ErrorEnvelope`.

## Acceptance Criteria

### FR-22: Review credit purchases before authorization
*(Illustrative package sizes and prices below are configurable test fixtures.)*

**Happy path — Transparent pricing**
- **GIVEN** a package of 100 credits for R$ 4,99.
- **WHEN** the user selects it.
- **THEN** Mixi SHALL show 100 credits and the total price of R$ 4,99 together before authorization.
- **AND** selecting the package alone SHALL NOT authorize payment.
*(Backend contract scope: store checkout sheet UI is client-dependent; backend returns terms together and keeps intent in `previewed` until explicit `authorize`.)*

**Happy path — Changing packages**
- **GIVEN** the user initially selects 100 credits.
- **WHEN** they switch to 250 credits for R$ 9,99.
- **THEN** both the displayed quantity and total price SHALL reflect the new selection.

**Edge case — Price changes before payment**
- **GIVEN** the original price is no longer available.
- **WHEN** the user attempts to proceed.
- **THEN** Mixi SHALL show the revised terms and require explicit approval before proceeding.

**Failure path — Pricing unavailable**
- **GIVEN** Mixi cannot verify the current price or currency.
- **WHEN** the user selects the credit package.
- **THEN** Mixi SHALL explain that pricing is unavailable and prevent authorization until the terms can be displayed.

### FR-23: Grant purchased credits exactly once
**Happy path — Successful purchase**
- **GIVEN** the user purchases 100 credits.
- **WHEN** payment is confirmed.
- **THEN** Mixi SHALL increase the available balance to 120 credits.

**Failure path — Duplicate payment confirmation**
- **GIVEN** the purchase has already been credited.
- **WHEN** Mixi receives another confirmation for the same transaction.
- **THEN** the available balance SHALL remain at 120 credits.

**Failure path — Interrupted purchase**
- **GIVEN** Mixi closes after payment authorization but before credit delivery.
- **WHEN** the user reopens Mixi and the purchase is confirmed.
- **THEN** Mixi SHALL restore the transaction and bring the available balance to 120 credits without requiring another purchase.

**Edge case — Multiple legitimate purchases**
- **GIVEN** the user intentionally purchases the same package twice.
- **WHEN** both distinct purchases are confirmed.
- **THEN** Mixi SHALL grant 100 credits for each transaction, bringing the available balance to 220 credits.

### FR-24: No credits for invalid purchases or incomplete ads
**Happy path — Purchase canceled before authorization**
- **GIVEN** the user starts a credit purchase.
- **WHEN** they cancel or leave before authorizing payment.
- **THEN** Mixi SHALL NOT grant credits and the available balance SHALL remain at 20 credits.

**Failure path — Payment declined or confirmation failed**
- **GIVEN** the user authorizes a credit purchase.
- **WHEN** payment is declined or confirmation fails.
- **THEN** Mixi SHALL NOT grant credits for that purchase and the available balance SHALL remain at 20 credits.

**Edge case — Interrupted purchase still pending confirmation**
- **GIVEN** a purchase is interrupted after payment authorization.
- **WHEN** the user reopens Mixi while confirmation is still pending.
- **THEN** Mixi SHALL NOT grant credits and the available balance SHALL remain at 20 credits.

### §6 Balance Verification During Purchase Authorization
- **GIVEN** a user has a `previewed` purchase intent with current verified pricing.
- **WHEN** `POST /api/v1/economy/purchases/intents/{id}/authorize` runs while the wallet balance cannot be verified.
- **THEN** Mixi SHALL fail with `503 BALANCE_UNAVAILABLE` and keep the intent unauthorized.

## Done Criteria
- [ ] Return verified BRL 499 centavos as `currency: "BRL", price_amount_minor: 499`. Preserve verified currency through authorization. No localized strings in monetary fields.
- [ ] Failing tests written first (Full TDD) in `tests/mascot_economy/test_credit_purchases_and_webhooks.py`.
- [ ] `GET /packages` returns `503 PRICING_UNAVAILABLE` when pricing/currency cannot be verified; creating an intent leaves status `previewed` without authorizing payment.
- [ ] `POST /intents/{id}/authorize` revalidates terms (`409 TERMS_CHANGED`, `503 PRICING_UNAVAILABLE`) AND verifies wallet availability (`503 BALANCE_UNAVAILABLE` per §6).
- [ ] `verify`, `restore`, and signed `POST /webhooks/billing/{store}` validate signatures, `PURCHASED` status, environment, and account/product binding; reject invalid signatures (`400 INVALID_SIGNATURE`); grant zero credits for `PENDING`/`CANCELLED`/`DECLINED`.
- [ ] Duplicate webhook or verification for the same `(store_platform, store_environment, store_transaction_id)` grants exactly once (TDD Invariant #16 billing); interrupted authorized purchase yields 0 until confirmed then restores once (TDD Invariant #17); two distinct legitimate purchases of the same package grant twice.
- [ ] Raw payment receipts never appear in logs or `ErrorEnvelope` payloads.
- [ ] All 7 HTTP endpoints registered via `purchases_router` pass JWT/webhook/cross-user `404` tests.
- [ ] `pytest tests/mascot_economy/test_credit_purchases_and_webhooks.py` exits 0.
