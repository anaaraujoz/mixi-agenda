"""User settings service managing IANA timezone, appointment reminders, and versioned cloud consent."""

from __future__ import annotations

import zoneinfo
from collections.abc import Callable
from datetime import UTC, datetime, time
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, StrictBool, StrictInt
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from mixi.planning_core.models import UserSettings
from mixi.shared.errors import FieldError, MixiAPIError
from mixi.shared.models import User
from mixi.shared.planning_contracts import CloudVisionConsentSnapshot, UserSettingsSnapshot

DEFAULT_CLOUD_VISION_CONSENT_VERSION = "2026-12-pt-br-v1"
DEFAULT_APPOINTMENT_REMINDER_MINUTES = 30
MIN_REMINDER_MINUTES = 0
MAX_REMINDER_MINUTES = 40320

_AVAILABLE_TIMEZONES = frozenset(zoneinfo.available_timezones())


def validate_iana_timezone(value: str) -> str:
    """Validate and normalize an IANA timezone string."""
    normalized = value.strip() if isinstance(value, str) else ""
    if not normalized or normalized not in _AVAILABLE_TIMEZONES:
        raise ValueError("INVALID_TIMEZONE")
    try:
        ZoneInfo(normalized)
    except (ZoneInfoNotFoundError, ValueError):
        raise ValueError("INVALID_TIMEZONE") from None
    return normalized


class CloudVisionConsentPatch(BaseModel):
    """Explicit grant or revocation update for cloud-vision processing consent (§6)."""

    model_config = ConfigDict(extra="forbid")

    active: StrictBool
    version: str | None = None


class UserSettingsPatch(BaseModel):
    """Partial update payload with explicit clear-vs-omit semantics via model_fields_set."""

    model_config = ConfigDict(extra="forbid")

    timezone: str | None = None
    default_appointment_reminder_minutes: StrictBool | StrictInt | None = None
    daily_paper_reminder_time: time | None = None
    cloud_vision_consent: CloudVisionConsentPatch | None = None


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _build_consent_snapshot(
    row: UserSettings | None,
    *,
    current_consent_version: str,
) -> CloudVisionConsentSnapshot:
    if row is None:
        return CloudVisionConsentSnapshot(active=False)
    granted_at = row.cloud_vision_consent_at
    recorded_version = row.cloud_vision_consent_version
    revoked_at = row.cloud_vision_consent_revoked_at
    is_active = (
        granted_at is not None
        and revoked_at is None
        and bool(current_consent_version.strip())
        and recorded_version == current_consent_version
    )
    return CloudVisionConsentSnapshot(
        active=is_active,
        version=recorded_version,
        granted_at=granted_at,
        revoked_at=revoked_at,
    )


def _build_settings_snapshot(
    user_timezone: str,
    row: UserSettings | None,
    *,
    current_consent_version: str,
) -> UserSettingsSnapshot:
    return UserSettingsSnapshot(
        timezone=user_timezone,
        default_appointment_reminder_minutes=(
            row.default_appointment_reminder_minutes
            if row is not None
            else DEFAULT_APPOINTMENT_REMINDER_MINUTES
        ),
        daily_paper_reminder_time=row.daily_paper_reminder_time if row is not None else None,
        cloud_vision_consent=_build_consent_snapshot(
            row, current_consent_version=current_consent_version
        ),
    )


