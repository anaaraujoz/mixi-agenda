"""HTTP endpoints for Google PKCE OAuth2 start, code exchange, and connection revocation."""

from __future__ import annotations

from collections.abc import AsyncIterator

import httpx
from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from mixi.google_integration.auth_service import (
    GoogleAuthService,
    OAuthExchangeRequest,
    OAuthExchangeResponse,
    OAuthStartRequest,
    OAuthStartResponse,
)
from mixi.google_integration.encryption import TokenEncryptionError, TokenEnvelopeCipher
from mixi.shared.auth import AuthenticatedPrincipal, get_current_principal
from mixi.shared.db import get_planning_session
from mixi.shared.errors import MixiAPIError

router = APIRouter(prefix="/api/v1/google", tags=["google"])


def get_token_cipher(request: Request) -> TokenEnvelopeCipher:
    """Resolve the envelope cipher lazily from app state or runtime settings."""
    cached = getattr(request.app.state, "token_cipher", None)
    if isinstance(cached, TokenEnvelopeCipher):
        return cached
    try:
        return TokenEnvelopeCipher.from_settings(request.app.state.settings)
    except TokenEncryptionError:
        raise MixiAPIError(status_code=503, code="SERVICE_UNAVAILABLE", retryable=False) from None


async def get_google_http_client(request: Request) -> AsyncIterator[httpx.AsyncClient]:
    """Yield an app-managed httpx client or a short-lived safe client."""
    shared = getattr(request.app.state, "google_http_client", None)
    if isinstance(shared, httpx.AsyncClient):
        yield shared
        return
    timeout = request.app.state.settings.google_http_timeout_sec
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client:
        yield client


def get_google_auth_service(
    request: Request,
    session: AsyncSession = Depends(get_planning_session),
    cipher: TokenEnvelopeCipher = Depends(get_token_cipher),
    http_client: httpx.AsyncClient = Depends(get_google_http_client),
) -> GoogleAuthService:
    return GoogleAuthService(
        session,
        settings=request.app.state.settings,
        cipher=cipher,
        http_client=http_client,
    )


@router.post("/oauth/start", response_model=OAuthStartResponse)
async def start_google_oauth(
    body: OAuthStartRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    service: GoogleAuthService = Depends(get_google_auth_service),
) -> OAuthStartResponse:
    return await service.start_oauth(principal.user_id, body.redirect_uri)


@router.post("/oauth/exchange", response_model=OAuthExchangeResponse)
async def exchange_google_oauth(
    body: OAuthExchangeRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    service: GoogleAuthService = Depends(get_google_auth_service),
) -> OAuthExchangeResponse:
    return await service.exchange_code(
        principal.user_id,
        code=body.code,
        state=body.state,
        redirect_uri=body.redirect_uri,
    )


@router.delete("/connection", status_code=204)
async def revoke_google_connection(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    service: GoogleAuthService = Depends(get_google_auth_service),
) -> Response:
    await service.revoke_connection(principal.user_id)
    return Response(status_code=204)
