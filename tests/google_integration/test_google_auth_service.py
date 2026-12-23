"""Full TDD tests for TokenEnvelopeCipher and GoogleAuthService (PKCE S256, binding, refresh, redaction)."""

from __future__ import annotations

import base64
import hashlib
import logging
import os
import uuid
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse

import httpx
import psycopg
import pytest
from sqlalchemy import text

from mixi.shared.config import Settings
from mixi.shared.db import DatabasePools
from mixi.shared.errors import MixiAPIError
from mixi.shared.logging import configure_logging


def _insert_user(admin_dsn: str, user_id: uuid.UUID) -> None:
    with psycopg.connect(admin_dsn, autocommit=True) as admin:
        admin.execute(
            """
            INSERT INTO core.users (id, status, timezone, created_at, updated_at)
            VALUES (%s, 'active', 'America/Sao_Paulo', now(), now())
            """,
            (user_id,),
        )


def _make_settings(migrated_db: dict[str, str]) -> Settings:
    return Settings(
        _env_file=None,
        planning_dsn=migrated_db["planning_dsn"],
        require_tls=False,
        google_client_id="mixi-test-client.apps.googleusercontent.com",
        google_client_secret="CANARY_CLIENT_SECRET_XYZ",
        google_oauth_allowed_redirect_uris=("mixi://oauth/callback",),
        google_oauth_state_ttl_sec=600,
    )


def _make_cipher():
    from mixi.google_integration.encryption import TokenEnvelopeCipher

    return TokenEnvelopeCipher(
        active_key_id="k1",
        keys={"k1": os.urandom(32), "k2": os.urandom(32)},
    )


def _extract_state(auth_url: str) -> str:
    return parse_qs(urlparse(auth_url).query)["state"][0]


def _pkce_challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def test_token_envelope_cipher_round_trip_rotation_and_tamper_rejection():
    from mixi.google_integration.encryption import TokenEncryptionError, TokenEnvelopeCipher

    k1 = os.urandom(32)
    k2 = os.urandom(32)
    c1 = TokenEnvelopeCipher(active_key_id="k1", keys={"k1": k1})
    ct1, key_id1 = c1.encrypt(b"ya29.secret-token", associated_data=b"ctx:1")
    ct2, key_id2 = c1.encrypt(b"ya29.secret-token", associated_data=b"ctx:1")
    assert key_id1 == key_id2 == "k1"
    assert ct1 != ct2  # fresh DEK/nonces every encryption
    assert b"ya29.secret-token" not in ct1
    assert c1.decrypt(ct1, key_id1, associated_data=b"ctx:1") == b"ya29.secret-token"

    # Key rotation: active key switches to k2, old k1 ciphertext still decrypts.
    c2 = TokenEnvelopeCipher(active_key_id="k2", keys={"k1": k1, "k2": k2})
    assert c2.decrypt(ct1, "k1", associated_data=b"ctx:1") == b"ya29.secret-token"
    ct_new, key_id_new = c2.encrypt(b"1//rotated", associated_data=b"ctx:1")
    assert key_id_new == "k2"
    assert c2.decrypt(ct_new, "k2", associated_data=b"ctx:1") == b"1//rotated"

    # Tampered ciphertext, wrong AAD, wrong key_id, or unknown key_id fail safely.
    tampered = bytearray(ct1)
    tampered[-1] ^= 0xFF
    with pytest.raises(TokenEncryptionError):
        c2.decrypt(bytes(tampered), "k1", associated_data=b"ctx:1")
    with pytest.raises(TokenEncryptionError):
        c2.decrypt(ct1, "k1", associated_data=b"ctx:2")
    with pytest.raises(TokenEncryptionError):
        c2.decrypt(ct1, "k2", associated_data=b"ctx:1")
    with pytest.raises(TokenEncryptionError):
        c2.decrypt(ct1, "missing", associated_data=b"ctx:1")


