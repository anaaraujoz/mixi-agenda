"""Google PKCE S256 OAuth2 lifecycle, token encryption, refresh, revocation, and account binding."""

from __future__ import annotations

import base64
import hashlib
import re
import secrets
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from typing import Literal
from urllib.parse import urlencode, urlparse
from uuid import UUID, uuid4

import httpx
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from mixi.google_integration.encryption import TokenEncryptionError, TokenEnvelopeCipher
from mixi.planning_core.models import GoogleConnection, OAuthAttempt
from mixi.shared.config import Settings
from mixi.shared.errors import FieldError, MixiAPIError
from mixi.shared.models import User

GOOGLE_OAUTH_SCOPES = (
    "openid",
    "https://www.googleapis.com/auth/calendar.events",
    "https://www.googleapis.com/auth/tasks",
)
_REFRESH_SKEW = timedelta(seconds=60)


class GoogleReauthRequiredError(RuntimeError):
    """Raised when Google authorization is missing, expired, revoked, or account-mismatched.

    Never converted into HTTP 401 (which is reserved strictly for Mixi JWTs).
    """

    error_code = "GOOGLE_REAUTH_REQUIRED"

    def __init__(self, message: str = "GOOGLE_REAUTH_REQUIRED") -> None:
        super().__init__(message)


class GoogleUpstreamError(RuntimeError):
    """Raised on transient Google API failures without leaking provider response payloads."""

    def __init__(self, message: str = "UPSTREAM_UNAVAILABLE", *, retryable: bool = True) -> None:
        self.retryable = retryable
        super().__init__(message)


class OAuthStartRequest(BaseModel):
    """Request body for POST /api/v1/google/oauth/start."""

    model_config = ConfigDict(extra="forbid")

    redirect_uri: str


class OAuthStartResponse(BaseModel):
    """Response body for POST /api/v1/google/oauth/start."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    authorization_url: str = Field(repr=False)
    expires_at: datetime


class OAuthExchangeRequest(BaseModel):
    """Request body for POST /api/v1/google/oauth/exchange."""

    model_config = ConfigDict(extra="forbid")

    code: str = Field(repr=False)
    state: str = Field(repr=False)
    redirect_uri: str


class OAuthExchangeResponse(BaseModel):
    """Response body for POST /api/v1/google/oauth/exchange."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    connection_id: UUID
    status: Literal["connected"]
    account_changed: bool


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _hash_state(raw_state: str) -> str:
    return hashlib.sha256(raw_state.encode("utf-8")).hexdigest()


def _build_pkce_challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def _attempt_aad(user_id: UUID, state_hash: str) -> bytes:
    return f"oauth_attempt:{user_id}:{state_hash}".encode()


def _connection_aad(user_id: UUID, connection_id: UUID, sub: str, purpose: str) -> bytes:
    return f"google_connection:{user_id}:{connection_id}:{purpose}:{sub}".encode()


def _valid_redirect_uri(uri: str, settings: Settings) -> bool:
    if (
        not uri
        or uri not in settings.google_oauth_allowed_redirect_uris
        or "#" in uri
        or "\\" in uri
        or any(c.isspace() or not c.isprintable() for c in uri)
    ):
        return False
    try:
        parsed = urlparse(uri)
        port = parsed.port  # Force validation of malformed or out-of-range ports.
    except ValueError:
        return False
    if parsed.username is not None or port == 0 or parsed.netloc.endswith(":"):
        return False
    if parsed.scheme == "https":
        return bool(parsed.hostname)
    if parsed.scheme == "http":
        return parsed.hostname in {"localhost", "127.0.0.1", "::1"}
    # Registered native-app callbacks may use a private scheme and a single slash.
    return parsed.scheme not in {"", "javascript", "data", "file", "vbscript", "blob"} and bool(
        parsed.hostname or parsed.path.startswith("/")
    )


def _parse_tokens(payload: object) -> tuple[str, str | None, int] | None:
    if not isinstance(payload, dict) or "error" in payload:
        return None
    access = payload.get("access_token")
    refresh = payload.get("refresh_token")
    expires = payload.get("expires_in")
    scopes = payload.get("scope")
    if (
        not isinstance(access, str)
        or not re.fullmatch(r"[A-Za-z0-9._~+/-]+=*", access)
        or (
            "refresh_token" in payload
            and (not isinstance(refresh, str) or not re.fullmatch(r"[!-~]+", refresh))
        )
        or type(expires) is not int
        or not 0 < expires <= 2**31 - 1
        or str(payload.get("token_type", "Bearer")).lower() != "bearer"
        or (
            "scope" in payload
            and (not isinstance(scopes, str) or not set(GOOGLE_OAUTH_SCOPES).issubset(scopes.split()))
        )
    ):
        return None
    return access, refresh, expires


