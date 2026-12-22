# Design: mix-agenda-mobile

## Trace

- **FR-IDs covered:** FR-01, FR-02, FR-03, FR-04, FR-05, FR-06, FR-07, FR-08, FR-09, FR-10, FR-11, FR-12, FR-13, FR-14, FR-15, FR-16, FR-17, FR-18, FR-19, FR-20, FR-21, FR-22, FR-23, FR-24, FR-25, FR-26, FR-27, FR-28, FR-29, FR-30 *(+ lightweight deferred visual-separation seam for FR-31–FR-40; zero editor UI in v1)*
- **Requirements:** ../requirements.md *(canonical: ../../mix-agenda/requirements.md · backend contract: ../../mix-agenda/design/design.md)*

### Traceability Matrix

| FR-IDs | Owning Domain / Module | Primary Local Tables / State | Backend Endpoints Consumed | Client Interfaces / Adapters |
| --- | --- | --- | --- | --- |
| FR-01 | `domains/planning/scan` | `local_page_photos`, ephemeral draft cache, in-memory review state | `POST /api/v1/scans/photo`, `POST /api/v1/scans/extracted` *(Option 4 seam)*, `GET /api/v1/scans/{session_id}` | `ScanPhotoPipeline`, `ScanExtractorAdapter`, `ScanReviewRepository` |
| FR-02 | `domains/planning/scan` | In-memory proposal edit draft | `PATCH /api/v1/scans/{session_id}/proposals/{proposal_id}`, `POST .../discard` | `ScanReviewRepository`, `EntryEditorForm`, `ApiFailure` mapper |
| FR-03 | `domains/planning/scan`, `domains/planning/sync` | `planning_idempotency_records`, `local_planner_entries`, `local_pending_paper_notes`, `local_page_photos` | `POST /api/v1/scans/{session_id}/confirm`, `GET /api/v1/sync-operations`, `GET /api/v1/sync-operations/{operation_id}`, `POST .../retry` | `ScanReviewRepository`, `IdempotencyCoordinator`, `SyncOperationTracker`, `AuthenticatedHttpClient` |
| FR-04 | `domains/planning/scan` | `planning_idempotency_records` | `POST /api/v1/scans/{session_id}/exceptions/{proposal_id}/resolve` (`missing_appointment`) | `ScanReviewRepository`, `SyncOperationTracker` |
| FR-05 | `domains/planning/scan` | `planning_idempotency_records`, `local_pending_paper_notes` | `POST /api/v1/scans/{session_id}/exceptions/{proposal_id}/resolve` (`uncertain_entry_match`, `uncertain_note_match`) | `ScanReviewRepository`, `PaperReminderReconciler` |
| FR-06 | `domains/planning/scan` | `planning_idempotency_records` | `POST /api/v1/scans/{session_id}/exceptions/{proposal_id}/resolve` (`conflict_present`, `conflict_deleted`, `remote_unavailable`) | `ScanReviewRepository` (`If-Match` / `INTERVENING_CONFLICT` refresh) |
| FR-07 | `domains/planning/scan`, `domains/planning/sync` | `local_user_settings`, in-memory proposal edit draft | `GET /api/v1/settings`, `PATCH /api/v1/settings`, `PATCH .../proposals/{proposal_id}` | `PlanningApiClient`, `ReminderPicker`, `ScanReviewRepository` |
| FR-08 | `domains/planning/capture` | `planning_idempotency_records`, `local_planner_entries`, `local_pending_paper_notes`, in-memory draft | `POST /api/v1/quick-capture/parse`, `POST /api/v1/quick-capture/confirm` | `QuickCaptureRepository`, `SpeechTranscriberAdapter`, `PaperReminderReconciler` |
| FR-09 | `domains/planning/capture` | `local_pending_paper_notes`, `local_notification_registry`, `local_user_settings`, `planning_idempotency_records` | `GET /api/v1/paper-notes/pending`, `PUT/DELETE /api/v1/paper-notes/{note_id}/reminder`, `POST .../written-down` | `PaperReminderReconciler`, `LocalNotificationDriver`, deep-link validator |
| FR-10 | `domains/planning/views`, `domains/planning/sync` | `local_planner_entries`, `pending_task_completions`, `planning_idempotency_records` | `GET /api/v1/planning/daily`, `GET /api/v1/planning/weekly`, `GET /api/v1/planning/todos`, `PUT /api/v1/tasks/{entry_id}/completion`, `POST /api/v1/google/sync`, `POST /api/v1/google/oauth/*`, `DELETE /api/v1/google/connection` | `PlanningSyncCoordinator`, `SyncOperationTracker`, `GoogleOAuthAdapter` |
| FR-11 | `domains/planning/scan`, `domains/planning/sync` | `planning_idempotency_records`, `local_page_photos`, `pending_task_completions` | `POST /scans/{id}/confirm`, `POST .../resolve`, `POST .../abandon`, `GET/POST /sync-operations*`, `POST /google/sync` | `ScanReviewRepository`, `ScanPhotoPipeline`, `SyncOperationTracker`, `GoogleOAuthAdapter` |
| FR-12 | `domains/planning/views`, `domains/planning/sync` | `local_planner_entries` (`due_date`, `local_scheduled_time`) | `GET /api/v1/planning/*`, `POST /api/v1/google/sync`, `POST /api/v1/scans/{id}/confirm` | `PlanningSyncCoordinator`, branded `IsoDateOnly` / `LocalWallTime` mappers |
| FR-13 | `app/(tabs)/index.tsx`, `domains/economy/mascot` | `economy_display_cache` (`mascot_outfit`) | `GET /api/v1/economy/mascot` | `MascotRenderer`, route-level `<ErrorBoundary fallback={null}>` |
| FR-14 | `domains/economy/mascot` | `economy_display_cache` (`mascot_outfit`, `owned_accessories`) | `PATCH /api/v1/economy/mascot/outfit` | `EconomyRepository`, `MascotRenderer` |
| FR-15 | `domains/economy/mascot` | `economy_display_cache` (`mascot_outfit`) | `GET /api/v1/economy/mascot` | `EconomyRepository`, `MascotRenderer` |
| FR-16 | `app/`, ESLint CI boundary, `domains/planning` vs `domains/economy` | Physically split `mixi_planning.db` & `mixi_economy.db`; partitioned TanStack Query keys | Core `/api/v1/*` decoupled from `/api/v1/economy/*` | ESLint boundary rules, route-level `<ErrorBoundary>`, `AccountScopedLifecycle` |
| FR-17 | `domains/economy/wallet` | TanStack Query `['economy', 'wallet']` *(never persisted for spending)* | `GET /api/v1/economy/wallet` | `EconomyRepository` |
| FR-18 | `domains/economy/wallet` | TanStack Query `['economy', 'rewards']` | `GET /api/v1/economy/rewards/planning` | `EconomyRepository` |
| FR-19 | `domains/economy/wallet` | TanStack Query `['economy', 'rewards']` *(read-only display; zero client-side grant)* | `GET /api/v1/economy/rewards/planning` | `EconomyRepository` |
| FR-20 | `domains/economy/ads` *(quarantined)* | In-memory `AdSessionUiState` (opaque IDs only) | `POST /api/v1/economy/ads/offers`, `POST .../opt-in`, `POST .../events` | `AdRewardCoordinator`, `AdProviderAdapter` |
| FR-21 | `domains/economy/ads` *(quarantined)* | In-memory `AdSessionUiState` *(verification polling; zero local grant)* | `GET /api/v1/economy/ads/sessions/{id}` | `AdRewardCoordinator`, `AdProviderAdapter` |
| FR-22 | `domains/economy/purchases` | `pending_purchase_intents` | `GET /api/v1/economy/purchases/packages`, `POST .../intents`, `POST .../intents/{id}/authorize` | `PurchaseCoordinator`, `StoreBillingAdapter` |
| FR-23 | `domains/economy/purchases` | `pending_purchase_intents` | `POST /api/v1/economy/purchases/verify`, `POST .../restore`, `GET .../intents/{id}` | `PurchaseCoordinator`, `StoreBillingAdapter` |
| FR-24 | `domains/economy/ads`, `domains/economy/purchases` | `pending_purchase_intents`, in-memory `AdSessionUiState` | `POST .../ads/sessions/{id}/events`, `GET .../ads/sessions/{id}`, `POST .../purchases/verify`, `GET .../purchases/intents/{id}` | `AdRewardCoordinator`, `PurchaseCoordinator`, `StoreBillingAdapter` |
| FR-25 | `domains/economy/ads` *(DB + ESLint + AndroidManifest boundary)* | Zero access to `mixi_planning.db`, `local_page_photos`, or planning query keys | `/api/v1/economy/ads/*` (opaque `session_id` only) | `AdProviderAdapter`, AndroidManifest auto-init removal, `RedactingLogger`, ESLint rules |
| FR-26 | `domains/economy/accessories`, `domains/economy/mascot` | In-memory preview slot *(exiting leaves equipped outfit untouched)* | `GET /api/v1/economy/accessories` | `EconomyRepository`, `MascotRenderer` (`mode="preview"`) |
| FR-27 | `domains/economy/accessories` | `economy_idempotency_records`, `economy_display_cache` *(updated after confirmed commit)* | `POST /api/v1/economy/accessories/{id}/unlock` | `EconomyRepository`, `IdempotencyCoordinator` (economy instance) |
| FR-28 | `domains/economy/accessories` | `economy_idempotency_records`, `economy_display_cache` | `POST /api/v1/economy/accessories/{id}/unlock` | `EconomyRepository`, `IdempotencyCoordinator` (economy instance) |
| FR-29 | `domains/economy/accessories` | `economy_idempotency_records` *(never uses cached balance/price for spend)* | `GET /api/v1/economy/accessories`, `POST .../unlock` | `EconomyRepository`, `ApiFailure` (`INSUFFICIENT_BALANCE` / `BALANCE_UNAVAILABLE`) |
| FR-30 | `domains/economy/accessories` | `economy_display_cache` (`owned_accessories`) | `GET /api/v1/economy/accessories/owned` | `EconomyRepository` (independent of catalog availability) |
| FR-31–FR-40 *(deferred seam)* | `shared/theme` | Reserved `documentDirectory/mixi-theme-assets/<userId>/` & future `mixi_preferences.db` *(no persistence/editor in v1)* | None in v1 | `ThemeContextValue` (`ThemeDefinition`, `ProtectedSafetyTokens` for FR-36) |

