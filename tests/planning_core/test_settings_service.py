"""Full TDD tests for UserSettingsService, timezone isolation, reminders, and consent lifecycle."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, time

import psycopg
import pytest
from sqlalchemy import text

from mixi.shared.config import Settings
from mixi.shared.db import DatabasePools
from mixi.shared.errors import MixiAPIError


def _insert_user(admin_dsn: str, user_id: uuid.UUID, tz: str = "UTC") -> None:
    with psycopg.connect(admin_dsn, autocommit=True) as admin:
        admin.execute(
            """
            INSERT INTO core.users (id, status, timezone, created_at, updated_at)
            VALUES (%s, 'active', %s, now(), now())
            """,
            (user_id, tz),
        )


def _make_pools(migrated_db: dict[str, str]) -> DatabasePools:
    return DatabasePools(
        Settings(
            _env_file=None,
            planning_dsn=migrated_db["planning_dsn"],
            economy_dsn=migrated_db["economy_dsn"],
            require_tls=False,
        )
    )


async def test_get_settings_returns_defaults_without_settings_row(migrated_db: dict[str, str]):
    from mixi.planning_core.settings_service import UserSettingsService

    user_id = uuid.uuid4()
    _insert_user(migrated_db["admin_dsn"], user_id, tz="UTC")
    pools = _make_pools(migrated_db)
    try:
        async for session in pools.get_planning_session():
            service = UserSettingsService(session)
            snap = await service.get_settings(user_id)
            assert snap.timezone == "UTC"
            assert snap.default_appointment_reminder_minutes == 30
            assert snap.daily_paper_reminder_time is None
            assert snap.cloud_vision_consent.active is False
            assert snap.cloud_vision_consent.version is None
            assert snap.cloud_vision_consent.granted_at is None
            assert snap.cloud_vision_consent.revoked_at is None
    finally:
        await pools.dispose()


async def test_timezone_round_trip_visible_to_economy_role_without_implicit_consent(
    migrated_db: dict[str, str],
):
    from mixi.planning_core.settings_service import UserSettingsPatch, UserSettingsService

    user_id = uuid.uuid4()
    _insert_user(migrated_db["admin_dsn"], user_id, tz="UTC")
    pools = _make_pools(migrated_db)
    try:
        for tz in ("America/Manaus", "America/Sao_Paulo"):
            async for planning_session in pools.get_planning_session():
                service = UserSettingsService(planning_session)
                updated = await service.update_settings(user_id, UserSettingsPatch(timezone=tz))
                assert updated.timezone == tz
                assert updated.cloud_vision_consent.active is False
                assert updated.cloud_vision_consent.granted_at is None

            async for economy_session in pools.get_economy_session():
                economy_tz = await economy_session.scalar(
                    text("SELECT timezone FROM core.users WHERE id = :uid"),
                    {"uid": user_id},
                )
                assert economy_tz == tz
    finally:
        await pools.dispose()


async def test_reminder_bounds_and_invalid_values_leave_prior_settings_intact(
    migrated_db: dict[str, str],
):
    from mixi.planning_core.settings_service import UserSettingsPatch, UserSettingsService

    user_id = uuid.uuid4()
    _insert_user(migrated_db["admin_dsn"], user_id, tz="America/Sao_Paulo")
    pools = _make_pools(migrated_db)
    try:
        async for session in pools.get_planning_session():
            service = UserSettingsService(session)
            assert (
                await service.update_settings(
                    user_id, UserSettingsPatch(default_appointment_reminder_minutes=0)
                )
            ).default_appointment_reminder_minutes == 0
            assert (
                await service.update_settings(
                    user_id, UserSettingsPatch(default_appointment_reminder_minutes=40320)
                )
            ).default_appointment_reminder_minutes == 40320
            await service.update_settings(
                user_id, UserSettingsPatch(default_appointment_reminder_minutes=45)
            )

            for bad_value in (-1, 40321, True):
                with pytest.raises(MixiAPIError) as exc_info:
                    await service.update_settings(
                        user_id,
                        UserSettingsPatch(
                            timezone="America/Manaus",
                            default_appointment_reminder_minutes=bad_value,
                        ),
                    )
                assert exc_info.value.status_code == 422
                assert exc_info.value.code == "VALIDATION_ERROR"
                assert any(
                    err.field == "default_appointment_reminder_minutes"
                    for err in exc_info.value.field_errors
                )

            snap = await service.get_settings(user_id)
            assert snap.default_appointment_reminder_minutes == 45
            assert snap.timezone == "America/Sao_Paulo"
    finally:
        await pools.dispose()


async def test_invalid_timezone_rejects_atomically(migrated_db: dict[str, str]):
    from mixi.planning_core.settings_service import UserSettingsPatch, UserSettingsService

    user_id = uuid.uuid4()
    _insert_user(migrated_db["admin_dsn"], user_id, tz="America/Sao_Paulo")
    pools = _make_pools(migrated_db)
    try:
        async for session in pools.get_planning_session():
            service = UserSettingsService(session)
            for bad_tz in ("Invalid/Zone", "", "   "):
                with pytest.raises(MixiAPIError) as exc_info:
                    await service.update_settings(
                        user_id,
                        UserSettingsPatch(
                            timezone=bad_tz,
                            default_appointment_reminder_minutes=90,
                        ),
                    )
                assert exc_info.value.status_code == 422
                assert exc_info.value.code == "VALIDATION_ERROR"
                assert any(err.field == "timezone" for err in exc_info.value.field_errors)

            snap = await service.get_settings(user_id)
            assert snap.timezone == "America/Sao_Paulo"
            assert snap.default_appointment_reminder_minutes == 30
    finally:
        await pools.dispose()


async def test_daily_paper_reminder_time_clear_vs_omit_semantics(migrated_db: dict[str, str]):
    from mixi.planning_core.settings_service import UserSettingsPatch, UserSettingsService

    user_id = uuid.uuid4()
    _insert_user(migrated_db["admin_dsn"], user_id)
    pools = _make_pools(migrated_db)
    try:
        async for session in pools.get_planning_session():
            service = UserSettingsService(session)
            set_snap = await service.update_settings(
                user_id, UserSettingsPatch(daily_paper_reminder_time=time(20, 0))
            )
            assert set_snap.daily_paper_reminder_time == time(20, 0)

            omit_snap = await service.update_settings(
                user_id, UserSettingsPatch(default_appointment_reminder_minutes=60)
            )
            assert omit_snap.daily_paper_reminder_time == time(20, 0)
            assert omit_snap.default_appointment_reminder_minutes == 60

            clear_snap = await service.update_settings(
                user_id, UserSettingsPatch(daily_paper_reminder_time=None)
            )
            assert clear_snap.daily_paper_reminder_time is None
            assert clear_snap.default_appointment_reminder_minutes == 60
    finally:
        await pools.dispose()


async def test_versioned_cloud_vision_consent_lifecycle(migrated_db: dict[str, str]):
    from mixi.planning_core.settings_service import (
        CloudVisionConsentPatch,
        UserSettingsPatch,
        UserSettingsService,
    )

    user_id = uuid.uuid4()
    _insert_user(migrated_db["admin_dsn"], user_id, tz="America/Sao_Paulo")
    t1 = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)
    t2 = datetime(2026, 12, 23, 12, 0, tzinfo=UTC)
    t3 = datetime(2026, 12, 24, 12, 0, tzinfo=UTC)

    pools = _make_pools(migrated_db)
    try:
        async for session in pools.get_planning_session():
            v1_service = UserSettingsService(
                session, current_consent_version="2026-12-pt-br-v1", clock=lambda: t1
            )

            # Missing or stale version rejected atomically without altering other fields.
            for bad_version in (None, "", "2026-11-old"):
                with pytest.raises(MixiAPIError) as exc_info:
                    await v1_service.update_settings(
                        user_id,
                        UserSettingsPatch(
                            timezone="America/Manaus",
                            cloud_vision_consent=CloudVisionConsentPatch(
                                active=True, version=bad_version
                            ),
                        ),
                    )
                assert exc_info.value.status_code == 422
                assert exc_info.value.code == "VALIDATION_ERROR"
                assert any(
                    err.code == "CONSENT_VERSION_MISMATCH"
                    for err in exc_info.value.field_errors
                )
            assert (await v1_service.get_settings(user_id)).timezone == "America/Sao_Paulo"

            # Explicit current grant activates consent.
            granted = await v1_service.update_settings(
                user_id,
                UserSettingsPatch(
                    cloud_vision_consent=CloudVisionConsentPatch(
                        active=True, version="2026-12-pt-br-v1"
                    )
                ),
            )
            assert granted.cloud_vision_consent.active is True
            assert granted.cloud_vision_consent.version == "2026-12-pt-br-v1"
            assert granted.cloud_vision_consent.granted_at == t1
            assert granted.cloud_vision_consent.revoked_at is None

            # Effective disclosure version bumps -> inactive while preserving audit metadata.
            v2_service = UserSettingsService(
                session, current_consent_version="2027-01-pt-br-v2", clock=lambda: t2
            )
            stale_read = await v2_service.get_settings(user_id)
            assert stale_read.cloud_vision_consent.active is False
            assert stale_read.cloud_vision_consent.version == "2026-12-pt-br-v1"
            assert stale_read.cloud_vision_consent.granted_at == t1
            assert stale_read.cloud_vision_consent.revoked_at is None

            # Unrelated edit never silently upgrades consent.
            edited = await v2_service.update_settings(
                user_id, UserSettingsPatch(timezone="America/Manaus")
            )
            assert edited.timezone == "America/Manaus"
            assert edited.cloud_vision_consent.active is False
            assert edited.cloud_vision_consent.version == "2026-12-pt-br-v1"
            assert edited.cloud_vision_consent.granted_at == t1

            # Resubmitting stale grant fails atomically.
            with pytest.raises(MixiAPIError) as exc_info:
                await v2_service.update_settings(
                    user_id,
                    UserSettingsPatch(
                        default_appointment_reminder_minutes=15,
                        cloud_vision_consent=CloudVisionConsentPatch(
                            active=True, version="2026-12-pt-br-v1"
                        ),
                    ),
                )
            assert exc_info.value.status_code == 422
            assert (await v2_service.get_settings(user_id)).default_appointment_reminder_minutes == 30

            # Revocation succeeds even from a stale client and preserves audit fields.
            revoked = await v2_service.update_settings(
                user_id,
                UserSettingsPatch(
                    cloud_vision_consent=CloudVisionConsentPatch(
                        active=False, version="2026-12-pt-br-v1"
                    )
                ),
            )
            assert revoked.cloud_vision_consent.active is False
            assert revoked.cloud_vision_consent.version == "2026-12-pt-br-v1"
            assert revoked.cloud_vision_consent.granted_at == t1
            assert revoked.cloud_vision_consent.revoked_at == t2
            assert revoked.timezone == "America/Manaus"

            # Explicit re-grant with the new current version reactivates consent.
            v2_regrant_service = UserSettingsService(
                session, current_consent_version="2027-01-pt-br-v2", clock=lambda: t3
            )
            regranted = await v2_regrant_service.update_settings(
                user_id,
                UserSettingsPatch(
                    cloud_vision_consent=CloudVisionConsentPatch(
                        active=True, version="2027-01-pt-br-v2"
                    )
                ),
            )
            assert regranted.cloud_vision_consent.active is True
            assert regranted.cloud_vision_consent.version == "2027-01-pt-br-v2"
            assert regranted.cloud_vision_consent.granted_at == t3
            assert regranted.cloud_vision_consent.revoked_at is None
    finally:
        await pools.dispose()


async def test_settings_missing_user_returns_404(migrated_db: dict[str, str]):
    from mixi.planning_core.settings_service import UserSettingsService

    pools = _make_pools(migrated_db)
    try:
        async for session in pools.get_planning_session():
            service = UserSettingsService(session)
            with pytest.raises(MixiAPIError) as exc_info:
                await service.get_settings(uuid.uuid4())
            assert exc_info.value.status_code == 404
            assert exc_info.value.code == "NOT_FOUND"
    finally:
        await pools.dispose()


async def test_settings_owns_transaction_and_serializes_first_edits(migrated_db):
    import asyncio

    from sqlalchemy.exc import InvalidRequestError

    from mixi.planning_core.settings_service import UserSettingsPatch, UserSettingsService

    user = uuid.uuid4()
    _insert_user(migrated_db["admin_dsn"], user)
    pools = _make_pools(migrated_db)

    async def edit(**fields):
        async for session in pools.get_planning_session():
            await UserSettingsService(session).update_settings(user, UserSettingsPatch(**fields))
            assert not session.in_transaction()

    try:
        async for session in pools.get_planning_session():
            service = UserSettingsService(session)
            async with session.begin():
                with pytest.raises(InvalidRequestError):
                    await service.update_settings(user, UserSettingsPatch(timezone="America/Manaus"))
        await asyncio.gather(
            edit(default_appointment_reminder_minutes=7),
            edit(daily_paper_reminder_time=time(10, 30)),
        )
        async for session in pools.get_planning_session():
            snapshot = await UserSettingsService(session).get_settings(user)
            assert snapshot.default_appointment_reminder_minutes == 7
            assert snapshot.daily_paper_reminder_time == time(10, 30)
    finally:
        await pools.dispose()


async def test_invalid_stored_zone_is_not_projected_and_can_be_repaired(migrated_db):
    from mixi.planning_core.settings_service import UserSettingsPatch, UserSettingsService

    user = uuid.uuid4()
    _insert_user(migrated_db["admin_dsn"], user, tz="CANARY/Unknown")
    pools = _make_pools(migrated_db)
    try:
        async for session in pools.get_planning_session():
            service = UserSettingsService(session)
            with pytest.raises(MixiAPIError) as error:
                await service.get_settings(user)
            assert "CANARY" not in str(error.value)
            repaired = await service.update_settings(user, UserSettingsPatch(timezone="UTC"))
            assert repaired.timezone == "UTC"
    finally:
        await pools.dispose()
