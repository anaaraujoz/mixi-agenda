"""TDD tests for Alembic migrations (001-003), constraints, least-privilege roles, and tenant FKs."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timezone

import psycopg
import pytest
from psycopg import errors as pg_errors

from conftest import run_alembic_downgrade, run_alembic_upgrade

EXPECTED_TABLES = {
    "core": {"users"},
    "planning": {
        "user_settings",
        "google_connections",
        "oauth_attempts",
        "planner_spreads",
        "planner_entries",
        "spread_entries",
        "pending_paper_notes",
        "scan_sessions",
        "scan_proposals",
        "sync_operations",
        "sync_operation_items",
        "reward_outbox_events",
    },
    "economy": {
        "credit_wallets",
        "credit_ledger",
        "idempotency_records",
        "processed_reward_events",
        "ad_reward_sessions",
        "credit_purchases",
        "accessories",
        "user_accessories",
        "mascot_outfits",
    },
}


def _seed_user(conn: psycopg.Connection, user_id: uuid.UUID, tz: str = "America/Sao_Paulo") -> None:
    now = datetime.now(timezone.utc)
    conn.execute(
        """
        INSERT INTO core.users (id, status, timezone, created_at, updated_at)
        VALUES (%s, 'active', %s, %s, %s)
        """,
        (user_id, tz, now, now),
    )


def test_all_22_tables_and_key_indexes_exist(migrated_db: dict[str, str]):
    with psycopg.connect(migrated_db["migration_dsn"]) as conn:
        rows = conn.execute(
            """
            SELECT table_schema, table_name
            FROM information_schema.tables
            WHERE table_schema IN ('core', 'planning', 'economy') AND table_type = 'BASE TABLE'
            """
        ).fetchall()
        actual: dict[str, set[str]] = {"core": set(), "planning": set(), "economy": set()}
        for schema, name in rows:
            actual[schema].add(name)
        assert actual == EXPECTED_TABLES
        assert sum(len(v) for v in actual.values()) == 22

        index_rows = conn.execute(
            """
            SELECT schemaname, tablename, indexname, indexdef
            FROM pg_indexes
            WHERE schemaname IN ('core', 'planning', 'economy')
            """
        ).fetchall()
        index_defs = {name: definition for _, _, name, definition in index_rows}
        assert "ix_scan_sessions_cloud_admission" in index_defs
        assert "WHERE (extractor_source = 'cloud_vlm'::text)" in index_defs["ix_scan_sessions_cloud_admission"]
        assert "ix_credit_ledger_user_type_date" in index_defs
        assert "DESC" in index_defs["ix_credit_ledger_user_type_date"]
        assert "uq_credit_ledger_daily_planning_reward" in index_defs
        assert "uq_scan_sessions_user_request_id" in index_defs
        assert "uq_reward_outbox_unacked" in index_defs or "ix_reward_outbox_due" in index_defs
        assert "ix_sync_operation_items_due" in index_defs
        assert "ix_scan_proposals_session_bucket_status" in index_defs


def test_scan_sessions_readability_state_constraint(migrated_db: dict[str, str]):
    user_id = uuid.uuid4()
    now = datetime.now(timezone.utc)
    with psycopg.connect(migrated_db["admin_dsn"], autocommit=True) as conn:
        _seed_user(conn, user_id)

        def insert_session(status: str, readability: str | None) -> None:
            conn.execute(
                """
                INSERT INTO planning.scan_sessions (
                    id, user_id, extractor_source, schema_version,
                    readability_status, status, session_review_revision,
                    created_at, draft_expires_at
                )
                VALUES (%s, %s, 'cloud_vlm', '1.0.0', %s, %s, 1, %s, %s)
                """,
                (uuid.uuid4(), user_id, readability, status, now, now),
            )

        # Valid combinations.
        insert_session("processing", None)
        insert_session("failed", None)
        insert_session("abandoned", None)
        insert_session("expired", None)
        insert_session("review_ready", "ok")
        insert_session("review_ready", "partial")
        insert_session("partially_confirmed", "ok")
        insert_session("completed", "ok")
        insert_session("unreadable", "unreadable")

        # Invalid combinations.
        for bad_status, bad_readability in [
            ("review_ready", None),
            ("partially_confirmed", None),
            ("completed", None),
            ("unreadable", None),
            ("processing", "ok"),
            ("review_ready", "unreadable"),
            ("unreadable", "ok"),
        ]:
            with pytest.raises(pg_errors.CheckViolation):
                insert_session(bad_status, bad_readability)


def test_pending_paper_notes_and_credit_ledger_check_constraints(migrated_db: dict[str, str]):
    user_id = uuid.uuid4()
    entry_id = uuid.uuid4()
    now = datetime.now(timezone.utc)
    with psycopg.connect(migrated_db["admin_dsn"], autocommit=True) as conn:
        _seed_user(conn, user_id)
        conn.execute(
            """
            INSERT INTO planning.planner_entries (
                id, user_id, version, kind, title, external_provider,
                remote_state, sync_state, created_at, updated_at
            )
            VALUES (%s, %s, 1, 'task', 'Comprar leite', 'google_tasks', 'present', 'synced', %s, %s)
            """,
            (entry_id, user_id, now, now),
        )
        # Pending with written_down_at set must fail.
        with pytest.raises(pg_errors.CheckViolation):
            conn.execute(
                """
                INSERT INTO planning.pending_paper_notes (
                    id, user_id, planner_entry_id, status, written_down_at, written_down_via
                )
                VALUES (%s, %s, %s, 'pending', %s, 'manual')
                """,
                (uuid.uuid4(), user_id, entry_id, now),
            )
        # Written down without timestamp/via must fail.
        with pytest.raises(pg_errors.CheckViolation):
            conn.execute(
                """
                INSERT INTO planning.pending_paper_notes (
                    id, user_id, planner_entry_id, status
                )
                VALUES (%s, %s, %s, 'written_down')
                """,
                (uuid.uuid4(), user_id, entry_id),
            )
        # Valid pending note.
        conn.execute(
            """
            INSERT INTO planning.pending_paper_notes (id, user_id, planner_entry_id, status)
            VALUES (%s, %s, %s, 'pending')
            """,
            (uuid.uuid4(), user_id, entry_id),
        )

        # Ledger reward_scan must be exactly 5 and require local_calendar_date.
        with pytest.raises(pg_errors.CheckViolation):
            conn.execute(
                """
                INSERT INTO economy.credit_ledger (
                    id, user_id, idempotency_key, entry_type, amount, local_calendar_date, created_at
                )
                VALUES (%s, %s, %s, 'reward_scan', 10, %s, %s)
                """,
                (uuid.uuid4(), user_id, f"k-{uuid.uuid4()}", date(2026, 12, 22), now),
            )
        with pytest.raises(pg_errors.CheckViolation):
            conn.execute(
                """
                INSERT INTO economy.credit_ledger (
                    id, user_id, idempotency_key, entry_type, amount, local_calendar_date, created_at
                )
                VALUES (%s, %s, %s, 'reward_scan', 5, NULL, %s)
                """,
                (uuid.uuid4(), user_id, f"k-{uuid.uuid4()}", now),
            )


def test_downgrade_base_and_reupgrade_head(isolated_db: dict[str, str]):
    migration_dsn = isolated_db["migration_dsn"]
    run_alembic_upgrade(migration_dsn, "head")
    run_alembic_downgrade(migration_dsn, "base")

    with psycopg.connect(migration_dsn) as conn:
        remaining = conn.execute(
            """
            SELECT schema_name FROM information_schema.schemata
            WHERE schema_name IN ('core', 'planning', 'economy')
            """
        ).fetchall()
        assert remaining == []

    # Re-upgrade cleanly for downstream fixtures.
    run_alembic_upgrade(migration_dsn, "head")
    with psycopg.connect(migration_dsn) as conn:
        count = conn.execute(
            """
            SELECT count(*) FROM information_schema.tables
            WHERE table_schema IN ('core', 'planning', 'economy') AND table_type = 'BASE TABLE'
            """
        ).fetchone()[0]
        assert count == 22


def test_least_privilege_role_matrix(migrated_db: dict[str, str]):
    user_id = uuid.uuid4()
    with psycopg.connect(migrated_db["admin_dsn"], autocommit=True) as conn:
        _seed_user(conn, user_id)

    # mixi_economy_role
    with psycopg.connect(migrated_db["economy_dsn"], autocommit=True) as conn:
        row = conn.execute("SELECT timezone FROM core.users WHERE id = %s", (user_id,)).fetchone()
        assert row == ("America/Sao_Paulo",)
        conn.execute(
            "INSERT INTO economy.credit_wallets (user_id, available_balance, updated_at) VALUES (%s, 0, now())",
            (user_id,),
        )
        with pytest.raises(pg_errors.InsufficientPrivilege):
            conn.execute("SELECT * FROM planning.planner_entries")
        with pytest.raises(pg_errors.InsufficientPrivilege):
            conn.execute("SELECT * FROM planning.reward_outbox_events")
        with pytest.raises(pg_errors.InsufficientPrivilege):
            conn.execute("UPDATE core.users SET timezone = 'UTC' WHERE id = %s", (user_id,))

    # mixi_planning_role
    with psycopg.connect(migrated_db["planning_dsn"], autocommit=True) as conn:
        conn.execute("SELECT id, timezone FROM core.users WHERE id = %s", (user_id,))
        conn.execute(
            "UPDATE core.users SET timezone = 'America/Manaus', updated_at = now() WHERE id = %s",
            (user_id,),
        )
        with pytest.raises(pg_errors.InsufficientPrivilege):
            conn.execute("UPDATE core.users SET status = 'deleted' WHERE id = %s", (user_id,))
        with pytest.raises(pg_errors.InsufficientPrivilege):
            conn.execute("UPDATE core.users SET deleted_at = now() WHERE id = %s", (user_id,))
        with pytest.raises(pg_errors.InsufficientPrivilege):
            conn.execute("SELECT * FROM economy.credit_wallets")
        conn.execute(
            """
            INSERT INTO planning.reward_outbox_events (
                id, user_id, reward_type, source_dedup_key,
                occurred_at, eligibility_timezone, local_calendar_date
            )
            VALUES (%s, %s, 'qualifying_scan', %s, now(), 'America/Manaus', '2026-12-22')
            """,
            (uuid.uuid4(), user_id, f"scan:{uuid.uuid4()}:qualifying_scan"),
        )

    # mixi_outbox_relay_role
    with psycopg.connect(migrated_db["relay_dsn"], autocommit=True) as conn:
        rows = conn.execute("SELECT id FROM planning.reward_outbox_events WHERE user_id = %s", (user_id,)).fetchall()
        assert len(rows) >= 1
        conn.execute(
            "UPDATE planning.reward_outbox_events SET attempt_count = attempt_count + 1 WHERE id = %s",
            (rows[0][0],),
        )
        for forbidden_sql in [
            "SELECT * FROM planning.planner_entries",
            "SELECT * FROM planning.pending_paper_notes",
            "SELECT * FROM planning.scan_proposals",
            "SELECT * FROM planning.google_connections",
            "SELECT * FROM core.users",
            "SELECT * FROM economy.credit_wallets",
        ]:
            with pytest.raises(pg_errors.InsufficientPrivilege):
                conn.execute(forbidden_sql)


def test_cross_user_direct_sql_references_rejected(migrated_db: dict[str, str]):
    """TDD Invariant #20: composite tenant foreign keys block cross-user references."""
    user_a = uuid.uuid4()
    user_b = uuid.uuid4()
    now = datetime.now(timezone.utc)
    conn_a = uuid.uuid4()
    spread_a = uuid.uuid4()
    entry_a = uuid.uuid4()
    session_a = uuid.uuid4()
    op_a = uuid.uuid4()
    ledger_a = uuid.uuid4()
    accessory_id = uuid.uuid4()

    with psycopg.connect(migrated_db["admin_dsn"], autocommit=True) as conn:
        _seed_user(conn, user_a)
        _seed_user(conn, user_b)
        conn.execute(
            """
            INSERT INTO planning.google_connections (
                id, user_id, google_account_sub, encrypted_access_token, encrypted_refresh_token,
                encryption_key_id, token_expires_at, primary_calendar_id, primary_tasklist_id,
                status, created_at, updated_at
            )
            VALUES (%s, %s, 'sub-a', E'\\x01', E'\\x02', 'k1', %s, 'primary', '@default', 'connected', %s, %s)
            """,
            (conn_a, user_a, now, now, now),
        )
        conn.execute(
            """
            INSERT INTO planning.planner_spreads (
                id, user_id, spread_key, layout_type, date_start, date_end
            )
            VALUES (%s, %s, 'daily:2026-12-22', 'daily', '2026-12-22', '2026-12-22')
            """,
            (spread_a, user_a),
        )
        conn.execute(
            """
            INSERT INTO planning.planner_entries (
                id, user_id, version, kind, title, google_connection_id,
                external_provider, remote_state, sync_state, created_at, updated_at
            )
            VALUES (%s, %s, 1, 'appointment', 'Dentista', %s, 'google_calendar', 'present', 'synced', %s, %s)
            """,
            (entry_a, user_a, conn_a, now, now),
        )
        conn.execute(
            """
            INSERT INTO planning.scan_sessions (
                id, user_id, spread_id, extractor_source, schema_version,
                readability_status, status, session_review_revision, created_at, draft_expires_at
            )
            VALUES (%s, %s, %s, 'cloud_vlm', '1.0.0', 'ok', 'review_ready', 1, %s, %s)
            """,
            (session_a, user_a, spread_a, now, now),
        )
        conn.execute(
            """
            INSERT INTO planning.sync_operations (
                id, user_id, idempotency_key, operation_type, request_fingerprint,
                scan_session_id, status, created_at, updated_at
            )
            VALUES (%s, %s, 'idem-a', 'batch_confirm', 'hash-a', %s, 'in_progress', %s, %s)
            """,
            (op_a, user_a, session_a, now, now),
        )
        conn.execute(
            """
            INSERT INTO economy.credit_ledger (
                id, user_id, idempotency_key, entry_type, amount, local_calendar_date, created_at
            )
            VALUES (%s, %s, %s, 'reward_scan', 5, '2026-12-22', %s)
            """,
            (ledger_a, user_a, f"led-{uuid.uuid4()}", now),
        )
        conn.execute(
            """
            INSERT INTO economy.accessories (
                id, slug, display_name, slot, credit_price, price_version, asset_key, asset_url
            )
            VALUES (%s, %s, 'Chapéu', 'hat', 10, 1, 'hat-1', 'https://assets.example/hat-1.png')
            """,
            (accessory_id, f"hat-{uuid.uuid4().hex[:6]}"),
        )
        conn.execute(
            """
            INSERT INTO economy.user_accessories (user_id, accessory_id, slot, unlocked_at)
            VALUES (%s, %s, 'hat', %s)
            """,
            (user_a, accessory_id, now),
        )

        # User B attempting to reference User A's google_connection_id.
        with pytest.raises(pg_errors.ForeignKeyViolation):
            conn.execute(
                """
                INSERT INTO planning.planner_entries (
                    id, user_id, version, kind, title, google_connection_id,
                    external_provider, remote_state, sync_state, created_at, updated_at
                )
                VALUES (%s, %s, 1, 'appointment', 'Hijack', %s, 'google_calendar', 'present', 'synced', %s, %s)
                """,
                (uuid.uuid4(), user_b, conn_a, now, now),
            )

        # User B attempting to reference User A's spread_id.
        with pytest.raises(pg_errors.ForeignKeyViolation):
            conn.execute(
                """
                INSERT INTO planning.scan_sessions (
                    id, user_id, spread_id, extractor_source, schema_version,
                    readability_status, status, session_review_revision, created_at, draft_expires_at
                )
                VALUES (%s, %s, %s, 'cloud_vlm', '1.0.0', 'ok', 'review_ready', 1, %s, %s)
                """,
                (uuid.uuid4(), user_b, spread_a, now, now),
            )

        # User B attempting to reference User A's planner_entry_id.
        with pytest.raises(pg_errors.ForeignKeyViolation):
            conn.execute(
                """
                INSERT INTO planning.pending_paper_notes (id, user_id, planner_entry_id, status)
                VALUES (%s, %s, %s, 'pending')
                """,
                (uuid.uuid4(), user_b, entry_a),
            )

        # User B attempting to reference User A's scan_session_id in scan_proposals.
        with pytest.raises(pg_errors.ForeignKeyViolation):
            conn.execute(
                """
                INSERT INTO planning.scan_proposals (
                    id, user_id, scan_session_id, revision, bucket, detection_kind,
                    review_status, proposed_payload
                )
                VALUES (%s, %s, %s, 1, 'ready', 'addition', 'pending', '{}'::jsonb)
                """,
                (uuid.uuid4(), user_b, session_a),
            )

        # User B attempting to reference User A's operation_id.
        entry_b = uuid.uuid4()
        conn.execute(
            """
            INSERT INTO planning.planner_entries (
                id, user_id, version, kind, title, external_provider,
                remote_state, sync_state, created_at, updated_at
            )
            VALUES (%s, %s, 1, 'task', 'Task B', 'google_tasks', 'present', 'synced', %s, %s)
            """,
            (entry_b, user_b, now, now),
        )
        with pytest.raises(pg_errors.ForeignKeyViolation):
            conn.execute(
                """
                INSERT INTO planning.sync_operation_items (
                    id, user_id, operation_id, planner_entry_id, effect_type,
                    item_idempotency_key, confirmed_payload, confirmed_at,
                    confirmed_timezone, confirmed_local_date, expected_entry_version, status
                )
                VALUES (%s, %s, %s, %s, 'create_task', 'ik-b', '{}'::jsonb, %s, 'UTC', '2026-12-22', 1, 'queued')
                """,
                (uuid.uuid4(), user_b, op_a, entry_b, now),
            )

        # Hold all other parents valid while swapping only the draft reference.
        op_b, proposal_a, item = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
        conn.execute("""
            INSERT INTO planning.sync_operations
                (id,user_id,idempotency_key,operation_type,request_fingerprint,status,created_at,updated_at)
            VALUES (%s,%s,'idem-b','batch_confirm','hash-b','in_progress',now(),now())
        """, (op_b, user_b))
        conn.execute("""
            INSERT INTO planning.scan_proposals
                (id,user_id,scan_session_id,bucket,detection_kind,review_status,proposed_payload)
            VALUES (%s,%s,%s,'ready','addition','pending','{}')
        """, (proposal_a, user_a, session_a))
        insert_item = """
            INSERT INTO planning.sync_operation_items
                (id,user_id,operation_id,planner_entry_id,effect_type,item_idempotency_key,
                 confirmed_payload,confirmed_at,confirmed_timezone,confirmed_local_date,
                 expected_entry_version,status,scan_session_id,proposal_id)
            VALUES (%s,%s,%s,%s,'create_task','item','{}',now(),'UTC',current_date,1,'queued',%s,%s)
        """
        for scan, proposal in ((session_a, None), (None, proposal_a)):
            with pytest.raises(pg_errors.ForeignKeyViolation):
                conn.execute(insert_item, (item, user_b, op_b, entry_b, scan, proposal))
        conn.execute(insert_item, (item, user_b, op_b, entry_b, None, None))
        for scan, proposal in ((session_a, None), (None, proposal_a)):
            with pytest.raises(pg_errors.ForeignKeyViolation):
                conn.execute("""
                    UPDATE planning.sync_operation_items SET scan_session_id=%s, proposal_id=%s
                    WHERE id=%s
                """, (scan, proposal, item))
        accepted = uuid.uuid4()
        conn.execute(insert_item, (accepted, user_a, op_a, entry_a, session_a, proposal_a))
        conn.execute("DELETE FROM planning.scan_proposals WHERE id=%s", (proposal_a,))
        assert conn.execute("""
            SELECT user_id, proposal_id, confirmed_payload, status
            FROM planning.sync_operation_items WHERE id=%s
        """, (accepted,)).fetchone() == (user_a, None, {}, "queued")

        # User B attempting to reference User A's ledger_entry_id.
        with pytest.raises(pg_errors.ForeignKeyViolation):
            conn.execute(
                """
                INSERT INTO economy.processed_reward_events (
                    event_id, user_id, outcome, ledger_entry_id, processed_at
                )
                VALUES (%s, %s, 'credited', %s, %s)
                """,
                (uuid.uuid4(), user_b, ledger_a, now),
            )

        # User B attempting to equip User A's owned accessory.
        with pytest.raises(pg_errors.ForeignKeyViolation):
            conn.execute(
                """
                INSERT INTO economy.mascot_outfits (user_id, slot, accessory_id, updated_at)
                VALUES (%s, 'hat', %s, %s)
                """,
                (user_b, accessory_id, now),
            )
