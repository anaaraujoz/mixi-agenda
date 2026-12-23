"""Schema-hidden internal maintenance route for Neon scheduled trigger deliveries."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from fastapi import APIRouter, FastAPI, Request, Response
from neon_functions import (
    ScheduleTriggerInvocation,
    TriggerDeliveryError,
    parse_trigger_delivery,
)

from mixi.shared.config import Settings

logger = logging.getLogger("mixi.maintenance")

MaintenancePass = Callable[[], Awaitable[int]]


@dataclass(frozen=True)
class MaintenanceResult:
    """Aggregate result of a bounded maintenance sweep (no sensitive details)."""

    succeeded: int
    failed: int
    skipped: int


async def _run_bounded_pass(
    name: str,
    fn: MaintenancePass | None,
    timeout_sec: float,
) -> str:
    if fn is None:
        return "skipped"
    try:
        await asyncio.wait_for(fn(), timeout=timeout_sec)
        return "succeeded"
    except TimeoutError:
        logger.warning("maintenance_pass_timeout pass=%s", name)
        return "failed"
    except Exception:
        logger.error("maintenance_pass_failed pass=%s", name)
        return "failed"


def create_maintenance_router(
    *,
    settings: Settings,
    sync_recovery: MaintenancePass | None = None,
    outbox_relay: MaintenancePass | None = None,
    draft_cleanup: MaintenancePass | None = None,
) -> APIRouter:
    """Build the internal maintenance router (mounted outside compose_app and OpenAPI)."""
    router = APIRouter(include_in_schema=False)

    @router.post("/_internal/maintenance", include_in_schema=False)
    async def handle_maintenance(request: Request) -> Response:
        if not settings.maintenance_enabled:
            return Response(status_code=404)
        if not settings.maintenance_trusted_ingress:
            return Response(status_code=403)
        if (
            not settings.maintenance_target_host
            or request.url.hostname != settings.maintenance_target_host
            or not settings.expected_neon_branch_id
            or not settings.neon_branch_id
            or settings.neon_branch_id != settings.expected_neon_branch_id
        ):
            return Response(status_code=403)

        raw_body = await request.body()
        try:
            delivery = parse_trigger_delivery(request.headers, raw_body)
        except TriggerDeliveryError as exc:
            return Response(status_code=exc.status_code)

        if not isinstance(delivery, ScheduleTriggerInvocation):
            return Response(status_code=403)
        if (
            not settings.maintenance_trigger_id
            or delivery.trigger.id != settings.maintenance_trigger_id
            or delivery.trigger.name != settings.maintenance_trigger_name
        ):
            return Response(status_code=403)

        passes: tuple[tuple[str, MaintenancePass | None], ...] = (
            ("sync_recovery", sync_recovery),
            ("outbox_relay", outbox_relay),
            ("draft_cleanup", draft_cleanup),
        )
        succeeded = 0
        failed = 0
        skipped = 0
        for pass_name, fn in passes:
            outcome = await _run_bounded_pass(pass_name, fn, settings.maintenance_pass_timeout_sec)
            if outcome == "succeeded":
                succeeded += 1
            elif outcome == "failed":
                failed += 1
            else:
                skipped += 1

        result = MaintenanceResult(succeeded=succeeded, failed=failed, skipped=skipped)
        logger.info(
            "maintenance_sweep_complete succeeded=%d failed=%d skipped=%d",
            result.succeeded,
            result.failed,
            result.skipped,
        )
        if result.succeeded == 0:
            return Response(status_code=503)
        return Response(status_code=204)

    return router


def mount_maintenance_route(
    app: FastAPI,
    *,
    settings: Settings,
    sync_recovery: MaintenancePass | None = None,
    outbox_relay: MaintenancePass | None = None,
    draft_cleanup: MaintenancePass | None = None,
) -> None:
    """Mount the schema-hidden maintenance handler on the deployment wrapper app."""
    app.include_router(
        create_maintenance_router(
            settings=settings,
            sync_recovery=sync_recovery,
            outbox_relay=outbox_relay,
            draft_cleanup=draft_cleanup,
        ),
        include_in_schema=False,
    )
