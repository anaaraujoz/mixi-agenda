"""Declarative allowlisted FastAPI composition root for Mixi's 13 feature routers."""

from __future__ import annotations

import importlib
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse
from starlette._utils import get_route_path
from starlette.types import ASGIApp, Receive, Scope, Send

from mixi.shared.config import Settings
from mixi.shared.db import DatabasePools
from mixi.shared.errors import (
    MixiAPIError,
    build_error_envelope,
    register_exception_handlers,
)
from mixi.shared.logging import configure_logging


@dataclass(frozen=True)
class RouterSpec:
    """Allowlisted feature router module specification."""

    name: str
    module_path: str
    attr: str = "router"


FEATURE_ROUTER_REGISTRY: tuple[RouterSpec, ...] = (
    RouterSpec(name="settings_router", module_path="mixi.planning_core.settings_router"),
    RouterSpec(name="google_integration.router", module_path="mixi.google_integration.router"),
    RouterSpec(name="review_router", module_path="mixi.scan_pipeline.review_router"),
    RouterSpec(name="sync_router", module_path="mixi.planning_core.sync_router"),
    RouterSpec(name="commit_router", module_path="mixi.scan_pipeline.commit_router"),
    RouterSpec(name="capture_router", module_path="mixi.planning_core.capture_router"),
    RouterSpec(name="paper_notes_router", module_path="mixi.planning_core.paper_notes_router"),
    RouterSpec(name="views_router", module_path="mixi.planning_core.views_router"),
    RouterSpec(name="wallet_router", module_path="mixi.mascot_economy.wallet_router"),
    RouterSpec(name="ads_router", module_path="mixi.mascot_economy.ads_router"),
    RouterSpec(name="purchases_router", module_path="mixi.mascot_economy.purchases_router"),
    RouterSpec(name="accessories_router", module_path="mixi.mascot_economy.accessories_router"),
    RouterSpec(name="mascot_router", module_path="mixi.mascot_economy.mascot_router"),
)


class PhotoReleaseGate:
    """Run before FastAPI can parse multipart bodies or resolve dependencies."""

    def __init__(self, app: ASGIApp, settings: Settings):
        self.app = app
        self.settings = settings

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] == "http"
            and scope["method"] == "POST"
            and get_route_path(scope).rstrip("/") == "/api/v1/scans/photo"
            and not self.settings.scan_live_enabled
        ):
            error = build_error_envelope(code="UPSTREAM_UNAVAILABLE")
            await JSONResponse(error.model_dump(mode="json"), status_code=502)(scope, receive, send)
            return
        await self.app(scope, receive, send)


def require_live_scan_enabled(request: Request) -> None:
    """Fail closed when live photo processing is disabled, independent of Gateway availability."""
    settings: Settings = request.app.state.settings
    if not settings.scan_live_enabled:
        raise MixiAPIError(status_code=502, code="UPSTREAM_UNAVAILABLE", retryable=False)


def iter_app_route_pairs(app: FastAPI) -> list[tuple[str, str]]:
    """Return all registered (METHOD, path) pairs, unwrapping FastAPI _IncludedRouter nodes."""
    pairs: list[tuple[str, str]] = []
    for route in app.routes:
        if hasattr(route, "effective_route_contexts"):
            for ctx in route.effective_route_contexts():
                path = getattr(ctx, "path", "")
                for method in getattr(ctx, "methods", None) or set():
                    if method not in {"HEAD", "OPTIONS"}:
                        pairs.append((method, path))
        else:
            path = getattr(route, "path", "")
            for method in getattr(route, "methods", None) or set():
                if method not in {"HEAD", "OPTIONS"}:
                    pairs.append((method, path))
    return pairs


def _assert_no_duplicate_routes(app: FastAPI) -> None:
    seen: set[tuple[str, str]] = set()
    for key in iter_app_route_pairs(app):
        if key in seen:
            raise ValueError(f"Duplicate route detected: {key[0]} {key[1]}")
        seen.add(key)


def compose_app(
    settings: Settings | None = None,
    enabled_routers: Sequence[str] | None = None,
) -> FastAPI:
    """Compose the public Mixi FastAPI app without operational maintenance routes."""
    resolved_settings = settings or Settings()
    configure_logging()
    pools = DatabasePools(resolved_settings)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        try:
            yield
        finally:
            await pools.dispose()

    app = FastAPI(title="Mixi API", version="0.1.0", lifespan=lifespan)
    app.add_middleware(PhotoReleaseGate, settings=resolved_settings)
    app.state.settings = resolved_settings
    app.state.pools = pools
    register_exception_handlers(app)

    registry_by_name = {spec.name: spec for spec in FEATURE_ROUTER_REGISTRY}
    if enabled_routers is None:
        selected_specs = FEATURE_ROUTER_REGISTRY
        allow_missing = True
    else:
        unknown = [name for name in enabled_routers if name not in registry_by_name]
        if unknown:
            raise ValueError(f"Unknown router(s): {', '.join(unknown)}")
        selected_specs = tuple(registry_by_name[name] for name in enabled_routers)
        allow_missing = False

    for spec in selected_specs:
        try:
            module = importlib.import_module(spec.module_path)
        except ModuleNotFoundError as exc:
            if allow_missing and exc.name == spec.module_path:
                continue
            raise
        router = getattr(module, spec.attr)
        if not isinstance(router, APIRouter):
            raise TypeError(f"{spec.module_path}.{spec.attr} must be a FastAPI APIRouter")
        app.include_router(router)

    _assert_no_duplicate_routes(app)
    return app
