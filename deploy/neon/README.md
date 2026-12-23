# Mixi — Neon Ohio Deployment Runbook

Target region: **AWS US East (Ohio) — `aws-us-east-2`** (Neon Postgres + Neon Functions + Neon AI Gateway).

> **Important:** Live photo processing (`MIXI_SCAN_LIVE_ENABLED`) and scheduled maintenance (`MIXI_MAINTENANCE_ENABLED`) **start disabled** by default. Local unit/integration tests verify application logic only and **do not** authorize production photo uploads or trigger activation.

## 1. Provisioning & Least-Privilege SQL Roles

1. Provision a synthetic development/staging branch in `aws-us-east-2` first (never clone production data into CI or previews).
2. Bootstrap the four non-superuser SQL roles with a **separate provisioning identity** (never placed inside the Neon Function runtime):
   ```bash
   psql "$PROVISIONING_DSN" \
     -v db_name="mixi" \
     -v migration_password="<MIGRATION_SECRET>" \
     -v planning_password="<PLANNING_SECRET>" \
     -v economy_password="<ECONOMY_SECRET>" \
     -v relay_password="<RELAY_SECRET>" \
     -f deploy/neon/roles.sql
   ```
3. Confirm none of the four roles have `SUPERUSER`, `CREATEDB`, `CREATEROLE`, `BYPASSRLS`, or privileged role memberships (`neon_superuser`, `pg_read_all_data`, `pg_write_all_data`).

## 2. CI-Only Migrations

Run Alembic migrations from CI/deploy pipelines using a **direct (non-pooled)** `MIXI_MIGRATION_DSN` authenticated as `mixi_migration_role`:

```bash
export MIXI_MIGRATION_DSN="postgresql://mixi_migration_role:<SECRET>@<DIRECT_HOST>/mixi?sslmode=require"
alembic upgrade head
```

Never expose `MIXI_MIGRATION_DSN` to the Neon Function runtime. For greenfield rollbacks only, `alembic downgrade base` reverses `003 -> 002 -> 001`. Post-launch schema changes strictly follow expand-and-contract and must preserve `economy.credit_ledger` and `economy.user_accessories`.

## 3. Effective Function Environment Variables

Neon injects owner credentials into `DATABASE_URL` and `DATABASE_URL_UNPOOLED` by default. **Explicitly override both** with restricted branch-local values so no owner credential survives in the Function environment.

| Variable | Required Value |
| --- | --- |
| `NEON_BRANCH_ID` | Branch ID supplied by Neon runtime |
| `MIXI_EXPECTED_NEON_BRANCH_ID` | Explicit target branch ID for this deployment |
| `DATABASE_URL` | Restricted pooled DSN (overrides Neon-injected owner URL) |
| `DATABASE_URL_UNPOOLED` | Restricted DSN (overrides Neon-injected owner URL) |
| `MIXI_PLANNING_DSN` | Pooled TLS DSN for `mixi_planning_role` (`sslmode=require` or stronger) |
| `MIXI_ECONOMY_DSN` | Pooled TLS DSN for `mixi_economy_role` (`sslmode=require` or stronger) |
| `MIXI_RELAY_DSN` | Pooled TLS DSN for `mixi_outbox_relay_role` (`sslmode=require` or stronger) |
| `MIXI_JWT_SECRET` | Random secret, ≥ 32 chars |
| `MIXI_SCAN_LIVE_ENABLED` | **`false`** until privacy, consent, retention, and ingress evidence pass |
| `MIXI_MAINTENANCE_ENABLED` | **`false`** until Task 14 verifies trigger binding |
| `MIXI_MAINTENANCE_TRUSTED_INGRESS` | **`false`** outside verified Neon ingress |
| `MIXI_MAINTENANCE_TRIGGER_ID` | Bound schedule trigger ID (set during Task 14) |
| `NEON_AI_GATEWAY_BASE_URL` / `NEON_AI_GATEWAY_TOKEN` | Branch-scoped Gateway config (scan adapter only) |

Validate the environment **before** promotion using `mixi.shared.config.validate_deployment_environment()` and `mixi.shared.db.verify_pool_identity()` (neither logs or prints connection strings).

## 4. Packaging & Local Smoke Check

```bash
python deploy/neon/stage.py --smoke-import
```

This builds `build/neon/mixi/` containing only `mixi/`, production `pyproject.toml`, and `uv.lock` (excluding tests, fixtures, mobile code, `.sddw`, `.agents`, `alembic`, spreadsheets, markdown docs, and credentials) and verifies `mixi.main:app` imports with an empty environment and network calls blocked.

## 5. Local Evidence vs. Hosted Ingress Verification (Release Gate)

