# Task 1 review for Tasks 2–14

Reviewed 2026-12-22 on `prod` at `4292c11`, including tests from `55c2f99`. This is a handoff for the remaining work. The findings below describe the original state. See the remediation record for current status. Approved scope and acceptance status are unchanged.

## Remediation record · 2026-12-22

The foundation changes are in the working tree. Task 2 has not started. The original review is preserved below for traceability.

| Finding | Implemented and verified locally |
| --- | --- |
| Runtime identity | DSN and branch checks precede connection use. Every checkout checks the authenticated roles, memberships, schema privileges and table/column grants. Tests reject swapped credentials, extra grants and indirect membership. Optional pools validate independently. |
| Logs and errors | Redaction covers propagated messages, structured arguments, exception text and SQL parameters. Validation locations expose declared fields only. Synthetic canaries cover child loggers, later handlers, unknown keys and typed mappings. |
| Transactions | Sessions start outside a transaction. Services own commit and rollback. A second connection verified persistence after commit and rollback on cancellation. |
| Test isolation | The local fixture uses a disposable PostgreSQL 17 container. CI explicitly selects a fresh loopback service. Existing Mixi roles block provisioning. |
| Deployment syntax and packaging | The fixed comment parses. The pinned Neon schema validates the config. Staging prunes dev dependencies and compares production pins with the root lock. A clean production-only import passed locally on x86-64. |
| Deployment verification | The protected job checks endpoint ownership, region, branch, all five URLs, SQL permissions, evidence for the exact commit and origin probes. Synthetic transport tests exercise success and rejection. Maintenance checks the configured target host and trigger name. |
| Photo admission | The ASGI gate rejects disabled photo POSTs before the first receive call. |
| Tenant references | Migration 004 adds tenant-scoped foreign keys. Tests reject cross-user inserts and updates and verify accepted work survives proposal deletion. |
| Reward attribution | Event validation requires canonical source UUIDs, matching event types and a consistent original local day. Use the shared reward_source_key helper for new producers. |
| Public inventory | Incremental tests validate available routes and JWT dependencies. The release command requires every module and compares all 47 method/path pairs. |

**Verification.** A clean locked environment passed 87 tests against disposable PostgreSQL 17, including migration rollback and re-upgrade. Import Linter kept its contract. The Node schema check, both lock checks, production smoke import and resolution of 35 ARM64 wheels passed.

**Evidence still required.** No native ARM64 machine, protected GitHub run or hosted Neon target was used. The [deployment runbook](../../../deploy/neon/README.md) describes the protected inputs and release checks. Scans and scheduling remain disabled. Tasks 3 and 5 still need real consent, streaming and provider tests. Task 10 needs crash/replay tests against the real relay. Task 14 must run the complete inventory, provider signature tests and hosted checks. These components do not exist in Task 1.

## Original findings before the first protected routes and workers

### High · Runtime pools accept the wrong database identity · Tasks 2, 5, 6, 10, 14

In `src/mixi/shared/db.py:149–176`, pool creation normalizes the URL and probes connectivity. Neither it nor `shared/app_composition.py:83–98` calls the role or deployment validators. On disposable PostgreSQL, passing the admin DSN as the planning DSN with local TLS enforcement off yielded a session whose `current_user` was `postgres`. The TLS setting controls transport only. A configuration mistake can therefore defeat schema isolation (FR-16, FR-25, §6).

Validate the expected role and endpoint before use, then verify the actual connection before handing it to application code. The standalone check at `db.py:76–137` examines selected direct memberships and role flags. It misses effective grants and indirect memberships. Exercise the actual dependencies with swapped roles, elevated privileges, a mismatched branch and valid restricted credentials. Keep checks independent so an unavailable economy or relay pool cannot block planning.

### High · Log and error redaction misses real output paths · Tasks 2, 3, 5, 11, 12

- `src/mixi/shared/logging.py:86–139` installs a filter on the named logger. A child logger propagated a dictionary argument containing a synthetic refresh token to a handler unchanged. Directly logging a dictionary containing journal text on the parent also exposed the marker. The filter skips exception text. SQL engines in `shared/db.py` disable echo but omit `hide_parameters=True`, leaving exceptions another possible source of bound values.
- `src/mixi/shared/errors.py:116–120` copies validation locations into the response. A synthetic endpoint with forbidden extra fields echoed an arbitrary submitted key in `field_errors[0].field`. This was the key, not the field value.

Apply filtering at output handlers, sanitize structured messages and exception formatting, and map untrusted validation keys to safe field names. Capture formatted logs and HTTP responses with synthetic markers in nested data, unknown keys, exceptions and SQL parameters. Preserve normal pt-BR field feedback and stable codes (§6).

### High · A yielded session already has a transaction · Tasks 2, 6, 7, 10, 13

