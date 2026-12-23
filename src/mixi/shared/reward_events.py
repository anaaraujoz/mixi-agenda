"""Strict sanitized reward event contract crossing the planning/economy boundary (FR-18, FR-19, FR-25)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, field_validator

RewardType = Literal["qualifying_scan", "note_written_down"]
RewardProcessingOutcome = Literal[
    "credited",
    "cap_reached",
    "timezone_guard_skipped",
    "duplicate_ignored",
]


class SanitizedRewardEvent(BaseModel):
    """Opaque reward event with zero journal content, titles, photos, or appointment dates."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    event_id: UUID
    user_id: UUID
    reward_type: RewardType
    source_dedup_key: str
    occurred_at: datetime
    eligibility_timezone: str
    local_calendar_date: date

    @field_validator("source_dedup_key")
    @classmethod
    def validate_source_dedup_key(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("source_dedup_key must not be blank.")
        return stripped

    @field_validator("occurred_at")
    @classmethod
    def validate_occurred_at_tz_aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("occurred_at must be timezone-aware.")
        return value

    @field_validator("eligibility_timezone")
    @classmethod
    def validate_iana_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError("eligibility_timezone must be a valid IANA timezone.") from None
        return value
