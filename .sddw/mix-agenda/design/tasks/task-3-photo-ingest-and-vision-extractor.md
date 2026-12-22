# Task 3: Implement memory-only ingestion and the Neon AI Gateway open-weight VisionExtractor

## Trace
- **FR-IDs:** FR-01, FR-07, FR-11, FR-12 *(+ §6 photo non-retention, consent, no-training & redaction)*
- **Depends on:** task-1
- **Design:** ../design.md
- **Requirements:** ../../requirements.md

## Files
- `src/mixi/scan_pipeline/vision_policy.py` — create
- `tests/scan_pipeline/test_vision_policy.py` — create
- `tests/scan_pipeline/fixtures/pt_br/manifest.json` — create
- `scripts/evaluate_vision.py` — create
- `src/mixi/scan_pipeline/pt_br.py` — integrate existing localization helpers
- `src/mixi/scan_pipeline/schemas.py` — create
- `src/mixi/scan_pipeline/photo_ingest.py` — create
- `src/mixi/scan_pipeline/vision_extractor.py` — create
- `tests/scan_pipeline/test_extracted_page_schema.py` — create
- `tests/scan_pipeline/test_photo_ingest_guard.py` — create
- `tests/scan_pipeline/test_vision_extractor.py` — create

## Design References
- design.md §Neon Ohio deployment, §Photo processing and release conditions, §Model selection and cost controls
- design.md §Brazilian Portuguese at the API boundary
- design.md §Architecture (Module 1: `PhotoIngestGuard`, `VisionExtractor`, `ManagedVLMExtractor`; Data Flow §1 Stage 1 & Option 4 Seam)
- design.md §Data Models (§1 Canonical Contract DTO `ExtractedPage` / `ExtractedEntry`)
- design.md §Interface Contracts (Internal Interfaces: `VisionExtractor.extract_page`)
- design.md §Design Decisions (Decision 1: Neon AI Gateway with On-Device Migration Seam; Decision 4: Photo Retention & Memory-Only Upload Handling; Decision 5: Stateless VLM + Deterministic Matcher)
- design.md §Verification & Full TDD Invariants (Photo exceeding temp-file spool threshold; Equivalent `cloud_vlm` & `on_device_vlm` `ExtractedPage` fixtures)

## Contracts (task-specific)

### Internal Interfaces
- `scan_pipeline.schemas`:
  - `ExtractedPage`, `ExtractedEntry`, `SpreadHint`, `SourceRegion`: strict Pydantic v2 DTOs (`extra="forbid"`, bounded entry count/string lengths, unique `temp_id`, `confidence` in `0.0..1.0`, `explicit_reminder_minutes` in `0..40320`, `date_evidence` in `explicit | inferred | ambiguous | absent`, zero raw image byte fields).
  - `validate_untrusted_extracted_page(raw_payload: Mapping[str, Any], supported_versions: set[str]) -> ExtractedPage`: validates untrusted Option 4 client payloads, enforces supported `schema_version`, rejects injected IDs/buckets/reward flags/remote links, and forces `extractor_source = "on_device_vlm"` server-side.
- `PhotoIngestGuard.ingest_stream(chunks: AsyncIterator[bytes], content_type: str | None, consent: CloudVisionConsentSnapshot) -> AsyncContextManager[IngestedImageBuffer]`:
  - Pre: verifies active cloud-processing consent (`403 CLOUD_CONSENT_REQUIRED` if absent or revoked); streams into bounded memory-only `bytearray` (≤ 8 MB, bypassing `UploadFile` disk spooling).
  - Post: validates MIME (`image/jpeg` or `image/webp`), magic bytes, and pixel dimension limits (`400 INVALID_IMAGE`, `413 IMAGE_TOO_LARGE`), strips EXIF/GPS metadata, normalizes orientation in memory, and zeroes/releases the buffer in `finally` on both success and exception paths.
- `VisionExtractor` (Protocol) & `ManagedVLMExtractor`:
  - `extract_page(image_stream_bytes: memoryview | bytes, mime_type: str, context: ExtractionContext) -> ExtractedPage`
  - Pre: `ExtractionContext` carries only anchor date, timezone, and optional spread hint (never synced entries or notes — Decision 5).
  - Post: uses an approved Neon AI Gateway route under verified no-training and retention terms, parses strictly into `ExtractedPage` with server-assigned `extractor_source = "cloud_vlm"`; forces `entries = []` when `readability_status == "unreadable"`; logs zero image bytes or extracted journal text.

### Model policy and evaluation (FR-01, FR-07, FR-11–FR-12, §6)

- Implement `ManagedVLMExtractor` with async HTTP, explicit timeouts and no automatic redirects/retries. Bind an immutable server allowlist, a per-request permit callback and a metering sink at construction. Task 5 supplies durable admission and consent checks. Use fakes here. Never serialize the permit, secrets or user identity into the model request.
- `vision_policy.py` validates an environment-specific release configuration. Require a current approval version, fixed model IDs, known prices and expiry, verified image support, limits on pixels/bytes/tokens/duration, and a maximum of two total calls. A paid call needs its own explicit enablement and reservation. Disable dispatch on missing evidence or a stale policy. Never honor a model ID from a client, document, prompt or response.
- Use the existing `EXTRACTION_INSTRUCTIONS`, a single normalized JPEG/WebP, and bounded `ExtractionContext`. Count base64 and JSON overhead before dispatch. Accept only the requested structured result after strict DTO validation. Reject unexpected links, actions, provenance, extra fields, invalid dates and oversized output. A schema failure can use the approved fallback once. No JSON repair call. If the second output is invalid, return a safe failure without reconciliation.
- `scripts/evaluate_vision.py` defaults to offline replay. The fixture manifest records synthetic inputs, expected fields and review outcomes. Compare candidates on identical pages and report aggregate field accuracy, schema failures, wall time, token use and cost. Export only synthetic validated observations for Task 4 to score against expected review buckets. Include cursive pt-BR, accents, ambiguous dates, grids, checkboxes, strikeouts, poor lighting and instructions written on the page. A live synthetic run requires an isolated test branch, explicit opt-in and a finite spend limit. Never use a real planner as a fixture.

