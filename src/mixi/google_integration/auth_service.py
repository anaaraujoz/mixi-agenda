"""Google PKCE S256 OAuth2 lifecycle, token encryption, refresh, revocation, and account binding."""

from __future__ import annotations

import base64
import hashlib
import secrets
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from typing import Literal
from urllib.parse import urlencode, urlparse
from uuid import UUID, uuid4

import httpx
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select, update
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

    authorization_url: str
    expires_at: datetime


class OAuthExchangeRequest(BaseModel):
    """Request body for POST /api/v1/google/oauth/exchange."""

    model_config = ConfigDict(extra="forbid")

    code: str
    state: str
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
    return f"oauth_attempt:{user_id}:{state_hash}".encode("utf-8")


def _connection_aad(user_id: UUID, connection_id: UUID) -> bytes:
    return f"google_connection:{user_id}:{connection_id}".encode("utf-8")


def _validate_redirect_uri(redirect_uri: str, settings: Settings) -> str:
    candidate = redirect_uri.strip()
    if not candidate or any(ch.isspace() or ord(ch) < 32 for ch in candidate):
        raise MixiAPIError(
            status_code=422,
            code="VALIDATION_ERROR",
            field_errors=[FieldError(field="redirect_uri", code="INVALID_REDIRECT_URI")],
        )
    parsed = urlparse(candidate)
    if not parsed.scheme or parsed.fragment:
        raise MixiAPIError(
            status_code=422,
            code="VALIDATION_ERROR",
            field_errors=[FieldError(field="redirect_uri", code="INVALID_REDIRECT_URI")],
        )
    allowed = settings.google_oauth_allowed_redirect_uris
    if allowed:
        if candidate not in allowed:
            raise MixiAPIError(
                status_code=422,
                code="VALIDATION_ERROR",
                field_errors=[FieldError(field="redirect_uri", code="INVALID_REDIRECT_URI")],
            )
    else:
        is_local_http = parsed.scheme == "http" and parsed.hostname in {"localhost", "127.0.0.1"}
        if parsed.scheme == "http" and not is_local_http:
            raise MixiAPIError(
                status_code=422,
                code="VALIDATION_ERROR",
                field_errors=[FieldError(field="redirect_uri", code="INVALID_REDIRECT_URI")],
            )
    return candidate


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
        validated_redirect = _validate_redirect_uri(redirect_uri, self._settings)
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
                select(User.id).where(User.id == user_id, User.status == "active")
            )
            if active_user is None:
                raise MixiAPIError(status_code=404, code="NOT_FOUND")
            self._session.add(
                OAuthAttempt(
                    state_hash=state_hash,
                    user_id=user_id,
                    code_verifier_encrypted=encrypted_verifier,
                    encryption_key_id=key_id,
                    redirect_uri=validated_redirect,
                    expires_at=expires_at,
                    consumed_at=None,
                )
            )
            await self._session.flush()

        query = urlencode(
            {
                "client_id": self._settings.google_client_id,
                "redirect_uri": validated_redirect,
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
        if not code or not code.strip() or not state or not state.strip():
            raise MixiAPIError(status_code=400, code="INVALID_STATE")
        if not self._settings.google_client_id:
            raise MixiAPIError(status_code=503, code="SERVICE_UNAVAILABLE", retryable=False)

        candidate_redirect = redirect_uri.strip()
        if not candidate_redirect:
            raise MixiAPIError(status_code=400, code="INVALID_STATE")
        state_hash = _hash_state(state.strip())
        now = self._clock()

        # Short TX 1: validate and atomically consume the single-use OAuth attempt.
        async with self._transaction():
            attempt = await self._session.scalar(
                select(OAuthAttempt)
                .where(OAuthAttempt.state_hash == state_hash)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            if (
                attempt is None
                or attempt.user_id != user_id
                or attempt.consumed_at is not None
                or attempt.expires_at <= now
                or attempt.redirect_uri != candidate_redirect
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
            await self._session.flush()

        # External HTTP calls happen strictly outside any open DB transaction.
        access_token, refresh_token, expires_in = await self._exchange_code_remote(
            code=code.strip(),
            code_verifier=code_verifier,
            redirect_uri=candidate_redirect,
        )
        google_sub = await self._fetch_google_sub(access_token)
        token_expires_at = self._clock() + timedelta(seconds=expires_in)

        # Short TX 2: persist envelope-encrypted credentials and enforce account_sub binding.
        async with self._transaction():
            existing_rows = (
                await self._session.execute(
                    select(GoogleConnection)
                    .where(GoogleConnection.user_id == user_id)
                    .order_by(GoogleConnection.updated_at.desc(), GoogleConnection.created_at.desc())
                    .with_for_update()
                    .execution_options(populate_existing=True)
                )
            ).scalars().all()
            non_revoked = [row for row in existing_rows if row.status != "revoked"]
            same_account_row = next(
                (row for row in non_revoked if row.google_account_sub == google_sub),
                None,
            )

            tx_now = self._clock()
            if same_account_row is not None:
                connection_id = same_account_row.id
                aad = _connection_aad(user_id, connection_id)
                enc_access, key_id = self._cipher.encrypt(
                    access_token.encode("utf-8"), associated_data=aad
                )
                enc_refresh, _ = self._cipher.encrypt(
                    refresh_token.encode("utf-8"), associated_data=aad
                )
                same_account_row.encrypted_access_token = enc_access
                same_account_row.encrypted_refresh_token = enc_refresh
                same_account_row.encryption_key_id = key_id
                same_account_row.token_expires_at = token_expires_at
                same_account_row.status = "connected"
                same_account_row.updated_at = tx_now
                for other in non_revoked:
                    if other.id != connection_id:
                        other.status = "revoked"
                        other.encrypted_access_token = b""
                        other.encrypted_refresh_token = b""
                        other.updated_at = tx_now
                account_changed = False
            else:
                account_changed = bool(non_revoked)
                for other in non_revoked:
                    other.status = "revoked"
                    other.encrypted_access_token = b""
                    other.encrypted_refresh_token = b""
                    other.updated_at = tx_now

                connection_id = uuid4()
                aad = _connection_aad(user_id, connection_id)
                enc_access, key_id = self._cipher.encrypt(
                    access_token.encode("utf-8"), associated_data=aad
                )
                enc_refresh, _ = self._cipher.encrypt(
                    refresh_token.encode("utf-8"), associated_data=aad
                )
                self._session.add(
                    GoogleConnection(
                        id=connection_id,
                        user_id=user_id,
                        google_account_sub=google_sub,
                        encrypted_access_token=enc_access,
                        encrypted_refresh_token=enc_refresh,
                        encryption_key_id=key_id,
                        token_expires_at=token_expires_at,
                        primary_calendar_id="primary",
                        primary_tasklist_id="@default",
                        calendar_sync_token=None,
                        tasks_last_synced_at=None,
                        status="connected",
                        created_at=tx_now,
                        updated_at=tx_now,
                    )
                )
            await self._session.flush()

        return OAuthExchangeResponse(
            connection_id=connection_id,
            status="connected",
            account_changed=account_changed,
        )

    async def revoke_connection(self, user_id: UUID) -> None:
        """Revoke all active Google connections for the user and wipe stored tokens."""
        tokens_to_revoke: list[str] = []
        now = self._clock()

        async with self._transaction():
            rows = (
                await self._session.execute(
                    select(GoogleConnection)
                    .where(
                        GoogleConnection.user_id == user_id,
                        GoogleConnection.status != "revoked",
                    )
                    .with_for_update()
                    .execution_options(populate_existing=True)
                )
            ).scalars().all()

            for row in rows:
                aad = _connection_aad(user_id, row.id)
                if row.encrypted_refresh_token:
                    try:
                        tokens_to_revoke.append(
                            self._cipher.decrypt(
                                bytes(row.encrypted_refresh_token),
                                row.encryption_key_id,
                                associated_data=aad,
                            ).decode("utf-8")
                        )
                    except (TokenEncryptionError, UnicodeDecodeError):
                        pass
                row.status = "revoked"
                row.encrypted_access_token = b""
                row.encrypted_refresh_token = b""
                row.updated_at = now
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
        now = self._clock()
        refresh_token: str | None = None
        bound_sub: str = ""

        async with self._transaction():
            conn = await self._session.scalar(
                select(GoogleConnection)
                .where(
                    GoogleConnection.id == connection_id,
                    GoogleConnection.user_id == user_id,
                )
                .execution_options(populate_existing=True)
            )
            if conn is None or conn.status != "connected":
                raise GoogleReauthRequiredError()
            if expected_account_sub is not None and conn.google_account_sub != expected_account_sub:
                raise GoogleReauthRequiredError()

            aad = _connection_aad(user_id, conn.id)
            if conn.token_expires_at > now + _REFRESH_SKEW:
                try:
                    return self._cipher.decrypt(
                        bytes(conn.encrypted_access_token),
                        conn.encryption_key_id,
                        associated_data=aad,
                    ).decode("utf-8")
                except (TokenEncryptionError, UnicodeDecodeError):
                    raise GoogleReauthRequiredError() from None

            bound_sub = conn.google_account_sub
            try:
                refresh_token = self._cipher.decrypt(
                    bytes(conn.encrypted_refresh_token),
                    conn.encryption_key_id,
                    associated_data=aad,
                ).decode("utf-8")
            except (TokenEncryptionError, UnicodeDecodeError):
                raise GoogleReauthRequiredError() from None

        # Refresh strictly outside DB transaction so locks are never held across network I/O.
        new_access_token, rotated_refresh, expires_in = await self._refresh_token_remote(
            user_id=user_id,
            connection_id=connection_id,
            refresh_token=refresh_token,
        )
        new_refresh_token = rotated_refresh or refresh_token
        tx_now = self._clock()
        new_expires_at = tx_now + timedelta(seconds=expires_in)

        async with self._transaction():
            conn = await self._session.scalar(
                select(GoogleConnection)
                .where(
                    GoogleConnection.id == connection_id,
                    GoogleConnection.user_id == user_id,
                )
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            # Never resurrect a connection revoked concurrently while refresh was in flight.
            if conn is None or conn.status != "connected" or conn.google_account_sub != bound_sub:
                raise GoogleReauthRequiredError()

            aad = _connection_aad(user_id, conn.id)
            enc_access, key_id = self._cipher.encrypt(
                new_access_token.encode("utf-8"), associated_data=aad
            )
            enc_refresh, _ = self._cipher.encrypt(
                new_refresh_token.encode("utf-8"), associated_data=aad
            )
            conn.encrypted_access_token = enc_access
            conn.encrypted_refresh_token = enc_refresh
            conn.encryption_key_id = key_id
            conn.token_expires_at = new_expires_at
            conn.updated_at = tx_now
            await self._session.flush()

        return new_access_token

    async def _exchange_code_remote(
        self,
        *,
        code: str,
        code_verifier: str,
        redirect_uri: str,
    ) -> tuple[str, str, int]:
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
        except ValueError:
            raise MixiAPIError(status_code=400, code="OAUTH_EXCHANGE_FAILED") from None

        access_token = payload.get("access_token") if isinstance(payload, dict) else None
        refresh_token = payload.get("refresh_token") if isinstance(payload, dict) else None
        expires_in = payload.get("expires_in") if isinstance(payload, dict) else None
        if (
            not isinstance(access_token, str)
            or not access_token
            or not isinstance(refresh_token, str)
            or not refresh_token
            or not isinstance(expires_in, int)
            or isinstance(expires_in, bool)
            or expires_in <= 0
        ):
            raise MixiAPIError(status_code=400, code="OAUTH_EXCHANGE_FAILED")
        return access_token, refresh_token, expires_in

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
        except ValueError:
            raise MixiAPIError(status_code=400, code="OAUTH_EXCHANGE_FAILED") from None

        sub = payload.get("sub") if isinstance(payload, dict) else None
        if not isinstance(sub, str) or not sub.strip():
            raise MixiAPIError(status_code=400, code="OAUTH_EXCHANGE_FAILED")
        return sub.strip()

    async def _refresh_token_remote(
        self,
        *,
        user_id: UUID,
        connection_id: UUID,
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

        if response.status_code in {400, 401}:
            await self._mark_reauth_required(user_id=user_id, connection_id=connection_id)
            raise GoogleReauthRequiredError()
        if response.status_code != 200:
            raise GoogleUpstreamError(retryable=response.status_code >= 500 or response.status_code == 429)

        try:
            payload = response.json()
        except ValueError:
            await self._mark_reauth_required(user_id=user_id, connection_id=connection_id)
            raise GoogleReauthRequiredError() from None

        access_token = payload.get("access_token") if isinstance(payload, dict) else None
        rotated_refresh = payload.get("refresh_token") if isinstance(payload, dict) else None
        expires_in = payload.get("expires_in") if isinstance(payload, dict) else None
        if (
            not isinstance(access_token, str)
            or not access_token
            or not isinstance(expires_in, int)
            or isinstance(expires_in, bool)
            or expires_in <= 0
        ):
            await self._mark_reauth_required(user_id=user_id, connection_id=connection_id)
            raise GoogleReauthRequiredError()

        if rotated_refresh is not None and (not isinstance(rotated_refresh, str) or not rotated_refresh):
            rotated_refresh = None
        return access_token, rotated_refresh, expires_in

    async def _mark_reauth_required(self, *, user_id: UUID, connection_id: UUID) -> None:
        async with self._transaction():
            await self._session.execute(
                update(GoogleConnection)
                .where(
                    GoogleConnection.id == connection_id,
                    GoogleConnection.user_id == user_id,
                    GoogleConnection.status == "connected",
                )
                .values(status="reauth_required", updated_at=self._clock())
            )
