"""Canonical idempotency request fingerprinting and status types."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from typing import Any, Literal

from pydantic import BaseModel

IdempotencyStatus = Literal["in_progress", "completed"]


def compute_request_fingerprint(payload: Mapping[str, Any] | BaseModel) -> str:
    """Compute a canonical SHA-256 hex digest for request-hash idempotency binding."""
    data = payload.model_dump(mode="json") if isinstance(payload, BaseModel) else dict(payload)
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