**§6 Prohibitions coverage:** ESLint CI boundary rules forbidding `domains/economy` ↔ `domains/planning` and isolating `domains/economy/ads/`; physically split `mixi_planning.db` and `mixi_economy.db` with `AccountScopedLifecycle` per-user isolation/wipe; `android.allowBackup: false` + Android 12+ `dataExtractionRules` + iOS backup exclusions; native AndroidManifest audit stripping AdMob auto-init/preloading (FR-25); default `ephemeral` scan photo cache with immediate intermediate deletion and separate cloud-vision vs. local-retention consent checks; zero client-side credit granting, zero cached spendable balances/prices, zero unconfirmed mutations, zero blind `tasks.insert` replay; closed-union allowlisted `RedactingLogger` across JS and native crash hooks.

---

## Architecture

Cross-platform **Expo (Prebuild / EAS Development Builds) + TypeScript** client living in `mobile/` alongside the FastAPI backend (`src/mixi/`). **Android-first** for v1 (tuned for 3–4 GB RAM low/mid-range Android devices), **iOS-ready** via platform-neutral adapters and Expo SDK alignment. Expo Go is **not** used because native modules (`react-native-google-mobile-ads`, `react-native-purchases`, speech recognition) require development builds.

Follows **Option 1B — 2-Domain Modular Architecture**, mirroring the single hard privacy and fault-isolation wall between `planning` and `economy` on the backend while letting `scan`, `capture`, `views`, and `sync` share planning forms freely without bloating `src/shared/`.

```text
mobile/
├── app.config.ts                # Config plugins, allowBackup: false, App Links, privacy manifest
├── android/                     # Prebuilt (gitignored/managed via config plugins + dataExtractionRules)
├── eas.json                     # dev / preview / production build profiles
├── eslint.config.js             # Domain boundary rules (CI-enforced)
├── package.json
└── src/
    ├── app/                     # Expo Router routes ONLY (composition root; Stack.Protected)
    │   ├── _layout.tsx          # Providers, ThemeContext, AccountScopedLifecycle gate
    │   ├── sign-in.tsx
    │   ├── (tabs)/
    │   │   ├── index.tsx        # Daily View: ONLY composition root pairing DailySchedule + MascotSlot
    │   │   ├── weekly.tsx
    │   │   ├── todos.tsx
    │   │   └── settings.tsx
    │   ├── scan/                # camera.tsx, review.tsx, conflict/[proposalId].tsx
    │   ├── capture.tsx          # Text / voice quick capture modal
    │   ├── paper-notes.tsx      # Pending paper-sync notes + per-note override
    │   ├── sync-operations.tsx  # Pending/failed sync operation recovery
    │   ├── mascot.tsx           # Wardrobe, accessory preview & atomic unlock
    │   └── credits.tsx          # Balance, earning rules, opt-in ad, credit packs
    ├── domains/
    │   ├── planning/            # Owns mixi_planning.db; ZERO imports from domains/economy
    │   │   ├── scan/            # Camera, ephemeral prep, 4-bucket review, conflict resolution
    │   │   ├── capture/         # Text/voice capture, pending notes, PaperReminderReconciler
    │   │   ├── views/           # DailyScheduleScreen, WeeklyScreen, TodosScreen
    │   │   ├── sync/            # PlanningSyncCoordinator, SyncOperationTracker, GoogleOAuthAdapter
    │   │   ├── forms/           # Shared planning UI: EntryEditorForm, ReminderPicker, SyncStatusBadge
    │   │   ├── api/             # PlanningApiClient (generated DTO mappers)
    │   │   ├── db/              # mixi_planning.db schema, migrations, planning IdempotencyStore
    │   │   └── adapters/        # ScanPhotoPipeline, CloudVlmExtractor, SpeechTranscriber, LocalNotificationDriver
    │   └── economy/             # Owns mixi_economy.db; ZERO imports from domains/planning
    │       ├── mascot/          # MascotSlot, MascotRenderer, LayeredImageMascotRenderer, wardrobe UI
    │       ├── wallet/          # Balance & daily planning reward progress (read-only server display)
    │       ├── accessories/     # Catalog, preview, owned collection, atomic unlock UI
    │       ├── purchases/       # PurchaseCoordinator, RevenueCat StoreBillingAdapter
    │       ├── ads/             # QUARANTINED: AdRewardCoordinator, AdProviderAdapter (AdMob SSV)
    │       ├── api/             # EconomyApiClient (generated DTO mappers)
    │       └── db/              # mixi_economy.db schema, migrations, economy IdempotencyStore
    └── shared/                  # ZERO domain imports; ZERO SQLite DB handles
        ├── api/                 # OpenAPI wire types, AuthenticatedHttpClient, ApiFailure decoder
        ├── auth/                # SessionAdapter, SecureStore token store, AccountScopedLifecycle
        ├── idempotency/         # Pure generic IdempotencyStore/Coordinator port + SHA-256 canonicalizer
        ├── logging/             # Closed-union allowlisted RedactingLogger
        ├── i18n/                # Pure pt-BR strings and formatters, no device or account state
        ├── theme/               # ThemeDefinition, ProtectedSafetyTokens (FR-36), memoized ThemeProvider
        ├── types/               # Branded IsoDateOnly, LocalWallTime, UtcInstant, IanaTimeZone, OpaqueRevision
        └── components/          # Generic UI primitives (ErrorBoundary, LockedCtaButton, StatePlaceholder)
```

### Components

#### Composition Root (`src/app/`)
- `RootLayout` (`_layout.tsx`): initializes `ThemeProvider`, domain-partitioned TanStack Query client, `SessionAdapter` (`loading | signed-out | signed-in`), `AccountScopedLifecycle`, and versioned deep-link handler (routed strictly after `signed-in` and navigation ready) — **does not** initialize AdMob or preload ads — new
- `DailyTabRoute` (`(tabs)/index.tsx`): sole composition point rendering `<DailyScheduleScreen />` alongside `<ErrorBoundary fallback={null}><MascotBannerSlot /></ErrorBoundary>` so economy outages or corrupt artwork never obscure or block planning (FR-13, FR-16) — new

#### Domain 1: `domains/planning/` (FR-01–FR-12, §6)
- `ScanPhotoPipeline`: `expo-camera` + `expo-image-manipulator` preparation pipeline normalizing orientation, stripping and verifying EXIF removal, deleting camera/crop intermediates immediately, compressing to JPEG/WebP ≤ 8 MB in `cacheDirectory/mixi-scan-drafts/`, enforcing explicit `RetentionConsent` for opt-in archival, and sweeping orphans — new
- `ScanExtractorAdapter` & `CloudVlmExtractorAdapter`: checks `cloud_vision_consent_at`, sends fresh `FormData` + `X-Scan-Request-Id` to `POST /api/v1/scans/photo`, returns discriminated `ScanExtractOutcome`, and preserves the Option 4 `OnDeviceVlmExtractorAdapter` seam (`POST /api/v1/scans/extracted`) — new
- `ScanReviewRepository`: manages 4-bucket scan review (`ready`, `missing_appointments`, `uncertain_matches`, `conflicts`), `PATCH` edit/reclassify with `expected_revision` and clear-vs-omit semantics, `discard`, `confirmReady` (`ready` only), discriminated individual exception resolution (incl. `If-Match` / `INTERVENING_CONFLICT` full refresh), and `abandon` preserving accepted operations — new
- `QuickCaptureRepository` & `SpeechTranscriberAdapter`: ephemeral NL text/voice parsing (`POST /quick-capture/parse`) preserving editable fields on failure and never inventing dates, native speech-to-text with zero audio retention, cloud-vs-on-device processing disclosure, and explicit manual fallback — new
- `PaperReminderReconciler` & `LocalNotificationDriver` (`expo-notifications`): reconciles backend pending notes + per-note one-shot overrides against `local_notification_registry` and actual OS schedules across wall-clock timezone/DST, reboot, permission revocation, and exact-alarm/Doze degradation; cancels immediately on manual or scan-confirmed `"Já anotei no papel"` — new
- `PlanningSyncCoordinator` & `SyncOperationTracker`: renders `mixi_planning.db` immediately, merges server projections transactionally without treating window absence as global deletion, refetches projections after `POST /google/sync`, serializes per-entry task completion/reopening, handles `202` bounded polling, `partial_failure`, `blocked_auth`, and `outcome_unknown` reconciliation without blind re-insert — new
- `GoogleOAuthAdapter`: initiates PKCE via `POST /google/oauth/start`, opens backend HTTPS callback + verified Android App Link handoff (Chrome Custom Tabs / `ASWebAuthenticationSession`), exchanges `{ code, state, redirect_uri }`, supports `DELETE /google/connection`, and quarantines old-connection queued operations on `account_changed: true` — new
- `PlanningApiClient` & `mixi_planning.db` repository layer: typed OpenAPI wrapper + additive `PRAGMA user_version` SQLite layer + planning-owned `IdempotencyStore` — new

