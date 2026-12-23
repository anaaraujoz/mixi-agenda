"""Structured log redaction filter protecting tokens, receipts, images, and journal text (§6)."""

from __future__ import annotations

import logging
import re
from typing import Any

REDACTED = "[REDACTED]"

_SENSITIVE_ATTR_NAMES = frozenset(
    {
        "authorization",
        "access_token",
        "refresh_token",
        "oauth_token",
        "oauth_code",
        "code",
        "state",
        "authorization_url",
        "google_client_secret",
        "mixi_google_client_secret",
        "mixi_token_encryption_keys",
        "synctoken",
        "pagetoken",
        "calendar_sync_token",
        "oauth_state",
        "code_verifier",
        "client_secret",
        "encryption_key",
        "token_encryption_keys",
        "encrypted_access_token",
        "encrypted_refresh_token",
        "id_token",
        "jwt",
        "token",
        "secret",
        "password",
        "dsn",
        "database_url",
        "payment_receipt",
        "receipt",
        "receipt_data",
        "purchase_token",
        "image",
        "image_bytes",
        "raw_image",
        "photo_bytes",
        "request_body",
        "response_body",
        "raw_response",
        "provider_payload",
        "provider_response",
        "title",
        "notes",
        "extracted_text",
        "extracted_page_json",
        "journal_text",
        "body",
    }
)

_BEARER_RE = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9\-._~+/]+=*")
_JWT_RE = re.compile(r"\beyJ[A-Za-z0-9\-_]+\.[A-Za-z0-9\-_]+\.[A-Za-z0-9\-_]+\b")
_GOOGLE_TOKEN_RE = re.compile(r"\bya29\.[A-Za-z0-9\-._]+\b")
_GOOGLE_REFRESH_TOKEN_RE = re.compile(r"\b1//[A-Za-z0-9\-._~+/]+\b")
# Match form/query fields and quoted dictionary keys after logging interpolation.
_OAUTH_FIELD_RE = re.compile(
    r"""(?i)\b(?:(?:mixi_)?(?:google_client_secret|token_encryption_keys)|client_secret|"""
    r"""code_verifier|(?:oauth_)?(?:code|state)|(?:refresh_|access_|id_)?token|"""
    r"""syncToken|pageToken|authorization_url)["']?\s*[:=]\s*"""
)
_DSN_PW_RE = re.compile(r"(?i)(postgres(?:ql)?(?:\+[a-z0-9_]+)?://[^:/\s]+:)[^@\s]+(@)")
_DATA_URL_RE = re.compile(r"(?i)data:image/[a-z0-9.+-]+;base64,[A-Za-z0-9+/=]+")
_RECEIPT_RE = re.compile(r"\bMII[A-Za-z0-9+/=_-]{12,}\b")


def redact_text(value: str) -> str:
    """Strip credentials, tokens, image data URLs, receipts, and DSN passwords from text."""
    text = _BEARER_RE.sub(f"Bearer {REDACTED}", value)
    text = _JWT_RE.sub(REDACTED, text)
    text = _GOOGLE_TOKEN_RE.sub(REDACTED, text)
    text = _GOOGLE_REFRESH_TOKEN_RE.sub(REDACTED, text)
    text = _DSN_PW_RE.sub(rf"\1{REDACTED}\2", text)
    text = _DATA_URL_RE.sub(f"data:image/{REDACTED}", text)
    text = _RECEIPT_RE.sub(REDACTED, text)
    # The rest may contain a quoted value, multiple fields or an entire key ring.
    match = _OAUTH_FIELD_RE.search(text)
    return text[:match.end()] + REDACTED if match else text


def redact_value(value: Any) -> Any:
    """Recursively redact sensitive values inside log arguments and extra metadata."""
    if isinstance(value, (bytes, bytearray, memoryview, BaseException)):
        return REDACTED
    if isinstance(value, str):
        return redact_text(value)
    if isinstance(value, dict):
        return {
            k: (REDACTED if str(k).lower() in _SENSITIVE_ATTR_NAMES else redact_value(v))
            for k, v in value.items()
        }
    if isinstance(value, tuple):
        return tuple(redact_value(v) for v in value)
    if isinstance(value, list):
        return [redact_value(v) for v in value]
    return value


class RedactingLogFilter(logging.Filter):
    """Logging filter that strips sensitive payloads before records leave the process."""

    def filter(self, record: logging.LogRecord) -> bool:
        if record.exc_info or record.exc_text:
            record.exc_info = None
            record.exc_text = REDACTED
        record.stack_info = None
        if not isinstance(record.msg, str):
            record.msg = redact_value(record.msg)

        if record.args:
            if isinstance(record.args, dict):
                record.args = {
                    k: (REDACTED if str(k).lower() in _SENSITIVE_ATTR_NAMES else redact_value(v))
                    for k, v in record.args.items()
                }
            elif isinstance(record.args, tuple):
                record.args = tuple(redact_value(arg) for arg in record.args)
            else:
                record.args = redact_value(record.args)

        # Resolve positional placeholders before stripping named credentials. This
        # also covers URL objects passed by httpx instead of plain strings.
        if isinstance(record.msg, str):
            try:
                rendered = record.getMessage()
            except (TypeError, ValueError, KeyError):
                rendered = REDACTED
            sanitized = redact_text(rendered)
            if sanitized != rendered or rendered == REDACTED:
                record.msg, record.args = sanitized, ()

        for key in list(record.__dict__.keys()):
            if key.lower() in _SENSITIVE_ATTR_NAMES:
                record.__dict__[key] = REDACTED
            elif key not in {
                "name",
                "msg",
                "args",
                "levelname",
                "levelno",
                "pathname",
                "filename",
                "module",
                "exc_info",
                "exc_text",
                "stack_info",
                "lineno",
                "funcName",
                "created",
                "msecs",
                "relativeCreated",
                "thread",
                "threadName",
                "processName",
                "process",
                "taskName",
            }:
                record.__dict__[key] = redact_value(record.__dict__[key])
        return True


class _PropagationGuard(logging.Handler):
    """Filter child records before propagation, including to sinks added later."""

    def emit(self, record: logging.LogRecord) -> None:
        pass  # The host owns formatting and output.


def configure_logging(level: int = logging.INFO) -> logging.Logger:
    logger = logging.getLogger("mixi")
    logger.setLevel(level)
    if not logger.hasHandlers():
        logger.addHandler(logging.StreamHandler())
    for name in ("mixi", "sqlalchemy", "uvicorn", "uvicorn.error", "uvicorn.access", "httpx", "httpcore"):
        parent = logging.getLogger(name)
        if not any(isinstance(h, _PropagationGuard) for h in parent.handlers):
            parent.addHandler(_PropagationGuard())
        for handler in parent.handlers:
            if not any(isinstance(f, RedactingLogFilter) for f in handler.filters):
                handler.addFilter(RedactingLogFilter())
    return logger
