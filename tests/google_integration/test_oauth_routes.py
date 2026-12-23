"""Full TDD HTTP tests for Google OAuth routes and cross-user isolation."""

from __future__ import annotations

import os
import uuid
from datetime import timedelta
from urllib.parse import parse_qs, urlparse

import httpx
import psycopg
from conftest import TEST_JWT_SECRET, make_jwt
from httpx import ASGITransport, AsyncClient

from mixi.shared.app_composition import compose_app
from mixi.shared.config import Settings


def _insert_user(admin_dsn: str, user_id: uuid.UUID) -> None:
    with psycopg.connect(admin_dsn, autocommit=True) as admin:
        admin.execute(
            """
            INSERT INTO core.users (id, status, timezone, created_at, updated_at)
            VALUES (%s, 'active', 'America/Sao_Paulo', now(), now())
            """,
            (user_id,),
        )


def _auth_header(user_id: uuid.UUID, **kwargs) -> dict[str, str]:
    return {"Authorization": f"Bearer {make_jwt(user_id, **kwargs)}"}


def _extract_state(auth_url: str) -> str:
    return parse_qs(urlparse(auth_url).query)["state"][0]


def _make_app(migrated_db: dict[str, str], http_client: httpx.AsyncClient):
    from mixi.google_integration.encryption import TokenEnvelopeCipher
    from mixi.google_integration.router import get_google_http_client, get_token_cipher

    settings = Settings(
        _env_file=None,
        planning_dsn=migrated_db["planning_dsn"],
        require_tls=False,
        jwt_secret=TEST_JWT_SECRET,
        google_client_id="mixi-test-client.apps.googleusercontent.com",
        google_client_secret="CANARY_CLIENT_SECRET_HTTP",
        google_oauth_allowed_redirect_uris=("mixi://oauth/callback",),
    )
    cipher = TokenEnvelopeCipher(active_key_id="k1", keys={"k1": os.urandom(32)})
    app = compose_app(settings=settings, enabled_routers=["google_integration.router"])
    app.dependency_overrides[get_token_cipher] = lambda: cipher

    async def _override_client():
        yield http_client

    app.dependency_overrides[get_google_http_client] = _override_client
    return app


async def test_oauth_routes_require_valid_mixi_jwt(migrated_db: dict[str, str]):
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda _r: httpx.Response(500))) as http_client:
        app = _make_app(migrated_db, http_client)
        expired = make_jwt(uuid.uuid4(), expires_delta=timedelta(minutes=-5))
        try:
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                for headers in ({}, {"Authorization": "Bearer bad"}, {"Authorization": f"Bearer {expired}"}):
                    assert (
                        await client.post(
                            "/api/v1/google/oauth/start",
                            headers=headers,
                            json={"redirect_uri": "mixi://oauth/callback"},
                        )
                    ).status_code == 401
                    assert (
                        await client.post(
                            "/api/v1/google/oauth/exchange",
                            headers=headers,
                            json={"code": "c", "state": "s", "redirect_uri": "mixi://oauth/callback"},
                        )
                    ).status_code == 401
                    assert (
                        await client.delete("/api/v1/google/connection", headers=headers)
                    ).status_code == 401
        finally:
            await app.state.pools.dispose()