#### Domain 2: `domains/economy/` (Strictly Isolated — FR-13–FR-30)
- `EconomyRepository` & `mixi_economy.db` repository layer: typed OpenAPI wrapper for mascot, wallet, planning rewards, catalog, owned collection, atomic unlock, and outfit mutations; caches **only** `mascot_outfit` and `owned_accessories` display metadata (never spendable balance or verified price); economy-owned `IdempotencyStore` — new
- `MascotRenderer` & `LayeredImageMascotRenderer`: swappable UI port supporting `mode="daily" | "preview"` (future Rive/Skia drop-in); bundled default fallback in `daily`, `"Preview unavailable"` without substitution in `preview` — new
- `AdRewardCoordinator` & `AdProviderAdapter` *(quarantined inside `domains/economy/ads/`)*: lazy post-opt-in initialization (native AndroidManifest auto-init disabled), opaque `session_id` SSV custom data only, event-stream lifecycle reporting, `client_completed` → `completed_pending_verify` only, and resumable verification polling without replaying the ad — new
- `PurchaseCoordinator` & `StoreBillingAdapter` *(RevenueCat `react-native-purchases`)*: 10-step purchase lifecycle keeping FastAPI authoritative over `credit_purchases` intents, pre-authorization `terms_version` checks, and `credit_ledger` grants, while delegating Play consumption / StoreKit 2 `finishTransaction` to RevenueCat as single settlement owner (never settling `PENDING` purchases) — new

#### Shared Infrastructure (`src/shared/`) — *zero domain imports, zero DB handles*
- `AuthenticatedHttpClient` & `SessionAdapter`: Mixi Bearer JWT attachment, single-flight refresh bound to monotonic `sessionGeneration`, transient outage vs. invalid-credential distinction, fresh `FormData` rebuild on retry (no `Request.clone()`), and separation of Mixi `401` from Google `blocked_auth` / `GOOGLE_REAUTH_REQUIRED` — new
- `AccountScopedLifecycle`: coordinates per-user partitioning and verified cleanup across both SQLite DBs, filesystem namespaces, OS notifications, pending ops, and query caches on sign-out/switch — new
- `IdempotencyStore<TRecord>` / `IdempotencyCoordinator<TRecord>`: pure generic port + canonical SHA-256 hashing fixtures shared with FastAPI — new
- `ApiFailure` decoder & branded temporal/revision mappers: runtime-validated OpenAPI DTOs → `IsoDateOnly`, `LocalWallTime`, `UtcInstant`, `IanaTimeZone`, `OpaqueRevision` and discriminated `ApiFailure` preserving extension fields — new
- `RedactingLogger`: closed `SafeDiagnosticEvent` allowlist logger used across JS and native crash hooks — new
- `ThemeProvider`: memoized `StyleSheet`-compatible `ThemeContextValue` exposing `ThemeDefinition` and opaque high-contrast `ProtectedSafetyTokens` (FR-36 seam) — new

### Data Flow

#### 1. Photo Scan → Prep → Cloud VLM (v1) / Option 4 Seam → 4-Bucket Review → Finalize

```text
Camera (expo-camera)
  ──► ScanPhotoPipeline.captureAndPrepare()
        ├── normalize orientation, crop, compress <= 8 MB (JPEG/WebP)
        ├── strip EXIF/GPS & verify encoded output; delete intermediates immediately
        └── write cacheDirectory/mixi-scan-drafts/<draftId>.jpg (ephemeral default)
                                        │
        ┌── v1 CloudVlmExtractorAdapter (checks cloud_vision_consent_at; fresh FormData + X-Scan-Request-Id)
        │     ──► POST /api/v1/scans/photo
        └── future Option 4 OnDeviceVlmExtractorAdapter
              ──► POST /api/v1/scans/extracted (canonical ExtractedPage DTO)
                                        ▼
ScanReviewRepository (4 buckets: ready | missing_appointments | uncertain_matches | conflicts)
  ├── edit/reclassify (PATCH + expected_revision, clear-vs-omit) / discard
  ├── [1-tap Confirm: ready ONLY]  ──► planning IdempotencyCoordinator (SQLite pre-persist + replay payload)
  │                                      ──► POST /scans/{id}/confirm (202 poll via SyncOperationTracker)
  ├── [Individual Resolve: FR-04–06] ──► POST /scans/{id}/exceptions/{pid}/resolve (If-Match ETag)
  │                                      └── INTERVENING_CONFLICT ──► refresh both versions, re-prompt
  └── [Abandon] ──► POST /scans/{id}/abandon (preserves already-accepted operations)
                                        ▼
Photo finalization (§6):
  ├── default: ScanPhotoPipeline.discard(draftId) (delete cache file immediately)
  └── explicit opt-in consent: ScanPhotoPipeline.saveWithConsent(draftId, consent)
        ──► move to documentDirectory/mixi-saved-pages/<userId>/ (backup-excluded)
```

#### 2. Local-First Planning Views, Two-Way Task Completion & Paper Reminders

```text
Daily / Weekly / To-Do UI (FlashList + immediate read from mixi_planning.db)
  ├── Refresh / Pull-to-refresh ──► PlanningSyncCoordinator.refresh(scope)
  │     └── transactional merge by planner_entry_id (window absence != deletion; preserve local_scheduled_time)
  ├── Google Sync ──► POST /google/sync ──► refetch affected daily/weekly/todos projections
  │     └── account_changed: true ──► quarantine queued ops bound to old google_connection_id
  ├── Task Complete / Reopen ──► atomic SQLite write (pending_task_completions + idempotency key)
  │     ──► serialized per-entry PUT /tasks/{id}/completion (optimistic UI; rollback on non-retryable error)
  └── Quick Capture / Paper Notes (FR-08–FR-09)
        ├── Text or SpeechTranscriberAdapter ──► POST /quick-capture/parse (zero invented dates)
        ├── User edits draft ──► POST /quick-capture/confirm ──► merge entry + pending note locally
        └── PaperReminderReconciler.reconcile(snapshot, reason)
              ──► diff local_notification_registry vs OS schedules ──► LocalNotificationDriver (expo-notifications)
              ──► tap notification ──► validate { version, type, route, noteId } (read-only nav)
```

#### 3. Isolated `domains/economy/` Flows (Zero `planning` Access)

```text
Daily View route (src/app/(tabs)/index.tsx):
  <DailyScheduleScreen />   +   <ErrorBoundary fallback={null}><MascotBannerSlot /></ErrorBoundary>

Rewarded Ad (quarantined domains/economy/ads/ — FR-20–21, FR-24–25):
  POST /ads/offers (show offered_credits)
    ──► explicit user opt-in ──► POST /ads/sessions/{id}/opt-in (locks accepted_credits & version)
    ──► lazy AdProviderAdapter.initialize(privacyPolicy) (AdMob auto-init disabled in manifest)
    ──► AdProviderAdapter.show({ sessionId, offerVersion }, onEvent) (opaque sessionId in SSV only)
    ──► report playback events to /ads/sessions/{id}/events (client_completed => completed_pending_verify)
    ──► poll GET /ads/sessions/{id} (resumable on reopen without replaying ad)

Credit Purchase (RevenueCat behind StoreBillingAdapter — FR-22–24):
  GET /purchases/packages + RevenueCat offerings (match SKU, quantity, amount, currency, terms)
    ──► POST /purchases/intents (persist pending_purchase_intents)
    ──► show reviewed terms ──► POST /purchases/intents/{id}/authorize (stop on TERMS_CHANGED / 503)
    ──► RevenueCat purchase (opaque server-issued appUserId; never settle PENDING e.g. Pix/Boleto)
    ──► FastAPI POST /purchases/verify (or startup /restore) confirms via RevenueCat server API
    ──► atomic credit_ledger + credit_wallets grant; RevenueCat handles single-owner Play consume / Apple finish

Accessory Unlock (FR-27–29):
  GET /accessories (live price + balance; never cached for spend)
    ──► economy IdempotencyCoordinator ──► POST /accessories/{id}/unlock (expected_price_version + expected_credit_price)
    ──► handle PRICE_CHANGED | INSUFFICIENT_BALANCE (exact shortfall) | BALANCE_UNAVAILABLE | already_owned: true
```

### Security, Privacy, Budget-Android Performance & Isolation Boundaries

- **CI ESLint domain boundaries (mirroring backend `.importlinter`):**
  - `domains/economy/**` SHALL NOT import from `domains/planning/**` (and vice versa).
  - `domains/economy/ads/**` SHALL NOT import from `domains/planning/**`, `domains/economy/{mascot,accessories,purchases,wallet}/**`, or app state — only `shared/api` opaque transport types, `shared/logging` safe events, and `shared/theme`.
  - `shared/**` SHALL NOT import from `domains/**` or open domain SQLite files.
