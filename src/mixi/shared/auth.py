"""Bearer JWT authentication helper for protected /api/v1/* routes."""

from __future__ import annotations

from uuid import UUID

import jwt
from fastapi import Header, Request
from pydantic import BaseModel, ConfigDict

from mixi.shared.errors import MixiAPIError


class AuthenticatedPrincipal(BaseModel):
    """Authenticated user identity extracted from a verified Mixi JWT."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    user_id: UUID


def is_webhook_path(path: str) -> bool:
    """Signed provider webhooks bypass Mixi Bearer JWT auth."""
    return path.startswith("/api/v1/webhooks/")


def verify_jwt_bearer(
    authorization: str | None,
    *,
    secret: str | None = None,
    algorithms: tuple[str, ...] = ("HS256",),
) -> AuthenticatedPrincipal:
    """Verify Authorization: Bearer <jwt> and return the authenticated user UUID.

    Raises HTTP 401 exclusively for missing, malformed, invalid, or expired Mixi JWTs.
    """
    if not authorization or not secret:
        raise MixiAPIError(status_code=401, code="UNAUTHORIZED")

    parts = authorization.strip().split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise MixiAPIError(status_code=401, code="UNAUTHORIZED")

    token = parts[1].strip()
    if not token:
        raise MixiAPIError(status_code=401, code="UNAUTHORIZED")

    try:
        claims = jwt.decode(
            token,
            secret,
            algorithms=list(algorithms),
            options={"require": ["sub", "exp"]},
        )
        user_id = UUID(str(claims["sub"]))
    except (jwt.PyJWTError, ValueError, TypeError, KeyError):
        raise MixiAPIError(status_code=401, code="UNAUTHORIZED") from None

    return AuthenticatedPrincipal(user_id=user_id)


def get_current_principal(
    request: Request,
    authorization: str | None = Header(default=None),
) -> AuthenticatedPrincipal:
    """FastAPI dependency enforcing Mixi Bearer JWT authentication."""
    settings = request.app.state.settings
    return verify_jwt_bearer(
        authorization,
        secret=settings.jwt_secret,
        algorithms=settings.jwt_algorithms,
    )
