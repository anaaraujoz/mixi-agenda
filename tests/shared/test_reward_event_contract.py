"""TDD tests for strict SanitizedRewardEvent allowlist contract (FR-18, FR-19, FR-25)."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from typing import get_args

import pytest
from pydantic import ValidationError


def test_sanitized_reward_event_valid_payloads():
    from mixi.shared.reward_events import RewardProcessingOutcome, SanitizedRewardEvent

    event = SanitizedRewardEvent(
        event_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        reward_type="qualifying_scan",
        source_dedup_key=f"scan:{uuid.uuid4()}:qualifying_scan",
        occurred_at=datetime(2026, 12, 22, 15, 0, tzinfo=timezone.utc),
        eligibility_timezone="America/Sao_Paulo",
        local_calendar_date=date(2026, 12, 22),
    )
    assert event.reward_type == "qualifying_scan"

    event2 = SanitizedRewardEvent(
        event_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        reward_type="note_written_down",
        source_dedup_key=f"note:{uuid.uuid4()}:note_written_down",
        occurred_at=datetime(2026, 12, 22, 15, 0, tzinfo=timezone.utc),
        eligibility_timezone="America/Manaus",
        local_calendar_date=date(2026, 12, 22),
    )
    assert event2.reward_type == "note_written_down"
    assert set(get_args(RewardProcessingOutcome)) == {
        "credited",
        "cap_reached",
        "timezone_guard_skipped",
        "duplicate_ignored",
    }


@pytest.mark.parametrize(
    ("extra_key", "extra_val"),
    [
        ("title", "Dentista"),
        ("notes", "Levar radiografia"),
        ("photo_bytes", b"raw-jpeg"),
        ("appointment_date", "2026-12-25"),
        ("extracted_text", "Reunião com João"),
    ],
)
def test_sanitized_reward_event_rejects_journal_and_unknown_fields(extra_key: str, extra_val: object):
    from mixi.shared.reward_events import SanitizedRewardEvent

    payload = {
        "event_id": uuid.uuid4(),
        "user_id": uuid.uuid4(),
        "reward_type": "qualifying_scan",
        "source_dedup_key": f"scan:{uuid.uuid4()}:qualifying_scan",
        "occurred_at": datetime(2026, 12, 22, 15, 0, tzinfo=timezone.utc),
        "eligibility_timezone": "America/Sao_Paulo",
        "local_calendar_date": date(2026, 12, 22),
        extra_key: extra_val,
    }
    with pytest.raises(ValidationError):
        SanitizedRewardEvent(**payload)


def test_sanitized_reward_event_rejects_naive_datetime_bad_tz_and_blank_key():
    from mixi.shared.reward_events import SanitizedRewardEvent

    base = {
        "event_id": uuid.uuid4(),
        "user_id": uuid.uuid4(),
        "reward_type": "qualifying_scan",
        "source_dedup_key": f"scan:{uuid.uuid4()}:qualifying_scan",
        "occurred_at": datetime(2026, 12, 22, 15, 0, tzinfo=timezone.utc),
        "eligibility_timezone": "America/Sao_Paulo",
        "local_calendar_date": date(2026, 12, 22),
    }
    with pytest.raises(ValidationError):
        SanitizedRewardEvent(**(base | {"occurred_at": datetime(2026, 12, 22, 15, 0)}))
    with pytest.raises(ValidationError):
        SanitizedRewardEvent(**(base | {"eligibility_timezone": "Not/A_Zone"}))
    with pytest.raises(ValidationError):
        SanitizedRewardEvent(**(base | {"reward_type": "free_bonus"}))
    with pytest.raises(ValidationError):
        SanitizedRewardEvent(**(base | {"source_dedup_key": "   "}))