- **Physical database & account isolation:** Separate `mixi_planning.db` and `mixi_economy.db` SQLite files plus partitioned TanStack Query keys (`['planning', ...]` vs `['economy', ...]`). `AccountScopedLifecycle` guarantees one user's mirrors, saved photos, alarms, pending operations, or billing intents cannot leak to another account on the same device.
- **Backup & transfer exclusion (§6):** `android.allowBackup: false` in `app.config.ts` **plus** explicit Android 12+ `dataExtractionRules` (`cloud-backup` and `device-transfer` exclusions for both SQLite DBs and `mixi-saved-pages/`) and iOS `NSURLIsExcludedFromBackupKey` on private files.
- **Native AdMob privacy audit (FR-25):** Config plugin removes/disables `com.google.android.gms.ads.APPLICATION_ID` auto-init providers / preloaders (`DELAY_APP_MEASUREMENT_INIT`, manual `MobileAds.initialize` strictly after opt-in and privacy config). CI inspects the merged `AndroidManifest.xml` to verify zero unwanted auto-init flags. Mediation SDKs, crash telemetry, and analytics callbacks are prohibited from receiving navigation history, account timezone, note counts, screenshots, or planning state.
- **Budget-Android performance guardrails (3–4 GB RAM targets):**
  - `@shopify/flash-list` for Daily, Weekly, To-Do, Scan Review, Pending Notes, and Accessory Catalog lists.
  - `expo-image` (Android Glide downsampling + disk/memory cache) for mascot layers and consented local scan thumbnails.
  - React Native `StyleSheet.create` + memoized `ThemeContext` (zero CSS-interop wrappers or extra Nitro style runtimes).
  - Deferred FR-34 material effects use lightweight tiled paper-grain assets and fall back from live GPU blur to tinted translucent surfaces on Android < 12 / low-RAM tiers.
- **5-State UX Contract (all data-bearing screens):** Every screen models `loading` (skeleton matching real row height, delayed spinner ~500 ms, `null` vs `[]`), `empty` (cause-specific copy: first-use vs. no-changes vs. all-done), `error` (plain cause, box-scoped partial failure, retry action, copyable machine code), `overflow` (long titles wrapped/capped with `minWidth: 0`, missing values safe), and `loaded`. Submit CTAs (`Confirm`, `Unlock`, `Authorize`) preserve width and block duplicate taps while in flight. Optimistic UI applies **only** to reversible task completion toggles (FR-10) — never to unlocks, purchases, or deletes.

---

## Data Models

### 1. Secure Credentials (`expo-secure-store` + Memory)

- **`SessionState`** (in-memory discriminated union — prevents protected-route flash):
  `{ status: 'loading' } | { status: 'signed-out' } | { status: 'signed-in'; userId: string; sessionGeneration: number }`
- **`expo-secure-store`:** `mixiRefreshToken` only (encrypted device-local credential; **cleared only** on explicit sign-out or confirmed `invalid_credentials` refresh response, never on transient offline/5xx failures).
- **Memory only:** short-lived `mixiAccessToken`.
- **Zero Google tokens on-device:** mobile passes PKCE `code` + `state` to FastAPI; backend owns Google OAuth tokens.

### 2. Database `mixi_planning.db` (`expo-sqlite`, accessible ONLY by `domains/planning`)

All tenant rows carry `user_id TEXT NOT NULL` and are queried strictly scoped to the active `user_id` (and purged/isolated via `AccountScopedLifecycle`). Constrained `TEXT` with `CHECK` constraints mirrors backend conventions.

- **`local_user_settings`** *(FR-07, FR-09, §6)*:
  - `user_id (TEXT PK)`
  - `timezone (TEXT NOT NULL)`: validated IANA timezone (`IanaTimeZone`)
  - `default_appointment_reminder_minutes (INTEGER NOT NULL DEFAULT 30 CHECK BETWEEN 0 AND 40320)`
  - `daily_paper_reminder_time (TEXT | NULL)`: `HH:mm` wall-clock time
  - `cloud_vision_consent_at (TEXT | NULL)`, `cloud_vision_consent_version (TEXT | NULL)`
  - `local_photo_retention_consent_at (TEXT | NULL)`: separate opt-in controlling `saved_with_consent` photo archival
  - `updated_at (TEXT NOT NULL)`
- **`local_planner_entries`** *(FR-10, FR-12)*:
  - `user_id (TEXT NOT NULL)`, `id (TEXT NOT NULL)`, `PRIMARY KEY (user_id, id)`
  - `kind (TEXT NOT NULL CHECK IN ('appointment', 'task'))`
  - `title (TEXT NOT NULL)`, `notes (TEXT | NULL)`
  - `starts_at (TEXT | NULL)`, `ends_at (TEXT | NULL)`, `entry_timezone (TEXT | NULL)`, `all_day_start_date (TEXT | NULL)`, `all_day_end_date (TEXT | NULL)`
  - `due_date (TEXT | NULL)`: date-only `YYYY-MM-DD` (`IsoDateOnly`, never converted through UTC)
  - `local_scheduled_time (TEXT | NULL)`: local wall-clock `HH:mm` (`LocalWallTime`, preserved across pulls per FR-12)
  - `reminder_minutes (INTEGER | NULL)`, `reminder_source (TEXT | NULL)`
  - `is_completed (INTEGER NOT NULL DEFAULT 0)`
  - `sync_state (TEXT NOT NULL CHECK IN ('synced', 'pending_push', 'sync_failed', 'deleted_locally', 'tombstoned'))`
  - `version (INTEGER NOT NULL)`, `updated_at (TEXT NOT NULL)`
- **`local_pending_paper_notes`** *(FR-09)*:
  - `user_id (TEXT NOT NULL)`, `id (TEXT NOT NULL)`, `PRIMARY KEY (user_id, id)`
  - `planner_entry_id (TEXT NOT NULL)`
  - `status (TEXT NOT NULL CHECK IN ('pending', 'written_down'))`
  - `reminder_override_at (TEXT | NULL)`
  - `written_down_at (TEXT | NULL)`, `written_down_via (TEXT | NULL CHECK IN ('manual', 'scan'))`
  - `updated_at (TEXT NOT NULL)`
- **`local_page_photos`** *(FR-01, §6, v2 3D Journal/Scrapbooking prep)*:
  - `user_id (TEXT NOT NULL)`, `id (TEXT NOT NULL)`, `PRIMARY KEY (user_id, id)`
  - `scan_session_id (TEXT | NULL)`, `spread_key (TEXT | NULL)`
  - `local_file_uri (TEXT NOT NULL)`: never logged via `RedactingLogger`
  - `width (INTEGER NOT NULL)`, `height (INTEGER NOT NULL)`, `byte_size (INTEGER NOT NULL)`
  - `retention_mode (TEXT NOT NULL CHECK IN ('ephemeral', 'saved_with_consent'))`
  - `captured_at (TEXT NOT NULL)`
- **`local_notification_registry`** *(FR-09)*:
  - `user_id (TEXT NOT NULL)`, `schedule_key (TEXT NOT NULL)`, `PRIMARY KEY (user_id, schedule_key)` *(e.g. `'daily_digest'` or `'note_override:<noteId>'`)*
  - `os_notification_id (TEXT NOT NULL)`
  - `fire_spec_json (TEXT NOT NULL)`: wall-clock `HH:mm` + `timezone` or one-shot ISO timestamp
  - `pending_count_or_note_id (TEXT NOT NULL)`
  - `reconciled_at (TEXT NOT NULL)`
- **`planning_idempotency_records`** *(FR-03, FR-08–FR-11)*:
  - `user_id (TEXT NOT NULL)`, `operation_key (TEXT NOT NULL)`, `PRIMARY KEY (user_id, operation_key)`
  - `idempotency_key (TEXT NOT NULL)`: UUIDv4
  - `operation_type (TEXT NOT NULL CHECK IN ('batch_confirm', 'exception_resolve', 'quick_capture', 'task_status_update', 'mark_written_down'))`
  - `payload_hash (TEXT NOT NULL)`: canonical SHA-256 hex digest matching FastAPI
  - `canonical_request_json (TEXT NOT NULL)`: full replay payload for interrupted requests *(never logs)*
  - `server_operation_id (TEXT | NULL)`
  - `status (TEXT NOT NULL CHECK IN ('pending', 'in_flight', 'terminal'))`
  - `created_at (TEXT NOT NULL)`, `updated_at (TEXT NOT NULL)`
- **`pending_task_completions`** *(FR-10)*:
  - `user_id (TEXT NOT NULL)`, `entry_id (TEXT NOT NULL)`, `PRIMARY KEY (user_id, entry_id)`
  - `desired_is_completed (INTEGER NOT NULL)`
  - `idempotency_key (TEXT NOT NULL)`
  - `retry_count (INTEGER NOT NULL DEFAULT 0)`, `last_error_code (TEXT | NULL)`, `updated_at (TEXT NOT NULL)`

### 3. Database `mixi_economy.db` (`expo-sqlite`, accessible ONLY by `domains/economy`)

