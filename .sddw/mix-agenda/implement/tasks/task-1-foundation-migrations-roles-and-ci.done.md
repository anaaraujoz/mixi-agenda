# Task 1 Completion: Prepare the Neon Ohio Function, Postgres migrations, role isolation, shared contracts and CI

## Summary
Implemented Mixi's backend foundation on branch `prod`: packaging metadata (`pyproject.toml`, `uv.lock` verified for Linux `arm64` Python 3.14 binary wheels), `.importlinter` isolation contract, `deploy/neon/roles.sql`, reversible Alembic migrations `001`–`003` (22 tables across `core`, `planning`, `economy` plus least-privilege role grants), SQLAlchemy ORM models, shared runtime/security/localization contracts (`config`, `db`, `auth`, `errors`, `logging`, `idempotency`, `reward_events`, `planning_contracts`, `pt_br`, `app_composition`), schema-hidden `POST /_internal/maintenance` using `neon_functions.parse_trigger_delivery`, `mixi.main:app`, `deploy/neon/stage.py`, `neon.ts`, `deploy/neon/README.md`, and `.github/workflows/ci.yml`.

## Commits
- `55c2f99` test(mix-agenda): add failing foundation, migration, role, and runtime tests (FR-01, FR-11, FR-16, FR-17, FR-18, FR-19, FR-25, FR-27, FR-28, FR-29)
- `4292c11` feat(mix-agenda): implement Neon foundation, migrations, roles, shared contracts and CI (FR-01, FR-11, FR-16, FR-17, FR-18, FR-19, FR-25, FR-27, FR-28, FR-29)
- `fa9481a` fix(mix-agenda): harden Task 1 role isolation, logging, transactions, migration 004, and Neon verification (FR-01, FR-11, FR-16, FR-17, FR-18, FR-19, FR-25, FR-27, FR-28, FR-29)

## Deviations
- **Rule 1: Bug** — `ck_scan_sessions_readability_state` initially allowed `readability_status IS NULL` for `review_ready`, `partially_confirmed`, `completed`, and `unreadable` due to SQL three-valued logic evaluating `CHECK` to `NULL` → added explicit `readability_status IS NOT NULL AND ...` guards in `alembic/versions/001_create_core_and_planning_schema.py` and `src/mixi/planning_core/models.py`.
- **Rule 1: Bug** — FastAPI `0.168.4` keeps included `APIRouter` entries as `_IncludedRouter` objects instead of flattening them onto `app.routes`, which hid mounted routes from duplicate-route validation → added `iter_app_route_pairs()` in `src/mixi/shared/app_composition.py` to unwrap `effective_route_contexts()` and updated `tests/test_application_composition.py` to use it.
- **Rule 3: Blocking** — `tests/` imports failed under pytest without `tests/__init__.py` (`ModuleNotFoundError: No module named 'tests'`) → changed imports in Task 1 test files to `from conftest import ...` prior to the RED commit.
- **Rule 3: Blocking** — Alembic `1.20.1` emitted deprecation warnings for unset `path_separator` → added `path_separator = os` in `alembic.ini`.

## Difficulties
- Local `.venv` was populated via `uv pip install` prior to adding `[project]` metadata, so `lint-imports` required `PYTHONPATH=src .venv/bin/lint-imports` locally (CI uses `uv sync --frozen`, installing `mixi` editable).
- Rootless Podman PostgreSQL (`127.0.0.1:5432`) and `.git/` writes run outside the standard tool sandbox, so DB tests and git commits ran with sandbox bypass while pure unit/staging/lint checks ran sandboxed.

## Notes
- Verified against real PostgreSQL `17.12` (`mixi-postgres`): `75 passed in 7.99s` (zero warnings), including all 22 tables, reversible `003 -> 002 -> 001` downgrade/re-upgrade, least-privilege role matrix, TDD Invariant #20 (composite tenant FK rejections), and TDD Invariant #21 foundation (planning session succeeds when economy DSN is unreachable).
- `PYTHONPATH=src .venv/bin/lint-imports` passed (`Analyzed 24 files, 13 dependencies. Contracts: 1 kept, 0 broken.`).
- `uv lock --check` passed, Linux `aarch64-unknown-linux-gnu` Python 3.14 `--only-binary :all:` dry-run resolved all 35 production packages (including 12 native binary wheels), and `deploy/neon/stage.py --smoke-import` succeeded with an empty environment and `socket.socket.connect` blocked.
- Live photo handling (`MIXI_SCAN_LIVE_ENABLED`) and scheduled maintenance (`MIXI_MAINTENANCE_ENABLED`) remain disabled by default pending hosted Ohio ingress/privacy verification and Task 14 worker wiring.
- Post-review remediation recorded in `task-1-review.md` (`fa9481a`): added migration `004_scope_sync_item_drafts.py`, runtime role/grant enforcement on every pool checkout, hardened log/error redaction across propagated loggers and declared validation fields, explicit transaction ownership (no premature autobegin), disposable PostgreSQL 17 test fixture, pinned `@neon/config` schema validation, staging lockfile pruning/verification, and updated verification checks (`87 passed in 24.13s`). Native ARM64 execution and hosted Neon evidence remain pending.