async def test_oauth_http_flow_account_change_isolation_and_error_redaction(
    migrated_db: dict[str, str],
):
    user_a = uuid.uuid4()
    user_b = uuid.uuid4()
    _insert_user(migrated_db["admin_dsn"], user_a)
    _insert_user(migrated_db["admin_dsn"], user_b)

    state_box = {"sub": "sub-http-a1", "fail_token": False}

    def handler(request: httpx.Request) -> httpx.Response:
        if "oauth2.googleapis.com/token" in str(request.url):
            if state_box["fail_token"]:
                return httpx.Response(
                    400,
                    json={
                        "error": "invalid_grant",
                        "error_description": "CANARY_PROVIDER_SECRET ya29.LEAK 1//LEAK",
                    },
                )
            return httpx.Response(
                200,
                json={
                    "access_token": f"ya29.{state_box['sub']}",
                    "refresh_token": f"1//ref-{state_box['sub']}",
                    "expires_in": 3600,
                },
            )
        if "userinfo" in str(request.url):
            return httpx.Response(200, json={"sub": state_box["sub"]})
        if "revoke" in str(request.url):
            return httpx.Response(200)
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        app = _make_app(migrated_db, http_client)
        try:
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                # Disallowed redirect URI -> 422 VALIDATION_ERROR.
                r_bad = await client.post(
                    "/api/v1/google/oauth/start",
                    headers=_auth_header(user_a),
                    json={"redirect_uri": "https://attacker.example/cb"},
                )
                assert r_bad.status_code == 422
                assert r_bad.json()["code"] == "VALIDATION_ERROR"

                # Start & exchange for User A.
                r_start = await client.post(
                    "/api/v1/google/oauth/start",
                    headers=_auth_header(user_a),
                    json={"redirect_uri": "mixi://oauth/callback"},
                )
                assert r_start.status_code == 200
                st1 = _extract_state(r_start.json()["authorization_url"])
                assert "expires_at" in r_start.json()

                # User B cannot steal User A's state.
                r_steal = await client.post(
                    "/api/v1/google/oauth/exchange",
                    headers=_auth_header(user_b),
                    json={"code": "c1", "state": st1, "redirect_uri": "mixi://oauth/callback"},
                )
                assert r_steal.status_code == 400
                assert r_steal.json()["code"] == "INVALID_STATE"

                r_ex1 = await client.post(
                    "/api/v1/google/oauth/exchange",
                    headers=_auth_header(user_a),
                    json={"code": "c1", "state": st1, "redirect_uri": "mixi://oauth/callback"},
                )
                assert r_ex1.status_code == 200
                assert r_ex1.json()["status"] == "connected"
                assert r_ex1.json()["account_changed"] is False
                conn1_id = r_ex1.json()["connection_id"]

                # Replaying consumed state -> 400 INVALID_STATE.
                r_replay = await client.post(
                    "/api/v1/google/oauth/exchange",
                    headers=_auth_header(user_a),
                    json={"code": "c1", "state": st1, "redirect_uri": "mixi://oauth/callback"},
                )
                assert r_replay.status_code == 400
                assert r_replay.json()["code"] == "INVALID_STATE"

                # Provider failure -> 400 OAUTH_EXCHANGE_FAILED without secret leakage.
                r_start_fail = await client.post(
                    "/api/v1/google/oauth/start",
                    headers=_auth_header(user_a),
                    json={"redirect_uri": "mixi://oauth/callback"},
                )
                state_box["fail_token"] = True
                r_fail = await client.post(
                    "/api/v1/google/oauth/exchange",
                    headers=_auth_header(user_a),
                    json={
                        "code": "bad-code",
                        "state": _extract_state(r_start_fail.json()["authorization_url"]),
                        "redirect_uri": "mixi://oauth/callback",
                    },
                )
                assert r_fail.status_code == 400
                assert r_fail.json()["code"] == "OAUTH_EXCHANGE_FAILED"
                assert "CANARY_" not in r_fail.text
                assert "ya29.LEAK" not in r_fail.text
                assert "1//LEAK" not in r_fail.text

                # Reconnect different account -> account_changed=True.
                state_box["fail_token"] = False
                state_box["sub"] = "sub-http-a2"
                r_start2 = await client.post(
                    "/api/v1/google/oauth/start",
                    headers=_auth_header(user_a),
                    json={"redirect_uri": "mixi://oauth/callback"},
                )
                r_ex2 = await client.post(
                    "/api/v1/google/oauth/exchange",
                    headers=_auth_header(user_a),
                    json={
                        "code": "c2",
                        "state": _extract_state(r_start2.json()["authorization_url"]),
                        "redirect_uri": "mixi://oauth/callback",
                    },
                )
                assert r_ex2.status_code == 200
                assert r_ex2.json()["account_changed"] is True
                assert r_ex2.json()["connection_id"] != conn1_id

                # User B deleting connection does not affect User A.
                assert (
                    await client.delete("/api/v1/google/connection", headers=_auth_header(user_b))
                ).status_code == 204
                with psycopg.connect(migrated_db["admin_dsn"]) as admin:
                    status_a = admin.execute(
                        "SELECT status FROM planning.google_connections WHERE id = %s",
                        (uuid.UUID(r_ex2.json()["connection_id"]),),
                    ).fetchone()
                assert status_a == ("connected",)

                # User A revokes own connection -> 204.
                assert (
                    await client.delete("/api/v1/google/connection", headers=_auth_header(user_a))
                ).status_code == 204
                with psycopg.connect(migrated_db["admin_dsn"]) as admin:
                    status_a_after = admin.execute(
                        "SELECT status FROM planning.google_connections WHERE id = %s",
                        (uuid.UUID(r_ex2.json()["connection_id"]),),
                    ).fetchone()
                assert status_a_after == ("revoked",)
        finally:
            await app.state.pools.dispose()


async def test_redirects_require_exact_safe_registration_and_state(migrated_db):
    user = uuid.uuid4()
    _insert_user(migrated_db["admin_dsn"], user)

    def no_http(request):
        raise AssertionError("Unexpected request")

    async with AsyncClient(transport=httpx.MockTransport(no_http)) as google:
        app = _make_app(migrated_db, google)
        settings = app.state.settings
        try:
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test", headers=_auth_header(user)
            ) as client:
                path = "/api/v1/google/oauth/"
                for uri in (
                    "https://[bad",
                    "https://host:invalid",
                    "javascript:alert(1)",
                    "https://user@host/cb",
                    "http://example.org/",
                    "mixi://oauth/callback#",
                ):
                    settings.google_oauth_allowed_redirect_uris = (uri,)
                    response = await client.post(path + "start", json={"redirect_uri": uri})
                    assert response.status_code == 422
                    assert response.json()["field_errors"][0]["code"] == "INVALID_REDIRECT_URI"
                settings.google_oauth_allowed_redirect_uris = ()
                assert (
                    await client.post(path + "start", json={"redirect_uri": "https://other.example"})
                ).status_code == 422
                uri = "mixi://oauth/callback"
                settings.google_oauth_allowed_redirect_uris = (uri,)
                response = await client.post(path + "start", json={"redirect_uri": uri})
                state = _extract_state(response.json()["authorization_url"])
                for redirect, token in ((uri + " ", state), (uri, " " + state), (uri, state)):
                    if redirect == uri and token == state:
                        settings.google_oauth_allowed_redirect_uris = ()
                    result = await client.post(
                        path + "exchange",
                        json={
                            "code": "a",
                            "state": token,
                            "redirect_uri": redirect,
                        },
                    )
                    assert result.status_code == 400 and result.json()["code"] == "INVALID_STATE"
        finally:
            await app.state.pools.dispose()