- **`economy_display_cache`** *(FR-13, FR-15, FR-30)*:
  - `user_id (TEXT NOT NULL)`, `cache_kind (TEXT NOT NULL CHECK IN ('mascot_outfit', 'owned_accessories'))`, `PRIMARY KEY (user_id, cache_kind)`
  - `payload_json (TEXT NOT NULL)`: last-known `default_appearance` / `equipped_slots` or owned accessory list (`id`, `slug`, `display_name`, `slot`, `asset_key`, `asset_url`)
  - `outfit_revision (INTEGER | NULL)`, `updated_at (TEXT NOT NULL)`
  - **Hard invariant:** **NEVER** stores spendable `available_balance` or `verified_price` for unlock confirmation (FR-17, FR-29).
- **`pending_purchase_intents`** *(FR-22–FR-24)*:
  - `user_id (TEXT NOT NULL)`, `intent_id (TEXT NOT NULL)`, `PRIMARY KEY (user_id, intent_id)`
  - `package_id (TEXT NOT NULL)`, `store_product_id (TEXT NOT NULL)`
  - `credit_quantity (INTEGER NOT NULL)`, `price_amount_minor (INTEGER NOT NULL)`, `currency (TEXT NOT NULL)`, `terms_version (TEXT NOT NULL)`
  - `status (TEXT NOT NULL CHECK IN ('previewed', 'authorized_pending_verify', 'pending_store', 'confirmed', 'cancelled', 'declined'))`
  - `store_transaction_id (TEXT | NULL)`, `updated_at (TEXT NOT NULL)`
- **`economy_idempotency_records`** *(FR-27–FR-28)*:
  - `user_id (TEXT NOT NULL)`, `operation_key (TEXT NOT NULL)`, `PRIMARY KEY (user_id, operation_key)`
  - `idempotency_key (TEXT NOT NULL)`: UUIDv4
  - `operation_type (TEXT NOT NULL CHECK IN ('accessory_unlock'))`
  - `payload_hash (TEXT NOT NULL)`, `canonical_request_json (TEXT NOT NULL)`
  - `status (TEXT NOT NULL CHECK IN ('pending', 'in_flight', 'terminal'))`
  - `created_at (TEXT NOT NULL)`, `updated_at (TEXT NOT NULL)`

### 4. Device-Local Filesystem Namespaces (`expo-file-system`)

- `FileSystem.cacheDirectory/mixi-scan-drafts/`: ephemeral camera captures, crop/compression intermediates (deleted immediately after preparation), and unconsented review images (purged on confirm, abandon, cancel, expire, fail, sign-out, and cold-start sweep).
- `FileSystem.documentDirectory/mixi-saved-pages/<userId>/`: opt-in consented local scan archive (`saved_with_consent`); never uploaded to backend object storage, excluded from cloud backup / device transfer, individually or bulk deletable when revoking `local_photo_retention_consent_at`.
- `FileSystem.documentDirectory/mixi-theme-assets/<userId>/`: reserved namespace for deferred FR-31–FR-40 user background images (not populated in v1) paired with future `mixi_preferences.db` so restoring default appearance (FR-40) never touches `mixi_planning.db` or `mixi_economy.db`.

### 5. In-Memory State (Zustand & TanStack Query)

- **Non-persisted Zustand slices:** active scan proposal edits before `PATCH`, quick-capture draft before `/parse`, temporary accessory preview slot (exiting leaves equipped outfit untouched — FR-26), and isolated `AdSessionUiState` (`sessionId`, `offeredCredits`, `offerVersion`, `status` — opaque IDs only, FR-25).
- **Domain-partitioned TanStack Query keys:** strictly `['planning', ...]` vs `['economy', ...]`; economy queries carry short stale times / live fetches for wallet, rewards, and catalog prices so spend decisions always reflect server-verified state.

### 6. Migrations & Rollback Strategy

- Each SQLite file (`mixi_planning.db`, `mixi_economy.db`) manages additive schema versions independently via `PRAGMA user_version` (`v1` initial).
- Because authoritative planning and ledger state lives in PostgreSQL + RevenueCat/Play Store, rollback or local DB corruption recovery safely rebuilds the affected SQLite file and re-hydrates from FastAPI + RevenueCat restore without touching `expo-secure-store` credentials or consented files in `documentDirectory/mixi-saved-pages/`.

---

## Interface Contracts

### Wire DTOs, Branded Types & Domain-Split API Clients

TypeScript wire types are generated from FastAPI's `/openapi.json` (`openapi-typescript`), validated at runtime on critical boundaries (Zod or equivalent), and explicitly mapped into branded domain types to prevent timezone and revision bugs:

- `IsoDateOnly` (`YYYY-MM-DD`, never passed through `new Date()` UTC shifting)
- `LocalWallTime` (`HH:mm`, FR-12 local-only task time)
- `UtcInstant` (ISO-8601 UTC timestamp)
- `IanaTimeZone` (e.g., `America/Sao_Paulo`)
- `OpaqueRevision` (server-issued `revision`, `session_review_revision`, `outfit_revision`, `external_etag`, `price_version`, `terms_version`)

**Domain-split API clients (ESLint-enforced):**
- `PlanningApiClient` (`domains/planning/api/`): `POST /api/v1/scans/photo`, `POST /api/v1/scans/extracted`, `GET /api/v1/scans/{session_id}`, `PATCH /api/v1/scans/{session_id}/proposals/{proposal_id}`, `POST .../discard`, `POST /api/v1/scans/{session_id}/confirm`, `POST /api/v1/scans/{session_id}/exceptions/{proposal_id}/resolve`, `POST /api/v1/scans/{session_id}/abandon`, `GET /api/v1/sync-operations`, `GET /api/v1/sync-operations/{operation_id}`, `POST .../retry`, `POST /api/v1/quick-capture/parse`, `POST /api/v1/quick-capture/confirm`, `GET /api/v1/paper-notes/pending`, `PUT/DELETE /api/v1/paper-notes/{note_id}/reminder`, `POST .../written-down`, `GET /api/v1/planning/daily`, `GET /api/v1/planning/weekly`, `GET /api/v1/planning/todos`, `PUT /api/v1/tasks/{entry_id}/completion`, `POST /api/v1/google/sync`, `GET/PATCH /api/v1/settings`, `POST /api/v1/google/oauth/start`, `POST /api/v1/google/oauth/exchange`, `DELETE /api/v1/google/connection`.
- `EconomyApiClient` (`domains/economy/api/`): `GET /api/v1/economy/mascot`, `PATCH /api/v1/economy/mascot/outfit`, `GET /api/v1/economy/wallet`, `GET /api/v1/economy/rewards/planning`, `POST /api/v1/economy/ads/offers`, `POST .../opt-in`, `POST .../events`, `GET /api/v1/economy/ads/sessions/{id}`, `GET /api/v1/economy/purchases/packages`, `POST .../intents`, `POST .../intents/{id}/authorize`, `POST .../verify`, `POST .../restore`, `GET .../intents/{id}`, `GET /api/v1/economy/accessories`, `GET /api/v1/economy/accessories/owned`, `POST /api/v1/economy/accessories/{id}/unlock`.

All async native, SQLite, network, and permission APIs consistently return `Promise<T>` and accept `AbortSignal` where cancellable (handling backgrounding and unmount cleanly).

### Brazilian Portuguese presentation (FR-01–FR-30)

- Use `shared/i18n/ptBR.ts` for Mixi-owned copy and formatting from first render, including on an English device. Map stable codes to plain language and actionable recovery. Unknown failures use a safe local message. Never display provider text or translate user titles, notes or wire keys. Keep UI text out of persisted operations. Third-party dialogs follow their provider.
- Suggest the device IANA zone on first account setup and confirm via settings. Keep the saved zone on later launches. Format instants with that explicit zone, day-only dates directly by their components and local task times as `HH:mm`. Parse numeric date edits day first, rejecting rollover. Display credit counts as integers with singular/plural copy. Use verified currency and amount from matching terms for store review, never a conversion or a hardcoded price.
- In `domains/planning/capture`, pass the same locale to speech and parse. On recognizer failure offer typing in pt-BR without losing input. Use count-only reminder text, suppress zero and keep the existing deep link. In review distinguish “Já anotei no papel” from task completion. Use “Papel” and “Google Agenda” on conflicts.
- Use pt-BR for app-owned native permission explanations, notification channels and accessibility labels. Allow wrapping and text scaling on small Android screens. Keep the full price and quantity, both conflict choices and confirmation actions readable. Verify with TalkBack and large type on a development build.

### Shared Core Ports (`src/shared/`)

- **`SessionAdapter`**:
  - `restore() -> Promise<SessionState>`
  - `getAccessToken() -> string | null`
  - `refresh() -> Promise<RefreshOutcome>` (`'refreshed' | 'invalid_credentials' | 'transient_failure'`)
  - `signOut() -> Promise<void>`
  - Pre: `sessionGeneration` increments on every sign-in / sign-out.
  - Post: `expo-secure-store` cleared **only** on explicit sign-out or confirmed `invalid_credentials`; offline/timeout/5xx preserves credentials.
- **`AccountScopedLifecycle`**:
  - `activate(userId: string) -> Promise<void>`
  - `deactivate(userId: string) -> Promise<void>`
  - Post: isolates or clears both SQLite mirrors, drafts, saved files (on explicit delete), OS notification registrations, pending ops, and TanStack Query caches; invalidates all in-flight responses from prior `sessionGeneration`.