async def test_pkce_oauth_start_exchange_single_use_expiry_and_isolation(
    migrated_db: dict[str, str],
):
    from mixi.google_integration.auth_service import GoogleAuthService

    user_a = uuid.uuid4()
    user_b = uuid.uuid4()
    _insert_user(migrated_db["admin_dsn"], user_a)
    _insert_user(migrated_db["admin_dsn"], user_b)

    now = datetime(2026, 12, 22, 15, 0, tzinfo=UTC)
    settings = _make_settings(migrated_db)
    cipher = _make_cipher()
    captured_verifiers: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == settings.google_oauth_token_url:
            form = parse_qs(request.content.decode("utf-8"))
            captured_verifiers.append(form["code_verifier"][0])
            return httpx.Response(
                200,
                json={
                    "access_token": "ya29.CANARY_ACCESS_001",
                    "refresh_token": "1//CANARY_REFRESH_001",
                    "expires_in": 3600,
                    "token_type": "Bearer",
                },
            )
        if str(request.url) == settings.google_oauth_userinfo_url:
            assert request.headers["Authorization"] == "Bearer ya29.CANARY_ACCESS_001"
            return httpx.Response(200, json={"sub": "google-sub-alice"})
        return httpx.Response(404)

    pools = DatabasePools(settings)
    try:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
            async for session in pools.get_planning_session():
                service = GoogleAuthService(
                    session,
                    settings=settings,
                    cipher=cipher,
                    http_client=http_client,
                    clock=lambda: now,
                )

                with pytest.raises(MixiAPIError) as bad_redir:
                    await service.start_oauth(user_a, "https://evil.example/cb")
                assert bad_redir.value.status_code == 422

                started = await service.start_oauth(user_a, "mixi://oauth/callback")
                params = parse_qs(urlparse(started.authorization_url).query)
                raw_state = params["state"][0]
                code_challenge = params["code_challenge"][0]
                assert params["code_challenge_method"] == ["S256"]
                assert started.expires_at == now + timedelta(seconds=600)

                # DB stores only hashed state and encrypted verifier.
                expected_hash = hashlib.sha256(raw_state.encode("utf-8")).hexdigest()
                async with session.begin():
                    row = (
                        await session.execute(
                            text(
                                "SELECT state_hash, code_verifier_encrypted, encryption_key_id "
                                "FROM planning.oauth_attempts WHERE state_hash = :h"
                            ),
                            {"h": expected_hash},
                        )
                    ).mappings().one()
                assert row["state_hash"] != raw_state
                assert row["encryption_key_id"] == "k1"

                # User B cannot consume User A's state.
                with pytest.raises(MixiAPIError) as wrong_user:
                    await service.exchange_code(
                        user_b,
                        code="code-1",
                        state=raw_state,
                        redirect_uri="mixi://oauth/callback",
                    )
                assert wrong_user.value.status_code == 400
                assert wrong_user.value.code == "INVALID_STATE"

                # Mismatched redirect_uri fails without consuming state.
                with pytest.raises(MixiAPIError) as wrong_redir:
                    await service.exchange_code(
                        user_a,
                        code="code-1",
                        state=raw_state,
                        redirect_uri="mixi://other/callback",
                    )
                assert wrong_redir.value.status_code == 400
                assert wrong_redir.value.code == "INVALID_STATE"

                # Valid exchange consumes state, sends matching PKCE verifier, encrypts tokens.
                exchanged = await service.exchange_code(
                    user_a,
                    code="code-1",
                    state=raw_state,
                    redirect_uri="mixi://oauth/callback",
                )
                assert exchanged.status == "connected"
                assert exchanged.account_changed is False
                assert len(captured_verifiers) == 1
                assert _pkce_challenge(captured_verifiers[0]) == code_challenge

                async with session.begin():
                    conn_row = (
                        await session.execute(
                            text(
                                "SELECT google_account_sub, encrypted_access_token, encrypted_refresh_token, "
                                "encryption_key_id, status FROM planning.google_connections WHERE id = :cid"
                            ),
                            {"cid": exchanged.connection_id},
                        )
                    ).mappings().one()
                assert conn_row["google_account_sub"] == "google-sub-alice"
                assert conn_row["encryption_key_id"] == "k1"
                assert b"CANARY_ACCESS_001" not in bytes(conn_row["encrypted_access_token"])
                assert b"CANARY_REFRESH_001" not in bytes(conn_row["encrypted_refresh_token"])

                # Replaying consumed state fails with 400 INVALID_STATE.
                with pytest.raises(MixiAPIError) as replay:
                    await service.exchange_code(
                        user_a,
                        code="code-2",
                        state=raw_state,
                        redirect_uri="mixi://oauth/callback",
                    )
                assert replay.value.status_code == 400
                assert replay.value.code == "INVALID_STATE"

                # Expired state fails with 400 INVALID_STATE.
                started_exp = await service.start_oauth(user_a, "mixi://oauth/callback")
                exp_state = _extract_state(started_exp.authorization_url)
                expired_service = GoogleAuthService(
                    session,
                    settings=settings,
                    cipher=cipher,
                    http_client=http_client,
                    clock=lambda: now + timedelta(seconds=601),
                )
                with pytest.raises(MixiAPIError) as expired_exc:
                    await expired_service.exchange_code(
                        user_a,
                        code="code-exp",
                        state=exp_state,
                        redirect_uri="mixi://oauth/callback",
                    )
                assert expired_exc.value.status_code == 400
                assert expired_exc.value.code == "INVALID_STATE"
    finally:
        await pools.dispose()


