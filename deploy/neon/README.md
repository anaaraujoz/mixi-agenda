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