## Acceptance Criteria

### FR-01: Diff-only scan review
**Failure path — Unreadable photo**
- **GIVEN** the user photographs a blurry, dark, or blank page with no legible planner entries.
- **WHEN** Mixi processes the scan.
- **THEN** Mixi SHALL inform the user that no entries could be read and offer to retake the photo.
- **AND** Mixi SHALL NOT propose fabricated entries or modify any existing synced data.

### FR-07: Default and per-appointment alerts
**Edge case — Explicit handwritten reminder**
- **GIVEN** the default reminder is 30 minutes and the planner reads “Dentista sex. 15h — lembrar 2h antes.”
- **WHEN** Mixi interprets the entry.
- **THEN** Mixi SHALL propose a two-hour reminder instead of the default.
- **AND** the user SHALL be able to adjust it before confirmation.
*(Backend contract scope: extractor emits `explicit_reminder_minutes: 120` within `0..40320` without altering user settings.)*

### FR-12: Google Tasks time-sync limitations
**Edge case — No artificial appointments**
- **GIVEN** a task contains a specific time.
- **WHEN** Mixi synchronizes it.
- **THEN** Mixi SHALL NOT automatically create a Google Calendar appointment to compensate for Google Tasks’ limitations.
*(Backend contract scope: `ExtractedEntry.kind` preserves `task` or `unknown` for timed tasks without coercing them into `appointment`.)*

### §6 Consent, Transient Memory-Only Handling & No-Training Boundaries
- **GIVEN** a user has never granted or has revoked cloud-processing consent.
- **WHEN** `PhotoIngestGuard.ingest_stream` is invoked for a photo scan.
- **THEN** Mixi SHALL reject the request with `403 CLOUD_CONSENT_REQUIRED` before buffering or calling `ManagedVLMExtractor`.
- **GIVEN** a 4 MB planner JPEG exceeding standard temp-file spool thresholds is processed (or fails mid-parse).
- **WHEN** `PhotoIngestGuard` handles the stream.
- **THEN** zero temporary image files SHALL be created on disk and the memory buffer SHALL be released in `finally`.

**§6 — Bound paid fallback and prevent disclosure**
- **GIVEN** a synthetic image, two approved models and a malformed structured response from the primary.
- **WHEN** policy permits a second call and consent remains current.
- **THEN** one independently authorized fallback may run inline. Only its validated result is used. A third request is impossible.
- **GIVEN** a revoked permit, unknown price, an unreadable result, ambiguous timeout, provider refusal, throttle or exhausted credits.
- **WHEN** evaluated for fallback.
- **THEN** there is no second send. Only a genuine unreadable result follows the unreadable path. The image and all encoded copies are released even on cancellation.

## Done Criteria
- [ ] Write failing `tests/scan_pipeline/test_vision_policy.py` tests before implementation. Assert call counts, credential isolation, strict payload allowlist, malformed and oversized responses, revocation between calls, kill switch, budget exhaustion and safe pt-BR recovery.
- [ ] Offline evaluation and `pytest tests/scan_pipeline` pass with all live network calls blocked. Record candidate metrics separately from model approval. No production defaults based on a temporary free price.
- [ ] Include `scan_pipeline/pt_br.py` instructions and verify Portuguese fixtures for “sex.”, “04/05/2027”, “15h30”, “lembrar 2h antes” and invalid dates with no guessed replacement.
- [ ] Failing tests written first (Full TDD) in `tests/scan_pipeline/test_extracted_page_schema.py`, `tests/scan_pipeline/test_photo_ingest_guard.py`, and `tests/scan_pipeline/test_vision_extractor.py`.
- [ ] `ExtractedPage` rejects unsupported `schema_version`, duplicate `temp_id`, image bytes, out-of-range `confidence` / `explicit_reminder_minutes`, injected IDs/buckets/reward flags, and client-supplied `extractor_source` overrides (TDD Invariant #23 DTO contract).
- [ ] Streaming a 3–8 MB JPEG/WebP (above standard temp-file spool threshold) creates zero temporary files on disk, verified via filesystem/tempfile instrumentation on both success and exception paths (TDD Invariant #22).
- [ ] Uploads exceeding 8 MB raise `413 IMAGE_TOO_LARGE`; invalid MIME, corrupted payloads, and excessive pixel counts raise `400 INVALID_IMAGE`; EXIF/GPS tags are stripped and orientation normalized in memory; memory buffer is cleared/released in `finally`.
- [ ] Missing or revoked cloud-processing consent raises `403 CLOUD_CONSENT_REQUIRED` before any VLM API call.
- [ ] `ManagedVLMExtractor` sends only image bytes + minimal `ExtractionContext` (no calendar/note history), blocks calls without documented approval of model and processor terms, returns empty `entries` on `readability_status = "unreadable"`, and emits zero image bytes or journal text in logs.
- [ ] `pytest tests/scan_pipeline/test_extracted_page_schema.py tests/scan_pipeline/test_photo_ingest_guard.py tests/scan_pipeline/test_vision_extractor.py` exits 0.
