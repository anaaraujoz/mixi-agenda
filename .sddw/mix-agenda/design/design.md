# Design: mix-agenda

## Trace

- **FR-IDs covered:** FR-01, FR-02, FR-03, FR-04, FR-05, FR-06, FR-07, FR-08, FR-09, FR-10, FR-11, FR-12, FR-13, FR-14, FR-15, FR-16, FR-17, FR-18, FR-19, FR-20, FR-21, FR-22, FR-23, FR-24, FR-25, FR-26, FR-27, FR-28, FR-29, FR-30
- **Requirements:** ../requirements.md

### Traceability Matrix

| FR-IDs | Owning Module | Primary Tables / DTO | Key Endpoints | Internal Interfaces |
| --- | --- | --- | --- | --- |
| FR-01 | `scan_pipeline` | `ExtractedPage`, `planner_spreads`, `spread_entries`, `scan_sessions`, `scan_proposals` | `POST /api/v1/scans/photo`, `POST /api/v1/scans/extracted`, `GET /api/v1/scans/{session_id}` | `PhotoIngestGuard`, `VisionExtractor`, `ReconcileAndDiffEngine` |
| FR-02 | `scan_pipeline` | `scan_proposals` | `PATCH /api/v1/scans/{session_id}/proposals/{proposal_id}`, `POST .../discard` | `ReviewSessionService` |
| FR-03 | `scan_pipeline`, `planning_core`, `google_integration` | `sync_operations`, `sync_operation_items`, `planner_entries`, `pending_paper_notes` | `POST /api/v1/scans/{session_id}/confirm`, `GET/POST /api/v1/sync-operations...` | `SyncCommitOrchestrator`, `SyncRecoveryWorker`, `GoogleCalendarGateway`, `GoogleTasksGateway` |
| FR-04 | `scan_pipeline` | `spread_entries`, `scan_proposals`, `sync_operation_items` | `POST /api/v1/scans/{session_id}/exceptions/{proposal_id}/resolve` (`missing_appointment`) | `ReconcileAndDiffEngine`, `SyncCommitOrchestrator`, `GoogleCalendarGateway` |
| FR-05 | `scan_pipeline` | `scan_proposals`, `pending_paper_notes`, `planner_entries` | `POST /api/v1/scans/{session_id}/exceptions/{proposal_id}/resolve` (`uncertain_entry_match`, `uncertain_note_match`) | `ReconcileAndDiffEngine`, `SyncCommitOrchestrator` |
| FR-06 | `scan_pipeline`, `google_integration` | `scan_proposals` (`reviewed_*`), `planner_entries`, `sync_operation_items` | `POST /api/v1/scans/{session_id}/exceptions/{proposal_id}/resolve` (`conflict_present`, `conflict_deleted`) | `ReconcileAndDiffEngine`, `GoogleCalendarGateway` (`If-Match`) |
| FR-07 | `scan_pipeline`, `planning_core` | `user_settings`, `planner_entries` (`reminder_minutes`, `reminder_source`), `scan_proposals` | `GET/PATCH /api/v1/settings`, `PATCH .../proposals/{proposal_id}` | `UserSettingsService`, `ReconcileAndDiffEngine`, `GoogleCalendarGateway` |
| FR-08 | `planning_core`, `google_integration` | `planner_entries`, `pending_paper_notes`, `sync_operations`, `sync_operation_items` | `POST /api/v1/quick-capture/parse`, `POST /api/v1/quick-capture/confirm` | `QuickCaptureService`, `GoogleCalendarGateway`, `GoogleTasksGateway` |
| FR-09 | `planning_core` | `user_settings`, `pending_paper_notes`, `reward_outbox_events` | `GET /api/v1/paper-notes/pending`, `PUT/DELETE /api/v1/paper-notes/{note_id}/reminder`, `POST .../written-down` | `PaperReminderService` (device-local OS schedule sync) |
| FR-10 | `planning_core`, `google_integration` | `planner_entries`, `google_connections`, `sync_operations`, `sync_operation_items` | `GET /api/v1/planning/daily`, `GET /api/v1/planning/weekly`, `GET /api/v1/planning/todos`, `PUT /api/v1/tasks/{entry_id}/completion`, `POST /api/v1/google/sync` | `PlanningViewService`, `GoogleTasksGateway`, `GoogleCalendarGateway` |
| FR-11 | `scan_pipeline`, `google_integration` | `spread_entries`, `scan_sessions`, `scan_proposals`, `sync_operations`, `sync_operation_items` | `POST /scans/{id}/confirm`, `POST .../resolve`, `POST .../abandon`, `GET/POST /sync-operations...` | `ReconcileAndDiffEngine`, `SyncCommitOrchestrator`, `GoogleCalendarGateway` (`If-Match`), `GoogleTasksGateway` (`outcome_unknown`) |
| FR-12 | `planning_core`, `google_integration` | `planner_entries` (`due_date`, `local_scheduled_time`) | `GET /api/v1/planning/*`, `POST /api/v1/google/sync`, `POST /api/v1/scans/{id}/confirm` | `GoogleTasksGateway` (date-only `due` adapter) |
| FR-13 | `mascot_economy` | `mascot_outfits`, `accessories` | `GET /api/v1/economy/mascot` | `MascotProfileService` |
| FR-14 | `mascot_economy` | `mascot_outfits`, `user_accessories` | `PATCH /api/v1/economy/mascot/outfit` | `MascotProfileService` |
| FR-15 | `mascot_economy` | `mascot_outfits`, `user_accessories` | `GET /api/v1/economy/mascot` | `MascotProfileService` |
| FR-16 | All (`planning` / `economy` boundary) | `planning.reward_outbox_events` | Core `/api/v1/*` decoupled from `/api/v1/economy/*` | `OutboxRelay` (async, zero blocking dependency) |
| FR-17 | `mascot_economy` | `credit_wallets`, `credit_ledger` | `GET /api/v1/economy/wallet` | `CreditLedgerService` |
| FR-18 | `mascot_economy` | `credit_ledger`, `processed_reward_events` | `GET /api/v1/economy/rewards/planning` | `CreditLedgerService` |
| FR-19 | `scan_pipeline`, `planning_core`, `mascot_economy` | `reward_outbox_events`, `processed_reward_events`, `credit_ledger`, `credit_wallets` | `POST /scans/{id}/confirm`, `POST .../resolve`, `POST .../written-down`, `GET /economy/rewards/planning` | `OutboxRelay`, `CreditLedgerService` |
| FR-20 | `mascot_economy` | `ad_reward_sessions` | `POST /api/v1/economy/ads/offers`, `POST .../opt-in`, `POST .../events` | `AdRewardService`, `AdPrivacyBoundary` |
| FR-21 | `mascot_economy` | `ad_reward_sessions`, `credit_ledger`, `credit_wallets` | `GET /api/v1/economy/ads/sessions/{id}`, `GET/POST /api/v1/webhooks/ads/{provider}/ssv` | `AdVerificationService`, `CreditLedgerService` |
| FR-22 | `mascot_economy` | `credit_purchases` | `GET /api/v1/economy/purchases/packages`, `POST .../intents`, `POST .../authorize` | `PurchaseVerificationService` |
| FR-23 | `mascot_economy` | `credit_purchases`, `credit_ledger`, `credit_wallets` | `POST .../verify`, `POST .../restore`, `GET .../intents/{id}`, `POST /api/v1/webhooks/billing/{store}` | `PurchaseVerificationService`, `CreditLedgerService` |
| FR-24 | `mascot_economy` | `ad_reward_sessions`, `credit_purchases`, `credit_ledger` | `POST .../ads/sessions/{id}/events`, `webhooks/ads/...`, `purchases/...` | `AdVerificationService`, `PurchaseVerificationService` |
| FR-25 | `mascot_economy` (DB + CI boundary) | `economy.*`, `planning.reward_outbox_events` (zero journal fields) | `/api/v1/economy/ads/*`, `/api/v1/webhooks/ads/*` | `AdPrivacyBoundary` |
| FR-26 | `mascot_economy` | `accessories`, `user_accessories`, `credit_wallets` | `GET /api/v1/economy/accessories` | `AccessoryStoreService` |
| FR-27 | `mascot_economy` | `credit_wallets`, `credit_ledger`, `user_accessories`, `accessories` | `POST /api/v1/economy/accessories/{id}/unlock` | `CreditLedgerService` |
| FR-28 | `mascot_economy` | `user_accessories`, `credit_ledger` | `POST /api/v1/economy/accessories/{id}/unlock` | `CreditLedgerService` |
| FR-29 | `mascot_economy` | `credit_wallets`, `accessories` | `GET /api/v1/economy/accessories`, `POST .../unlock` | `CreditLedgerService` |
| FR-30 | `mascot_economy` | `user_accessories`, `accessories` | `GET /api/v1/economy/accessories/owned` | `AccessoryStoreService` |

**§6 Prohibitions coverage:** Unconfirmed writes / discards / duplicate rescans (`ReconcileAndDiffEngine`, `SyncCommitOrchestrator`); missing appointment / conflict / intervening edit protection (`spread_entries`, `If-Match` ETags); no invented dates / unconfirmed `"Já anotei no papel"` / fake sync success (`ExtractedPage`, `QuickCaptureService`, `sync_operation_items`); Google Tasks date-only boundary (`GoogleTasksGateway`); non-blocking planning vs. economy (`reward_outbox_events`, `OutboxRelay`); ledger integrity / no invalid grants / explicit opt-in & price review (`credit_ledger`, `AdVerificationService`, `PurchaseVerificationService`, `CreditLedgerService`); ad privacy isolation (`AdPrivacyBoundary`, `mixi_economy_role`); transient photo non-retention, explicit cloud-processing consent, no training without separate opt-in, and log/diagnostic redaction (`PhotoIngestGuard`, `ErrorEnvelope`).

---

## Architecture

Mixi runs one **FastAPI modular monolith on Neon Functions** with Neon Postgres in AWS US East (Ohio), `aws-us-east-2`. Four modules share the deployment. Postgres holds durable work for sync recovery, outbox delivery and draft expiry. Neon AI Gateway serves approved open-weight vision models behind `VisionExtractor`.

> **Backend Scope Note:** This design covers the **backend API, persistence, and background workers**. Client-side responsibilities (on-device voice transcription, OS notification scheduling/permissions, daily-view mascot rendering, artwork fallback UI, and ad/purchase checkout UI) are supported via contract-tested API projections here and deferred to a separate mobile client design/taskify pass.

### Neon Ohio deployment

**Scope.** Backend deployment decision for FR-01–FR-30 and §6. Deployment and live-photo approvals are pending. Keep the 13 routers and 47 public method/path pairs, existing JWT and webhook verification, four database roles, pt-BR client and Google contracts. The mobile client receives only the HTTPS API origin for Neon access. It never connects directly to Neon Postgres or AI Gateway. The device prepares photos, transcribes speech and schedules reminders. The server parses quick notes locally. Only photo extraction uses AI Gateway.

