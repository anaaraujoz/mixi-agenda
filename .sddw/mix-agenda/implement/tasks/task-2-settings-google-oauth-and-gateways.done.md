# Task 2 Completion: Implement user settings, consent lifecycle, Google PKCE OAuth & Calendar/Tasks gateways

## Summary
Implemented Mixi's user settings and versioned cloud-processing consent lifecycle (`settings_service.py`, `settings_router.py`), AES-256-GCM envelope encryption (`encryption.py`), PKCE `S256` Google OAuth2 service and routes (`auth_service.py`, `router.py`), and async Google Calendar v3 (`calendar_gateway.py`) and Google Tasks v1 (`tasks_gateway.py`) gateways, backed by Full TDD tests across all 6 Task 2 test files.

## Commits
- `dd53783` test(mix-agenda): add failing tests for settings, consent, Google OAuth and gateways (FR-01, FR-03, FR-06, FR-07, FR-08, FR-09, FR-10, FR-11, FR-12)
- `8616376` feat(mix-agenda): implement settings, consent lifecycle, Google OAuth and gateways (FR-01, FR-03, FR-06, FR-07, FR-08, FR-09, FR-10, FR-11, FR-12)

## Deviations
- **Rule 2: Missing Critical** — Added optional consent/OAuth/encryption configuration fields in `src/mixi/shared/config.py`, pt-BR error/field messages in `src/mixi/shared/pt_br.py`, and OAuth/refresh-token redaction rules (`code_verifier`, `client_secret`, `1//...` refresh tokens, `httpx`/`httpcore` logger guards) in `src/mixi/shared/logging.py`.
- **Rule 1: Bug** — `GoogleAuthService.exchange_code` initially ran `_validate_redirect_uri()` before checking `attempt.redirect_uri`, returning `422` instead of `400 INVALID_STATE` on mismatched `redirect_uri` → compared stripped `redirect_uri` directly against `attempt.redirect_uri` inside the attempt validation check.
- **Rule 1: Bug** — `GoogleAuthService._transaction()` silently fell back to `begin_nested()` when a caller had an autobegun transaction, and `tests/google_integration/test_google_auth_service.py` ran bare inspection queries outside `session.begin()`, causing a row-lock deadlock during the concurrent revocation test → removed the `begin_nested()` fallback in `GoogleAuthService._transaction()` and wrapped the test's 4 ad-hoc DB reads in `async with session.begin():`.
- **Rule 1: Bug** — `GoogleCalendarGateway.list_window` sent `singleEvents=true` alongside `syncToken` (forbidden by Google Calendar API v3) → restricted `singleEvents=true` to non-`syncToken` window queries.
- **Rule 2: Missing Critical** — `GoogleAuthService.start_oauth` did not verify an active `core.users` row before inserting into `planning.oauth_attempts`, and required `google_client_secret` even for public-client PKCE flows → added active user check (`404 NOT_FOUND`) and made `client_secret` optional when building token/refresh form payloads.

## Difficulties
- `uv lock` inside `deploy/neon/stage.py` could not resolve PyPI DNS inside the standard sandbox, and Podman disposable PostgreSQL 17 and `.git` writes also require running outside the sandbox → ran `lint-imports` and `check_routes` sandboxed, and ran pytest, `stage.py --smoke-import`, and git commits with sandbox bypass.

## Notes
- Verified against disposable PostgreSQL 17: Task 2 suite `31 passed in 9.44s`; full regression suite `118 passed in 17.85s` (zero warnings).
- Static and packaging checks passed: `PYTHONPATH=src .venv/bin/lint-imports` (`Analyzed 31 files, 36 dependencies. Contracts: 1 kept, 0 broken.`), `check_routes(compose_app(), complete=False)` (`ROUTES_OK`), and `deploy/neon/stage.py --smoke-import` (clean bundle at `build/neon/mixi` with empty-env isolated import).
- All 5 new HTTP endpoints (`GET/PATCH /api/v1/settings`, `POST /api/v1/google/oauth/start`, `POST /api/v1/google/oauth/exchange`, `DELETE /api/v1/google/connection`) are auto-mounted via `app_composition.py` and enforce `get_current_principal`.
- Next unblocked tasks: `task-3` (photo ingest & VisionExtractor), `task-4` (reconcile & diff engine), `task-6` (sync operations, outbox & recovery worker), and `task-10` (credit wallet, ledger & outbox relay). Note: `tzdata` is pruned from the staged production bundle (dev-only dependency in `pyproject.toml`), so hosted Linux images should be checked for system zoneinfo files before production promotion.
