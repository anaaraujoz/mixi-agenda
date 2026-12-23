"""Full TDD HTTP tests for GET/PATCH /api/v1/settings."""

from __future__ import annotations

import uuid
from datetime import timedelta

import psycopg
from conftest import TEST_JWT_SECRET, make_jwt
from httpx import ASGITransport, AsyncClient

from mixi.shared.app_composition import compose_app
from mixi.shared.config import Settings


def _insert_user(admin_dsn: str, user_id: uuid.UUID, tz: str = "UTC") -> None:
    with psycopg.connect(admin_dsn, autocommit=True) as admin:
        admin.execute(
            """
            INSERT INTO core.users (id, status, timezone, created_at, updated_at)
            VALUES (%s, 'active', %s, now(), now())
            """,
            (user_id, tz),
        )


def _auth_header(user_id: uuid.UUID, **kwargs) -> dict[str, str]:
    return {"Authorization": f"Bearer {make_jwt(user_id, **kwargs)}"}


def _make_app(migrated_db: dict[str, str], *, consent_version: str = "2026-12-pt-br-v1"):
    settings = Settings(
        _env_file=None,
        planning_dsn=migrated_db["planning_dsn"],
        require_tls=False,
        jwt_secret=TEST_JWT_SECRET,
        cloud_vision_consent_version=consent_version,
    )
    return compose_app(settings=settings, enabled_routers=["settings_router"])


async def test_settings_routes_require_valid_mixi_jwt(migrated_db: dict[str, str]):
    app = _make_app(migrated_db)
    expired = make_jwt(uuid.uuid4(), expires_delta=timedelta(minutes=-5))
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            for headers in ({}, {"Authorization": "Bearer bad.jwt"}, {"Authorization": f"Bearer {expired}"}):
                r_get = await client.get("/api/v1/settings", headers=headers)
                assert r_get.status_code == 401
                assert r_get.json()["code"] == "UNAUTHORIZED"
                r_patch = await client.patch("/api/v1/settings", headers=headers, json={"timezone": "America/Manaus"})
                assert r_patch.status_code == 401
                assert r_patch.json()["code"] == "UNAUTHORIZED"
    finally:
        await app.state.pools.dispose()


async def test_settings_get_patch_clear_omit_and_cross_user_isolation(migrated_db: dict[str, str]):
    user_a = uuid.uuid4()
    user_b = uuid.uuid4()
    _insert_user(migrated_db["admin_dsn"], user_a)
    _insert_user(migrated_db["admin_dsn"], user_b)

    app = _make_app(migrated_db, consent_version="2026-12-pt-br-v1")
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            r0 = await client.get("/api/v1/settings", headers=_auth_header(user_a))
            assert r0.status_code == 200
            assert r0.json() == {
                "timezone": "UTC",
                "default_appointment_reminder_minutes": 30,
                "daily_paper_reminder_time": None,
                "cloud_vision_consent": {
                    "active": False,
                    "version": None,
                    "granted_at": None,
                    "revoked_at": None,
                },
            }

            r_patch = await client.patch(
                "/api/v1/settings",
                headers=_auth_header(user_a),
                json={
                    "timezone": "America/Manaus",
                    "default_appointment_reminder_minutes": 60,
                    "daily_paper_reminder_time": "20:30:00",
                    "cloud_vision_consent": {"active": True, "version": "2026-12-pt-br-v1"},
                },
            )
            assert r_patch.status_code == 200
            body = r_patch.json()
            assert body["timezone"] == "America/Manaus"
            assert body["default_appointment_reminder_minutes"] == 60
            assert body["daily_paper_reminder_time"] == "20:30:00"
            assert body["cloud_vision_consent"]["active"] is True
            assert body["cloud_vision_consent"]["version"] == "2026-12-pt-br-v1"
            assert body["cloud_vision_consent"]["granted_at"] is not None
            assert body["cloud_vision_consent"]["revoked_at"] is None

            # Omitting daily_paper_reminder_time preserves it.
            r_omit = await client.patch(
                "/api/v1/settings",
                headers=_auth_header(user_a),
                json={"timezone": "America/Sao_Paulo"},
            )
            assert r_omit.status_code == 200
            assert r_omit.json()["timezone"] == "America/Sao_Paulo"
            assert r_omit.json()["daily_paper_reminder_time"] == "20:30:00"

            # Passing null clears it.
            r_clear = await client.patch(
                "/api/v1/settings",
                headers=_auth_header(user_a),
                json={"daily_paper_reminder_time": None},
            )
            assert r_clear.status_code == 200
            assert r_clear.json()["daily_paper_reminder_time"] is None

            # User B remains completely isolated.
            r_b = await client.get("/api/v1/settings", headers=_auth_header(user_b))
            assert r_b.status_code == 200
            assert r_b.json()["timezone"] == "UTC"
            assert r_b.json()["default_appointment_reminder_minutes"] == 30
            assert r_b.json()["cloud_vision_consent"]["active"] is False
    finally:
        await app.state.pools.dispose()