class UserSettingsService:
    """Service owning core.users.timezone and planning.user_settings transactions."""

    def __init__(
        self,
        session: AsyncSession,
        *,
        current_consent_version: str = DEFAULT_CLOUD_VISION_CONSENT_VERSION,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._session = session
        self._current_consent_version = current_consent_version
        self._clock = clock or _utc_now

    def _validate_patch(
        self, patch: UserSettingsPatch
    ) -> tuple[str | None, int | None, list[FieldError]]:
        field_errors: list[FieldError] = []
        validated_tz: str | None = None
        validated_reminder: int | None = None
        fields_set = patch.model_fields_set

        if "timezone" in fields_set:
            if patch.timezone is None:
                field_errors.append(FieldError(field="timezone", code="INVALID_TIMEZONE"))
            else:
                try:
                    validated_tz = validate_iana_timezone(patch.timezone)
                except ValueError:
                    field_errors.append(FieldError(field="timezone", code="INVALID_TIMEZONE"))

        if "default_appointment_reminder_minutes" in fields_set:
            raw_reminder = patch.default_appointment_reminder_minutes
            if (
                raw_reminder is None
                or isinstance(raw_reminder, bool)
                or not isinstance(raw_reminder, int)
                or raw_reminder < MIN_REMINDER_MINUTES
                or raw_reminder > MAX_REMINDER_MINUTES
            ):
                field_errors.append(
                    FieldError(
                        field="default_appointment_reminder_minutes",
                        code="INVALID_REMINDER_INTERVAL",
                    )
                )
            else:
                validated_reminder = raw_reminder

        if patch.daily_paper_reminder_time is not None and patch.daily_paper_reminder_time.tzinfo is not None:
            field_errors.append(
                FieldError(field="daily_paper_reminder_time", code="INVALID_LOCAL_TIME")
            )

        if "cloud_vision_consent" in fields_set:
            consent = patch.cloud_vision_consent
            if consent is None:
                field_errors.append(
                    FieldError(field="cloud_vision_consent", code="VALIDATION_ERROR")
                )
            elif consent.active and (
                not consent.version or not consent.version.strip()
                or consent.version != self._current_consent_version
            ):
                field_errors.append(
                    FieldError(field="cloud_vision_consent", code="CONSENT_VERSION_MISMATCH")
                )

        return validated_tz, validated_reminder, field_errors

    async def get_settings(self, user_id: UUID) -> UserSettingsSnapshot:
        """Return the account settings snapshot for an active user."""
        async with self._session.begin():
            # One statement gives both tables the same READ COMMITTED snapshot.
            result = await self._session.execute(
                select(User.timezone, UserSettings)
                .outerjoin(UserSettings, UserSettings.user_id == User.id)
                .where(User.id == user_id, User.status == "active")
                .execution_options(populate_existing=True)
            )
            pair = result.one_or_none()
            if pair is None:
                raise MixiAPIError(status_code=404, code="NOT_FOUND")
            user_tz, row = pair
            # Legacy/imported core rows may predate API validation. Do not guess
            # a local day or prevent the user from repairing it with PATCH.
            try:
                user_tz = validate_iana_timezone(user_tz)
            except ValueError:
                raise MixiAPIError(
                    status_code=500, code="INTERNAL_ERROR",
                    field_errors=[FieldError(field="timezone", code="INVALID_TIMEZONE")],
                ) from None
            return _build_settings_snapshot(
                user_tz,
                row,
                current_consent_version=self._current_consent_version,
            )

    async def update_settings(
        self, user_id: UUID, patch: UserSettingsPatch
    ) -> UserSettingsSnapshot:
        """Validate and apply settings updates atomically under mixi_planning_role."""
        validated_tz, validated_reminder, field_errors = self._validate_patch(patch)
        if field_errors:
            raise MixiAPIError(
                status_code=422,
                code="VALIDATION_ERROR",
                field_errors=field_errors,
            )

        fields_set = patch.model_fields_set
        needs_settings_write = bool(
            fields_set
            & {
                "default_appointment_reminder_minutes",
                "daily_paper_reminder_time",
                "cloud_vision_consent",
            }
        )

        async with self._session.begin():
            current_tz = await self._session.scalar(
                # Serialize even the first PATCH, when there is no settings row to lock.
                select(User.timezone)
                .where(User.id == user_id, User.status == "active")
                .with_for_update(key_share=True)
            )
            if current_tz is None:
                raise MixiAPIError(status_code=404, code="NOT_FOUND")

            now = self._clock()
            if validated_tz is not None:
                # Column-scoped grant on core.users permits updating only timezone and updated_at.
                result = await self._session.execute(
                    update(User)
                    .where(User.id == user_id, User.status == "active")
                    .values(timezone=validated_tz, updated_at=now)
                )
                if result.rowcount != 1:
                    raise MixiAPIError(status_code=404, code="NOT_FOUND")
                effective_tz = validated_tz
            else:
                effective_tz = current_tz

            row = await self._session.scalar(
                select(UserSettings)
                .where(UserSettings.user_id == user_id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )

            if needs_settings_write:
                if row is None:
                    row = UserSettings(
                        user_id=user_id,
                        default_appointment_reminder_minutes=DEFAULT_APPOINTMENT_REMINDER_MINUTES,
                        daily_paper_reminder_time=None,
                        cloud_vision_consent_at=None,
                        cloud_vision_consent_version=None,
                        cloud_vision_consent_revoked_at=None,
                        updated_at=now,
                    )
                    self._session.add(row)

                if validated_reminder is not None:
                    row.default_appointment_reminder_minutes = validated_reminder

                if "daily_paper_reminder_time" in fields_set:
                    row.daily_paper_reminder_time = patch.daily_paper_reminder_time

                if "cloud_vision_consent" in fields_set and patch.cloud_vision_consent is not None:
                    consent = patch.cloud_vision_consent
                    if consent.active:
                        row.cloud_vision_consent_at = now
                        row.cloud_vision_consent_version = self._current_consent_version
                        row.cloud_vision_consent_revoked_at = None
                    else:
                        # Revocation works even on stale clients and preserves prior audit fields.
                        row.cloud_vision_consent_revoked_at = now

                row.updated_at = now
                await self._session.flush()

            return _build_settings_snapshot(
                effective_tz,
                row,
                current_consent_version=self._current_consent_version,
            )
