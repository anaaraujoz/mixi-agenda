"""Pure Pydantic v2 snapshots shared between scan_pipeline and planning_core.

Avoids importing google_integration gateways into pure reconciliation logic.
"""

from __future__ import annotations

from datetime import date, datetime, time
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class SpreadEntryBaseline(BaseModel):
    """Per-spread last confirmed paper snapshot for 3-way diffing."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    spread_id: UUID
    planner_entry_id: UUID
    association_status: Literal["active", "retired"]
    last_confirmed_paper_snapshot: dict[str, Any] | None = None
    last_seen_scan_id: UUID | None = None


class PlannerEntrySnapshot(BaseModel):
    """Immutable snapshot of a persisted planning.planner_entries row."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: UUID
    version: int
    kind: Literal["appointment", "task"]
    title: str
    notes: str | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    entry_timezone: str | None = None
    all_day_start_date: date | None = None
    all_day_end_date: date | None = None
    due_date: date | None = None
    local_scheduled_time: time | None = None
    reminder_minutes: int | None = None
    reminder_source: Literal["default", "handwritten", "user_override", "remote_calendar"] | None = None
    is_completed: bool = False
    google_connection_id: UUID | None = None
    external_provider: Literal["google_calendar", "google_tasks"]
    external_collection_id: str | None = None
    external_id: str | None = None
    external_etag: str | None = None
    external_updated_at: datetime | None = None
    remote_state: Literal["present", "deleted", "unavailable"] = "present"
    last_accepted_digital_snapshot: dict[str, Any] | None = None
    sync_state: Literal["synced", "pending_push", "sync_failed", "deleted_locally", "tombstoned"] = "synced"


class LiveRemoteEventSnapshot(BaseModel):
    """Live Google Calendar event state fetched for reconciliation."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    external_id: str
    external_etag: str | None = None
    remote_state: Literal["present", "deleted", "unavailable"]
    title: str | None = None
    notes: str | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    all_day_start_date: date | None = None
    all_day_end_date: date | None = None
    reminder_minutes: int | None = None
    updated_at: datetime | None = None


class LiveRemoteTaskSnapshot(BaseModel):
    """Live Google Tasks item state (date-only due, no local scheduled time)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    external_id: str
    external_etag: str | None = None
    remote_state: Literal["present", "deleted", "unavailable"]
    title: str | None = None
    notes: str | None = None
    due_date: date | None = None
    is_completed: bool = False
    updated_at: datetime | None = None


class LiveRemoteState(BaseModel):
    """Combined live remote snapshot for a spread reconciliation pass."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    calendar_events: list[LiveRemoteEventSnapshot] = Field(default_factory=list)
    tasks: list[LiveRemoteTaskSnapshot] = Field(default_factory=list)
    calendar_unavailable: bool = False
    tasks_unavailable: bool = False


class PendingPaperNoteSnapshot(BaseModel):
    """Pending paper-sync note snapshot for quick-note matching."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: UUID
    planner_entry_id: UUID
    title: str
    kind: Literal["appointment", "task"]
    due_date: date | None = None
    starts_at: datetime | None = None
    status: Literal["pending", "written_down"] = "pending"
    reminder_override_at: datetime | None = None


class InFlightOpSnapshot(BaseModel):
    """Active sync_operation_item snapshot used to suppress duplicate scan proposals."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    item_id: UUID
    planner_entry_id: UUID
    effect_type: str
    status: str
    proposal_id: UUID | None = None


class CloudVisionConsentSnapshot(BaseModel):
    """Versioned explicit cloud-processing consent projection (§6)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    active: bool
    version: str | None = None
    granted_at: datetime | None = None
    revoked_at: datetime | None = None


class UserSettingsSnapshot(BaseModel):
    """Account planning preferences including IANA timezone and consent status."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    timezone: str = "UTC"
    default_appointment_reminder_minutes: int = Field(default=30, ge=0, le=40320)
    daily_paper_reminder_time: time | None = None
    cloud_vision_consent: CloudVisionConsentSnapshot = Field(
        default_factory=lambda: CloudVisionConsentSnapshot(active=False)
    )