- **Local application evidence** (unit/DB tests in CI): verifies SQL schemas, role isolation matrix, tenant FK rejection, `ErrorEnvelope` pt-BR redaction, `compose_app()` composition, `parse_trigger_delivery` rejection logic, and staging hygiene.
- **Hosted ingress evidence** (required **before** enabling `MIXI_SCAN_LIVE_ENABLED=true`):
  - Verify on native and any configured custom origins that full accepted `multipart/form-data` envelopes (up to 8 MB + overhead) stream without disk spooling or platform payload capture.
  - Verify Neon strips client-supplied `x-neon-*` headers and delivers genuine schedule invocations to `/_internal/maintenance`.
  - Record processor chain, transfer review, no-training terms, retention terms (including Databricks abuse-prevention retention notice review), and versioned pt-BR consent notice matching the deployed client.
  - **Missing any hosted evidence item blocks enabling live scans.**

## 6. Rollback Procedure

1. Set `MIXI_SCAN_LIVE_ENABLED=false` and disable the maintenance schedule trigger.
2. Restore the previous compatible staged build and verified restricted environment overrides.
3. Verify `/_internal/maintenance` and non-scan routes, then resume durable recovery (`SyncRecoveryWorker`, `OutboxRelay`, `DraftCleanupWorker`).
4. **Never** rewind `economy.credit_ledger` or downgrade a live post-launch schema to undo a deployment.

## 7. Foundation checks before promotion

Run `uv sync --locked`, `npm ci --ignore-scripts` and `npm run check:neon` using Python 3.14 and Node 22.23.1. Run `uv run pytest` with rootless Podman available. By default the suite starts and removes a PostgreSQL 17 container on an ephemeral loopback port. CI can supply a fresh single-use service with `MIXI_TEST_DISPOSABLE=1` and `MIXI_TEST_ADMIN_DSN` targeting `127.0.0.1/mixi_test`. Never use a shared cluster. Existing Mixi roles cause setup to stop before DDL.

Apply through migration 004. Before upgrading an existing database, check for orphaned or mismatched scan and proposal references on sync items. Migration 004 rejects invalid references. Deleting a draft proposal clears only its link on a sync item. Preserve the durable payload, frozen time, tenant, and idempotency key. Services own transactions and must commit before external work. Use `async with session.begin()` for each unit of work.

The Function requires `MIXI_NEON_ENDPOINT_HOST` set to the exact pooled Ohio hostname. Both injected URL overrides must use the planning role and the same database. The direct override may use the matching direct host. Set `MIXI_MAINTENANCE_TARGET_HOST` to the exact trusted Function hostname without scheme or port and `MIXI_MAINTENANCE_TRIGGER_NAME` to the configured schedule name (default `mixi-maintenance`). The Host check supplements the trusted-ingress requirement. A Host header alone never authenticates a request.

The protected GitHub environment `neon-ohio-synthetic-verify` needs reviewed branch restrictions and the following inputs. Keep credentials in environment secrets only. Never put the Neon API key inside the Function.

- Secrets are `NEON_API_KEY` (project-scoped for endpoint inspection), `DATABASE_URL`, `DATABASE_URL_UNPOOLED`, `MIXI_PLANNING_DSN`, `MIXI_ECONOMY_DSN`, `MIXI_RELAY_DSN` and `MIXI_JWT_SECRET`. Use synthetic branch credentials only.
- Variables are `MIXI_NEON_PROJECT_ID`, `NEON_BRANCH_ID`, `MIXI_EXPECTED_NEON_BRANCH_ID`, `MIXI_NEON_ENDPOINT_HOST`, `MIXI_SYNTHETIC_ORIGINS` (space-separated HTTPS origins, native first, no trailing slashes), and `MIXI_HOSTED_EVIDENCE`.
- Set the evidence variable only after reviewing the hosted checks in section 5. Its JSON object must identify the exact `commit` SHA, `branch` ID, `project` ID, `function` (`mixi`) and ordered `origins` array. Reviewers record boolean results for `synthetic_only`, `restricted_runtime`, `streaming`, `no_disk`, `no_payload_capture`, `trigger_headers_stripped`, `schedule_disabled` and `retention_reviewed`. Missing, false or stale results block promotion. These attestations require independent hosted measurements. Probes of the disabled routes cannot establish retention or streaming behavior.

Manual dispatch verifies the [Neon compute endpoint](https://neon.com/docs/reference/api/endpoints/get-project-endpoint), SQL identities, grants and disabled routes. It also runs the complete 47-route check, which intentionally fails until all 13 routers exist. Ordinary development runs validate the subset already mounted. Neither workflow enables scans, schedules or deployment.