async def test_settings_validation_errors_stale_consent_and_unknown_key_redaction(
    migrated_db: dict[str, str],
):
    user_id = uuid.uuid4()
    _insert_user(migrated_db["admin_dsn"], user_id, tz="America/Sao_Paulo")

    app_v1 = _make_app(migrated_db, consent_version="2026-12-pt-br-v1")
    try:
        async with AsyncClient(transport=ASGITransport(app=app_v1), base_url="http://test") as client:
            r_neg = await client.patch(
                "/api/v1/settings",
                headers=_auth_header(user_id),
                json={"default_appointment_reminder_minutes": -5},
            )
            assert r_neg.status_code == 422
            assert r_neg.json()["code"] == "VALIDATION_ERROR"
            assert r_neg.json()["field_errors"][0]["field"] == "default_appointment_reminder_minutes"
            assert r_neg.json()["field_errors"][0]["code"] == "INVALID_REMINDER_INTERVAL"

            r_tz = await client.patch(
                "/api/v1/settings",
                headers=_auth_header(user_id),
                json={"timezone": "Mars/Olympus"},
            )
            assert r_tz.status_code == 422
            assert r_tz.json()["field_errors"][0]["field"] == "timezone"

            r_extra = await client.patch(
                "/api/v1/settings",
                headers=_auth_header(user_id),
                json={"SECRET_CANARY_KEY": "value"},
            )
            assert r_extra.status_code == 422
            assert "SECRET_CANARY_KEY" not in r_extra.text

            r_grant = await client.patch(
                "/api/v1/settings",
                headers=_auth_header(user_id),
                json={"cloud_vision_consent": {"active": True, "version": "2026-12-pt-br-v1"}},
            )
            assert r_grant.status_code == 200
            assert r_grant.json()["cloud_vision_consent"]["active"] is True
    finally:
        await app_v1.state.pools.dispose()

    app_v2 = _make_app(migrated_db, consent_version="2027-01-pt-br-v2")
    try:
        async with AsyncClient(transport=ASGITransport(app=app_v2), base_url="http://test") as client:
            r_read = await client.get("/api/v1/settings", headers=_auth_header(user_id))
            assert r_read.status_code == 200
            assert r_read.json()["cloud_vision_consent"]["active"] is False
            assert r_read.json()["cloud_vision_consent"]["version"] == "2026-12-pt-br-v1"

            r_stale_grant = await client.patch(
                "/api/v1/settings",
                headers=_auth_header(user_id),
                json={"cloud_vision_consent": {"active": True, "version": "2026-12-pt-br-v1"}},
            )
            assert r_stale_grant.status_code == 422
            assert r_stale_grant.json()["field_errors"][0]["code"] == "CONSENT_VERSION_MISMATCH"

            r_revoke = await client.patch(
                "/api/v1/settings",
                headers=_auth_header(user_id),
                json={"cloud_vision_consent": {"active": False}},
            )
            assert r_revoke.status_code == 200
            assert r_revoke.json()["cloud_vision_consent"]["active"] is False
            assert r_revoke.json()["cloud_vision_consent"]["revoked_at"] is not None
            assert r_revoke.json()["timezone"] == "America/Sao_Paulo"
    finally:
        await app_v2.state.pools.dispose()


async def test_local_time_and_consent_patch_are_atomic(migrated_db):
    user = uuid.uuid4()
    _insert_user(migrated_db["admin_dsn"], user)
    app = _make_app(migrated_db, consent_version="v2")
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test", headers=_auth_header(user)
        ) as client:
            path = "/api/v1/settings"
            for invalid in ("12:00Z", "08:00:00-03:00", 3600):
                response = await client.patch(
                    path,
                    json={
                        "timezone": "America/Manaus",
                        "daily_paper_reminder_time": invalid,
                    },
                )
                assert response.status_code == 422
                error = response.json()["field_errors"][0]
                assert error["field"] == "daily_paper_reminder_time"
                assert "horário" in error["message"]
            assert (await client.get(path)).json()["timezone"] == "UTC"

            async def consent(**patch):
                return await client.patch(path, json={"cloud_vision_consent": patch})

            assert (await consent(active=True)).status_code == 422
            revoked = (await consent(active=False, version="v1")).json()["cloud_vision_consent"]
            assert revoked["revoked_at"] and revoked["granted_at"] is None
            assert revoked["version"] is None and not revoked["active"]
            assert (await consent(active=True, version="v2")).status_code == 200
            revoked = (await consent(active=False, version="v1")).json()["cloud_vision_consent"]
            assert revoked["granted_at"] and revoked["version"] == "v2"
            granted = (await consent(active=True, version="v2")).json()["cloud_vision_consent"]
            assert granted["active"] and granted["revoked_at"] is None
    finally:
        await app.state.pools.dispose()