- **`AuthenticatedHttpClient`**:
  - `request<T>(spec: HttpRequestSpec) -> Promise<T>` (supports fresh `bodyFactory: () => FormData | string` so retries never reuse a consumed native `FormData` stream or `Request.clone()`)
  - Post: attaches Mixi Bearer JWT; deduplicates concurrent HTTP `401` into one single-flight refresh bound to `sessionGeneration` with at most 1 replay; **never** triggers Mixi sign-out on `status: "blocked_auth"` or `error_code: "GOOGLE_REAUTH_REQUIRED"`.
- **`IdempotencyStore<TRecord>` & `IdempotencyCoordinator<TRecord>`**:
  - `claim(identity: MutationIdentity) -> Promise<TRecord>`
  - `attachOperation(key: string, operationId: string) -> Promise<void>`
  - `complete(key: string, result: DurableResult) -> Promise<void>`
  - `execute<T>(identity: MutationIdentity, dispatch: (key: string) => Promise<T>) -> Promise<T>`
  - Pre: instantiated separately in `domains/planning` and `domains/economy`; `shared/` holds zero DB handles, paths, or domain flags.
  - Post: persists full `canonical_request_json` + SHA-256 hash matching FastAPI fixtures before dispatch; reuses key for identical intent; mints new key only after explicit revision, price, or user-decision change.
- **`ApiFailure` discriminated union**:
  - `ValidationFailure | ConflictFailure | AuthenticationFailure | AvailabilityFailure | TransportFailure | UnknownFailure`
  - Post: preserves validated `operation_id`, `field_errors[]`, `recovery_actions[]`, `revised_price?`, `price_version?`, and `shortfall?` for domain-level handling without exposing raw provider payloads (§6).
- **`RedactingLogger`**:
  - `record(event: SafeDiagnosticEvent) -> void`
  - Pre: `SafeDiagnosticEvent` is a closed union permitting only approved machine codes, coarse timings, and sanitized component names.
  - Post: structurally excludes request/response bodies, auth headers, OAuth callback URLs, raw exception objects, provider payloads, SQLite params, file paths/URIs, speech transcripts, payment receipts, screenshots, and content-bearing breadcrumbs across JS and native crash hooks (§6).
- **`ThemeContextValue`**:
  - `{ readonly theme: Readonly<ThemeDefinition>; readonly safety: Readonly<ProtectedSafetyTokens> }`
  - Post: opaque high-contrast surfaces and independent text/warning/focus/confirmation tokens protect scan corrections, conflict comparisons, and confirm controls (FR-36). Theme persistence/editing remains deferred.

### Planning Domain Contracts (`src/domains/planning/`)

- **`PlanningSyncCoordinator`**:
  - `refresh(scope: PlanningReadScope, signal?: AbortSignal) -> Promise<RefreshResult>`
  - `pullGoogleChanges() -> Promise<GoogleSyncResult>` *(calls `POST /google/sync` then refetches affected `daily`, `weekly`, and `todos` projections)*
  - `setTaskCompletion(entryId: string, isCompleted: boolean) -> Promise<CompletionResult>`
  - `resumePendingOperations() -> Promise<RecoveryResult>`
  - `retryOperation(operationId: string, itemIds?: string[]) -> Promise<OperationResult>`
  - Post: renders SQLite immediately with pending/stale indicators; merges snapshots transactionally by `planner_entry_id` without treating window absence as global deletion; preserves `local_scheduled_time`, date-only `due_date`, `sync_state`, and pending completion overlays; writes `pending_task_completions` + `planning_idempotency_records` atomically before `PUT /tasks/{id}/completion`; serializes completion mutations per `entryId` so stale responses cannot overwrite a newer toggle; resumes on startup, foreground, and connectivity restoration.
- **`SyncOperationTracker`**:
  - `list() -> Promise<SyncOperationSummary[]>`, `getDetail(operationId: string) -> Promise<SyncOperationDetail>`, `retry(operationId: string, itemIds?: string[]) -> Promise<OperationResult>`
  - Post: handles `202` bounded-backoff polling, lost-response replay via original key, `partial_failure` (preserves successes, counts remaining failures), `blocked_auth` (routes to Google reconnect), `outcome_unknown` (requests backend reconciliation, never blindly re-inserts), `IDEMPOTENCY_KEY_REUSED` (stops and surfaces integrity error), and `NO_RETRYABLE_ITEMS` (refreshes operation state).
- **`ScanPhotoPipeline`**:
  - `captureAndPrepare() -> Promise<PreparedPhoto>`
  - `discard(draftId: string) -> Promise<void>`
  - `saveWithConsent(draftId: string, consent: RetentionConsent) -> Promise<SavedPhoto>`
  - `sweepOrphanedDrafts() -> Promise<SweepResult>`
  - Post: tracks originals, cropped derivatives, compressed uploads (≤ 8 MB JPEG/WebP), and temp files; normalizes orientation before EXIF strip and verifies zero residual metadata; deletes intermediates immediately after preparation; purges ephemeral files on completion, abandon, cancel, expire, failure, sign-out, and cold start; handles missing cache files with explicit recapture; `saveWithConsent` requires non-null `local_photo_retention_consent_at`.
- **`ScanExtractorAdapter`**:
  - `extract(photo: PreparedPhoto, spreadHint?: SpreadHint, signal?: AbortSignal) -> Promise<ScanExtractOutcome>` (`processing | review_ready | unreadable | failed`)
  - v1 `CloudVlmExtractorAdapter`: verifies active `cloud_vision_consent_at` (§6), supplies fresh `FormData` factory + persistent `X-Scan-Request-Id` on authorized retries to `POST /api/v1/scans/photo`.
  - Future `OnDeviceVlmExtractorAdapter`: submits canonical `ExtractedPage` JSON to `POST /api/v1/scans/extracted`.
- **`ScanReviewRepository`**:
  - `resume(sessionId: string) -> Promise<ScanReview>`
  - `edit(input: EditProposal) -> Promise<UpdatedProposal>` (`PATCH` + `expected_revision` + discriminated `AppointmentEdit | TaskEdit` with clear-vs-omit semantics)
  - `discard(input: DiscardProposal) -> Promise<DiscardResult>` (`expected_revision`)
  - `confirmReady(input: ConfirmReady) -> Promise<OperationResult>` (`expected_session_review_revision` + ready-only `proposal_revisions[]`)
  - `resolve(input: ResolveException) -> Promise<OperationResult>` (discriminated union covering `missing_appointment`, `uncertain_entry_match`, `uncertain_note_match`, `conflict_present` with `If-Match` / `reviewed_external_etag`, `conflict_deleted`, `remote_unavailable`)
  - `abandon(sessionId: string) -> Promise<void>` (preserves previously accepted `sync_operations`)
  - Post: on `INTERVENING_CONFLICT`, refreshes both versions and requires another individual choice (never substitutes a newer ETag silently); handles `NO_READY_CHANGES`, `ALREADY_FINALIZED`, `STALE_REVISION`, `SESSION_EXPIRED`, and `PROPOSAL_ALREADY_CLAIMED` individually.
- **`QuickCaptureRepository` & `SpeechTranscriberAdapter`**:
  - `parse(input: QuickCaptureParseInput) -> Promise<ParseResult>`, `confirm(draft: CaptureDraft) -> Promise<ConfirmedCapture>`
  - `SpeechTranscriberAdapter`: `isAvailable()`, `requestPermission()`, `start(locale)`, `stop() -> Promise<TranscriptResult>`
  - Post: parsing is ephemeral and confirmation explicit; preserves editable fields on failure; never invents missing due dates or converts timed tasks to appointments; covers cancellation, permission denial, unavailable recognizer, interruption, and unintelligible audio; zero raw audio retention; transparently discloses whether Android speech recognition uses cloud processing.
- **`PaperReminderReconciler` & `LocalNotificationDriver`**:
  - `reconcile(snapshot: ReminderSnapshot, reason: ReconcileReason) -> Promise<ReconcileResult>`
  - `cancelAllForUser(userId: string) -> Promise<void>`
  - Backed by planning endpoints `GET /paper-notes/pending`, `PUT`/`DELETE /paper-notes/{id}/reminder`, `POST /paper-notes/{id}/written-down` and thin `LocalNotificationDriver` (`expo-notifications`).
  - Post: uses wall-clock daily scheduling with explicit timezone semantics (never fixed 24-hour intervals); reconciles SQLite registry vs actual OS schedules on timezone/DST change, Android reboot, permission change, app resume, settings change, and `"Já anotei no papel"`; separates Android notification permission, exact-alarm access, and Doze degradation honestly; validates read-only deep-link payload `{ version: 1, type: 'paper_sync_reminder', route: '/paper-notes', noteId?: string }` (account scope + note existence; stale note falls back to list; never mutates state on tap). Pure scheduler module stays decoupled from the 5-method `LocalNotificationDriver` for future iOS 64-notification rolling windows and Story 8 categories.
- **`GoogleOAuthAdapter`**:
  - `connect() -> Promise<GoogleConnectionResult>`, `disconnect() -> Promise<void>` (`DELETE /google/connection`)
  - Post: uses backend HTTPS callback + verified Android App Link handoff (`ASWebAuthenticationSession` on iOS — no custom `mixi://` assumption for Android Google OAuth clients); validates state, expiry, redirect URI, and active Mixi session; on `account_changed: true`, quarantines queued operations tied to the previous `google_connection_id` so none replay against the new account.

