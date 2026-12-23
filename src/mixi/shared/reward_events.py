"""Strict sanitized reward event contract crossing the planning/economy boundary (FR-18, FR-19, FR-25)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

RewardType = Literal["qualifying_scan", "note_written_down"]
RewardProcessingOutcome = Literal[
    "credited",
    "cap_reached",
    "timezone_guard_skipped",
    "duplicate_ignored",
]


def reward_source_key(reward_type: RewardType, source_id: UUID) -> str:
    """Use the persisted scan session or pending note UUID, never request text."""
    prefix = "scan" if reward_type == "qualifying_scan" else "note"
    return f"{prefix}:{source_id}:{reward_type}"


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

    @model_validator(mode="after")
    def validate_source_and_day(self) -> SanitizedRewardEvent:
        parts = self.source_dedup_key.split(":")
        if len(parts) != 3 or self.source_dedup_key != reward_source_key(self.reward_type, UUID(parts[1])):
            raise ValueError("Reward key does not match event type and canonical UUID.")
        if (
            self.occurred_at.astimezone(ZoneInfo(self.eligibility_timezone)).date()
            != self.local_calendar_date
        ):
            raise ValueError("Reward date does not match original local day.")
        return self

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
        except ZoneInfoNotFoundError, ValueError:
            raise ValueError("eligibility_timezone must be a valid IANA timezone.") from None
        return value