async def test_account_change_revokes_previous_connection_and_blocks_old_ops(
    migrated_db: dict[str, str],
):
    from mixi.google_integration.auth_service import GoogleAuthService, GoogleReauthRequiredError

    user_id = uuid.uuid4()
    _insert_user(migrated_db["admin_dsn"], user_id)
    settings = _make_settings(migrated_db)
    cipher = _make_cipher()
    current_sub = {"value": "sub-account-1"}

    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == settings.google_oauth_token_url:
            return httpx.Response(
                200,
                json={
                    "access_token": f"ya29.{current_sub['value']}",
                    "refresh_token": f"1//ref-{current_sub['value']}",
                    "expires_in": 3600,
                },
            )
        if str(request.url) == settings.google_oauth_userinfo_url:
            return httpx.Response(200, json={"sub": current_sub["value"]})
        return httpx.Response(404)

    pools = DatabasePools(settings)
    try:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
            async for session in pools.get_planning_session():
                service = GoogleAuthService(
                    session, settings=settings, cipher=cipher, http_client=http_client
                )
                s1 = await service.start_oauth(user_id, "mixi://oauth/callback")
                c1 = await service.exchange_code(
                    user_id, code="c1", state=_extract_state(s1.authorization_url), redirect_uri="mixi://oauth/callback"
                )
                assert c1.account_changed is False

                # Reconnect same account -> keeps connection_id, account_changed=False.
                s2 = await service.start_oauth(user_id, "mixi://oauth/callback")
                c2 = await service.exchange_code(
                    user_id, code="c2", state=_extract_state(s2.authorization_url), redirect_uri="mixi://oauth/callback"
                )
                assert c2.account_changed is False
                assert c2.connection_id == c1.connection_id

                # Reconnect different account -> revokes old connection, account_changed=True.
                current_sub["value"] = "sub-account-2"
                s3 = await service.start_oauth(user_id, "mixi://oauth/callback")
                c3 = await service.exchange_code(
                    user_id, code="c3", state=_extract_state(s3.authorization_url), redirect_uri="mixi://oauth/callback"
                )
                assert c3.account_changed is True
                assert c3.connection_id != c1.connection_id

                with pytest.raises(GoogleReauthRequiredError):
                    await service.get_valid_access_token(user_id, c1.connection_id)

                with pytest.raises(GoogleReauthRequiredError):
                    await service.get_valid_access_token(
                        user_id, c3.connection_id, expected_account_sub="sub-account-1"
                    )

                tok = await service.get_valid_access_token(
                    user_id, c3.connection_id, expected_account_sub="sub-account-2"
                )
                assert tok == "ya29.sub-account-2"
    finally:
        await pools.dispose()