### Economy Domain Contracts (`src/domains/economy/`)

- **`EconomyRepository`**:
  - `getWallet() -> Promise<WalletResult>`
  - `getPlanningRewards() -> Promise<RewardProgressResult>`
  - `getCatalog() -> Promise<AccessoryPreview[]>`
  - `getOwned() -> Promise<OwnedAccessory[]>` *(independent of catalog availability; merges safe offline display fallback from `economy_display_cache` so owned items never appear unowned during outage — FR-30)*
  - `unlock(input: { accessoryId: string; expectedPriceVersion: OpaqueRevision; expectedCreditPrice: number }) -> Promise<UnlockResult>`
  - `updateOutfit(input: { expectedOutfitRevision: OpaqueRevision; setSlots?: Record<string, string | null>; clearAll?: boolean }) -> Promise<MascotState>`
  - Post: handles `PRICE_CHANGED`, `INSUFFICIENT_BALANCE` (verified exact shortfall), `BALANCE_UNAVAILABLE` (blocks spend, suppresses unverified shortfall), `already_owned: true` (zero debit), `PROGRESS_UNAVAILABLE`, `STALE_OUTFIT_REVISION` (refresh before retry), `ACCESSORY_NOT_OWNED` (reconcile ownership), and `INVALID_SLOT`. Never computes balance or planning rewards locally.
- **`MascotRenderer`**:
  - `<MascotRenderer model={MascotRenderModel} mode="daily" | "preview" onAssetError={...} />`
  - Default v1 implementation: `LayeredImageMascotRenderer` (using `expo-image`, swappable later to Rive or Skia).
  - Post: preserves equipped IDs on artwork error; falls back to bundled default in `daily`; shows `"Preview unavailable"` with price/ownership visible and **never** substitutes another accessory in `preview` (FR-26). Relies on the single route-level error boundary in Daily View.
- **`AdRewardCoordinator` & `AdProviderAdapter`** *(quarantined inside `domains/economy/ads/`)*:
  - `initialize(policy: AdPrivacyPolicy) -> Promise<void>`
  - `show(authorization: AcceptedAdSession, onEvent: (event: AdPlaybackEvent) => void) -> Promise<void>`
  - `dispose() -> Promise<void>`
  - Post: fetches `/ads/offers` → displays `offered_credits` → calls `/ads/sessions/{id}/opt-in` only on explicit tap → requires fresh approval after `OFFER_CHANGED`, `OFFER_EXPIRED`, or `load_failed` → initializes AdMob SDK **only** after privacy policy + opt-in → sends only opaque `sessionId` in SSV `customData` → reports lifecycle events separately → treats `client_completed` strictly as `completed_pending_verify` → resumes verification polling on reopen without replaying the ad.
- **`PurchaseCoordinator` & `StoreBillingAdapter`** *(RevenueCat `react-native-purchases`)*:
  - `getPackages() -> Promise<ReviewedPackage[]>`
  - `createIntent(packageId: string) -> Promise<PurchaseIntent>`
  - `authorize(intentId: string) -> Promise<AuthorizedPurchase>`
  - `launch(intentId: string) -> Promise<StorePurchaseResult>`
  - `verify(purchase: StorePurchase) -> Promise<VerificationResult>`
  - `recoverUnfinished() -> Promise<RecoveryResult>`
  - Enforces the 10-step flow: (1) fetch `/purchases/packages` + RevenueCat offerings; (2) match SKU, quantity, minor price, currency, terms; (3) create & persist `/purchases/intents`; (4) display reviewed terms; (5) call `/purchases/intents/{id}/authorize` immediately before checkout; (6) abort on `TERMS_CHANGED`, `PRICING_UNAVAILABLE`, or `BALANCE_UNAVAILABLE`; (7) launch RevenueCat checkout scoped to opaque server-issued `appUserId`; (8) verify completed transactions via FastAPI `/verify` or startup `/restore` (backed by RevenueCat server verification); (9) RevenueCat owns Play consumption / Apple `finishTransaction` as single settlement owner only after durable grant — never settling `PENDING` purchases (e.g., Pix / Boleto); (10) retry interrupted recovery independently of crediting, distinguishing repeated legitimate purchases by `store_transaction_id`.

### Upstream Backend Contract Clarifications (Pre-Implementation Alignment)

These 6 backend contract details should be finalized before implementing the corresponding mobile tasks (zero changes to approved v1 product requirements FR-01–FR-30):

1. **Mixi authentication endpoints:** Document Mixi account login, JWT refresh/rotation, and revocation endpoints referenced by `SessionAdapter` (backend `design.md` specifies Bearer JWT validation only).
2. **Android-compatible Google OAuth callback & `account_changed` semantics:** Register a backend HTTPS callback with verified Android App Link handoff (replacing bare custom URI scheme assumptions) and specify queued-operation quarantine behavior when `account_changed: true`.
3. **Resumable scan lookup by `X-Scan-Request-Id`:** Add lookup by `X-Scan-Request-Id` (or guaranteed deduplicated resubmission) for when an initial `POST /scans/photo` response drops before `scan_session_id` reaches the client, plus explicit discriminated union states (`processing | review_ready | unreadable | failed`).
4. **Planning snapshot membership & deletion semantics:** Define snapshot membership, deletion/tombstone signaling, and ordering guarantees across `GET /planning/daily`, `/weekly`, and `/todos` so `mixi_planning.db` merges stay exact.
5. **Economy idempotency recovery & error extensions:** Define recovery for an in-progress `accessory_unlock` idempotency record (no economy operation-status endpoint is documented yet) and formally specify wire fields for `revised_price`, `price_version`, and `shortfall` inside `ErrorEnvelope`.
6. **RevenueCat server verification DTOs & Task 12 alignment:** Define verification request DTOs, opaque server-issued `appUserId` derivation, intent-to-transaction correlation, and single settlement ownership; update backend `task-12-credit-purchases-and-store-verification.md` `StoreBillingVerifier` adapter to target RevenueCat's REST API / webhooks rather than direct Play Pub/Sub + Apple JWS verifiers.

---

## Design Decisions

### 1. Client Stack & Workspace Layout: Expo (Prebuild / Dev Builds) + TypeScript in `mobile/`
- **Chosen:** Expo SDK (`expo prebuild` / EAS Development Builds) + TypeScript in `mobile/`, Android-first launch, iOS-ready, generating wire types directly from FastAPI `/openapi.json`.
- **Rationale:** Reuses TypeScript across mobile and future web surfaces, provides the strongest ecosystem headroom for deferred 3D Journal Tour (WebGL/Three.js/Filament) and Option 4 on-device VLMs (`react-native-executorch`/`llama.rn`), gives cleanest Pydantic v2 → TS codegen, and avoids colliding with backend `pyproject.toml` / `src/mixi/`.
- **Rejected:** Flutter/Dart — cohesive Google tooling and fast tests, but smaller 3D/WebGL ecosystem and Dart-only skill transfer. Pure Native Kotlin/Compose — doubles UI and TDD rewrite cost when iOS launches. Python mobile UI frameworks (Flet/Kivy/BeeWare) — weak Play Billing, AdMob SSV, local-alarm, and polish maturity. PWA/Capacitor — incompatible with reliable offline local notifications (FR-09), Play Billing IAP rules (FR-22–24), and native rewarded-ad SSV SDKs (FR-20–25).

### 2. Architecture Topology: Option 1B — 2-Domain Modular (`planning` + `economy` + `shared`)
- **Chosen:** `src/app/` composition root + `src/domains/planning/` + `src/domains/economy/` (with quarantined `ads/`) + `src/shared/`, enforced by ESLint CI boundary rules.
- **Rationale:** Mirrors the single hard privacy/fault wall required by FR-16 and FR-25 (matching backend `.importlinter`), avoids unnecessary friction between `scan`/`capture`/`views`/`sync` (allowing shared planning forms/pickers), and cleanly reserves room for future `domains/creative/` (3D Journal, Scrapbooking, Theme Editor).
- **Rejected:** 4-feature rigid split — creates constant placement friction for shared planning forms (`EntryEditorForm`, `ReminderPicker`). Flat layer-based (`screens/`, `services/`, `store/`) — makes accidental planning-to-economy/ad leaks easy and harder to enforce in CI.

### 3. Local Persistence & Photo Retention: Split SQLite DBs + Opt-In Local Photo Archive
- **Chosen:** Physically split `expo-sqlite` files (`mixi_planning.db` local-first read mirror + `mixi_economy.db` display/purchase cache without spendable balances) + `expo-secure-store` (refresh token only) + default `ephemeral` scan cache with opt-in `saved_with_consent` archive in `documentDirectory/mixi-saved-pages/<userId>/` + reserved `mixi-theme-assets/<userId>/` & future `mixi_preferences.db` seam + `android.allowBackup: false` & Android 12+ `dataExtractionRules`.
- **Rationale:** Instant planning views on flaky mobile networks, honors §6's prohibition against retaining original photos without explicit consent while laying groundwork for 3D Journal/Scrapbooking, isolates theme resets (FR-40) from mascot/planning data, and physically separates planning data from economy code on-device.
- **Rejected:** Server-only read model — slow/blank screens offline or on poor signal. Single shared SQLite DB — weakens FR-16/FR-25 boundary guarantees. Unconsented photo persistence — violates §6. MMKV-only — weaker fit for structured relational queries, migrations, and partial-sync tracking.