class GoogleAuthService:
    """Manages PKCE S256 OAuth2 flows and encrypted Google credentials."""

    def __init__(
        self,
        session: AsyncSession,
        *,
        settings: Settings,
        cipher: TokenEnvelopeCipher,
        http_client: httpx.AsyncClient | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._session = session
        self._settings = settings
        self._cipher = cipher
        self._http_client = http_client
        self._clock = clock or _utc_now

    @asynccontextmanager
    async def _transaction(self) -> AsyncIterator[None]:
        async with self._session.begin():
            yield

    @asynccontextmanager
    async def _client(self) -> AsyncIterator[httpx.AsyncClient]:
        if self._http_client is not None:
            yield self._http_client
            return
        async with httpx.AsyncClient(
            timeout=self._settings.google_http_timeout_sec,
            follow_redirects=False,
        ) as client:
            yield client

    async def start_oauth(self, user_id: UUID, redirect_uri: str) -> OAuthStartResponse:
        """Persist a hashed single-use OAuth state and encrypted PKCE S256 verifier."""
        if not _valid_redirect_uri(redirect_uri, self._settings):
            raise MixiAPIError(
                status_code=422,
                code="VALIDATION_ERROR",
                field_errors=[FieldError(field="redirect_uri", code="INVALID_REDIRECT_URI")],
            )
        if not self._settings.google_client_id:
            raise MixiAPIError(status_code=503, code="SERVICE_UNAVAILABLE", retryable=False)

        raw_state = secrets.token_urlsafe(32)
        state_hash = _hash_state(raw_state)
        code_verifier = secrets.token_urlsafe(64)
        code_challenge = _build_pkce_challenge(code_verifier)

        now = self._clock()
        expires_at = now + timedelta(seconds=self._settings.google_oauth_state_ttl_sec)
        encrypted_verifier, key_id = self._cipher.encrypt(
            code_verifier.encode("ascii"),
            associated_data=_attempt_aad(user_id, state_hash),
        )

        async with self._transaction():
            active_user = await self._session.scalar(
                select(User.id)
                .where(User.id == user_id, User.status == "active")
                .with_for_update(key_share=True)
            )
            if active_user is None:
                raise MixiAPIError(status_code=404, code="NOT_FOUND")
            self._session.add(
                OAuthAttempt(
                    state_hash=state_hash,
                    user_id=user_id,
                    code_verifier_encrypted=encrypted_verifier,
                    encryption_key_id=key_id,
                    redirect_uri=redirect_uri,
                    expires_at=expires_at,
                    consumed_at=None,
                )
            )
            await self._session.flush()

        query = urlencode(
            {
                "client_id": self._settings.google_client_id,
                "redirect_uri": redirect_uri,
                "response_type": "code",
                "scope": " ".join(GOOGLE_OAUTH_SCOPES),
                "access_type": "offline",
                "prompt": "consent",
                "state": raw_state,
                "code_challenge": code_challenge,
                "code_challenge_method": "S256",
            }
        )
        return OAuthStartResponse(
            authorization_url=f"{self._settings.google_oauth_authorize_url}?{query}",
            expires_at=expires_at,
        )

    async def exchange_code(
        self,
        user_id: UUID,
        *,
        code: str,
        state: str,
        redirect_uri: str,
    ) -> OAuthExchangeResponse:
        """Consume single-use state, exchange code outside DB TX, and bind google_account_sub."""
        if (
            not code
            or not code.strip()
            or not state
            or not state.strip()
            or not _valid_redirect_uri(redirect_uri, self._settings)
        ):
            raise MixiAPIError(status_code=400, code="INVALID_STATE")
        if not self._settings.google_client_id:
            raise MixiAPIError(status_code=503, code="SERVICE_UNAVAILABLE", retryable=False)

        state_hash = _hash_state(state)

        # Short TX 1: validate and atomically consume the single-use OAuth attempt.
        async with self._transaction():
            attempt = await self._session.scalar(
                select(OAuthAttempt)
                .join(User, User.id == OAuthAttempt.user_id)
                .where(
                    OAuthAttempt.state_hash == state_hash,
                    OAuthAttempt.user_id == user_id,
                    User.status == "active",
                )
                .with_for_update(of=OAuthAttempt)
                .execution_options(populate_existing=True)
            )
            now = self._clock()
            if (
                attempt is None
                or attempt.user_id != user_id
                or attempt.consumed_at is not None
                or attempt.expires_at <= now
                or attempt.redirect_uri != redirect_uri
            ):
                raise MixiAPIError(status_code=400, code="INVALID_STATE")

            try:
                verifier_bytes = self._cipher.decrypt(
                    bytes(attempt.code_verifier_encrypted),
                    attempt.encryption_key_id,
                    associated_data=_attempt_aad(user_id, state_hash),
                )
                code_verifier = verifier_bytes.decode("ascii")
            except (TokenEncryptionError, UnicodeDecodeError):
                raise MixiAPIError(status_code=400, code="OAUTH_EXCHANGE_FAILED") from None

            attempt.consumed_at = now
            attempt.code_verifier_encrypted = b""
            await self._session.flush()

        # External HTTP calls happen strictly outside any open DB transaction.
        access_token, refresh_token, expires_in = await self._exchange_code_remote(
            code=code.strip(),
            code_verifier=code_verifier,
            redirect_uri=redirect_uri,
        )
        token_expires_at = self._clock() + timedelta(seconds=expires_in)
        google_sub = await self._fetch_google_sub(access_token)

        # Short TX 2: persist envelope-encrypted credentials and enforce account_sub binding.
        async with self._transaction():
            # Lock the parent first, including when no connection exists yet.
            # A disconnect deletes pending and in-flight attempts under the same lock.
            active = await self._session.scalar(
                select(User.id)
                .where(User.id == user_id, User.status == "active")
                .with_for_update(key_share=True)
            )
            if active is None or not await self._session.get(
                OAuthAttempt, state_hash, populate_existing=True
            ):
                raise MixiAPIError(status_code=400, code="INVALID_STATE")

            rows = (
                await self._session.scalars(
                    select(GoogleConnection)
                    .where(GoogleConnection.user_id == user_id, GoogleConnection.status != "revoked")
                    .order_by(GoogleConnection.updated_at.desc(), GoogleConnection.created_at.desc())
                    .with_for_update()
                    .execution_options(populate_existing=True)
                )
            ).all()
            previous_sub = (
                rows[0].google_account_sub
                if rows
                else await self._session.scalar(
                    select(GoogleConnection.google_account_sub)
                    .where(GoogleConnection.user_id == user_id)
                    .order_by(GoogleConnection.updated_at.desc(), GoogleConnection.created_at.desc())
                    .limit(1)
                )
            )
            account_changed = previous_sub is not None and previous_sub != google_sub
            same = next((row for row in rows if row.google_account_sub == google_sub), None)
            if refresh_token is None:
                if same is None:
                    raise MixiAPIError(status_code=400, code="OAUTH_EXCHANGE_FAILED")
                try:
                    refresh_token = self._read_token(same, "refresh")
                except GoogleReauthRequiredError:
                    raise MixiAPIError(status_code=400, code="OAUTH_EXCHANGE_FAILED") from None

            tx_now = self._clock()
            for row in rows:
                if row is not same:
                    self._wipe(row, tx_now)
            if same is None:
                same = GoogleConnection(
                    id=uuid4(),
                    user_id=user_id,
                    google_account_sub=google_sub,
                    primary_calendar_id="primary",
                    primary_tasklist_id="@default",
                    created_at=tx_now,
                )
                self._session.add(same)
            connection_id = same.id
            self._store_tokens(same, access_token, refresh_token, token_expires_at, tx_now)
            await self._session.flush()

        return OAuthExchangeResponse(
            connection_id=connection_id,
            status="connected",
            account_changed=account_changed,
        )

    def _read_token(self, row: GoogleConnection, purpose: Literal["access", "refresh"]) -> str:
        blob = row.encrypted_access_token if purpose == "access" else row.encrypted_refresh_token
        aad = _connection_aad(row.user_id, row.id, row.google_account_sub, purpose)
        try:
            try:
                raw = self._cipher.decrypt(bytes(blob), row.encryption_key_id, associated_data=aad)
            except TokenEncryptionError:
                # Read original Task 2 records until the next refresh rebinds them.
                legacy = f"google_connection:{row.user_id}:{row.id}".encode()
                raw = self._cipher.decrypt(bytes(blob), row.encryption_key_id, associated_data=legacy)
            if not raw:
                raise GoogleReauthRequiredError()
            return raw.decode("ascii")
        except (TokenEncryptionError, UnicodeDecodeError):
            raise GoogleReauthRequiredError() from None

    def _store_tokens(
        self,
        row: GoogleConnection,
        access: str,
        refresh: str,
        expires: datetime,
        now: datetime,
    ) -> None:
        row.encrypted_access_token, row.encryption_key_id = self._cipher.encrypt(
            access.encode(),
            associated_data=_connection_aad(row.user_id, row.id, row.google_account_sub, "access"),
        )
        row.encrypted_refresh_token, _ = self._cipher.encrypt(
            refresh.encode(),
            associated_data=_connection_aad(row.user_id, row.id, row.google_account_sub, "refresh"),
        )
        row.token_expires_at = expires
        row.status = "connected"
        row.updated_at = now

    @staticmethod
    def _wipe(row: GoogleConnection, now: datetime) -> None:
        row.status = "revoked"
        row.encrypted_access_token = row.encrypted_refresh_token = b""
        row.calendar_sync_token = None
        row.tasks_last_synced_at = None
        row.updated_at = now

    async def revoke_connection(self, user_id: UUID) -> None:
        """Revoke all active Google connections for the user and wipe stored tokens."""
        tokens_to_revoke: list[str] = []
        async with self._transaction():
            await self._session.scalar(
                select(User.id).where(User.id == user_id).with_for_update(key_share=True)
            )
            await self._session.execute(delete(OAuthAttempt).where(OAuthAttempt.user_id == user_id))
            now = self._clock()
            rows = (
                (
                    await self._session.execute(
                        select(GoogleConnection)
                        .where(
                            GoogleConnection.user_id == user_id,
                            GoogleConnection.status != "revoked",
                        )
                        .with_for_update()
                        .execution_options(populate_existing=True)
                    )
                )
                .scalars()
                .all()
            )

            for row in rows:
                for purpose in ("refresh", "access"):
                    try:
                        tokens_to_revoke.append(self._read_token(row, purpose))
                        break
                    except GoogleReauthRequiredError:
                        continue
                self._wipe(row, now)
            await self._session.flush()

        # Best-effort provider revocation outside DB transaction; never leak tokens.
        if tokens_to_revoke:
            async with self._client() as client:
                for token in tokens_to_revoke:
                    try:
                        await client.post(
                            self._settings.google_oauth_revoke_url,
                            data={"token": token},
                            timeout=self._settings.google_http_timeout_sec,
                            follow_redirects=False,
                        )
                    except httpx.HTTPError:
                        pass

    async def get_valid_access_token(
        self,
        user_id: UUID,
        connection_id: UUID,
        expected_account_sub: str | None = None,
    ) -> str:
        """Return a valid access token, refreshing if needed and enforcing account binding."""
        query = (
            select(GoogleConnection)
            .join(User, User.id == GoogleConnection.user_id)
            .where(
                GoogleConnection.id == connection_id,
                GoogleConnection.user_id == user_id,
                GoogleConnection.status == "connected",
                User.status == "active",
            )
            .execution_options(populate_existing=True)
        )
        async with self._transaction():
            conn = await self._session.scalar(query)
            if conn is None or (
                expected_account_sub is not None and conn.google_account_sub != expected_account_sub
            ):
                raise GoogleReauthRequiredError()
            if conn.token_expires_at > self._clock() + _REFRESH_SKEW:
                return self._read_token(conn, "access")
            bound_sub = conn.google_account_sub
            refresh_token = self._read_token(conn, "refresh")
            # Every write re-encrypts both tokens with fresh nonces, even if the
            # plaintext is unchanged. Use the original ciphertext as a generation.
            original = bytes(conn.encrypted_refresh_token)

        try:
            refreshed = await self._refresh_token_remote(refresh_token)
        except GoogleReauthRequiredError:
            refreshed = None

        # A newer connection wins against both stale successes and stale failures.
        received_at = self._clock()
        async with self._transaction():
            conn = await self._session.scalar(query.with_for_update(of=GoogleConnection))
            if conn is None or conn.google_account_sub != bound_sub:
                raise GoogleReauthRequiredError()
            if conn.encrypted_refresh_token != original:
                if conn.token_expires_at > self._clock() + _REFRESH_SKEW:
                    return self._read_token(conn, "access")
                raise GoogleReauthRequiredError()
            if refreshed is not None:
                access, rotated, expires_in = refreshed
                expires = received_at + timedelta(seconds=expires_in)
                self._store_tokens(conn, access, rotated or refresh_token, expires, self._clock())
                return access
            conn.status = "reauth_required"
            conn.updated_at = self._clock()
        # Commit the status before propagating the domain error.
        raise GoogleReauthRequiredError()

    async def _exchange_code_remote(
        self,
        *,
        code: str,
        code_verifier: str,
        redirect_uri: str,
    ) -> tuple[str, str | None, int]:
        form_data = {
            "grant_type": "authorization_code",
            "code": code,
            "code_verifier": code_verifier,
            "redirect_uri": redirect_uri,
            "client_id": self._settings.google_client_id,
        }
        if self._settings.google_client_secret:
            form_data["client_secret"] = self._settings.google_client_secret
        try:
            async with self._client() as client:
                response = await client.post(
                    self._settings.google_oauth_token_url,
                    data=form_data,
                    timeout=self._settings.google_http_timeout_sec,
                    follow_redirects=False,
                )
        except httpx.HTTPError:
            raise MixiAPIError(status_code=400, code="OAUTH_EXCHANGE_FAILED") from None

        if response.status_code != 200:
            raise MixiAPIError(status_code=400, code="OAUTH_EXCHANGE_FAILED")

        try:
            payload = response.json()
        except (ValueError, RecursionError):
            raise MixiAPIError(status_code=400, code="OAUTH_EXCHANGE_FAILED") from None

        tokens = _parse_tokens(payload)
        if tokens is None:
            raise MixiAPIError(status_code=400, code="OAUTH_EXCHANGE_FAILED")
        return tokens

    async def _fetch_google_sub(self, access_token: str) -> str:
        try:
            async with self._client() as client:
                response = await client.get(
                    self._settings.google_oauth_userinfo_url,
                    headers={"Authorization": f"Bearer {access_token}"},
                    timeout=self._settings.google_http_timeout_sec,
                    follow_redirects=False,
                )
        except httpx.HTTPError:
            raise MixiAPIError(status_code=400, code="OAUTH_EXCHANGE_FAILED") from None

        if response.status_code != 200:
            raise MixiAPIError(status_code=400, code="OAUTH_EXCHANGE_FAILED")

        try:
            payload = response.json()
        except (ValueError, RecursionError):
            raise MixiAPIError(status_code=400, code="OAUTH_EXCHANGE_FAILED") from None

        sub = payload.get("sub") if isinstance(payload, dict) else None
        if not isinstance(sub, str) or not re.fullmatch(r"[!-~]{1,255}", sub):
            raise MixiAPIError(status_code=400, code="OAUTH_EXCHANGE_FAILED")
        return sub

    async def _refresh_token_remote(
        self,
        refresh_token: str,
    ) -> tuple[str, str | None, int]:
        form_data = {
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
            "client_id": self._settings.google_client_id,
        }
        if self._settings.google_client_secret:
            form_data["client_secret"] = self._settings.google_client_secret
        try:
            async with self._client() as client:
                response = await client.post(
                    self._settings.google_oauth_token_url,
                    data=form_data,
                    timeout=self._settings.google_http_timeout_sec,
                    follow_redirects=False,
                )
        except httpx.HTTPError:
            raise GoogleUpstreamError(retryable=True) from None

        try:
            payload = response.json()
        except (ValueError, RecursionError):
            payload = None
        if response.status_code in {400, 401, 403} or (
            isinstance(payload, dict) and payload.get("error") == "invalid_grant"
        ):
            raise GoogleReauthRequiredError()
        if response.status_code != 200:
            raise GoogleUpstreamError(retryable=response.status_code >= 500 or response.status_code == 429)
        tokens = _parse_tokens(payload)
        if tokens is None:
            raise GoogleReauthRequiredError()
        return tokens