async def test_refresh_revocation_concurrency_and_zero_secret_leakage(
    migrated_db: dict[str, str],
    caplog: pytest.LogCaptureFixture,
):
    from mixi.google_integration.auth_service import GoogleAuthService, GoogleReauthRequiredError

    configure_logging()
    user_id = uuid.uuid4()
    _insert_user(migrated_db["admin_dsn"], user_id)
    settings = _make_settings(migrated_db)
    cipher = _make_cipher()
    clock_now = [datetime(2026, 12, 22, 16, 0, tzinfo=UTC)]
    refresh_mode = {"mode": "ok"}
    revoked_calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == settings.google_oauth_token_url:
            form = parse_qs(request.content.decode("utf-8"))
            if form["grant_type"] == ["authorization_code"]:
                return httpx.Response(
                    200,
                    json={
                        "access_token": "ya29.CANARY_ACCESS_INIT",
                        "refresh_token": "1//CANARY_REFRESH_INIT",
                        "expires_in": 3600,
                    },
                )
            if refresh_mode["mode"] == "ok":
                return httpx.Response(
                    200,
                    json={"access_token": "ya29.CANARY_ACCESS_REFRESHED", "expires_in": 3600},
                )
            if refresh_mode["mode"] == "revoke_during_refresh":
                # Simulate concurrent revocation while HTTP refresh is in flight.
                with psycopg.connect(migrated_db["admin_dsn"], autocommit=True) as admin:
                    admin.execute(
                        "UPDATE planning.google_connections SET status='revoked', "
                        "encrypted_access_token=E'', encrypted_refresh_token=E'' WHERE user_id=%s",
                        (user_id,),
                    )
                return httpx.Response(
                    200,
                    json={"access_token": "ya29.CANARY_MUST_NOT_RESURRECT", "expires_in": 3600},
                )
            return httpx.Response(
                400,
                json={
                    "error": "invalid_grant",
                    "error_description": "1//CANARY_REFRESH_INIT revoked CANARY_CLIENT_SECRET_XYZ",
                },
            )
        if str(request.url) == settings.google_oauth_userinfo_url:
            return httpx.Response(200, json={"sub": "sub-refresh-user"})
        if str(request.url) == settings.google_oauth_revoke_url:
            revoked_calls.append(request.content.decode("utf-8"))
            return httpx.Response(200)
        return httpx.Response(404)

    pools = DatabasePools(settings)
    try:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
            async for session in pools.get_planning_session():
                service = GoogleAuthService(
                    session,
                    settings=settings,
                    cipher=cipher,
                    http_client=http_client,
                    clock=lambda: clock_now[0],
                )
                s1 = await service.start_oauth(user_id, "mixi://oauth/callback")
                ex = await service.exchange_code(
                    user_id, code="ok", state=_extract_state(s1.authorization_url), redirect_uri="mixi://oauth/callback"
                )
                # Valid unexpired token returned without extra HTTP refresh.
                assert await service.get_valid_access_token(user_id, ex.connection_id) == "ya29.CANARY_ACCESS_INIT"

                # Advance clock past expiry -> refreshes and persists new access token.
                clock_now[0] = clock_now[0] + timedelta(hours=2)
                assert (
                    await service.get_valid_access_token(user_id, ex.connection_id)
                    == "ya29.CANARY_ACCESS_REFRESHED"
                )

                # Invalid grant marks connection reauth_required and raises GoogleReauthRequiredError.
                clock_now[0] = clock_now[0] + timedelta(hours=2)
                refresh_mode["mode"] = "invalid_grant"
                with caplog.at_level(logging.DEBUG, logger="mixi"):
                    with pytest.raises(GoogleReauthRequiredError) as exc_info:
                        await service.get_valid_access_token(user_id, ex.connection_id)
                assert "CANARY_" not in str(exc_info.value)
                assert "CANARY_" not in caplog.text
                async with session.begin():
                    status_after = await session.scalar(
                        text("SELECT status FROM planning.google_connections WHERE id = :cid"),
                        {"cid": ex.connection_id},
                    )
                assert status_after == "reauth_required"

                # Reconnect then simulate concurrent revoke during in-flight refresh.
                s2 = await service.start_oauth(user_id, "mixi://oauth/callback")
                ex2 = await service.exchange_code(
                    user_id, code="ok2", state=_extract_state(s2.authorization_url), redirect_uri="mixi://oauth/callback"
                )
                clock_now[0] = clock_now[0] + timedelta(hours=2)
                refresh_mode["mode"] = "revoke_during_refresh"
                with pytest.raises(GoogleReauthRequiredError):
                    await service.get_valid_access_token(user_id, ex2.connection_id)
                async with session.begin():
                    status_revoked = await session.scalar(
                        text("SELECT status FROM planning.google_connections WHERE id = :cid"),
                        {"cid": ex2.connection_id},
                    )
                assert status_revoked == "revoked"

                # Explicit revoke wipes DB tokens and calls remote revoke endpoint.
                refresh_mode["mode"] = "ok"
                s3 = await service.start_oauth(user_id, "mixi://oauth/callback")
                ex3 = await service.exchange_code(
                    user_id, code="ok3", state=_extract_state(s3.authorization_url), redirect_uri="mixi://oauth/callback"
                )
                await service.revoke_connection(user_id)
                assert len(revoked_calls) >= 1
                with pytest.raises(GoogleReauthRequiredError):
                    await service.get_valid_access_token(user_id, ex3.connection_id)
    finally:
        await pools.dispose()