- **Runtime.** One `mixi` Function in the [Ohio project](https://neon.com/docs/introduction/regions), with FastAPI ASGI entrypoint `mixi.main:app`, [Python 3.14](https://neon.com/docs/compute/functions/python), Pydantic v2, async HTTP and a locked uv build for Linux arm64. Stage only runtime source and required package files. Pin the CLI and dependencies, and verify native image and database wheels. Use ASGI lifespan for client and pool cleanup. No durable state in memory or local files.
- **Connections.** Bootstrap the migration identity and restricted [SQL roles](https://neon.com/docs/manage/roles) outside the Function. Run Alembic once per deploy with a direct migration DSN. Use distinct TLS [pooled DSNs](https://neon.com/docs/connect/connection-pooling) for planning, economy and relay. Bound connections per role and replica, open lazily, use transaction-local state, release before waiting on the model or Google, and test reconnect after suspension. Never switch runtime roles on a shared connection.
- **Secrets.** [Neon injects owner credentials](https://neon.com/docs/compute/functions/environment-variables) by default. Override **both** `DATABASE_URL` and `DATABASE_URL_UNPOOLED` with restricted branch-local values. Verify effective users and grants before promotion. Runtime code reads only the named role DSNs. Never provide the migration secret. Expose the branch Gateway token only through the scan adapter's configuration. A single process is a shared trust boundary. Enforce module access through composition and import checks, without claiming process isolation.
- **Environments.** Develop and run integration tests against synthetic-only databases. No production data clones or inherited live credentials in CI. Keep schedules, outbound provider calls and real uploads disabled on previews. Check the target branch ID, effective secrets, OAuth redirects, signed callback origins and trigger configuration before enabling a release. Roll back by disabling scans and the schedule, restoring the prior compatible build and configuration, then resuming durable work. Never rewind the ledger or a live schema to undo a deployment.

### Scheduled work on Neon Functions

FR-03, FR-09–FR-12, FR-16, FR-18–FR-19 and §6. Retain the CLI entry points for local tests and operator recovery. In production, a single [schedule trigger](https://neon.com/docs/compute/functions/triggers/overview) posts to `/_internal/maintenance` on the same Function. This operational route sits outside `/api/v1` and the public OpenAPI schema. It accepts no user-selected work or identifiers.

1. Require trusted Neon ingress and the Python SDK's `parse_trigger_delivery`. Check the schedule type, configured trigger ID, branch and target. Neon strips client-supplied trigger headers. Disable the route outside trusted ingress and reject missing, malformed, forged or wrong-trigger requests before DB access. A user JWT or invocation ID alone never authorizes work.
2. Start with `*/15 * * * *` UTC as a recovery sweep. Run bounded, independently timed batches for `SyncRecoveryWorker`, `OutboxRelay` and `DraftCleanupWorker`. Each uses its own transactions and role. Reserve time for each, isolate failures, cap per-run work and defer overflow. No daemon, sleep loop, permanent listener or durable reliance on post-response callbacks. Paper reminders and daily reward boundaries retain their original local-time rules.
3. Dispatch confirmed sync work immediately using the existing durable path. To avoid delaying rewards until the next sweep, the composition root may request a bounded best-effort relay pass after commit. Planning never awaits economy. The sweep alone must recover lost wakeups. Repeated, overlapping, skipped or out-of-order deliveries are normal. Claim due rows under short locks and leases, fence stale completions by claim generation, and reconcile ambiguous external outcomes before retrying.
4. Return empty success after processing or durably deferring work. Return a sanitized, empty retryable failure when the sweep itself cannot run. Trigger history may retain response fragments. Never echo delivery bodies. Measure oldest due age, expired leases, purge lag, duplicate suppression and empty sweeps. Tune cadence against backlog and database wake time, with no synthetic keepalive.

### Photo processing and release conditions

FR-01–FR-07, FR-11–FR-12, FR-16, FR-25 and §6. **Start with live photo handling disabled.** A synthetic fixture exercise may use an isolated test environment. No production inference or real-photo benchmark is authorized merely by selecting a hosting region, buying credits or deploying the code.

- **Privacy evidence.** Document the actual processor chain, processing locations, Brazil-to-US and onward transfers, retention and deletion terms, training restrictions and log settings for each candidate, including any fallback. Review the applicable transfer arrangement before launch. Ohio locates the Function and database. It does not establish where every model runs. [Neon's retention notice](https://neon.com/docs/ai-gateway/data-retention) allows Databricks to store inputs and outputs for up to 30 days for abuse prevention. [Metadata-only Gateway logs](https://neon.com/docs/ai-gateway/logs) do not eliminate this risk.
- **Consent.** Verify binding no-training terms and evidence that no provider retains photos beyond processing/review before enabling the existing consent path. If longer retention is unavoidable, keep the route disabled pending a separately reviewed, explicit retention choice and matching client/server support. No such grant is modeled in v1. Require a current, versioned pt-BR notice covering purpose, recipients, destination and retention before the phone sends bytes. Invalidate stale grants on material changes. Recheck before each dispatch, including fallback. Revocation stops future sends and cannot recall data already delivered. Training and optional local archiving are independent.
- **Ingress.** Prove the hosted request path can pass the entire accepted multipart envelope without disk spooling or payload capture. Instrument app reads, memory bounds and cleanup, and obtain platform evidence for layers app tests cannot inspect. No raw images, encoded copies or prompts in storage, queues, caches, backups, traces, exception reports or logs. Test disabled and revoked paths on native and any configured custom origins. Unverified managed buffering or retention blocks live scanning. Do not substitute an object-store upload.
- **Provider boundary.** Use the branch's trusted `NEON_AI_GATEWAY_BASE_URL` with `/v1/chat/completions` and server-only `NEON_AI_GATEWAY_TOKEN`. Send an inline [image data URL](https://neon.com/docs/ai-gateway/recipes/multimodal-input), fixed pt-BR instructions, schema and minimal anchor context. Bound decoded pixels, encoded request, reply size, output tokens, concurrency and elapsed time. Disable redirects, SDK retries, tools, external image fetches and response caching. Treat text on the page and model output as untrusted data. Assign model ID, schema version and provenance server-side. No model access to history, matching, writes, reward decisions or advertising.

### Model selection and cost controls

FR-01, FR-05, FR-07, FR-11–FR-12, FR-16, FR-25 and §6. These are operational assumptions to measure, separate from the credit wallet in FR-17–FR-29.

- **Candidates for evaluation.** Test [Kimi K3.1 Pro Fast](https://neon.com/ai-gateway) (`kimi-k3-1-pro-fast`) first if still available at zero token price. Compare [GLM 5.3 Flash](https://neon.com/docs/ai-gateway/models/glm-5-3-flash) and [Gemma 3 12B](https://neon.com/docs/ai-gateway/models/gemma-3-12b). Require open weights, image input, approved terms, a verified Ohio deployment path and tested output behavior. Pin explicit IDs by environment. No dynamic cheapest-model routing. Recheck price, availability and terms before enablement and after changes.
- **Evaluation.** Use a versioned, synthetic pt-BR planner set with expected observations and review buckets. Compare date/time and title accuracy, task/appointment classification, reminder extraction, false ready changes, unreadable handling, schema failures, latency and cost per valid page. Require zero fabricated entries on unreadable fixtures, zero unsafe ready changes on ambiguous fixtures and passing FR regression cases. Record reviewed accuracy and latency targets before production selection. Choose the least expensive passing configuration. No assumed winner or guaranteed response time.
- **Bounded fallback.** Default to one attempt with paid fallback off. Only a completed but structurally unusable response can qualify for one separately approved alternative in the same request, within the original deadline, consent and budget. Never merge outputs. Valid partial, uncertain or unreadable results go through normal review. No automatic resend on ambiguous timeout, transport failure, throttling, missing credit, policy rejection or price drift. Reject unsafe output. A failed extraction never masquerades as an empty page or triggers missing-item decisions.
- **Budget.** Track the reported US$150 Launch and US$250 AI Gateway balances independently. Verify eligibility, expiry, current rates and any automatic recharge in Billing. Treat expired or unknown balances as unavailable for budgeting. Even zero-priced models can require Gateway credits. Set explicit per-user and project request bounds, an operator-approved daily/monthly inference ceiling, per-call token limits, alerts and a kill switch. Fail closed on unknown prices or unavailable budget controls. Enforce across replicas before dispatch, independently of provider limits. No automatic top-up, paid upgrade, ad requirement or deduction of Mixi user credits.
- **Measurement.** Use [Gateway log metadata](https://neon.com/docs/ai-gateway/logs) and aggregate counts by allowlisted model, outcome and time window only. Include input/output tokens, calls, fallback rate, unit cost, p50/p95 latency, Function active/waiting time and invocations, Postgres CU-hours, storage, restore history and transfer. No user/session labels, raw exceptions, provider bodies or ad telemetry. Reconcile with [Neon billing](https://neon.com/docs/introduction/plans). Estimate gross cost before credits. For each model, multiply calls by (input tokens × input rate + output tokens × output rate) / 1,000,000. Compare actuals to [Ohio forecast](../../../Mixi-Neon-Ohio.xlsx), including loss of free access and a paid-only case. The workbook's 10% paid share is a sensitivity scenario, never an instruction to resend photos.

### Implementation sequence

| Work | Task owners | Evidence before release |
| --- | --- | --- |
| Runtime and access | [1](tasks/task-1-foundation-migrations-roles-and-ci.md) | Clean arm64 build, branch and role checks, safe defaults |
| Consent and model selection | [2](tasks/task-2-settings-google-oauth-and-gateways.md), [3](tasks/task-3-photo-ingest-and-vision-extractor.md), [4](tasks/task-4-reconcile-and-diff-engine.md) | Versioned grants, synthetic model comparison, deterministic review |
| Scan budgets and recovery | [5](tasks/task-5-scan-review-sessions-and-endpoints.md), [6](tasks/task-6-sync-operations-outbox-and-recovery-worker.md), [10](tasks/task-10-credit-wallet-ledger-and-outbox-relay.md) | Concurrent admission, expiry, safe replay and bounded maintenance |
| Deployment verification | [14](tasks/task-14-e2e-route-inventory-and-fault-isolation.md) | All existing invariants plus separate hosted privacy, performance and billing checks |

### Components

#### Module 1: `scan_pipeline` (Photo-to-Task Hero Pipeline — FR-01–FR-07, FR-11–FR-12, FR-19)
- `PhotoIngestGuard`: verifies active cloud-processing consent (§6), streams upload into a bounded memory-only buffer (no disk spool), validates MIME/size/pixel bounds, strips EXIF/GPS metadata, normalizes orientation, and guarantees buffer release in `finally` blocks — new
- `VisionExtractor` (Protocol) & `ManagedVLMExtractor` (Neon AI Gateway adapter): apply the approved open-weight model policy and validate strict Pydantic v2 `ExtractedPage` observations — new
- `PageSpreadTracker`: resolves candidate physical spreads (`daily` / `weekly`) and loads `spread_entries` history across rescans (FR-01, FR-04) — new
- `LiveStateFetcher`: pulls live Google Calendar events (with `etag` / `remote_state`), Google Tasks, pending quick notes, and in-flight `sync_operation_items` for reconciliation (FR-01, FR-04–FR-06, FR-11) — new
- `ReconcileAndDiffEngine`: pure deterministic 3-way matcher/differ comparing `ExtractedPage` against confirmed per-spread paper snapshots, live Google state, and pending quick notes; partitions findings into omitted unchanged entries plus 4 segregated review buckets (`ready`, `missing_appointments`, `uncertain_matches`, `conflicts`); applies formal FR-07 reminder precedence — new
- `ReviewSessionService`: manages draft `scan_sessions` and editable `scan_proposals`, validates edits/reclassifications (FR-02, FR-07), enforces `revision` and `session_review_revision` checks, and purges unconfirmed draft payloads on abandon/expiry without touching accepted operations (FR-11, §6) — new
- `SyncCommitOrchestrator`: atomically persists `sync_operations` + `sync_operation_items` before external calls, enforces `Idempotency-Key` request-hash binding, executes `ready`-only batch confirm (FR-03) and discriminated individual exception resolutions (FR-04–FR-06), runs `If-Match` Calendar guards (FR-11), clears confirmed `"Já anotei no papel"` notes, and inserts sanitized `reward_outbox_events` on the first `succeeded` qualifying item (FR-16, FR-18–FR-19) — new

#### Module 2: `google_integration` (FR-03, FR-06, FR-07, FR-10–FR-12)
- `GoogleAuthService`: handles PKCE `S256` OAuth2 start/exchange with single-use expiring `state`, envelope-encrypts access/refresh tokens with `encryption_key_id`, enforces `google_account_sub` binding across reconnects, refreshes tokens, and handles revocation (§6) — new
- `GoogleCalendarGateway`: async `httpx` Calendar API v3 adapter supporting client-generated event IDs + `extendedProperties.private`, window/syncToken pulls, `reminders.overrides`, and strict `If-Match` conditional `PATCH`/`DELETE` converting HTTP `412` into `PreconditionFailedError` (FR-03, FR-06–FR-07, FR-11) — new
- `GoogleTasksGateway`: async `httpx` Tasks API v1 date-only adapter (`due` serialized as `YYYY-MM-DDT00:00:00.000Z`, `deadline` untouched, `showCompleted=true&showHidden=true` pulls, automatic HTTP POST retries disabled on `tasks.insert`, `local_scheduled_time` never read/written or cleared per FR-12) — new

#### Module 3: `planning_core` (FR-07–FR-10, FR-12, FR-19)
- `QuickCaptureService`: ephemerally parses natural-language text or client-transcribed voice text into an editable draft without inventing missing dates; on confirm atomically creates `planner_entries`, `pending_paper_notes`, and durable `sync_operations` (FR-08) — new
- `PaperReminderService`: manages pending paper-sync notes, per-note reminder overrides (create/replace/clear), manual `"Já anotei no papel"` confirmation (emitting sanitized `reward_outbox_events`), and provides the authoritative snapshot that clients reconcile into device-local OS notifications (FR-09) — new
- `PlanningViewService`: serves deterministic timezone-bounded daily, weekly, and categorized to-do queries (`overdue`, `upcoming`, `undated`, `completed`), preserving local task times and sync-pending indicators, and handles desired-state task completion/reopening + incremental Google pulls (FR-10, FR-12) — new
- `UserSettingsService`: manages IANA timezone (stored on `core.users`), default appointment reminder (`0..40320` min), daily paper reminder time, and explicit cloud-processing consent lifecycle (FR-07, FR-09, §6) — new
- `SyncRecoveryWorker`: background worker serving all durable `planning.sync_operation_items` (`batch_confirm`, `exception_resolve`, `quick_capture`, `task_status_update`); claims due items with leases, retries `retryable_failure` items, reconciles Calendar `outcome_unknown` creates by client event ID, executes bounded non-inserting reconciliation checks for Tasks `outcome_unknown` creates, and accepts an injectable `ScanConflictRefreshHandler` protocol implemented by `scan_pipeline` for Calendar `412` scan-proposal refreshes (FR-03, FR-10–FR-11) — new

#### Module 4: `mascot_economy` (Strictly Isolated — FR-13–FR-30)
- `MascotProfileService`: returns default/equipped mascot appearance, outfit revision, and artwork status; updates equipped slots strictly from `user_accessories` at zero credit cost (FR-13–FR-15) — new
- `CreditLedgerService`: manages confirmed-only `credit_wallets` and append-only `credit_ledger`, consumes sanitized planning reward events with immutable confirmation-day attribution and monotonic `MAX(local_calendar_date)` timezone guard, and executes the 9-step wallet-locked ownership-first accessory unlock transaction (FR-17–FR-19, FR-27–FR-29) — new
- `AdRewardService` & `AdVerificationService`: manages ad offers, explicit opt-in with locked `accepted_credits` / `accepted_offer_version`, playback lifecycle invalidation on load failure, and cryptographically verified provider SSV callbacks (FR-20–FR-21, FR-24) — new
- `AdPrivacyBoundary`: enforces FR-25 across ad SDK config, request payload allowlists, SSV callbacks, diagnostics, and analytics isolation — new
- `PurchaseVerificationService`: manages durable purchase intents, pre-authorization terms revalidation, server-side App Store / Play Store receipt verification, billing webhooks, and interrupted-purchase restoration (FR-22–FR-24) — new
- `AccessoryStoreService`: serves catalog + preview projections (artwork, ownership, verified price, `price_version`, balance availability, verified shortfall) independently from durable owned-collection retrieval (FR-26, FR-30) — new

#### Cross-Module Relay Worker
- `OutboxRelay`: runs under `mixi_outbox_relay_role`; claims unpublished rows from `planning.reward_outbox_events` with leases, delivers sanitized opaque events to `CreditLedgerService.consume_reward_event` (at-least-once), acknowledges processed events (including zero-credit duplicates), applies exponential backoff on failure, and reclaims expired leases — new

### Data Flow

#### 1. Photo-to-Task Pipeline (Stage 1 → Option 4 Seam → Stage 2 → Safe Sync → Outbox)

```text
[Stage 1 — Cloud v1 (Option 1)]
Mobile (crop/compress)
  ──► PhotoIngestGuard (consent check, memory-only buffer, EXIF strip, release in finally)
  ──► Consent and cost checks → ManagedVLMExtractor → Neon AI Gateway (approved model only)
  ──► Canonical ExtractedPage DTO (no image bytes)
                                        │
[Future On-Device Seam (Option 4)]      ▼
Mobile (on-device VLM) ──► POST /scans/extracted (untrusted validation) ──► ExtractedPage DTO
                                        │
[Stage 2 — Reconciliation & Safe Sync]  ▼
LiveStateFetcher (Google Calendar + Tasks + spread_entries + pending_paper_notes + in-flight ops)
  ──► ReconcileAndDiffEngine (pure 3-way diff; unreadable => empty buckets & zero mutations)
        ├── omitted unchanged (FR-01, FR-11)
        ├── ready bucket (additions, clean edits, completions, clear "Já anotei no papel" matches)
        ├── missing_appointments bucket (FR-04 — excluded from batch confirm)
        ├── uncertain_matches bucket (FR-05 — excluded from batch confirm)
        └── conflicts bucket (FR-06 — side-by-side Paper vs. Google + reviewed_external_etag)
                                        │
                                        ▼
ReviewSessionService (edit / reclassify / discard — FR-02, FR-07; zero writes if abandoned — FR-11)
                                        │
         [1-tap Confirm: ready ONLY]    │    [Individual Resolve: FR-04/05/06]
                                        ▼
SyncCommitOrchestrator (Idempotency-Key + atomic persist of sync_operations & sync_operation_items)
        ├── GoogleCalendarGateway (client event ID on insert; If-Match ETag on PATCH/DELETE; 412 => conflict)
        ├── GoogleTasksGateway (date-only `due`, deadline untouched, no blind POST retry on timeout)
        ├── pending_paper_notes ("Já anotei no papel" clear on confirmed matches)
        └── First succeeded qualifying item ──► INSERT planning.reward_outbox_events (local TX; zero journal fields)
                                                              │
                                         [Async at-least-once — never blocks planning (FR-16)]
                                                              ▼
                                          OutboxRelay ──► economy.CreditLedgerService
```

#### 2. Quick Capture, Device-Local Paper Reminders & Planning Views

```text
Quick Capture (text or client-transcribed voice)
  ──► POST /quick-capture/parse (ephemeral, never invents missing dates)
  ──► User edits draft ──► POST /quick-capture/confirm (Idempotency-Key)
  ──► Atomic TX: planner_entries + pending_paper_notes (pending) + sync_operations/items
  ──► Mobile syncs pending notes & reminder prefs into device-local OS notifications (FR-09)

Planning Views & Two-Way Task Sync (FR-10, FR-12)
  ──► PUT /tasks/{id}/completion ({ is_completed }) ──► durable desired-state item ──► GoogleTasksGateway
  ──► POST /google/sync ──► Calendar syncToken + Tasks (showCompleted=true, showHidden=true)
                            (never overwrites planner_entries.local_scheduled_time)
```

#### 3. Isolated `mascot_economy` Flows (Zero `planning.*` Access)

```text
Rewarded Ad:
  POST /ads/offers ──► POST /ads/sessions/{id}/opt-in (lock accepted_credits & version)
    ──► POST .../events (playback_started | load_failed | cancelled | client_completed => pending verify)
    ──► Provider SSV webhook (signature-verified, opaque session ID only)
    ──► Atomic TX: ad_reward_sessions(confirmed) + credit_ledger + credit_wallets

Credit Purchase:
  GET /purchases/packages ──► POST /purchases/intents (immutable terms)
    ──► POST .../authorize (revalidates terms; 409 TERMS_CHANGED)
    ──► Store checkout ──► POST /verify or /restore or billing webhook (server-side store check)
    ──► Atomic TX: credit_purchases(confirmed) + credit_ledger + credit_wallets

Accessory Unlock (9-step atomic protocol, FR-27–FR-29):
  POST /accessories/{id}/unlock (Idempotency-Key)
    ──► Lock credit_wallets ──► ownership check first ──► price/version check ──► balance check
    ──► Atomic TX: credit_ledger (negative debit) + credit_wallets decrement + user_accessories insert
```

### Security, Privacy & Isolation Boundaries

- **Database schema & role separation:** `core.*`, `planning.*`, and `economy.*` schemas managed by `mixi_migration_role`. Runtime roles follow least privilege:
  - `mixi_planning_role`: read/write `planning.*`, read `core.users`, plus column-scoped `UPDATE (timezone, updated_at) ON core.users`; **no access** to `economy.*`.
  - `mixi_economy_role`: read/write `economy.*`, read `core.users` (including non-journal account `timezone` for FR-18 daily progress / `next_reset_at`, still excluded from ad providers by `AdPrivacyBoundary`); **zero access** to `planning.*`.
  - `mixi_outbox_relay_role`: read/claim/ack **only** `planning.reward_outbox_events` and invoke sanitized event delivery to `economy` — no access to entries, notes, proposals, or Google tokens.
- **Static boundary enforcement:** CI import-linter rule forbids `mascot_economy` from importing `scan_pipeline`, `google_integration`, or `planning_core` (enforces FR-16 and FR-25 structurally).
- **Non-blocking fault isolation (FR-16):** Planning commits only append to `planning.reward_outbox_events` locally; if `economy` or ad/store services are down, every planning flow in FR-01–FR-12 succeeds unaffected.
- **Transient photo handling (§6):** Enforce the hosted ingress and release checks above. Keep preview images on the device, bypass spooled form parsing and clear transient buffers on all exits.
- **Consent separation (§6):** A current cloud grant covers only the validated processing notice. It grants neither extended provider retention nor training.
- **Redaction (§6):** Request bodies, image bytes, extracted journal text, OAuth tokens, payment receipts, and raw provider responses are excluded from application logs, traces, and `ErrorEnvelope` payloads.

---

## Data Models

All evolving status/type columns use **constrained `TEXT` with `CHECK` constraints** rather than rigid PostgreSQL `ENUM` types (stable binary domains may use `BOOLEAN`). All tenant-owned tables expose `UNIQUE (user_id, id)` and use **tenant-qualified composite foreign keys** `FOREIGN KEY (user_id, <ref>_id)` to prevent cross-user references at the database level.

### 1. Canonical Contract DTO (`ExtractedPage` — Option 4 Seam, Pydantic v2)

Never contains raw image bytes. Validated strictly on both `ManagedVLMExtractor` output and untrusted `POST /api/v1/scans/extracted` input. `extractor_source` is assigned **server-side** by endpoint/pipeline, never trusted from client JSON.

- `ExtractedPage`:
  - `schema_version (str)`: semver/version checked against server compatibility list
  - `model_id (str)`: opaque model identifier
  - `extractor_source (cloud_vlm | on_device_vlm)`: server-assigned provenance
  - `readability_status (ok | partial | unreadable)`: `unreadable` forces empty proposals and zero missing-item mutations (FR-01)
  - `readability_reason (str | None)`: safe reason code (e.g., `blurry`, `dark`, `blank`)
  - `spread_hint`: `{ layout_type: daily | weekly | unknown, date_range_start: date | None, date_range_end: date | None }`
  - `entries (list[ExtractedEntry])`: bounded count and string lengths; unique `temp_id` per page
- `ExtractedEntry`:
  - `temp_id (str)`
  - `kind (appointment | task | unknown)`: uncertainty-first classification (never auto-converts timed tasks to appointments — FR-12)
  - `title (str)` (bounded, non-empty)
  - `notes (str | None)` (bounded)
  - `date (date | None)` + `date_evidence (explicit | inferred | ambiguous | absent)`: never invents missing dates (§6)
  - `start_time (time | None)`, `end_time (time | None)`
  - `completion_mark (checked | unchecked | unknown)`
  - `cross_out_mark (present | absent | unknown)`: never directly triggers deletion (FR-04, FR-11)
  - `explicit_reminder_minutes (int | None)`: bounded `0..40320` (FR-07)
  - `confidence (float)`: `CHECK 0.0 <= confidence <= 1.0`
  - `field_confidence (dict[str, float] | None)`: optional per-field scores for smaller on-device VLMs
  - `ambiguity_notes (str | None)`: bounded diagnostic cue for FR-05
  - `source_region ({ x, y, w, h } | None)`: optional normalized coordinates (`0.0..1.0`, relative to cropped/oriented page)

### 2. Schema `core.*`

- `core.users`:
  - `id (uuid PK)`
  - `status (text NOT NULL CHECK IN ('active', 'deleted'))`
  - `timezone (text NOT NULL DEFAULT 'UTC')`: validated IANA timezone (readable by both `mixi_planning_role` and `mixi_economy_role`; column-scoped update grant to `mixi_planning_role` via `UserSettingsService`; excluded from ad providers by `AdPrivacyBoundary`)
  - `created_at (timestamptz NOT NULL)`, `updated_at (timestamptz NOT NULL)`, `deleted_at (timestamptz | None)`

### 3. Schema `planning.*` (FR-01–FR-12, FR-19)

- `planning.user_settings`:
  - `user_id (uuid PK FK -> core.users.id)`
  - *(Account IANA `timezone` is stored on `core.users` and updated atomically through `UserSettingsService` so `mascot_economy` can compute FR-18 daily progress and `next_reset_at` without accessing `planning.*`.)*
  - `default_appointment_reminder_minutes (int NOT NULL DEFAULT 30 CHECK BETWEEN 0 AND 40320)`
  - `daily_paper_reminder_time (time | None)`
  - `cloud_vision_consent_at (timestamptz | None)`, `cloud_vision_consent_version (text | None)`, `cloud_vision_consent_revoked_at (timestamptz | None)`
  - `updated_at (timestamptz NOT NULL)`

- `planning.google_connections`:
  - `id (uuid PK)`, `user_id (uuid NOT NULL FK -> core.users.id)`, `UNIQUE (user_id, id)`
  - `google_account_sub (text NOT NULL)`: prevents silently syncing queued ops to a different reconnected account
  - `encrypted_access_token (bytea NOT NULL)`, `encrypted_refresh_token (bytea NOT NULL)`, `encryption_key_id (text NOT NULL)`: keys live outside DB
  - `token_expires_at (timestamptz NOT NULL)`
  - `primary_calendar_id (text NOT NULL)`, `primary_tasklist_id (text NOT NULL)`
  - `calendar_sync_token (text | None)`, `tasks_last_synced_at (timestamptz | None)`
  - `status (text NOT NULL CHECK IN ('connected', 'reauth_required', 'revoked'))`
  - `created_at`, `updated_at (timestamptz NOT NULL)`

- `planning.oauth_attempts`:
  - `state_hash (text PK)`, `user_id (uuid NOT NULL FK -> core.users.id)`
  - `code_verifier_encrypted (bytea NOT NULL)`, `encryption_key_id (text NOT NULL)`
  - `redirect_uri (text NOT NULL)`, `expires_at (timestamptz NOT NULL)`, `consumed_at (timestamptz | None)`

- `planning.planner_spreads`:
  - `id (uuid PK)`, `user_id (uuid NOT NULL FK -> core.users.id)`, `UNIQUE (user_id, id)`
  - `spread_key (text NOT NULL)`: candidate identity (e.g., `weekly:2026-W52`, `daily:2026-12-22`; treated as candidate match when multiple notebooks could exist)
  - `layout_type (text NOT NULL CHECK IN ('daily', 'weekly'))`
  - `date_start (date NOT NULL)`, `date_end (date NOT NULL)`, `CHECK (date_end >= date_start)`
  - `last_scanned_at (timestamptz | None)`

- `planning.planner_entries`:
  - `id (uuid PK)`, `user_id (uuid NOT NULL FK -> core.users.id)`, `UNIQUE (user_id, id)`
  - `version (int NOT NULL DEFAULT 1)`: optimistic concurrency version
  - `kind (text NOT NULL CHECK IN ('appointment', 'task'))`
  - `title (text NOT NULL CHECK btrim(title) <> '')`, `notes (text | None)`
  - *Appointment scheduling:* `starts_at (timestamptz | None)`, `ends_at (timestamptz | None)`, `entry_timezone (text | None)`, `all_day_start_date (date | None)`, `all_day_end_date (date | None)` (`CHECK` rejects `ends_at < starts_at` and `all_day_end_date < all_day_start_date`)
  - *Task scheduling (FR-12):* `due_date (date | None)`, `local_scheduled_time (time | None)` (local-only; never transmitted to or overwritten by Google Tasks)
  - *Reminder provenance (FR-07):* `reminder_minutes (int | None CHECK BETWEEN 0 AND 40320)`, `reminder_source (text | None CHECK IN ('default', 'handwritten', 'user_override', 'remote_calendar'))`
  - *Completion & source:* `is_completed (bool NOT NULL DEFAULT false)`, `source (text NOT NULL CHECK IN ('scan', 'quick_capture', 'google_import'))`
  - *Connection-scoped external identity:* `google_connection_id (uuid | None)`, `FOREIGN KEY (user_id, google_connection_id) -> google_connections(user_id, id)`, `external_provider (text NOT NULL CHECK IN ('google_calendar', 'google_tasks'))` (consistent with `kind`), `external_collection_id (text | None)`, `external_id (text | None)`, `external_etag (text | None)`, `external_updated_at (timestamptz | None)`
  - Partial `UNIQUE (user_id, google_connection_id, external_provider, external_collection_id, external_id) WHERE external_id IS NOT NULL`
  - `remote_state (text NOT NULL CHECK IN ('present', 'deleted', 'unavailable'))`
  - `last_accepted_digital_snapshot (jsonb | None)`
  - `sync_state (text NOT NULL CHECK IN ('synced', 'pending_push', 'sync_failed', 'deleted_locally', 'tombstoned'))`
  - `created_at`, `updated_at (timestamptz NOT NULL)`

- `planning.spread_entries` (many-to-many paper identity — supports entries appearing on both daily & weekly spreads or moving across weeks):
  - `user_id (uuid NOT NULL)`, `spread_id (uuid NOT NULL)`, `planner_entry_id (uuid NOT NULL)`
  - `PRIMARY KEY (user_id, spread_id, planner_entry_id)`
  - Tenant FKs `(user_id, spread_id) -> planner_spreads(user_id, id)` and `(user_id, planner_entry_id) -> planner_entries(user_id, id)`
  - `last_confirmed_paper_snapshot (jsonb | None)`: per-spread baseline for 3-way diffing
  - `last_seen_scan_id (uuid | None)`
  - `association_status (text NOT NULL CHECK IN ('active', 'retired'))`: preserved as `active` when user selects **Keep** on FR-04 so future rescans re-flag the absence; marked `retired` on removal with tombstone retention

- `planning.pending_paper_notes`:
  - `id (uuid PK)`, `user_id (uuid NOT NULL)`, `UNIQUE (user_id, id)`
  - `planner_entry_id (uuid NOT NULL)`, `UNIQUE (user_id, planner_entry_id)`, FK `(user_id, planner_entry_id) -> planner_entries(user_id, id)`
  - `status (text NOT NULL CHECK IN ('pending', 'written_down'))`
  - `reminder_override_at (timestamptz | None)`: one-shot override time; unconfirmed notes carry over into daily digest
  - `written_down_at (timestamptz | None)`, `written_down_via (text | None CHECK IN ('manual', 'scan'))`
  - `CHECK` enforces `written_down_at` and `written_down_via` are both `NULL` when `status = 'pending'` and both `NOT NULL` when `status = 'written_down'`

- `planning.scan_sessions`:
  - `id (uuid PK)`, `user_id (uuid NOT NULL FK -> core.users.id)`, `UNIQUE (user_id, id)`
  - `request_id (text | None)`, partial `UNIQUE (user_id, request_id) WHERE request_id IS NOT NULL`. A supplied ID identifies one immutable upload attempt. A repeated POST with the same ID resumes that session and ignores the replacement body. Without an ID, each submission is distinct.
  - `spread_id (uuid | None)`, FK `(user_id, spread_id) -> planner_spreads(user_id, id)`
  - `extractor_source (text NOT NULL CHECK IN ('cloud_vlm', 'on_device_vlm'))`, `schema_version (text NOT NULL)`
  - `readability_status (text | None CHECK IN ('ok', 'partial', 'unreadable'))`: null until a validated observation exists. Require a value for reviewable and unreadable sessions. No placeholder may trigger reconciliation.
  - `status (text NOT NULL CHECK IN ('processing', 'review_ready', 'unreadable', 'partially_confirmed', 'completed', 'abandoned', 'failed', 'expired'))`
  - `session_review_revision (int NOT NULL DEFAULT 1)`
  - `extracted_page_json (jsonb | None)`: purged on abandon/completion/draft TTL independently of `sync_operation_items` (no server-stored raw photo in v1)
  - `created_at (timestamptz NOT NULL)`, `confirmed_at (timestamptz | None)`, `draft_expires_at (timestamptz NOT NULL)`
  - Partial index on `(created_at, user_id) WHERE extractor_source = 'cloud_vlm'` for project and per-user admission counts. Count failures too. Draft cleanup preserves the minimal accounting metadata through the budget and replay windows.

- `planning.scan_proposals`:
  - `id (uuid PK)`, `user_id (uuid NOT NULL)`, `UNIQUE (user_id, id)`
  - `scan_session_id (uuid NOT NULL)`, FK `(user_id, scan_session_id) -> scan_sessions(user_id, id)` (no cascade deletion of accepted `sync_operation_items`)
  - `revision (int NOT NULL DEFAULT 1)`
  - `source_entry_temp_id (text | None)`
  - `bucket (text NOT NULL CHECK IN ('ready', 'missing_appointment', 'uncertain_match', 'conflict'))`
  - `detection_kind (text NOT NULL CHECK IN ('addition', 'update', 'completion', 'missing_appointment', 'uncertain_entry_match', 'uncertain_note_match', 'conflict_present', 'conflict_deleted', 'remote_unavailable', 'written_down_match'))`
  - `review_status (text NOT NULL CHECK IN ('pending', 'confirmed', 'discarded', 'kept'))`
  - `user_decision (text | None CHECK IN ('apply', 'keep', 'remove_missing', 'accept_match', 'confirm_written_down', 'create_separately', 'discard', 'use_paper', 'keep_google', 'custom_edit', 'recreate', 'keep_deleted', 'refresh', 'defer'))`
  - `target_entry_id (uuid | None)`, FK `(user_id, target_entry_id) -> planner_entries(user_id, id)`
  - `target_paper_note_id (uuid | None)`, FK `(user_id, target_paper_note_id) -> pending_paper_notes(user_id, id)`
  - `candidate_ids_json (jsonb | None)`: candidate entry/note IDs for FR-05 selection
  - `proposed_payload (jsonb NOT NULL)`: discriminated typed edit state
  - `reviewed_google_snapshot (jsonb | None)`, `reviewed_external_etag (text | None)`, `reviewed_remote_state (text | None CHECK IN ('present', 'deleted', 'unavailable'))`
  - `confidence (float | None CHECK BETWEEN 0.0 AND 1.0)`, `match_reason (text | None)`

- `planning.sync_operations`:
  - `id (uuid PK)`, `user_id (uuid NOT NULL FK -> core.users.id)`, `UNIQUE (user_id, id)`
  - `idempotency_key (text NOT NULL)`, `operation_type (text NOT NULL CHECK IN ('batch_confirm', 'exception_resolve', 'quick_capture', 'task_status_update'))`
  - `UNIQUE (user_id, operation_type, idempotency_key)`
  - `request_fingerprint (text NOT NULL)`: canonical SHA-256 hash of request body
  - `scan_session_id (uuid | None)`, FK `(user_id, scan_session_id) -> scan_sessions(user_id, id)`
  - `status (text NOT NULL CHECK IN ('in_progress', 'succeeded', 'partial_failure', 'failed'))`
  - `response_snapshot_json (jsonb | None)`
  - `created_at`, `updated_at (timestamptz NOT NULL)`

- `planning.sync_operation_items` (durable per-item effects — survives `scan_sessions` draft purge):
  - `id (uuid PK)`, `user_id (uuid NOT NULL)`, `UNIQUE (user_id, id)`
  - `operation_id (uuid NOT NULL)`, FK `(user_id, operation_id) -> sync_operations(user_id, id)`
  - `proposal_id (uuid | None)`, `proposal_revision (int | None)`, `scan_session_id (uuid | None)`
  - `planner_entry_id (uuid NOT NULL)`, FK `(user_id, planner_entry_id) -> planner_entries(user_id, id)`
  - `google_connection_id (uuid | None)`, FK `(user_id, google_connection_id) -> google_connections(user_id, id)`
  - `effect_type (text NOT NULL CHECK IN ('create_event', 'update_event', 'delete_event', 'recreate_event', 'create_task', 'update_task', 'set_task_completed', 'mark_written_down'))`
  - `qualifies_for_scan_reward (bool NOT NULL DEFAULT false)`
  - `item_idempotency_key (text NOT NULL)`, `UNIQUE (user_id, item_idempotency_key)`
  - `client_calendar_event_id (text | None)`: pre-persisted provider-compatible event ID for Calendar inserts
  - `confirmed_payload (jsonb NOT NULL)`: immutable confirmed intent
  - `confirmed_at (timestamptz NOT NULL)`, `confirmed_timezone (text NOT NULL)`, `confirmed_local_date (date NOT NULL)`: immutable attribution frozen at confirmation
  - `expected_entry_version (int NOT NULL)`, `expected_external_etag (text | None)`
  - `status (text NOT NULL CHECK IN ('queued', 'executing', 'succeeded', 'retryable_failure', 'outcome_unknown', 'blocked_auth', 'conflict'))`
  - `external_result_id (text | None)`, `attempt_count (int NOT NULL DEFAULT 0)`, `next_retry_at (timestamptz | None)`, `lease_expires_at (timestamptz | None)`, `last_error_code (text | None)`

- `planning.reward_outbox_events` (sanitized bridge — **zero journal content, titles, dates of appointments, or photos**):
  - `id (uuid PK)`
  - `user_id (uuid NOT NULL FK -> core.users.id)`
  - `reward_type (text NOT NULL CHECK IN ('qualifying_scan', 'note_written_down'))`
  - `source_dedup_key (text NOT NULL UNIQUE)`: e.g. `scan:<scan_session_id>:qualifying_scan` or `note:<pending_note_id>:note_written_down`
  - `occurred_at (timestamptz NOT NULL)`: server UTC timestamp frozen at qualification
  - `eligibility_timezone (text NOT NULL)`: account IANA timezone at original confirmation
  - `local_calendar_date (date NOT NULL)`: immutable local day for FR-18/FR-19
  - `attempt_count (int NOT NULL DEFAULT 0)`, `next_retry_at (timestamptz | None)`, `lease_expires_at (timestamptz | None)`
  - `acknowledged_at (timestamptz | None)`

### 4. Schema `economy.*` (FR-13–FR-30 — zero `planning.*` privileges)

- `economy.credit_wallets`:
  - `user_id (uuid PK FK -> core.users.id)`
  - `available_balance (int NOT NULL DEFAULT 0 CHECK (available_balance >= 0))`: confirmed credits only (FR-17)
  - `updated_at (timestamptz NOT NULL)`

- `economy.credit_ledger` (append-only confirmed postings only — pending verification lives in source tables):
  - `id (uuid PK)`, `user_id (uuid NOT NULL FK -> core.users.id)`, `UNIQUE (user_id, id)`
  - `idempotency_key (text NOT NULL UNIQUE)`
  - `entry_type (text NOT NULL CHECK IN ('reward_scan', 'reward_written_down', 'reward_ad', 'purchase', 'unlock_debit'))`
  - `amount (int NOT NULL)`: `CHECK` enforces `amount = 5` for `reward_scan` / `reward_written_down`, `amount > 0` for `reward_ad` / `purchase`, `amount < 0` for `unlock_debit`
  - `local_calendar_date (date | None)`: `CHECK` enforces `NOT NULL` for planning rewards
  - `reference_id (text | None)` (opaque source ID)
  - `created_at (timestamptz NOT NULL)`
  - Partial `UNIQUE (user_id, entry_type, local_calendar_date) WHERE entry_type IN ('reward_scan', 'reward_written_down')` (DB-enforces FR-18/FR-19 once-per-day cap)

- `economy.idempotency_records` (durable request-hash binding & response replay for economy mutations):
  - `user_id (uuid NOT NULL FK -> core.users.id)`, `operation_type (text NOT NULL CHECK IN ('accessory_unlock'))`, `idempotency_key (text NOT NULL)`
  - `PRIMARY KEY (user_id, operation_type, idempotency_key)`
  - `request_fingerprint (text NOT NULL)`: canonical SHA-256 hash of request body
  - `status (text NOT NULL CHECK IN ('in_progress', 'completed'))`
  - `response_status_code (int | None)`, `response_snapshot_json (jsonb | None)`
  - `created_at (timestamptz NOT NULL)`, `updated_at (timestamptz NOT NULL)`

- `economy.processed_reward_events` (durable consumer deduplication — acknowledges zero-credit duplicates cleanly):
  - `event_id (uuid PK)`
  - `user_id (uuid NOT NULL FK -> core.users.id)`
  - `outcome (text NOT NULL CHECK IN ('credited', 'cap_reached', 'timezone_guard_skipped', 'duplicate_ignored'))`
  - `ledger_entry_id (uuid | None)`, FK `(user_id, ledger_entry_id) -> credit_ledger(user_id, id)`
  - `processed_at (timestamptz NOT NULL)`

- `economy.ad_reward_sessions` (strict FR-25 allowlist — opaque IDs only):
  - `id (uuid PK)`, `user_id (uuid NOT NULL FK -> core.users.id)`, `UNIQUE (user_id, id)`
  - `offered_credits (int NOT NULL CHECK (offered_credits > 0))`, `offer_version (text NOT NULL)`, `offer_expires_at (timestamptz NOT NULL)`
  - `accepted_credits (int | None CHECK (accepted_credits > 0))`, `accepted_offer_version (text | None)`, `opted_in_at (timestamptz | None)`, `playback_started_at (timestamptz | None)`
  - `status (text NOT NULL CHECK IN ('offered', 'opted_in', 'playing', 'completed_pending_verify', 'confirmed', 'cancelled', 'failed', 'expired'))`
  - `provider_completion_id (text | None)`, partial `UNIQUE (provider_completion_id) WHERE provider_completion_id IS NOT NULL`
  - `ledger_entry_id (uuid | None)`, `UNIQUE (ledger_entry_id)`, FK `(user_id, ledger_entry_id) -> credit_ledger(user_id, id)`

- `economy.credit_purchases`:
  - `id (uuid PK)`, `user_id (uuid NOT NULL FK -> core.users.id)`, `UNIQUE (user_id, id)`
  - `store_platform (text NOT NULL CHECK IN ('apple_app_store', 'google_play'))`
  - `store_environment (text NOT NULL CHECK IN ('production', 'sandbox'))`
  - `store_product_id (text NOT NULL)`, `store_transaction_id (text | None)`
  - Partial `UNIQUE (store_platform, store_environment, store_transaction_id) WHERE store_transaction_id IS NOT NULL`
  - `package_id (text NOT NULL)`, `credit_quantity (int NOT NULL CHECK (credit_quantity > 0))`
  - `price_amount_minor (int NOT NULL CHECK (price_amount_minor >= 0))`, `currency (text NOT NULL)`, `terms_version (text NOT NULL)`, `intent_expires_at (timestamptz NOT NULL)`
  - `authorized_at (timestamptz | None)`
  - `status (text NOT NULL CHECK IN ('previewed', 'authorized_pending_verify', 'confirmed', 'declined', 'cancelled'))`
  - `ledger_entry_id (uuid | None)`, `UNIQUE (ledger_entry_id)`, FK `(user_id, ledger_entry_id) -> credit_ledger(user_id, id)`

- `economy.accessories`:
  - `id (uuid PK)`, `slug (text NOT NULL UNIQUE)`, `display_name (text NOT NULL)`
  - `slot (text NOT NULL CHECK (btrim(slot) <> ''))`, `UNIQUE (id, slot)`
  - `credit_price (int NOT NULL CHECK (credit_price >= 0))`, `price_version (int NOT NULL DEFAULT 1)`
  - `asset_key (text NOT NULL)`, `asset_url (text NOT NULL)`
  - `is_purchasable (bool NOT NULL DEFAULT true)`: retired accessories remain readable for existing owners (FR-30)

- `economy.user_accessories`:
  - `user_id (uuid NOT NULL FK -> core.users.id)`, `accessory_id (uuid NOT NULL)`, `slot (text NOT NULL)`
  - `PRIMARY KEY (user_id, accessory_id)`, `UNIQUE (user_id, accessory_id, slot)`
  - Composite FK `(accessory_id, slot) -> economy.accessories(id, slot)`
  - `ledger_entry_id (uuid | None)` (nullable only for zero-credit promotional items if ever added), partial `UNIQUE (ledger_entry_id) WHERE ledger_entry_id IS NOT NULL`, FK `(user_id, ledger_entry_id) -> credit_ledger(user_id, id)`
  - `unlocked_at (timestamptz NOT NULL)`

- `economy.mascot_outfits`:
  - `user_id (uuid NOT NULL FK -> core.users.id)`, `slot (text NOT NULL)`, `accessory_id (uuid NOT NULL)`
  - `PRIMARY KEY (user_id, slot)`
  - Composite FK `(user_id, accessory_id, slot) -> economy.user_accessories(user_id, accessory_id, slot)` (DB-guarantees ownership AND matching slot)
  - `updated_at (timestamptz NOT NULL)`

### 5. Key Indexes, Migrations & Rollback Strategy

- **Key indexes:** `planner_entries(user_id, starts_at)`, `planner_entries(user_id, due_date, is_completed)`, `spread_entries(user_id, spread_id, association_status)`, `pending_paper_notes(user_id, status)`, `scan_sessions(created_at, user_id) WHERE extractor_source = 'cloud_vlm'` (bounded admission counts), `scan_proposals(user_id, scan_session_id, bucket, review_status)`, `sync_operation_items(status, next_retry_at, lease_expires_at)`, `reward_outbox_events(next_retry_at, lease_expires_at) WHERE acknowledged_at IS NULL`, `credit_ledger(user_id, entry_type, local_calendar_date DESC)` (supports monotonic timezone check).
- **Alembic migrations:** Bootstrap `mixi_migration_role` before 001. Provision restricted logins separately and apply their schema grants in 003. Never require a true Postgres superuser in the Function.
  1. `001_create_core_and_planning_schema`
  2. `002_create_economy_schema`
  3. `003_configure_least_privilege_roles` (grants by `mixi_migration_role` to `mixi_planning_role`, `mixi_economy_role`, `mixi_outbox_relay_role`)
- **Rollback strategy:** Deterministic `downgrade()` (`003 → 002 → 001`) for greenfield environments; post-launch schema changes strictly use expand-and-contract (additive nullable columns → backfill → constraints) and preserve `economy.credit_ledger` and `economy.user_accessories` history.
- **Note on paper-sync reminders:** Per Design Decision 8, v1 schedules paper-sync reminders via device-local OS notifications synced from `planning.user_settings` and `planning.pending_paper_notes`; no server push-delivery table is required.

---

## Interface Contracts

### Shared Cross-Cutting Contracts

#### Brazilian Portuguese at the API boundary (FR-01–FR-30)

- Keep endpoints, enum values, machine codes, identifiers and canonical request hashes independent of display copy. Serve safe pt-BR summaries and field messages from `shared/pt_br.py` by code, with a generic fallback. Never interpolate provider exceptions, input or journal data. Store pt-BR accessory names in the existing `display_name` field. Preserve the verified package currency and integer minor amount (e.g. `BRL`, `499`).
- For FR-01–FR-07 and FR-11–FR-12, apply the static `scan_pipeline/pt_br.py` instructions to the managed extractor. Supply only the approved image and anchor context. Interpret Portuguese weekday abbreviations, day-first dates and handwritten times/reminders. Preserve spelling. Ambiguous evidence requires review, never a guessed US date or an automatic write. Compare canonically equivalent Unicode for matching without changing stored text or merging different names based on accent removal.
- For FR-08, `QuickCaptureService` passes validated `pt-BR`, an offset-aware `reference_time`, the account IANA timezone and reminder setting to `planning_core/pt_br.py`. Resolve relative expressions in that zone, including across midnight. A named weekday with “próxima” means the next occurrence strictly after today. Numeric dates need a reliable year. Invalid or unresolved schedules return `parsed: false` with a safe reason for correction. Preserve undated tasks. Propose appointment starts with offset, zone and reminder, leaving unspecified details editable. Keep local task times separate from ISO dates.
- An account's timezone is independent of language. Use settings for day boundaries and reward attribution (FR-09–FR-10, FR-18–FR-19). The database UTC default is a bootstrap value. Never infer a single Brazilian offset from `pt-BR`.

#### Protocol

- **Authentication:** Bearer JWT on all `/api/v1/*` endpoints (except signed provider webhooks under `/api/v1/webhooks/*`). HTTP **`401`** is reserved exclusively for invalid/expired Mixi JWTs; Google OAuth expiration surfaces as `status: "blocked_auth"` with `error_code: "GOOGLE_REAUTH_REQUIRED"` inside operation responses (FR-03).
- **Error Envelope (`ErrorEnvelope`):**
  ```json
  {
    "code": "VALIDATION_ERROR",
    "message": "Confira os campos indicados.",
    "field_errors": [{ "field": "end_time", "code": "END_BEFORE_START", "message": "O término deve ser depois do início." }],
    "retryable": false,
    "operation_id": "uuid-or-null",
    "recovery_actions": []
  }
  ```
  Never leaks raw provider payloads, credentials, payment receipts, or journal content (§6).
- **`Idempotency-Key` Contract** (scoped by `(user_id, operation_type)` with canonical SHA-256 request hash persisted before dispatch; planning mutations persist state in `planning.sync_operations` and economy mutations persist state in `economy.idempotency_records`):
  - Same key, same hash, executing → `202 Accepted` with existing `operation_id`
  - Same key, same hash, completed → replay recorded durable response
  - Same key, different hash → `409 IDEMPOTENCY_KEY_REUSED`
  - Different key, already-claimed proposal → `409 PROPOSAL_ALREADY_CLAIMED` (or existing operation)
  - Different key, already-owned accessory → `200 OK` owned status without debit (FR-28)
  - Dropped response after commit → client polls `GET /api/v1/sync-operations/{id}` or replays key to recover durable result

### API Endpoints (shared)

#### 1. Photo-to-Task Pipeline (FR-01–FR-07, FR-11–FR-12, §6)

- `POST /api/v1/scans/photo`: Stage 1 (Cloud VLM) + Stage 2 reconciliation
  - Authenticate, verify current consent and check for an existing request before reading the body. Only a new, validated upload reserves a `processing` row under a short transaction before inference. Release the connection while awaiting the provider. A concurrent duplicate returns the existing state. A new request finishes inline. Never return `202` for work that requires an unowned transient buffer.
  - A retry gets `202` while the owner is running or the current review once ready. Failure, expiration or abandonment cannot trigger another inference for that ID. Replay of a closed session returns `409 SESSION_EXPIRED` for a discarded or expired draft, `409 ALREADY_FINALIZED` for a completed session, or `502 UPSTREAM_UNAVAILABLE` for a failed upload. For partially confirmed scans, return `409 ALREADY_FINALIZED` and resume the surviving review via the known session ID. Never dispatch from a maintenance trigger.
  - Headers: optional `X-Scan-Request-Id` (enables resumable status check on client timeout)
  - Input: bounded memory-only `multipart/form-data` (`image`: `image/jpeg` or `image/webp` ≤ 8 MB, no disk spool; optional `spread_hint: { layout_type?, reference_date? }`)
  - Output: `201 Created` `{ scan_session_id, status: "review_ready" | "unreadable", session_review_revision, readability_status, spread, buckets: { ready[], missing_appointments[], uncertain_matches[], conflicts[] }, unchanged_count, summary_code }` (or `202 Accepted` `{ scan_session_id, status: "processing" }`; if interrupted pre-extraction, session becomes `failed` and requires photo resubmission under non-retention policy)
  - Errors: `400 INVALID_IMAGE`, `401`, `403 CLOUD_CONSENT_REQUIRED`, `409 SESSION_EXPIRED | ALREADY_FINALIZED`, `413 IMAGE_TOO_LARGE`, `422 INVALID_SPREAD_HINT`, `502/504 UPSTREAM_UNAVAILABLE`. Use the existing safe upstream envelope for disabled or unavailable inference, with no automatic replay. Distinguish this from a valid unreadable result.
- `POST /api/v1/scans/extracted`: Stage 2 only (future Option 4 on-device VLM seam)
  - Input: canonical `ExtractedPage` JSON (validated as untrusted; server sets `extractor_source = "on_device_vlm"` and rejects injected IDs, buckets, reward flags, or remote links)
  - Output: same `201 Created` review payload as `POST /api/v1/scans/photo`
  - Errors: `422 UNSUPPORTED_SCHEMA_VERSION | VALIDATION_ERROR`
- `GET /api/v1/scans/{session_id}`: resume or inspect scan review state
  - Output: `200 OK` `{ scan_session_id, status, session_review_revision, readability_status, spread, buckets, unchanged_count }`. For `processing` or `failed` before extraction, readability and spread are null and buckets empty. Clients must check status before interpreting the result.
  - Errors: `404 NOT_FOUND`
- `PATCH /api/v1/scans/{session_id}/proposals/{proposal_id}`: edit or reclassify draft proposal (FR-02, FR-07)
  - Input: `{ expected_revision }` plus discriminated `AppointmentEdit` (`title`, `notes`, `starts_at`, `ends_at`, `time_zone`, `reminder_minutes` `0..40320`) or `TaskEdit` (`title`, `notes`, `due_date?`, `local_scheduled_time?`, `is_completed`), with explicit clear-vs-omit semantics. Reclassification preserves compatible fields and never silently alters/deletes an existing remote item.
  - Output: `200 OK` refreshed proposal `{ proposal, revision, session_review_revision, bucket }`
  - Errors: `404 NOT_FOUND`, `409 STALE_REVISION | ALREADY_FINALIZED`, `422 VALIDATION_ERROR` (`field_errors[]`)
- `POST /api/v1/scans/{session_id}/proposals/{proposal_id}/discard`: discard draft proposal (FR-02, FR-11)
  - Input: `{ expected_revision }`
  - Output: `200 OK` `{ proposal_id, review_status: "discarded", session_review_revision, remaining_ready_count }`
  - Errors: `404 NOT_FOUND`, `409 STALE_REVISION | ALREADY_FINALIZED`
- `POST /api/v1/scans/{session_id}/confirm`: one-tap batch confirm of `ready` bucket ONLY (FR-03, FR-11, FR-16)
  - Headers: `Idempotency-Key` (required)
  - Input: `{ expected_session_review_revision, proposal_revisions: [{ proposal_id, revision }] }`
  - Output: `200 OK` (terminal) or `202 Accepted` (executing) `{ operation_id, status: "in_progress" | "succeeded" | "partial_failure" | "failed", items: [{ item_id, proposal_id, planner_entry_id, provider, status, action_required?, retryable, error_code? }], intervening_conflicts[] }`
  - Errors: `400 NO_READY_CHANGES` (zero external writes), `404 NOT_FOUND`, `409 STALE_REVISION | SESSION_EXPIRED | PROPOSAL_ALREADY_CLAIMED | IDEMPOTENCY_KEY_REUSED`
- `POST /api/v1/scans/{session_id}/exceptions/{proposal_id}/resolve`: individual exception resolution (FR-04–FR-06, FR-11)
  - Headers: `Idempotency-Key` (required)
  - Input: `{ expected_revision }` + discriminated union by `detection_kind`:
    - `missing_appointment`: `keep | remove_missing`
    - `uncertain_entry_match`: `accept_match(candidate_entry_id) | create_separately(edited_payload) | discard`
    - `uncertain_note_match`: `confirm_written_down(candidate_note_id) | create_separately(edited_payload) | discard`
    - `conflict_present`: `use_paper | keep_google | custom_edit(edited_payload)` (sends `If-Match: reviewed_external_etag`)
    - `conflict_deleted`: `recreate(edited_payload?) | keep_deleted`
    - `remote_unavailable`: `refresh | defer`
  - Output: `200 OK` or `202 Accepted` operation result with updated `proposal` / `planner_entry`
  - Errors: `404 NOT_FOUND`, `409 STALE_REVISION | INTERVENING_CONFLICT | IDEMPOTENCY_KEY_REUSED`, `422 INVALID_DECISION | VALIDATION_ERROR`
- `POST /api/v1/scans/{session_id}/abandon`: abandon review with zero writes and purge draft extraction payload (FR-11, §6)
  - Input: empty
  - Output: `204 No Content` (preserves any previously accepted `sync_operations`)
  - Errors: `404 NOT_FOUND`
- `GET /api/v1/sync-operations`: list outstanding/recent sync operations
  - Output: `200 OK` `{ operations[] }`
- `GET /api/v1/sync-operations/{operation_id}`: inspect per-item statuses and required recovery actions
  - Output: `200 OK` operation detail with `items[]`
  - Errors: `404 NOT_FOUND`
- `POST /api/v1/sync-operations/{operation_id}/retry`: retry non-succeeded items safely (FR-03, FR-10)
  - Input: `{ item_ids?: uuid[] }` (reconciles `outcome_unknown` items instead of blind re-insert)
  - Output: `200 OK` or `202 Accepted` updated operation summary
  - Errors: `404 NOT_FOUND`, `409 NO_RETRYABLE_ITEMS`

#### 2. Quick Capture, Paper Reminders, Planning Views, Settings & Google OAuth (FR-07–FR-10, FR-12)

- `POST /api/v1/quick-capture/parse`: ephemeral NL text / client-transcribed voice parse (FR-08)
  - Input: `{ text, capture_source: "text" | "voice_transcript", locale: "pt-BR", reference_time, timezone }`
  - Output: `200 OK` `{ parsed: bool, draft?: AppointmentDraft | TaskDraft, failure_reason? }` (never invents missing dates; zero writes)
  - Errors: `422 VALIDATION_ERROR`
- `POST /api/v1/quick-capture/confirm`: persist confirmed quick capture (FR-08)
  - Headers: `Idempotency-Key` (required)
  - Input: `{ draft: AppointmentDraft | TaskDraft }`
  - Output: `201 Created` `{ planner_entry, pending_paper_note, operation_id, sync_status }`
  - Errors: `409 IDEMPOTENCY_KEY_REUSED`, `422 VALIDATION_ERROR`
- `GET /api/v1/paper-notes/pending`: list pending paper-sync notes (FR-09)
  - Output: `200 OK` `{ daily_reminder_time, timezone, notes[] }`
- `PUT /api/v1/paper-notes/{note_id}/reminder`: create/replace one-shot per-note override (FR-09)
  - Input: `{ reminder_override_at }`
  - Output: `200 OK` updated note
  - Errors: `404 NOT_FOUND`, `422 VALIDATION_ERROR`
- `DELETE /api/v1/paper-notes/{note_id}/reminder`: clear per-note override (reverts to daily reminder — FR-09)
  - Output: `200 OK` updated note
  - Errors: `404 NOT_FOUND`
- `POST /api/v1/paper-notes/{note_id}/written-down`: manually confirm transcription (FR-09, FR-19)
  - Headers: `Idempotency-Key` (required)
  - Output: `200 OK` `{ note_id, status: "written_down", written_down_via: "manual" }` (appends sanitized outbox event)
  - Errors: `404 NOT_FOUND`
- `GET /api/v1/planning/daily?date=YYYY-MM-DD`: daily schedule + tasks (FR-10, FR-12)
  - Output: `200 OK` `{ date, timezone, appointments[], tasks[], sync_pending_count }`
- `GET /api/v1/planning/weekly?start_date=YYYY-MM-DD`: 7-day calendar window (FR-10, FR-12)
  - Output: `200 OK` `{ start_date, end_date, timezone, days[] }`
- `GET /api/v1/planning/todos`: categorized to-do list (FR-10, FR-12)
  - Output: `200 OK` `{ overdue[], upcoming[], undated[], completed[] }` (preserves `local_scheduled_time` and `sync_state`)
- `PUT /api/v1/tasks/{entry_id}/completion`: desired-state completion/reopening (FR-10)
  - Headers: `Idempotency-Key` (required)
  - Input: `{ is_completed: bool }`
  - Output: `200 OK` or `202 Accepted` `{ entry_id, is_completed, sync_state, operation_id }`
  - Errors: `404 NOT_FOUND`, `409 IDEMPOTENCY_KEY_REUSED`
- `POST /api/v1/google/sync`: incremental pull (Calendar `syncToken` + Tasks `showCompleted=true&showHidden=true`; preserves `local_scheduled_time` — FR-10, FR-12)
  - Output: `200 OK` `{ calendar_updated, tasks_updated, sync_status }`
  - Errors: `409 GOOGLE_REAUTH_REQUIRED`
- `GET /api/v1/settings` & `PATCH /api/v1/settings`: consent is active only for the current pt-BR notice version. A grant carries the version actually displayed. Revocation always works. Settings include timezone, `default_appointment_reminder_minutes` (`0..40320`), `daily_paper_reminder_time`, `cloud_vision_consent` (FR-07, FR-09, §6)
  - Errors: `422 VALIDATION_ERROR`
- `POST /api/v1/google/oauth/start`: initiates PKCE `S256` flow with single-use expiring `state` (§6)
  - Output: `200 OK` `{ authorization_url, expires_at }`
- `POST /api/v1/google/oauth/exchange`: completes OAuth code exchange and binds `google_account_sub`
  - Input: `{ code, state, redirect_uri }`
  - Output: `200 OK` `{ connection_id, status: "connected", account_changed: bool }`
  - Errors: `400 INVALID_STATE | OAUTH_EXCHANGE_FAILED`
- `DELETE /api/v1/google/connection`: revokes tokens and marks connection `revoked` → `204 No Content`

#### 3. Isolated Mascot, Credits, Ads, Purchases & Accessories (`/api/v1/economy/*`, `/api/v1/webhooks/*` — FR-13–FR-30)

- `GET /api/v1/economy/mascot`: returns `{ default_appearance, equipped_slots, artwork_status, outfit_revision }` (FR-13, FR-15)
- `PATCH /api/v1/economy/mascot/outfit`: equip/remove/clear owned slots at zero cost (FR-14–FR-15)
  - Input: `{ expected_outfit_revision, set_slots?: { [slot]: accessory_id | null }, clear_all?: bool }`
  - Output: `200 OK` updated mascot state
  - Errors: `403 ACCESSORY_NOT_OWNED`, `409 STALE_OUTFIT_REVISION`, `422 INVALID_SLOT`
- `GET /api/v1/economy/wallet`: confirmed balance only (FR-17)
  - Output: `200 OK` `{ available_balance }`
  - Errors: `503 BALANCE_UNAVAILABLE`
- `GET /api/v1/economy/rewards/planning`: published rules & daily progress (FR-18–FR-19)
  - Output: `200 OK` `{ scan_reward: { amount: 5, earned_today }, written_down_reward: { amount: 5, earned_today }, daily_total_earned, daily_cap: 10, timezone, next_reset_at }`
  - Errors: `503 PROGRESS_UNAVAILABLE`
- `POST /api/v1/economy/ads/offers`: creates an `offered` row in `economy.ad_reward_sessions` and returns `{ session_id, offer_version, offered_credits, expires_at }` (FR-20, FR-25)
- `POST /api/v1/economy/ads/sessions/{id}/opt-in`: explicit opt-in locking `accepted_credits` & `offer_version` (FR-20)
  - Errors: `404`, `409 OFFER_CHANGED | OFFER_EXPIRED`
- `POST /api/v1/economy/ads/sessions/{id}/events`: client lifecycle events (`playback_started | load_failed | cancelled | client_completed`; `load_failed` invalidates authorization; `client_completed` sets `completed_pending_verify` only and **never grants credits** — FR-20–FR-21, FR-24)
- `GET /api/v1/economy/ads/sessions/{id}`: poll verified reward status (FR-21)
- `GET/POST /api/v1/webhooks/ads/{provider}/ssv`: cryptographically signature-verified server-side callback (opaque session ID only; idempotent credit posting at locked rate — FR-21, FR-24–FR-25)
  - Errors: `400 INVALID_SIGNATURE | INVALID_PAYLOAD`
- `GET /api/v1/economy/purchases/packages`: active credit packages (`503 PRICING_UNAVAILABLE` blocks checkout — FR-22)
- `POST /api/v1/economy/purchases/intents`: create durable reviewed purchase intent (quantity, minor amount, currency, `terms_version`, expiry — FR-22)
- `POST /api/v1/economy/purchases/intents/{id}/authorize`: revalidate current package terms AND verify wallet availability before store checkout (`409 TERMS_CHANGED`, `503 PRICING_UNAVAILABLE | BALANCE_UNAVAILABLE` — FR-22, §6)
- `POST /api/v1/economy/purchases/verify` & `POST /api/v1/economy/purchases/restore`: server-side App Store / Play Store verification; grants once per distinct verified `PURCHASED` transaction including interrupted recovery (FR-23–FR-24)
- `GET /api/v1/economy/purchases/intents/{id}`: fetch purchase verification state (FR-23–FR-24)
- `POST /api/v1/webhooks/billing/{store}`: signed store billing notification handler (FR-23–FR-24)
- `GET /api/v1/economy/accessories`: catalog + preview projection (`artwork`, `ownership_status`, `verified_price?`, `price_version?`, `balance_available`, `shortfall?`, `unlock_eligible`; unavailable price blocks unlock without hiding artwork — FR-26, FR-29)
- `GET /api/v1/economy/accessories/owned`: durable owned collection independent of catalog sale availability or pricing outages (FR-30)
- `POST /api/v1/economy/accessories/{id}/unlock`: atomic ownership-first unlock (FR-27–FR-29)
  - Headers: `Idempotency-Key` (required)
  - Input: `{ expected_price_version, expected_credit_price }`
  - Output: `200 OK` `{ accessory_id, owned: true, available_balance, already_owned: bool }`
  - Errors: `404`, `409 PRICE_CHANGED` (includes revised price + verified shortfall if calculable), `422 INSUFFICIENT_BALANCE` (exact `shortfall`), `503 BALANCE_UNAVAILABLE` (no invented shortfall)

### Internal Interfaces (shared)

- `VisionExtractor.extract_page(image_stream_bytes: memoryview | bytes, mime_type: str, context: ExtractionContext) -> ExtractedPage`
  - Pre: current grant, approved policy and budget verified for this call, EXIF stripped, size/MIME/pixel bounds enforced, buffer strictly transient in memory. Authorization and budget state remain local to the call and outside `ExtractionContext`.
  - Post: returns schema-validated `ExtractedPage`; `unreadable` yields zero entries; buffer released; zero journal/image logging.
- `ReconcileAndDiffEngine.reconcile(extracted: ExtractedPage, spread_history: list[SpreadEntryBaseline], known_remote_entries: list[PlannerEntry], live_remote_state: LiveRemoteState, pending_notes: list[PendingPaperNote], in_flight_ops: list[SyncOperationItem], settings: UserSettings) -> ReconciliationResult`
  - Pre: identical contract whether `extracted` came from `cloud_vlm` or `on_device_vlm`.
  - Post: `unreadable` produces empty buckets and zero mutations; otherwise partitions into `omitted_unchanged`, `ready`, `missing_appointments`, `uncertain_matches`, `conflicts`. Enforces FR-07 reminder precedence: explicit user edit > explicit handwritten reminder > preserved custom reminder (`user_override` / `remote_calendar`) > configured default.
- `GoogleCalendarGateway`:
  - `list_window(conn, start, end, sync_token?) -> CalendarWindowResult`
  - `get_event(conn, external_id) -> RemoteEventState` (`present | deleted | unavailable`)
  - `create_event(conn, entry, client_event_id, private_props) -> RemoteSyncResult` (pre-persists `client_event_id` before insert; sets `extendedProperties.private.mixiItemId`)
  - `update_event(conn, entry, external_id, if_match_etag) -> RemoteSyncResult` (sends HTTP `If-Match`; raises `PreconditionFailedError` on `412`)
  - `delete_event(conn, external_id, if_match_etag) -> RemoteDeleteResult` (sends HTTP `If-Match`; raises `PreconditionFailedError` on `412`)
  - Pre: valid connection bound to expected `google_account_sub`. Post: never refreshes ETag silently to overwrite intervening edits.
- `GoogleTasksGateway`:
  - `list_tasks(conn, show_completed=True, show_hidden=True, updated_min?, page_token?) -> TasksListResult`
  - `create_task(conn, date_only_payload) -> RemoteSyncResult` (maps `due_date` → `due` as `YYYY-MM-DDT00:00:00.000Z`, omits `due` when undated, automatic POST retry disabled)
  - `patch_task(conn, external_id, date_only_payload) -> RemoteSyncResult` (partial update; never touches `deadline` or local `local_scheduled_time`)
  - `reconcile_ambiguous_create(conn, item) -> ReconciliationOutcome` (queries original account/tasklist with `updatedMin` + clock-skew buffer, pagination, `showCompleted=true`, `showHidden=true`; excludes already-linked IDs; never automatically re-inserts; escalates to individual resolution when identity cannot be proved)
- `SyncCommitOrchestrator`:
  - `commit_batch(user_id, session_id, expected_session_review_revision, proposal_revisions, idempotency_key) -> SyncOperationResult`
  - `resolve_exception(user_id, session_id, proposal_id, expected_revision, decision, idempotency_key) -> SyncOperationResult`
  - Pre: atomic check of session ownership, `ready`-only scope for batch confirm, proposal revisions, and idempotency hash.
  - Post: persists `sync_operations` + `sync_operation_items` before remote calls; emits sanitized `reward_outbox_events` locally on first `succeeded` qualifying item; never awaits `mascot_economy`.
- `SyncRecoveryWorker`:
  - `process_due_items(batch_size, lease_sec) -> int`, `reconcile_unknown_outcomes(batch_size) -> int`
  - Post: skips `succeeded` items; routes Calendar `412` to refreshed conflict proposals; never blind-retries ambiguous `tasks.insert`.
- `OutboxRelay`:
  - `RelayClaim(event: SanitizedRewardEvent, generation: int)` stays inside the relay. Increment `attempt_count` on claim and use it as the generation. Only the event crosses into economy. Ignore acknowledgements and releases unless the lease is active and the generation matches.
  - `claim_batch(limit, lease_sec) -> list[RelayClaim]`, `acknowledge(event_id, generation)`, `release_failed(event_id, generation, backoff_sec)`, `reclaim_expired_leases()`
  - Pre: runs under `mixi_outbox_relay_role`. Post: at-least-once delivery; zero-credit duplicate outcomes still acknowledged.
- `CreditLedgerService`:
  - `consume_reward_event(event: SanitizedRewardEvent) -> RewardProcessingOutcome`: locks wallet row; checks `processed_reward_events`; enforces monotonic `local_calendar_date > MAX(local_calendar_date)` per daily reward type (or same-day distinct activity not yet awarded); inserts confirmed 5-credit posting + updates wallet + records `processed_reward_events` atomically.
  - `unlock_accessory(user_id, accessory_id, expected_price_version, expected_price, idempotency_key) -> UnlockResult`: executes exact 9-step atomic protocol:
    1. Lock `economy.credit_wallets` row (`FOR UPDATE`).
    2. Check existing `economy.user_accessories` row.
    3. If already owned → return success (`already_owned: true`) with no debit or shortfall (FR-28).
    4. Lock/read current `economy.accessories` price & `price_version`.
    5. Compare against `expected_price_version` / `expected_price`.
    6. On mismatch → rollback/reject `409 PRICE_CHANGED` with revised price (and verified shortfall if calculable).
    7. Verify `available_balance >= credit_price` (else `422 INSUFFICIENT_BALANCE` with exact `shortfall` — FR-29).
    8. Insert negative `credit_ledger` debit, decrement `credit_wallets.available_balance`, and insert `user_accessories` row in one transaction (FR-27).
    9. Commit and return resulting ownership and balance.
- `AdVerificationService.verify_ssv_callback(provider, raw_query_or_body, headers) -> AdVerifyOutcome`: verifies provider signature, app/ad-unit binding, opaque session ID, and uniqueness before posting locked `accepted_credits`.
- `PurchaseVerificationService.verify_and_grant(user_id, store_platform, receipt_or_token) -> PurchaseVerifyOutcome`: verifies server-side against App Store / Play Store, enforces `PURCHASED` state and account/product binding, and posts once per distinct transaction.
- `AdPrivacyBoundary`: `build_provider_payload(session) -> AllowlistedAdPayload` plus SDK/diagnostic/analytics allowlist rules guaranteeing zero planning data or planning-derived metadata reaches advertising providers (FR-25).

---

## Design Decisions

### 1. Extraction Strategy: Neon AI Gateway with On-Device Migration Seam
- **Chosen:** Option 1 uses the open-weight vision policy above behind `VisionExtractor`. Preserve the canonical `ExtractedPage` contract for future Option 4 on-device extraction.
- **Rationale:** Compare layout and symbol recognition on the same Brazilian planner fixtures without changing deterministic reconciliation or taking on GPU operations.
- **Rejected:** Text-only OCR loses visual context. Self-hosting GPU inference introduces idle capacity and operational work. On-device VLMs remain deferred pending accuracy and device testing.

### 2. Backend Stack: FastAPI on Neon Functions and Neon Postgres
- **Chosen:** Use the Ohio deployment and scheduled work contracts above. Keep Alembic and async HTTP adapters.
- **Rationale:** Ohio supports Functions, Postgres and Gateway together. Keep database round trips near the API. Measure the additional mobile network delay from Brazil, especially on cold starts and photo uploads. Preserve the local-first client and minimize sequential API requests.
- **Rejected:** A separate São Paulo API talking to Ohio Postgres would add cross-region trips to transactions. Revisit regional placement if Brazilian device measurements or transfer review require a different deployment.

### 3. Service Topology: Modular Monolith with Schema/Role Isolation & Async Outbox
- **Chosen:** Single deployable FastAPI service with 4 bounded modules, separate Postgres schemas (`core`, `planning`, `economy`), least-privilege DB roles, CI import-linter checks, and a sanitized async outbox.
- **Rationale:** One deployment simplifies operations. Independent transactions preserve FR-16. Role grants, import boundaries and payload checks enforce FR-25 within the shared process.
- **Rejected:** Two-service split from day 1 — doubles deployment, CI/CD, and local TDD overhead before scale warrants it. Thin stateless backend (client-driven Google sync) — duplicates complex conflict/rescan/idempotency logic across clients and weakens server-verified FR-18/FR-19 rewards.

### 4. Photo Retention & Memory-Only Upload Handling
- **Chosen:** Keep previews device-local, stream up to 8 MB per image in memory and apply the photo release conditions above. Purge drafts independently of confirmed operations.
- **Rationale:** Minimize photo lifetime and avoid recoverable copies. Platform and processor behavior need separate evidence under §6.
- **Rejected:** FastAPI standard `UploadFile` — uses a spooled temporary file that can spill to disk above threshold. Persistent cloud object storage with TTL deletion — introduces unnecessary retention risk and orphan-cleanup failure modes for v1.

### 5. Extraction vs. Matching Boundary: Stateless VLM + Deterministic Matcher
- **Chosen:** Pass only the page image + minimal anchor metadata (today's date, timezone, optional spread hint) to the VLM; run all matching, 3-way diffing, and exception bucketing deterministically in `ReconcileAndDiffEngine`.
- **Rationale:** Identical validated observations always take the same reconciliation path. Extraction quality is evaluated separately. History stays outside the prompt.
- **Rejected:** Context-aware VLM matching (sending synced entries/notes in prompt) — leaks private planning history to AI vendors, breaks parity with small on-device VLMs, and makes diffing non-deterministic. Optional LLM tie-breaker — extra latency/cost/prompt surface for marginal gain over FR-05 user confirmation.

### 6. Google Calendar Concurrency & Creation Safety
- **Chosen:** Pre-persist a provider-compatible `client_calendar_event_id` before `events.insert` (plus `extendedProperties.private.mixiItemId`), and send HTTP **`If-Match: <reviewed_external_etag>`** on every Calendar `PATCH`/`DELETE`, converting `412 Precondition Failed` into a refreshed conflict proposal with a new revision.
- **Rationale:** Eliminates the GET-then-write race window and allows deterministic recovery of `outcome_unknown` Calendar creations without silently overwriting intervening edits (FR-06, FR-11).
- **Rejected:** Pre-write GET followed by unconditional PUT/PATCH — vulnerable to concurrent modifications between requests. Silent ETag refresh and retry — risks overwriting user edits made in Google Calendar.

### 7. Google Tasks Date Mapping & Ambiguous Create Recovery
- **Chosen:** Map Mixi `due_date` to Google Tasks `due` (`YYYY-MM-DDT00:00:00.000Z`, zero timezone conversion), omit `due` when undated, never transmit/overwrite `local_scheduled_time`, leave Google `deadline` untouched via partial updates, disable automatic HTTP POST retries on `tasks.insert`, and resolve `outcome_unknown` creates via conservative reconciliation (`updatedMin` + clock-skew buffer, pagination, `showCompleted=true`, `showHidden=true`, excluding already-linked IDs) escalating to individual resolution if identity cannot be proved.
- **Rationale:** Respects real Google Tasks API v1 limits (no `extendedProperties`, no client-supplied creation ID, no creation timestamp, date-only `due` distinct from `deadline`). Documents the honest residual limitation: exactly-once remote creation cannot be guaranteed by the documented API alone, so Mixi guarantees durable intent, single-dispatcher claims, and zero blind duplicate replays (FR-03, FR-11–FR-12).
- **Rejected:** Embedding `[mixi:id]` correlation tags in user-visible Google Tasks `notes` — pollutes user-owned notes and remains editable/deletable. Blind-retrying `tasks.insert` on timeout — creates duplicate tasks when the first insert succeeded remotely.

### 8. Paper-Sync Reminder Scheduling: Device-Local OS Notifications
- **Chosen:** Store `daily_paper_reminder_time`, `pending_paper_notes`, and one-shot `reminder_override_at` on the backend; clients reconcile those records into device-local OS notifications (FR-09).
- **Rationale:** Offline-reliable at 20:00, instant cancellation on `"Já anotei no papel"`, natural OS permission handling and local timezone/DST behavior, and eliminates FCM/APNs keys, device tokens, and server push-delivery infrastructure in v1.
- **Rejected:** Backend-driven FCM/APNs push scheduler with server delivery-tracking table — adds substantial push infrastructure/token lifecycle overhead and fails when the device is offline at reminder time.

### 9. Planning Reward Qualification Timing & Timezone Guard
- **Chosen:** Emit `qualifying_scan` on the **first `succeeded` qualifying item** (batch confirm or individual exception resolution) via `INSERT ... ON CONFLICT (source_dedup_key) DO NOTHING`, stamp immutable `occurred_at` / `eligibility_timezone` / `local_calendar_date` at original confirmation, and enforce a monotonic `local_calendar_date` check per reward type in `CreditLedgerService` (~15 extra lines over tap-time emission).
- **Rationale:** Closes both failed-sync credit farming (revoked Google connections earning credits without syncing) and backward timezone-hopping resets while fairly rewarding partially succeeded batches and individual resolutions (FR-18–FR-19).
- **Rejected:** Awarding immediately on “Confirmar” tap before Google responds — allows credits when Google sync never succeeds. Requiring 100% batch success — adds brittle sibling-aggregation complexity and unfairly blocks rewards on transient partial failures.

### 10. Accessory Unlock & Ad Verification Integrity
- **Chosen:** Execute unlocks inside a wallet-locked transaction checking **ownership before price and balance** (9-step C6 protocol), keep `credit_ledger` strictly append-only confirmed postings, and enforce a provider SSV webhook trust boundary for rewarded ads (never granting credits from client-submitted completion reports).
- **Rationale:** Prevents concurrent overspending, stale-price debits, erroneous shortfalls on already-owned accessories (FR-27–FR-29), and spoofed client ad completions (FR-21, FR-24).
- **Rejected:** Client-called `/complete` endpoint granting credits — trivial to forge. Composite PK alone without wallet lock + ownership-first ordering — permits duplicate debits, negative races, and FR-28 shortfall violations on stale screens.

---

## Verification & Full TDD Invariants

Run the standalone locale checks with `python3 -m pytest tests/test_pt_br.py` from the project root. Tasks 1, 3, 4 and 8 still own wiring these functions into the HTTP error handlers, vision adapter, comparison engine and capture service. A prompt fixture alone cannot establish handwriting accuracy.

Per `requirements.md` §6 (Full TDD), write failing tests for these critical invariants before implementing:

| Invariant / Test Case | Expected Behavior |
| --- | --- |
| Same appointment on daily & weekly spreads | One `planner_entries` row, two active `spread_entries` rows |
| Missing appointment kept across two rescans | Re-flagged on both rescans; never deleted or modified by batch confirm |
| Rejected uncertain match → `create_separately` | Original entry untouched; new separate entry created |
| Calendar edited between review & write | `If-Match` returns `412` → refreshed `conflict` proposal, zero overwrite |
| Deleted Google event edited on paper | Explicit `recreate` vs. `keep_deleted` decision; tombstone retained |
| Calendar insert succeeds, worker crashes | Recovery finds pre-persisted `client_calendar_event_id`; zero duplicate |
| Tasks insert succeeds, response drops | Transitions to `outcome_unknown`; zero blind POST replay |
| Task date round-trip across UTC−03 / UTC+14 / DST | `due_date` unchanged; `local_scheduled_time` and Google `deadline` preserved |
| Task completed in Google client | Pull with `showCompleted=true&showHidden=true` syncs completion & reopening |
| Two simultaneous confirms with different keys | One claimed operation; duplicate rejected with `409 PROPOSAL_ALREADY_CLAIMED` |
| Google auth expires mid-batch | Succeeded items stay `succeeded`; remaining move to `blocked_auth` (not HTTP `401`) |
| Scan draft expires during retry | Durable `sync_operation_items` remain recoverable |
| Qualifying scan earns both rewards, retried after midnight | Exactly 10 credits attributed to original `local_calendar_date` |
| Backward timezone change after earning today's cap | Monotonic `local_calendar_date` guard prevents re-earning same cap |
| Forged client ad completion report | Zero credits granted |
| Duplicate verified SSV callback or store webhook | Exactly one ledger posting |
| Purchase interrupted after authorization | Zero available credits until verified; one grant on restore/verify |
| Concurrent unlocks exceeding balance | Wallet lock prevents negative balance or half-applied ownership |
| Owned accessory resubmitted after price rise | Returns owned with zero debit and zero shortfall |
| Cross-user reference via direct SQL | Composite tenant FK rejects insert/update |
| Economy outage during planning flow | All FR-01–FR-12 operations succeed undisturbed |
| Photo exceeding temp-file spool threshold | Bounded memory-only stream; zero persistent image file created |
| Equivalent `cloud_vlm` & `on_device_vlm` `ExtractedPage` fixtures | Identical `ReconcileAndDiffEngine` output |