`src/mixi/shared/db.py:171–191` calls `await session.connection()` before yield. The probe showed `session.in_transaction() == True` immediately. Entering `async with session.begin()` raised `InvalidRequestError` with “A transaction is already begun on this Session.” A service assuming it owns the transaction will fail before its first write. Closing alone rolls back pending changes.

Choose one transaction owner. If services open transactions, separate the connectivity probe from the yielded session. Test successful persistence from a second connection, rollback on cancellation, and release of checked-out connections. For Task 10 verify the economy commit precedes relay acknowledgement, including zero-credit outcomes and a crash between the two commits.

### High · The test fixture changes cluster-wide passwords · All database tasks

`tests/conftest.py:104–130` creates a random database but applies `deploy/neon/roles.sql:36–39` to fixed role names. Those unconditional password changes affect existing roles across the cluster and survive database cleanup. Use a dedicated disposable cluster. Add a guard before provisioning and test that a shared or unapproved target is refused before any DDL.

## Before Neon deployment

### Blocker · The configuration cannot parse · Task 14 and any preview

`neon.ts:10` embeds the cron expression inside a block comment. Its first two characters close the comment. Running `node --input-type=module --check < neon.ts` failed with `SyntaxError: Unexpected token '*'`. The test at `tests/test_neon_runtime.py:538` only searches text. Use a line comment or describe the interval in words. Parse the config in CI and validate it with the deployment tooling before preview. Keep the trigger disabled.

### High · Staged lockfile is stale and ARM64 import remains unverified · Tasks 3, 14

`deploy/neon/stage.py:36–57,84–106` drops the dev group from the manifest and copies the original lock. The root passed `uv lock --check --offline`. Running the same check with `--project build/neon/mixi` failed because the dev group was removed. The smoke test uses the invoking interpreter. The ARM64 workflow resolves wheels in a dry run and imports on the default runner.

Make the staged manifest and lock agree while preserving production pins. Check the staged lock, install only its production dependencies in a clean environment and import the staged app on Linux ARM64. Include native dependencies used by later tasks. A stale lock is confirmed. Hosted build behavior remains untested.

### High · Protected verification lacks inputs and hosted evidence · Tasks 3, 5, 14

The final job in `.github/workflows/ci.yml` passes runner environment variables to `shared/config.py:187–239` without mapping the required branch IDs, DSNs or JWT secret or reading the deployed environment. With those inputs absent the validator stops at the branch check. Matching two strings alone cannot establish the actual project, region or database branch. The job also lacks live privilege and synthetic ingress checks.

Bind protected inputs without printing secrets. Verify the effective synthetic deployment, both injected URL overrides, project, region, branch, endpoint ownership and SQL privileges. Record hosted ingress and retention evidence separately. Keep real uploads and scheduling disabled pending their respective checks. Before enabling maintenance, test a wrong target with otherwise valid metadata. `src/mixi/maintenance.py` checks configured branch equality, schedule type and trigger ID, with no explicit target comparison.

## Regression coverage for upcoming work

- **Tasks 3 and 5 · Uploads.** `tests/test_neon_runtime.py:397–429` posts no body to a dummy route. Exercise the actual ASGI route with a receive spy and a provider spy. Disabled or unconsented requests must read zero chunks and make zero provider calls. Check oversized streams, cancellation and buffer cleanup separately.
- **Tasks 5–7 · Tenant references.** `alembic/versions/001_create_core_and_planning_schema.py:502–504,530–544` leaves item-level scan and proposal IDs unconstrained while enforcing operation, entry and connection ownership. The design permits draft purge. Decide how to validate those IDs at confirmation without deleting durable effects. Test cross-user inserts and updates with otherwise valid parents, plus recovery after purge. The current tenant test at `tests/test_migrations_and_roles.py:293` exercises inserts.
- **Tasks 7, 8 and 10 · Reward privacy and attribution.** `src/mixi/shared/reward_events.py` rejects extra fields but accepts arbitrary nonblank source keys and validates dates and zones independently. Generate opaque keys from trusted IDs, check the frozen local day against the event timestamp and original zone, and test delayed delivery across midnight and timezone changes. Keep journal text out of allowed string fields (FR-18, FR-19, FR-25).
- **Task 14 · Route inventory.** Default composition skips missing router modules during incremental development. Require all 13 routers explicitly in the final integration test and compare the 47 public method/path pairs with the design. Verify authentication on each protected route and keep maintenance outside OpenAPI.

## Verification scope

The initial local database service was unavailable. A fresh disposable PostgreSQL 17 container ran the full suite with **75 passed in 7.89 seconds** and was removed afterward. Import Linter kept its one contract. The separate probes above used synthetic data. No live Neon deployment, provider calls, GitHub Actions run or native ARM64 execution was performed. This review leaves implementation and task numbering unchanged.