### 4. Local Notification Engine: `expo-notifications` Behind `LocalNotificationDriver`
- **Chosen:** `expo-notifications` wrapped behind a thin ~5-method `LocalNotificationDriver` port decoupled from the pure TypeScript scheduling/reconciliation logic in `PaperReminderReconciler`.
- **Rationale:** First-party Expo SDK module with smoothest Android-to-iOS onboarding and Expo SDK upgrade cadence; supports Story 8 notification categories and iOS `timeSensitive` interruption levels while preparing the pure scheduler for iOS's 64-notification rolling cap. Keeps a 1-file Android swap path open if Story 9 Doze testing later requires `@notifee/react-native`.
- **Rejected:** `@notifee/react-native` upfront — stronger Android `AlarmManager`/Doze flags out of the box, but adds third-party native upgrade risk before Story 9 is even in v1 scope.

### 5. In-App Purchase Rail: RevenueCat Behind `StoreBillingAdapter`
- **Chosen:** RevenueCat (`react-native-purchases`) behind `StoreBillingAdapter`, while keeping FastAPI authoritative over `credit_purchases` intents, pre-authorization `terms_version` checks, and `credit_ledger` grants.
- **Rationale:** Eliminates solo/small-team maintenance of Google Play Billing annual upgrades, Pub/Sub RTDN plumbing, Play 3-day auto-refund consumption windows, and separate Apple App Store Server API ES256/x5c JWS verification; free tier covers up to $2,500/mo revenue; scoped strictly to `domains/economy/purchases/` with an opaque server-issued `appUserId` (zero planning data, FR-25).
- **Rejected:** Direct native billing (`expo-iap` / `react-native-iap` + custom Play/Apple verifiers) — zero vendor fee and matches backend Task 12 as originally drafted, but imposes heavy dual-store plumbing, RTDN, and annual forced-upgrade maintenance on a small team.

### 6. Styling & Budget-Android Performance: `StyleSheet` + Memoized `ThemeContext` + `FlashList` + `expo-image`
- **Chosen:** React Native `StyleSheet.create` + memoized `ThemeContext` (`ThemeDefinition` + `ProtectedSafetyTokens` for FR-36) + `@shopify/flash-list` + `expo-image` (Android Glide downsampling) + lightweight tiled paper-grain assets and tinted translucent fallback for live blur on Android < 12 / low-RAM devices.
- **Rationale:** Lowest cold-start memory, zero extra native styling runtime or CSS-interop wrappers, smooth 60fps recycled lists on 3–4 GB RAM Android phones, simplest Jest/RNTL TDD, and clean future path to drop Skia/blur into surface primitives when FR-31–FR-40 ships.
- **Rejected:** `react-native-unistyles` v3 upfront — adds C++ Nitro runtime complexity primarily to optimize live theme-slider scrubbing (FR-35, deferred beyond v1). NativeWind — heavier wrapper overhead and awkward fit for runtime user-chosen colors/textures. Default `FlatList`/`Image` and live blur over scrolling lists — degrades scroll FPS and risks OOM on budget Android devices.

### 7. Camera & Photo Prep Pipeline: `expo-camera` + `expo-image-manipulator`
- **Chosen:** First-party `expo-camera` (Android CameraX) + `expo-image-manipulator` behind `ScanPhotoPipeline` with a lightweight framing overlay and manual crop.
- **Rationale:** Smallest RAM/binary footprint on budget Android devices, zero third-party camera upgrade churn, and fully compatible with future Option 4 on-device VLMs (which operate on the captured still image rather than a live video frame processor).
- **Rejected:** `react-native-vision-camera` upfront — adds a heavier native testing matrix across budget Android handsets for live C++ frame processors not required in v1.

### 8. Swappable Mascot Rendering: `MascotRenderer` Abstraction
- **Chosen:** Render mascot and equipped/previewed accessories through `<MascotRenderer model mode="daily" | "preview" onAssetError />`, defaulting to `LayeredImageMascotRenderer` (`expo-image`).
- **Rationale:** Keeps the artwork authoring choice open (layered PNG/WebP/SVG vs. animated Rive vs. Skia) without leaking asset-format assumptions into Daily View, Wardrobe, or Accessory Preview screens.
- **Rejected:** Hardcoding Rive or Skia before mascot artwork is commissioned — premature dependency and asset lock-in.

### 9. Native Ad Privacy & Diagnostics Hardening
- **Chosen:** Disable AdMob auto-init/preloading in merged `AndroidManifest.xml` (verified in CI), initialize strictly after privacy policy + user opt-in inside quarantined `domains/economy/ads/`, and use a closed-union allowlisted `RedactingLogger` across JS and native crash hooks.
- **Rationale:** Lazy JS imports alone cannot stop native Android initialization providers from preloading ads or emitting telemetry (FR-25), and denylist string-stripping cannot safely sanitize arbitrary exception objects (§6).
- **Rejected:** Global AdMob initialization in `src/app/_layout.tsx` — violates FR-25 privacy boundary for non-opt-in users. Denylist error sanitizers — prone to leaking nested provider payloads, OAuth URLs, or journal text.

### 10. Full TDD & UI Verification Strategy
- **Chosen:** Write red-first tests in Jest + React Native Testing Library + MSW (mocking only narrow native adapter ports) + CI ESLint boundary checks + Maestro E2E flows on Android emulator/device, plus Better Design mobile checks (`get-review-rules`, `check-comprehension` with `surface: "phone"`, and `inspect-spacing` with native hierarchy captures) once UI screens exist.
- **Rationale:** Satisfies `requirements.md` §6 Full TDD with fast headless feedback while exercising real Android permissions, notifications, billing sandboxes, and low-RAM behavior before Play Store release.
- **Rejected:** Snapshot-only or unmocked full-app mocks — brittle and misses real contract, retry, and boundary regressions.

---

## Verification & Full TDD Invariants

Run the standalone locale checks from the project root with `node --experimental-strip-types mobile/tests/ptBR.test.mjs` (Node 22.23). These cover the formatting, copy and capture helpers before Expo integration. Keep native recognition, rendering, TalkBack and notification delivery in the device test plan.

Write failing tests **before** implementation for every approved v1 requirement (**FR-01–FR-30**) plus these critical client invariants:

| Test Scenario / Invariant | Expected Behavior |
| --- | --- |
| Refresh fails during network outage | `expo-secure-store` credentials preserved; user stays signed in |
| Concurrent HTTP `401` responses | Single-flight refresh executed once; bounded replay bound to `sessionGeneration` |
| Multipart scan retry after token expiry | Fresh `FormData` body rebuilt with same `X-Scan-Request-Id` |
| Scan confirmation response dropped | Replays original `Idempotency-Key`; zero duplicate external writes |
| Calendar edited between review & write | `If-Match` `412` → `INTERVENING_CONFLICT`; no overwrite, refreshed side-by-side decision |
| Google account changes during retry | `account_changed: true` quarantines queued ops tied to old connection |
| Google Tasks creation `outcome_unknown` | Requests backend reconciliation only; zero blind re-insertion |
| Rapid task complete → reopen | Serialized per entry; latest desired state survives stale server response |
| DST and UTC−03 / UTC+14 round-trip | Date-only `due_date` and wall-clock `local_scheduled_time` preserved |
| Scan-confirmed paper transcription | Local notification canceled immediately without duplicate entry |
| Android reboot and permission revocation | `local_notification_registry` reconciled with OS schedules; denied state shows Settings path |
| Process death during photo preparation | Cold-start sweep removes orphaned ephemeral cache files & intermediates |
| Economy DB or API unavailable | Every planning flow (FR-01–FR-12) succeeds undisturbed |
| Forged or duplicate ad callback | Zero unauthorized or duplicate credits granted |
| Ad SDK inspected after planning activity | Zero planning-derived data transmitted; SDK not initialized before opt-in |
| Purchase interrupted before verification | Zero spendable credits until verified; exactly one grant after restore/verify |
| Credit granted before consumption failure | RevenueCat settlement retries independently without another credit grant |
| Concurrent accessory unlocks | Economy idempotency key prevents duplicate debit or negative balance |
| Owned accessory during catalog outage | Ownership remains visible from `economy_display_cache` |
| English device, pt-BR text and voice, unavailable Brazilian recognizer | Portuguese UI, locale sent explicitly, manual fallback without loss |
| 04/05/2027 and 03:30 UTC in São Paulo and Manaus | May 4 stays date-only, instant renders on different local days |
| Zero, one and multiple notes or credits, verified BRL 499 centavos | No empty reminder, correct inflections, “R$ 4,99” alongside quantity |
| Unknown error, large type and TalkBack | Portuguese fallback without raw details, labels and critical actions remain accessible |
| Corrupt mascot artwork | Daily falls back cleanly without blocking planning; Preview shows unavailable with no substitution |
| Sensitive sentinel values in exceptions | `RedactingLogger` emits zero secrets, URIs, transcripts, receipts, or journal text |
| ESLint architecture boundary check | CI fails on any `domains/economy` ↔ `domains/planning` import or `ads/` leakage |
| Merged `AndroidManifest.xml` inspection | CI fails if AdMob auto-init/preload providers remain enabled |
