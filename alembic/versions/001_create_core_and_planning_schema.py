"""Create core and planning schemas (13 tables, composite tenant FKs, indexes).

Revision ID: 001
Revises:
Create Date: 2026-12-22
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE SCHEMA core")
    op.execute("REVOKE ALL ON SCHEMA core FROM PUBLIC")
    op.execute("CREATE SCHEMA planning")
    op.execute("REVOKE ALL ON SCHEMA planning FROM PUBLIC")

    # 1. core.users
    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("timezone", sa.Text(), nullable=False, server_default=sa.text("'UTC'")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status IN ('active', 'deleted')", name="ck_users_status"),
        schema="core",
    )

    # 2. planning.user_settings
    op.create_table(
        "user_settings",
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("core.users.id"),
            primary_key=True,
        ),
        sa.Column(
            "default_appointment_reminder_minutes",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("30"),
        ),
        sa.Column("daily_paper_reminder_time", sa.Time(), nullable=True),
        sa.Column("cloud_vision_consent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cloud_vision_consent_version", sa.Text(), nullable=True),
        sa.Column("cloud_vision_consent_revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "default_appointment_reminder_minutes BETWEEN 0 AND 40320",
            name="ck_user_settings_default_reminder_range",
        ),
        schema="planning",
    )

    # 3. planning.google_connections
    op.create_table(
        "google_connections",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("core.users.id"),
            nullable=False,
        ),
        sa.Column("google_account_sub", sa.Text(), nullable=False),
        sa.Column("encrypted_access_token", sa.LargeBinary(), nullable=False),
        sa.Column("encrypted_refresh_token", sa.LargeBinary(), nullable=False),
        sa.Column("encryption_key_id", sa.Text(), nullable=False),
        sa.Column("token_expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("primary_calendar_id", sa.Text(), nullable=False),
        sa.Column("primary_tasklist_id", sa.Text(), nullable=False),
        sa.Column("calendar_sync_token", sa.Text(), nullable=True),
        sa.Column("tasks_last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "id", name="uq_google_connections_user_id"),
        sa.CheckConstraint(
            "status IN ('connected', 'reauth_required', 'revoked')",
            name="ck_google_connections_status",
        ),
        schema="planning",
    )

    # 4. planning.oauth_attempts
    op.create_table(
        "oauth_attempts",
        sa.Column("state_hash", sa.Text(), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("core.users.id"),
            nullable=False,
        ),
        sa.Column("code_verifier_encrypted", sa.LargeBinary(), nullable=False),
        sa.Column("encryption_key_id", sa.Text(), nullable=False),
        sa.Column("redirect_uri", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        schema="planning",
    )

    # 5. planning.planner_spreads
    op.create_table(
        "planner_spreads",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("core.users.id"),
            nullable=False,
        ),
        sa.Column("spread_key", sa.Text(), nullable=False),
        sa.Column("layout_type", sa.Text(), nullable=False),
        sa.Column("date_start", sa.Date(), nullable=False),
        sa.Column("date_end", sa.Date(), nullable=False),
        sa.Column("last_scanned_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("user_id", "id", name="uq_planner_spreads_user_id"),
        sa.CheckConstraint("layout_type IN ('daily', 'weekly')", name="ck_planner_spreads_layout"),
        sa.CheckConstraint("date_end >= date_start", name="ck_planner_spreads_date_order"),
        schema="planning",
    )

    # 6. planning.planner_entries
    op.create_table(
        "planner_entries",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("core.users.id"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("entry_timezone", sa.Text(), nullable=True),
        sa.Column("all_day_start_date", sa.Date(), nullable=True),
        sa.Column("all_day_end_date", sa.Date(), nullable=True),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("local_scheduled_time", sa.Time(), nullable=True),
        sa.Column("reminder_minutes", sa.Integer(), nullable=True),
        sa.Column("reminder_source", sa.Text(), nullable=True),
        sa.Column("is_completed", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("source", sa.Text(), nullable=False, server_default=sa.text("'scan'")),
        sa.Column("google_connection_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("external_provider", sa.Text(), nullable=False),
        sa.Column("external_collection_id", sa.Text(), nullable=True),
        sa.Column("external_id", sa.Text(), nullable=True),
        sa.Column("external_etag", sa.Text(), nullable=True),
        sa.Column("external_updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("remote_state", sa.Text(), nullable=False),
        sa.Column("last_accepted_digital_snapshot", postgresql.JSONB(), nullable=True),
        sa.Column("sync_state", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "id", name="uq_planner_entries_user_id"),
        sa.ForeignKeyConstraint(
            ["user_id", "google_connection_id"],
            ["planning.google_connections.user_id", "planning.google_connections.id"],
            name="fk_planner_entries_user_google_connection",
        ),
        sa.CheckConstraint("kind IN ('appointment', 'task')", name="ck_planner_entries_kind"),
        sa.CheckConstraint("btrim(title) <> ''", name="ck_planner_entries_title_nonblank"),
        sa.CheckConstraint(
            "ends_at IS NULL OR starts_at IS NULL OR ends_at >= starts_at",
            name="ck_planner_entries_time_order",
        ),
        sa.CheckConstraint(
            "all_day_end_date IS NULL OR all_day_start_date IS NULL OR all_day_end_date >= all_day_start_date",
            name="ck_planner_entries_all_day_order",
        ),
        sa.CheckConstraint(
            "reminder_minutes IS NULL OR (reminder_minutes BETWEEN 0 AND 40320)",
            name="ck_planner_entries_reminder_range",
        ),
        sa.CheckConstraint(
            "reminder_source IS NULL OR reminder_source IN ('default', 'handwritten', 'user_override', 'remote_calendar')",
            name="ck_planner_entries_reminder_source",
        ),
        sa.CheckConstraint(
            "source IN ('scan', 'quick_capture', 'google_import')",
            name="ck_planner_entries_source",
        ),
        sa.CheckConstraint(
            "external_provider IN ('google_calendar', 'google_tasks')",
            name="ck_planner_entries_external_provider",
        ),
        sa.CheckConstraint(
            "(kind = 'appointment' AND external_provider = 'google_calendar') OR "
            "(kind = 'task' AND external_provider = 'google_tasks')",
            name="ck_planner_entries_kind_provider_match",
        ),
        sa.CheckConstraint(
            "remote_state IN ('present', 'deleted', 'unavailable')",
            name="ck_planner_entries_remote_state",
        ),
        sa.CheckConstraint(
            "sync_state IN ('synced', 'pending_push', 'sync_failed', 'deleted_locally', 'tombstoned')",
            name="ck_planner_entries_sync_state",
        ),
        schema="planning",
    )
    op.create_index(
        "uq_planner_entries_external_identity",
        "planner_entries",
        [
            "user_id",
            "google_connection_id",
            "external_provider",
            "external_collection_id",
            "external_id",
        ],
        unique=True,
        postgresql_where=sa.text("external_id IS NOT NULL"),
        schema="planning",
    )
    op.create_index(
        "ix_planner_entries_user_starts_at",
        "planner_entries",
        ["user_id", "starts_at"],
        schema="planning",
    )
    op.create_index(
        "ix_planner_entries_user_due_completed",
        "planner_entries",
        ["user_id", "due_date", "is_completed"],
        schema="planning",
    )

    # 7. planning.spread_entries
    op.create_table(
        "spread_entries",
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("spread_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("planner_entry_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("last_confirmed_paper_snapshot", postgresql.JSONB(), nullable=True),
        sa.Column("last_seen_scan_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("association_status", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("user_id", "spread_id", "planner_entry_id"),
        sa.ForeignKeyConstraint(
            ["user_id", "spread_id"],
            ["planning.planner_spreads.user_id", "planning.planner_spreads.id"],
            name="fk_spread_entries_user_spread",
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "planner_entry_id"],
            ["planning.planner_entries.user_id", "planning.planner_entries.id"],
            name="fk_spread_entries_user_entry",
        ),
        sa.CheckConstraint(
            "association_status IN ('active', 'retired')",
            name="ck_spread_entries_status",
        ),
        schema="planning",
    )
    op.create_index(
        "ix_spread_entries_user_spread_status",
        "spread_entries",
        ["user_id", "spread_id", "association_status"],
        schema="planning",
    )

    # 8. planning.pending_paper_notes
    op.create_table(
        "pending_paper_notes",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("planner_entry_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("reminder_override_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("written_down_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("written_down_via", sa.Text(), nullable=True),
        sa.UniqueConstraint("user_id", "id", name="uq_pending_paper_notes_user_id"),
        sa.UniqueConstraint("user_id", "planner_entry_id", name="uq_pending_paper_notes_user_entry"),
        sa.ForeignKeyConstraint(
            ["user_id", "planner_entry_id"],
            ["planning.planner_entries.user_id", "planning.planner_entries.id"],
            name="fk_pending_paper_notes_user_entry",
        ),
        sa.CheckConstraint("status IN ('pending', 'written_down')", name="ck_pending_paper_notes_status"),
        sa.CheckConstraint(
            "written_down_via IS NULL OR written_down_via IN ('manual', 'scan')",
            name="ck_pending_paper_notes_via",
        ),
        sa.CheckConstraint(
            "(status = 'pending' AND written_down_at IS NULL AND written_down_via IS NULL) OR "
            "(status = 'written_down' AND written_down_at IS NOT NULL AND written_down_via IS NOT NULL)",
            name="ck_pending_paper_notes_written_down_consistency",
        ),
        schema="planning",
    )
    op.create_index(
        "ix_pending_paper_notes_user_status",
        "pending_paper_notes",
        ["user_id", "status"],
        schema="planning",
    )

    # 9. planning.scan_sessions
    op.create_table(
        "scan_sessions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("core.users.id"),
            nullable=False,
        ),
        sa.Column("request_id", sa.Text(), nullable=True),
        sa.Column("spread_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("extractor_source", sa.Text(), nullable=False),
        sa.Column("schema_version", sa.Text(), nullable=False),
        sa.Column("readability_status", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("session_review_revision", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("extracted_page_json", postgresql.JSONB(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("draft_expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "id", name="uq_scan_sessions_user_id"),
        sa.ForeignKeyConstraint(
            ["user_id", "spread_id"],
            ["planning.planner_spreads.user_id", "planning.planner_spreads.id"],
            name="fk_scan_sessions_user_spread",
        ),
        sa.CheckConstraint(
            "extractor_source IN ('cloud_vlm', 'on_device_vlm')",
            name="ck_scan_sessions_extractor_source",
        ),
        sa.CheckConstraint(
            "readability_status IS NULL OR readability_status IN ('ok', 'partial', 'unreadable')",
            name="ck_scan_sessions_readability_status",
        ),
        sa.CheckConstraint(
            "status IN ('processing', 'review_ready', 'unreadable', 'partially_confirmed', "
            "'completed', 'abandoned', 'failed', 'expired')",
            name="ck_scan_sessions_status",
        ),
        sa.CheckConstraint(
            "(status = 'processing' AND readability_status IS NULL) OR "
            "(status IN ('review_ready', 'partially_confirmed', 'completed') "
            "AND readability_status IS NOT NULL AND readability_status IN ('ok', 'partial')) OR "
            "(status = 'unreadable' AND readability_status IS NOT NULL AND readability_status = 'unreadable') OR "
            "(status IN ('abandoned', 'failed', 'expired'))",
            name="ck_scan_sessions_readability_state",
        ),
        schema="planning",
    )
    op.create_index(
        "uq_scan_sessions_user_request_id",
        "scan_sessions",
        ["user_id", "request_id"],
        unique=True,
        postgresql_where=sa.text("request_id IS NOT NULL"),
        schema="planning",
    )
    op.create_index(
        "ix_scan_sessions_cloud_admission",
        "scan_sessions",
        ["created_at", "user_id"],
        postgresql_where=sa.text("extractor_source = 'cloud_vlm'"),
        schema="planning",
    )

    # 10. planning.scan_proposals
    op.create_table(
        "scan_proposals",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("scan_session_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("source_entry_temp_id", sa.Text(), nullable=True),
        sa.Column("bucket", sa.Text(), nullable=False),
        sa.Column("detection_kind", sa.Text(), nullable=False),
        sa.Column("review_status", sa.Text(), nullable=False),
        sa.Column("user_decision", sa.Text(), nullable=True),
        sa.Column("target_entry_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("target_paper_note_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("candidate_ids_json", postgresql.JSONB(), nullable=True),
        sa.Column("proposed_payload", postgresql.JSONB(), nullable=False),
        sa.Column("reviewed_google_snapshot", postgresql.JSONB(), nullable=True),
        sa.Column("reviewed_external_etag", sa.Text(), nullable=True),
        sa.Column("reviewed_remote_state", sa.Text(), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("match_reason", sa.Text(), nullable=True),
        sa.UniqueConstraint("user_id", "id", name="uq_scan_proposals_user_id"),
        sa.ForeignKeyConstraint(
            ["user_id", "scan_session_id"],
            ["planning.scan_sessions.user_id", "planning.scan_sessions.id"],
            name="fk_scan_proposals_user_session",
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "target_entry_id"],
            ["planning.planner_entries.user_id", "planning.planner_entries.id"],
            name="fk_scan_proposals_user_target_entry",
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "target_paper_note_id"],
            ["planning.pending_paper_notes.user_id", "planning.pending_paper_notes.id"],
            name="fk_scan_proposals_user_target_note",
        ),
        sa.CheckConstraint(
            "bucket IN ('ready', 'missing_appointment', 'uncertain_match', 'conflict')",
            name="ck_scan_proposals_bucket",
        ),
        sa.CheckConstraint(
            "detection_kind IN ('addition', 'update', 'completion', 'missing_appointment', "
            "'uncertain_entry_match', 'uncertain_note_match', 'conflict_present', "
            "'conflict_deleted', 'remote_unavailable', 'written_down_match')",
            name="ck_scan_proposals_detection_kind",
        ),
        sa.CheckConstraint(
            "review_status IN ('pending', 'confirmed', 'discarded', 'kept')",
            name="ck_scan_proposals_review_status",
        ),
        sa.CheckConstraint(
            "user_decision IS NULL OR user_decision IN ('apply', 'keep', 'remove_missing', "
            "'accept_match', 'confirm_written_down', 'create_separately', 'discard', "
            "'use_paper', 'keep_google', 'custom_edit', 'recreate', 'keep_deleted', "
            "'refresh', 'defer')",
            name="ck_scan_proposals_user_decision",
        ),
        sa.CheckConstraint(
            "reviewed_remote_state IS NULL OR reviewed_remote_state IN ('present', 'deleted', 'unavailable')",
            name="ck_scan_proposals_reviewed_remote_state",
        ),
        sa.CheckConstraint(
            "confidence IS NULL OR (confidence >= 0.0 AND confidence <= 1.0)",
            name="ck_scan_proposals_confidence_range",
        ),
        schema="planning",
    )
    op.create_index(
        "ix_scan_proposals_session_bucket_status",
        "scan_proposals",
        ["user_id", "scan_session_id", "bucket", "review_status"],
        schema="planning",
    )

    # 11. planning.sync_operations
    op.create_table(
        "sync_operations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("core.users.id"),
            nullable=False,
        ),
        sa.Column("idempotency_key", sa.Text(), nullable=False),
        sa.Column("operation_type", sa.Text(), nullable=False),
        sa.Column("request_fingerprint", sa.Text(), nullable=False),
        sa.Column("scan_session_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("response_snapshot_json", postgresql.JSONB(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "id", name="uq_sync_operations_user_id"),
        sa.UniqueConstraint(
            "user_id",
            "operation_type",
            "idempotency_key",
            name="uq_sync_operations_idempotency",
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "scan_session_id"],
            ["planning.scan_sessions.user_id", "planning.scan_sessions.id"],
            name="fk_sync_operations_user_session",
        ),
        sa.CheckConstraint(
            "operation_type IN ('batch_confirm', 'exception_resolve', 'quick_capture', 'task_status_update')",
            name="ck_sync_operations_type",
        ),
        sa.CheckConstraint(
            "status IN ('in_progress', 'succeeded', 'partial_failure', 'failed')",
            name="ck_sync_operations_status",
        ),
        schema="planning",
    )

    # 12. planning.sync_operation_items
    op.create_table(
        "sync_operation_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("operation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("proposal_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("proposal_revision", sa.Integer(), nullable=True),
        sa.Column("scan_session_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("planner_entry_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("google_connection_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("effect_type", sa.Text(), nullable=False),
        sa.Column(
            "qualifies_for_scan_reward",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("item_idempotency_key", sa.Text(), nullable=False),
        sa.Column("client_calendar_event_id", sa.Text(), nullable=True),
        sa.Column("confirmed_payload", postgresql.JSONB(), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("confirmed_timezone", sa.Text(), nullable=False),
        sa.Column("confirmed_local_date", sa.Date(), nullable=False),
        sa.Column("expected_entry_version", sa.Integer(), nullable=False),
        sa.Column("expected_external_etag", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("external_result_id", sa.Text(), nullable=True),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("next_retry_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error_code", sa.Text(), nullable=True),
        sa.UniqueConstraint("user_id", "id", name="uq_sync_operation_items_user_id"),
        sa.UniqueConstraint("user_id", "item_idempotency_key", name="uq_sync_operation_items_idem"),
        sa.ForeignKeyConstraint(
            ["user_id", "operation_id"],
            ["planning.sync_operations.user_id", "planning.sync_operations.id"],
            name="fk_sync_operation_items_user_operation",
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "planner_entry_id"],
            ["planning.planner_entries.user_id", "planning.planner_entries.id"],
            name="fk_sync_operation_items_user_entry",
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "google_connection_id"],
            ["planning.google_connections.user_id", "planning.google_connections.id"],
            name="fk_sync_operation_items_user_google_connection",
        ),
        sa.CheckConstraint(
            "effect_type IN ('create_event', 'update_event', 'delete_event', 'recreate_event', "
            "'create_task', 'update_task', 'set_task_completed', 'mark_written_down')",
            name="ck_sync_operation_items_effect_type",
        ),
        sa.CheckConstraint(
            "status IN ('queued', 'executing', 'succeeded', 'retryable_failure', "
            "'outcome_unknown', 'blocked_auth', 'conflict')",
            name="ck_sync_operation_items_status",
        ),
        schema="planning",
    )
    op.create_index(
        "ix_sync_operation_items_due",
        "sync_operation_items",
        ["status", "next_retry_at", "lease_expires_at"],
        schema="planning",
    )

    # 13. planning.reward_outbox_events (sanitized bridge — zero journal fields)
    op.create_table(
        "reward_outbox_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("core.users.id"),
            nullable=False,
        ),
        sa.Column("reward_type", sa.Text(), nullable=False),
        sa.Column("source_dedup_key", sa.Text(), nullable=False, unique=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("eligibility_timezone", sa.Text(), nullable=False),
        sa.Column("local_calendar_date", sa.Date(), nullable=False),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("next_retry_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "reward_type IN ('qualifying_scan', 'note_written_down')",
            name="ck_reward_outbox_events_type",
        ),
        schema="planning",
    )
    op.create_index(
        "ix_reward_outbox_due",
        "reward_outbox_events",
        ["next_retry_at", "lease_expires_at"],
        postgresql_where=sa.text("acknowledged_at IS NULL"),
        schema="planning",
    )


def downgrade() -> None:
    op.drop_table("reward_outbox_events", schema="planning")
    op.drop_table("sync_operation_items", schema="planning")
    op.drop_table("sync_operations", schema="planning")
    op.drop_table("scan_proposals", schema="planning")
    op.drop_table("scan_sessions", schema="planning")
    op.drop_table("pending_paper_notes", schema="planning")
    op.drop_table("spread_entries", schema="planning")
    op.drop_table("planner_entries", schema="planning")
    op.drop_table("planner_spreads", schema="planning")
    op.drop_table("oauth_attempts", schema="planning")
    op.drop_table("google_connections", schema="planning")
    op.drop_table("user_settings", schema="planning")
    op.drop_table("users", schema="core")
    op.execute("DROP SCHEMA IF EXISTS planning")
    op.execute("DROP SCHEMA IF EXISTS core")
