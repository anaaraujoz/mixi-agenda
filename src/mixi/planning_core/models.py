"""SQLAlchemy ORM models for the planning.* schema (12 tables)."""

from __future__ import annotations

import uuid
from datetime import date, datetime, time
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    PrimaryKeyConstraint,
    Text,
    Time,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from mixi.shared.models import Base


class UserSettings(Base):
    __tablename__ = "user_settings"
    __table_args__ = (
        CheckConstraint(
            "default_appointment_reminder_minutes BETWEEN 0 AND 40320",
            name="ck_user_settings_default_reminder_range",
        ),
        {"schema": "planning"},
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("core.users.id"), primary_key=True
    )
    default_appointment_reminder_minutes: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("30")
    )
    daily_paper_reminder_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    cloud_vision_consent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    cloud_vision_consent_version: Mapped[str | None] = mapped_column(Text, nullable=True)
    cloud_vision_consent_revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class GoogleConnection(Base):
    __tablename__ = "google_connections"
    __table_args__ = (
        UniqueConstraint("user_id", "id", name="uq_google_connections_user_id"),
        CheckConstraint(
            "status IN ('connected', 'reauth_required', 'revoked')",
            name="ck_google_connections_status",
        ),
        {"schema": "planning"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("core.users.id"), nullable=False
    )
    google_account_sub: Mapped[str] = mapped_column(Text, nullable=False)
    encrypted_access_token: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    encrypted_refresh_token: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    encryption_key_id: Mapped[str] = mapped_column(Text, nullable=False)
    token_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    primary_calendar_id: Mapped[str] = mapped_column(Text, nullable=False)
    primary_tasklist_id: Mapped[str] = mapped_column(Text, nullable=False)
    calendar_sync_token: Mapped[str | None] = mapped_column(Text, nullable=True)
    tasks_last_synced_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    status: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class OAuthAttempt(Base):
    __tablename__ = "oauth_attempts"
    __table_args__ = ({"schema": "planning"},)

    state_hash: Mapped[str] = mapped_column(Text, primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("core.users.id"), nullable=False
    )
    code_verifier_encrypted: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    encryption_key_id: Mapped[str] = mapped_column(Text, nullable=False)
    redirect_uri: Mapped[str] = mapped_column(Text, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PlannerSpread(Base):
    __tablename__ = "planner_spreads"
    __table_args__ = (
        UniqueConstraint("user_id", "id", name="uq_planner_spreads_user_id"),
        CheckConstraint("layout_type IN ('daily', 'weekly')", name="ck_planner_spreads_layout"),
        CheckConstraint("date_end >= date_start", name="ck_planner_spreads_date_order"),
        {"schema": "planning"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("core.users.id"), nullable=False
    )
    spread_key: Mapped[str] = mapped_column(Text, nullable=False)
    layout_type: Mapped[str] = mapped_column(Text, nullable=False)
    date_start: Mapped[date] = mapped_column(Date, nullable=False)
    date_end: Mapped[date] = mapped_column(Date, nullable=False)
    last_scanned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PlannerEntry(Base):
    __tablename__ = "planner_entries"
    __table_args__ = (
        UniqueConstraint("user_id", "id", name="uq_planner_entries_user_id"),
        ForeignKeyConstraint(
            ["user_id", "google_connection_id"],
            ["planning.google_connections.user_id", "planning.google_connections.id"],
            name="fk_planner_entries_user_google_connection",
        ),
        CheckConstraint("kind IN ('appointment', 'task')", name="ck_planner_entries_kind"),
        CheckConstraint("btrim(title) <> ''", name="ck_planner_entries_title_nonblank"),
        CheckConstraint(
            "ends_at IS NULL OR starts_at IS NULL OR ends_at >= starts_at",
            name="ck_planner_entries_time_order",
        ),
        CheckConstraint(
            "all_day_end_date IS NULL OR all_day_start_date IS NULL OR all_day_end_date >= all_day_start_date",
            name="ck_planner_entries_all_day_order",
        ),
        CheckConstraint(
            "reminder_minutes IS NULL OR (reminder_minutes BETWEEN 0 AND 40320)",
            name="ck_planner_entries_reminder_range",
        ),
        CheckConstraint(
            "reminder_source IS NULL OR reminder_source IN ('default', 'handwritten', 'user_override', 'remote_calendar')",
            name="ck_planner_entries_reminder_source",
        ),
        CheckConstraint(
            "source IN ('scan', 'quick_capture', 'google_import')",
            name="ck_planner_entries_source",
        ),
        CheckConstraint(
            "external_provider IN ('google_calendar', 'google_tasks')",
            name="ck_planner_entries_external_provider",
        ),
        CheckConstraint(
            "(kind = 'appointment' AND external_provider = 'google_calendar') OR "
            "(kind = 'task' AND external_provider = 'google_tasks')",
            name="ck_planner_entries_kind_provider_match",
        ),
        CheckConstraint(
            "remote_state IN ('present', 'deleted', 'unavailable')",
            name="ck_planner_entries_remote_state",
        ),
        CheckConstraint(
            "sync_state IN ('synced', 'pending_push', 'sync_failed', 'deleted_locally', 'tombstoned')",
            name="ck_planner_entries_sync_state",
        ),
        Index(
            "uq_planner_entries_external_identity",
            "user_id",
            "google_connection_id",
            "external_provider",
            "external_collection_id",
            "external_id",
            unique=True,
            postgresql_where=text("external_id IS NOT NULL"),
        ),
        Index("ix_planner_entries_user_starts_at", "user_id", "starts_at"),
        Index("ix_planner_entries_user_due_completed", "user_id", "due_date", "is_completed"),
        {"schema": "planning"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("core.users.id"), nullable=False
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    entry_timezone: Mapped[str | None] = mapped_column(Text, nullable=True)
    all_day_start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    all_day_end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    local_scheduled_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    reminder_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reminder_source: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_completed: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    source: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'scan'"))
    google_connection_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    external_provider: Mapped[str] = mapped_column(Text, nullable=False)
    external_collection_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    external_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    external_etag: Mapped[str | None] = mapped_column(Text, nullable=True)
    external_updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    remote_state: Mapped[str] = mapped_column(Text, nullable=False)
    last_accepted_digital_snapshot: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB, nullable=True
    )
    sync_state: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class SpreadEntry(Base):
    __tablename__ = "spread_entries"
    __table_args__ = (
        PrimaryKeyConstraint("user_id", "spread_id", "planner_entry_id"),
        ForeignKeyConstraint(
            ["user_id", "spread_id"],
            ["planning.planner_spreads.user_id", "planning.planner_spreads.id"],
            name="fk_spread_entries_user_spread",
        ),
        ForeignKeyConstraint(
            ["user_id", "planner_entry_id"],
            ["planning.planner_entries.user_id", "planning.planner_entries.id"],
            name="fk_spread_entries_user_entry",
        ),
        CheckConstraint(
            "association_status IN ('active', 'retired')",
            name="ck_spread_entries_status",
        ),
        Index(
            "ix_spread_entries_user_spread_status",
            "user_id",
            "spread_id",
            "association_status",
        ),
        {"schema": "planning"},
    )

    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    spread_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    planner_entry_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    last_confirmed_paper_snapshot: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB, nullable=True
    )
    last_seen_scan_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    association_status: Mapped[str] = mapped_column(Text, nullable=False)


class PendingPaperNote(Base):
    __tablename__ = "pending_paper_notes"
    __table_args__ = (
        UniqueConstraint("user_id", "id", name="uq_pending_paper_notes_user_id"),
        UniqueConstraint("user_id", "planner_entry_id", name="uq_pending_paper_notes_user_entry"),
        ForeignKeyConstraint(
            ["user_id", "planner_entry_id"],
            ["planning.planner_entries.user_id", "planning.planner_entries.id"],
            name="fk_pending_paper_notes_user_entry",
        ),
        CheckConstraint(
            "status IN ('pending', 'written_down')",
            name="ck_pending_paper_notes_status",
        ),
        CheckConstraint(
            "written_down_via IS NULL OR written_down_via IN ('manual', 'scan')",
            name="ck_pending_paper_notes_via",
        ),
        CheckConstraint(
            "(status = 'pending' AND written_down_at IS NULL AND written_down_via IS NULL) OR "
            "(status = 'written_down' AND written_down_at IS NOT NULL AND written_down_via IS NOT NULL)",
            name="ck_pending_paper_notes_written_down_consistency",
        ),
        Index("ix_pending_paper_notes_user_status", "user_id", "status"),
        {"schema": "planning"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    planner_entry_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    reminder_override_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    written_down_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    written_down_via: Mapped[str | None] = mapped_column(Text, nullable=True)


class ScanSession(Base):
    __tablename__ = "scan_sessions"
    __table_args__ = (
        UniqueConstraint("user_id", "id", name="uq_scan_sessions_user_id"),
        ForeignKeyConstraint(
            ["user_id", "spread_id"],
            ["planning.planner_spreads.user_id", "planning.planner_spreads.id"],
            name="fk_scan_sessions_user_spread",
        ),
        CheckConstraint(
            "extractor_source IN ('cloud_vlm', 'on_device_vlm')",
            name="ck_scan_sessions_extractor_source",
        ),
        CheckConstraint(
            "readability_status IS NULL OR readability_status IN ('ok', 'partial', 'unreadable')",
            name="ck_scan_sessions_readability_status",
        ),
        CheckConstraint(
            "status IN ('processing', 'review_ready', 'unreadable', 'partially_confirmed', "
            "'completed', 'abandoned', 'failed', 'expired')",
            name="ck_scan_sessions_status",
        ),
        CheckConstraint(
            "(status = 'processing' AND readability_status IS NULL) OR "
            "(status IN ('review_ready', 'partially_confirmed', 'completed') "
            "AND readability_status IS NOT NULL AND readability_status IN ('ok', 'partial')) OR "
            "(status = 'unreadable' AND readability_status IS NOT NULL AND readability_status = 'unreadable') OR "
            "(status IN ('abandoned', 'failed', 'expired'))",
            name="ck_scan_sessions_readability_state",
        ),
        Index(
            "uq_scan_sessions_user_request_id",
            "user_id",
            "request_id",
            unique=True,
            postgresql_where=text("request_id IS NOT NULL"),
        ),
        Index(
            "ix_scan_sessions_cloud_admission",
            "created_at",
            "user_id",
            postgresql_where=text("extractor_source = 'cloud_vlm'"),
        ),
        {"schema": "planning"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("core.users.id"), nullable=False
    )
    request_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    spread_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    extractor_source: Mapped[str] = mapped_column(Text, nullable=False)
    schema_version: Mapped[str] = mapped_column(Text, nullable=False)
    readability_status: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    session_review_revision: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("1")
    )
    extracted_page_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    draft_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ScanProposal(Base):
    __tablename__ = "scan_proposals"
    __table_args__ = (
        UniqueConstraint("user_id", "id", name="uq_scan_proposals_user_id"),
        ForeignKeyConstraint(
            ["user_id", "scan_session_id"],
            ["planning.scan_sessions.user_id", "planning.scan_sessions.id"],
            name="fk_scan_proposals_user_session",
        ),
        ForeignKeyConstraint(
            ["user_id", "target_entry_id"],
            ["planning.planner_entries.user_id", "planning.planner_entries.id"],
            name="fk_scan_proposals_user_target_entry",
        ),
        ForeignKeyConstraint(
            ["user_id", "target_paper_note_id"],
            ["planning.pending_paper_notes.user_id", "planning.pending_paper_notes.id"],
            name="fk_scan_proposals_user_target_note",
        ),
        CheckConstraint(
            "bucket IN ('ready', 'missing_appointment', 'uncertain_match', 'conflict')",
            name="ck_scan_proposals_bucket",
        ),
        CheckConstraint(
            "detection_kind IN ('addition', 'update', 'completion', 'missing_appointment', "
            "'uncertain_entry_match', 'uncertain_note_match', 'conflict_present', "
            "'conflict_deleted', 'remote_unavailable', 'written_down_match')",
            name="ck_scan_proposals_detection_kind",
        ),
        CheckConstraint(
            "review_status IN ('pending', 'confirmed', 'discarded', 'kept')",
            name="ck_scan_proposals_review_status",
        ),
        CheckConstraint(
            "user_decision IS NULL OR user_decision IN ('apply', 'keep', 'remove_missing', "
            "'accept_match', 'confirm_written_down', 'create_separately', 'discard', "
            "'use_paper', 'keep_google', 'custom_edit', 'recreate', 'keep_deleted', "
            "'refresh', 'defer')",
            name="ck_scan_proposals_user_decision",
        ),
        CheckConstraint(
            "reviewed_remote_state IS NULL OR reviewed_remote_state IN ('present', 'deleted', 'unavailable')",
            name="ck_scan_proposals_reviewed_remote_state",
        ),
        CheckConstraint(
            "confidence IS NULL OR (confidence >= 0.0 AND confidence <= 1.0)",
            name="ck_scan_proposals_confidence_range",
        ),
        Index(
            "ix_scan_proposals_session_bucket_status",
            "user_id",
            "scan_session_id",
            "bucket",
            "review_status",
        ),
        {"schema": "planning"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    scan_session_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    revision: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    source_entry_temp_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    bucket: Mapped[str] = mapped_column(Text, nullable=False)
    detection_kind: Mapped[str] = mapped_column(Text, nullable=False)
    review_status: Mapped[str] = mapped_column(Text, nullable=False)
    user_decision: Mapped[str | None] = mapped_column(Text, nullable=True)
    target_entry_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    target_paper_note_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    candidate_ids_json: Mapped[dict[str, Any] | list[Any] | None] = mapped_column(
        JSONB, nullable=True
    )
    proposed_payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    reviewed_google_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    reviewed_external_etag: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_remote_state: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    match_reason: Mapped[str | None] = mapped_column(Text, nullable=True)


class SyncOperation(Base):
    __tablename__ = "sync_operations"
    __table_args__ = (
        UniqueConstraint("user_id", "id", name="uq_sync_operations_user_id"),
        UniqueConstraint(
            "user_id",
            "operation_type",
            "idempotency_key",
            name="uq_sync_operations_idempotency",
        ),
        ForeignKeyConstraint(
            ["user_id", "scan_session_id"],
            ["planning.scan_sessions.user_id", "planning.scan_sessions.id"],
            name="fk_sync_operations_user_session",
        ),
        CheckConstraint(
            "operation_type IN ('batch_confirm', 'exception_resolve', 'quick_capture', 'task_status_update')",
            name="ck_sync_operations_type",
        ),
        CheckConstraint(
            "status IN ('in_progress', 'succeeded', 'partial_failure', 'failed')",
            name="ck_sync_operations_status",
        ),
        {"schema": "planning"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("core.users.id"), nullable=False
    )
    idempotency_key: Mapped[str] = mapped_column(Text, nullable=False)
    operation_type: Mapped[str] = mapped_column(Text, nullable=False)
    request_fingerprint: Mapped[str] = mapped_column(Text, nullable=False)
    scan_session_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    response_snapshot_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class SyncOperationItem(Base):
    __tablename__ = "sync_operation_items"
    __table_args__ = (
        UniqueConstraint("user_id", "id", name="uq_sync_operation_items_user_id"),
        UniqueConstraint("user_id", "item_idempotency_key", name="uq_sync_operation_items_idem"),
        ForeignKeyConstraint(
            ["user_id", "scan_session_id"],
            ["planning.scan_sessions.user_id", "planning.scan_sessions.id"],
            name="fk_sync_item_scan_session_id",
            ondelete="SET NULL (scan_session_id)",
        ),
        ForeignKeyConstraint(
            ["user_id", "proposal_id"],
            ["planning.scan_proposals.user_id", "planning.scan_proposals.id"],
            name="fk_sync_item_proposal_id",
            ondelete="SET NULL (proposal_id)",
        ),
        ForeignKeyConstraint(
            ["user_id", "operation_id"],
            ["planning.sync_operations.user_id", "planning.sync_operations.id"],
            name="fk_sync_operation_items_user_operation",
        ),
        ForeignKeyConstraint(
            ["user_id", "planner_entry_id"],
            ["planning.planner_entries.user_id", "planning.planner_entries.id"],
            name="fk_sync_operation_items_user_entry",
        ),
        ForeignKeyConstraint(
            ["user_id", "google_connection_id"],
            ["planning.google_connections.user_id", "planning.google_connections.id"],
            name="fk_sync_operation_items_user_google_connection",
        ),
        CheckConstraint(
            "effect_type IN ('create_event', 'update_event', 'delete_event', 'recreate_event', "
            "'create_task', 'update_task', 'set_task_completed', 'mark_written_down')",
            name="ck_sync_operation_items_effect_type",
        ),
        CheckConstraint(
            "status IN ('queued', 'executing', 'succeeded', 'retryable_failure', "
            "'outcome_unknown', 'blocked_auth', 'conflict')",
            name="ck_sync_operation_items_status",
        ),
        Index(
            "ix_sync_operation_items_due",
            "status",
            "next_retry_at",
            "lease_expires_at",
        ),
        {"schema": "planning"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    operation_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    proposal_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    proposal_revision: Mapped[int | None] = mapped_column(Integer, nullable=True)
    scan_session_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    planner_entry_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    google_connection_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    effect_type: Mapped[str] = mapped_column(Text, nullable=False)
    qualifies_for_scan_reward: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    item_idempotency_key: Mapped[str] = mapped_column(Text, nullable=False)
    client_calendar_event_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    confirmed_payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    confirmed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    confirmed_timezone: Mapped[str] = mapped_column(Text, nullable=False)
    confirmed_local_date: Mapped[date] = mapped_column(Date, nullable=False)
    expected_entry_version: Mapped[int] = mapped_column(Integer, nullable=False)
    expected_external_etag: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    external_result_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    next_retry_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    lease_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_error_code: Mapped[str | None] = mapped_column(Text, nullable=True)


class RewardOutboxEvent(Base):
    __tablename__ = "reward_outbox_events"
    __table_args__ = (
        CheckConstraint(
            "reward_type IN ('qualifying_scan', 'note_written_down')",
            name="ck_reward_outbox_events_type",
        ),
        Index(
            "ix_reward_outbox_due",
            "next_retry_at",
            "lease_expires_at",
            postgresql_where=text("acknowledged_at IS NULL"),
        ),
        {"schema": "planning"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("core.users.id"), nullable=False
    )
    reward_type: Mapped[str] = mapped_column(Text, nullable=False)
    source_dedup_key: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    eligibility_timezone: Mapped[str] = mapped_column(Text, nullable=False)
    local_calendar_date: Mapped[date] = mapped_column(Date, nullable=False)
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    next_retry_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    lease_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
