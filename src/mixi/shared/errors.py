"""Safe ErrorEnvelope contract and FastAPI exception handlers."""

from __future__ import annotations

import re
from typing import Sequence
from uuid import UUID

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.exceptions import HTTPException as StarletteHTTPException

from mixi.shared.pt_br import error_message

_HTTP_STATUS_CODES = {
    400: "VALIDATION_ERROR",
    401: "UNAUTHORIZED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    409: "STALE_REVISION",
    413: "IMAGE_TOO_LARGE",
    422: "VALIDATION_ERROR",
    502: "UPSTREAM_UNAVAILABLE",
    503: "SERVICE_UNAVAILABLE",
    504: "UPSTREAM_UNAVAILABLE",
}


class FieldError(BaseModel):
    """Safe field-level validation error with localized pt-BR copy."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    field: str
    code: str
    message: str | None = None

    def to_localized(self) -> FieldError:
        return FieldError(field=self.field, code=self.code, message=error_message(self.code))


class ErrorEnvelope(BaseModel):
    """Canonical error response body across all Mixi API endpoints."""

    model_config = ConfigDict(extra="forbid")

    code: str
    message: str
    field_errors: list[FieldError] = Field(default_factory=list)
    retryable: bool = False
    operation_id: UUID | None = None
    recovery_actions: list[str] = Field(default_factory=list)


class MixiAPIError(Exception):
    """Structured domain/API error converted directly into a safe ErrorEnvelope."""

    def __init__(
        self,
        *,
        status_code: int,
        code: str,
        field_errors: Sequence[FieldError] = (),
        retryable: bool = False,
        operation_id: UUID | None = None,
        recovery_actions: Sequence[str] = (),
    ) -> None:
        self.status_code = status_code
        self.code = code if re.fullmatch(r"[A-Z][A-Z0-9_]{0,63}", code) else "INTERNAL_ERROR"
        self.message = error_message(code)
        self.field_errors = [err.to_localized() for err in field_errors]
        self.retryable = retryable
        self.operation_id = operation_id
        self.recovery_actions = list(recovery_actions)
        super().__init__(self.message)


def build_error_envelope(
    *,
    code: str,
    field_errors: Sequence[FieldError] = (),
    retryable: bool = False,
    operation_id: UUID | None = None,
    recovery_actions: Sequence[str] = (),
) -> ErrorEnvelope:
    return ErrorEnvelope(
        code=code,
        message=error_message(code),
        field_errors=[err.to_localized() for err in field_errors],
        retryable=retryable,
        operation_id=operation_id,
        recovery_actions=list(recovery_actions),
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Attach safe pt-BR ErrorEnvelope handlers with zero raw exception leakage."""

    @app.exception_handler(MixiAPIError)
    async def handle_mixi_error(_request: Request, exc: MixiAPIError) -> JSONResponse:
        envelope = ErrorEnvelope(
            code=exc.code,
            message=exc.message,
            field_errors=exc.field_errors,
            retryable=exc.retryable,
            operation_id=exc.operation_id,
            recovery_actions=exc.recovery_actions,
        )
        return JSONResponse(status_code=exc.status_code, content=envelope.model_dump(mode="json"))

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
        field_errors: list[FieldError] = []
        # Only echo names declared by the route. Mapping keys and extra
        # properties in Pydantic error locations can contain user content.
        dependant = getattr(_request.scope.get("route"), "dependant", None)
        declared = set()
        for group in ("query_params", "path_params", "header_params", "body_params"):
            for param in getattr(dependant, group, ()):
                declared.add(param.alias)
                declared.update(getattr(param.field_info.annotation, "model_fields", {}))
        for item in exc.errors():
            loc = item.get("loc", ())
            field_name = loc[1] if len(loc) > 1 and loc[1] in declared else "request"
            field_errors.append(
                FieldError(
                    field=field_name,
                    code="VALIDATION_ERROR",
                    message=error_message("VALIDATION_ERROR"),
                )
            )
        envelope = build_error_envelope(code="VALIDATION_ERROR", field_errors=field_errors)
        return JSONResponse(status_code=422, content=envelope.model_dump(mode="json"))

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = _HTTP_STATUS_CODES.get(exc.status_code, "INTERNAL_ERROR")
        envelope = build_error_envelope(code=code, retryable=exc.status_code in {502, 503, 504})
        return JSONResponse(status_code=exc.status_code, content=envelope.model_dump(mode="json"))

    @app.exception_handler(Exception)
    async def handle_unexpected_error(_request: Request, _exc: Exception) -> JSONResponse:
        envelope = build_error_envelope(code="INTERNAL_ERROR", retryable=False)
        return JSONResponse(status_code=500, content=envelope.model_dump(mode="json"))
