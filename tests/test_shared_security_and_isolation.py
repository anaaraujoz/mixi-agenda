"""TDD tests for JWT auth, ErrorEnvelope pt-BR mapping, redaction, idempotency, and Invariant #21."""

from __future__ import annotations

import logging
import uuid
from datetime import timedelta

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pydantic import BaseModel
from sqlalchemy import text

from conftest import TEST_JWT_SECRET, make_jwt


def test_verify_jwt_bearer_accepts_valid_and_rejects_invalid_without_leak():
    from mixi.shared.auth import verify_jwt_bearer
    from mixi.shared.errors import MixiAPIError

    uid = uuid.uuid4()
    token = make_jwt(uid)
    principal = verify_jwt_bearer(f"Bearer {token}", secret=TEST_JWT_SECRET)
    assert principal.user_id == uid

    expired = make_jwt(uid, expires_delta=timedelta(minutes=-5))
    wrong_sig = make_jwt(uid, secret="completely-different-secret-key-at-least-32-bytes")
    non_uuid = make_jwt("not-a-uuid")
    for bad_header in [None, "", "Basic abc", "Bearer", "Bearer bad.token.here", f"Bearer {expired}", f"Bearer {wrong_sig}", f"Bearer {non_uuid}"]:
        with pytest.raises(MixiAPIError) as exc_info:
            verify_jwt_bearer(bad_header, secret=TEST_JWT_SECRET)
        assert exc_info.value.status_code == 401
        assert exc_info.value.code == "UNAUTHORIZED"
        if bad_header:
            assert bad_header.replace("Bearer ", "") not in exc_info.value.message


async def test_error_envelope_uses_pt_br_and_safe_unknown_fallback():
    from mixi.shared.errors import FieldError, MixiAPIError, register_exception_handlers

    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/known-error")
    async def known_error() -> None:
        raise MixiAPIError(
            status_code=422,
            code="VALIDATION_ERROR",
            field_errors=[FieldError(field="end_time", code="END_BEFORE_START")],
            recovery_actions=["FIX_FIELDS"],
        )

    @app.get("/unknown-code")
    async def unknown_code() -> None:
        raise MixiAPIError(status_code=500, code="SECRET_PROVIDER_DUMP_ya29.abc")

    @app.get("/unhandled")
    async def unhandled() -> None:
        raise RuntimeError("postgresql://user:secretpw@host/db ya29.oauthToken Dentista privado")

    async with AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://test") as client:
        r1 = await client.get("/known-error")
        assert r1.status_code == 422
        b1 = r1.json()
        assert b1["code"] == "VALIDATION_ERROR"
        assert b1["message"] == "Confira os campos indicados."
        assert b1["field_errors"] == [
            {
                "field": "end_time",
                "code": "END_BEFORE_START",
                "message": "O término deve ser depois do início.",
            }
        ]
        assert b1["recovery_actions"] == ["FIX_FIELDS"]

        r2 = await client.get("/unknown-code")
        assert r2.status_code == 500
        b2 = r2.json()
        assert b2["message"] == "Não foi possível concluir a ação."
        assert "ya29" not in b2["message"]

        r3 = await client.get("/unhandled")
        assert r3.status_code == 500
        assert "secretpw" not in r3.text
        assert "ya29.oauthToken" not in r3.text
        assert "Dentista privado" not in r3.text
        assert r3.json()["code"] == "INTERNAL_ERROR"
        assert r3.json()["message"] == "Não foi possível concluir a ação."


def test_redacting_log_filter_strips_sensitive_values():
    from mixi.shared.logging import RedactingLogFilter

    filt = RedactingLogFilter()
    jwt_val = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjMifQ.signature12345"
    oauth_val = "ya29.a0AfH6SMB_secret_token_999"
    jpeg_bytes = b"\xff\xd8\xff\xe0\x00\x10JFIF_secret_image"
    receipt = "MII_APPLE_RECEIPT_DATA_SECRET_999"
    dsn = "postgresql://mixi_planning_role:superSecretPw@ep-host/mixi"

    record = logging.LogRecord(
        name="mixi.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="Authorization: Bearer %s token=%s dsn=%s img=%s data:image/jpeg;base64,/9j/4AAQSkZJRg==",
        args=(jwt_val, oauth_val, dsn, jpeg_bytes),
        exc_info=None,
    )
    record.payment_receipt = receipt
    record.title = "Dentista sigiloso"
    record.notes = "Levar exames privados"
    record.extracted_text = "Texto do caderno"
    record.request_body = {"secret": "value"}

    assert filt.filter(record) is True
    rendered = record.getMessage()
    assert jwt_val not in rendered
    assert oauth_val not in rendered
    assert "superSecretPw" not in rendered
    assert "JFIF_secret_image" not in rendered
    assert "/9j/4AAQSkZJRg==" not in rendered
    assert receipt not in str(record.payment_receipt)
    assert "Dentista sigiloso" not in str(record.title)
    assert "Levar exames privados" not in str(record.notes)
    assert "Texto do caderno" not in str(record.extracted_text)
    assert "secret" not in str(record.request_body)


def test_idempotency_fingerprint_and_status():
    from mixi.shared.idempotency import IdempotencyStatus, compute_request_fingerprint

    class SampleModel(BaseModel):
        b: int
        a: str

    h1 = compute_request_fingerprint({"b": 2, "a": "x"})
    h2 = compute_request_fingerprint({"a": "x", "b": 2})
    h3 = compute_request_fingerprint(SampleModel(b=2, a="x"))
    h4 = compute_request_fingerprint({"a": "y", "b": 2})
    assert len(h1) == 64
    assert h1 == h2 == h3
    assert h1 != h4
    assert "in_progress" in IdempotencyStatus.__args__
    assert "completed" in IdempotencyStatus.__args__


async def test_planning_session_succeeds_when_economy_dsn_is_unreachable(migrated_db: dict[str, str]):
    """TDD Invariant #21 foundation: economy outage never blocks planning session access."""
    from mixi.shared.config import Settings
    from mixi.shared.db import DatabasePools

    settings = Settings(
        _env_file=None,
        planning_dsn=migrated_db["planning_dsn"],
        economy_dsn="postgresql://mixi_economy_role:pw@127.0.0.1:1/unreachable",
        require_tls=False,
    )
    pools = DatabasePools(settings)
    try:
        async for session in pools.get_planning_session():
            role = await session.scalar(text("SELECT current_user"))
            assert role == "mixi_planning_role"
    finally:
        await pools.dispose()
