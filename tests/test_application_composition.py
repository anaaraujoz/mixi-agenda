"""TDD tests for declarative 13-router FastAPI composition root."""

from __future__ import annotations

import types

import pytest
from fastapi import APIRouter
from httpx import ASGITransport, AsyncClient

EXPECTED_ROUTER_MODULES = (
    "mixi.planning_core.settings_router",
    "mixi.google_integration.router",
    "mixi.scan_pipeline.review_router",
    "mixi.planning_core.sync_router",
    "mixi.scan_pipeline.commit_router",
    "mixi.planning_core.capture_router",
    "mixi.planning_core.paper_notes_router",
    "mixi.planning_core.views_router",
    "mixi.mascot_economy.wallet_router",
    "mixi.mascot_economy.ads_router",
    "mixi.mascot_economy.purchases_router",
    "mixi.mascot_economy.accessories_router",
    "mixi.mascot_economy.mascot_router",
)


def test_registry_declares_all_13_feature_router_modules():
    from mixi.shared.app_composition import FEATURE_ROUTER_REGISTRY

    modules = tuple(spec.module_path for spec in FEATURE_ROUTER_REGISTRY)
    assert modules == EXPECTED_ROUTER_MODULES
    assert len(modules) == 13


def test_compose_app_rejects_unknown_router_name():
    from mixi.shared.app_composition import compose_app

    with pytest.raises(ValueError, match="Unknown router"):
        compose_app(enabled_routers=["nonexistent_router"])


def test_compose_app_mounts_allowlisted_routers_and_rejects_duplicates(monkeypatch: pytest.MonkeyPatch):
    from mixi.shared import app_composition

    r1 = APIRouter()
    r1.add_api_route("/api/v1/fake-a", lambda: {"a": 1}, methods=["GET"])
    mod1 = types.SimpleNamespace(router=r1)

    r2 = APIRouter()
    r2.add_api_route("/api/v1/fake-a", lambda: {"a": 2}, methods=["GET"])
    mod2 = types.SimpleNamespace(router=r2)

    registry = (
        app_composition.RouterSpec(name="fake_one", module_path="fake.one", attr="router"),
        app_composition.RouterSpec(name="fake_two", module_path="fake.two", attr="router"),
    )
    monkeypatch.setattr(app_composition, "FEATURE_ROUTER_REGISTRY", registry)
    monkeypatch.setattr(
        app_composition.importlib,
        "import_module",
        lambda path: {"fake.one": mod1, "fake.two": mod2}[path],
    )

    app_single = app_composition.compose_app(enabled_routers=["fake_one"])
    paths = {getattr(r, "path", "") for r in app_single.routes}
    assert "/api/v1/fake-a" in paths
    assert "/_internal/maintenance" not in paths

    with pytest.raises(ValueError, match="Duplicate route"):
        app_composition.compose_app(enabled_routers=["fake_one", "fake_two"])


async def test_main_app_composes_without_duplicates_and_mounts_hidden_maintenance():
    from mixi.main import app

    seen: set[tuple[str, str]] = set()
    for route in app.routes:
        methods = getattr(route, "methods", None) or set()
        path = getattr(route, "path", "")
        for method in methods:
            if method in {"HEAD", "OPTIONS"}:
                continue
            key = (method, path)
            assert key not in seen, f"Duplicate route detected: {key}"
            seen.add(key)

    assert ("POST", "/_internal/maintenance") in seen
    assert "/_internal/maintenance" not in app.openapi().get("paths", {})

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post("/_internal/maintenance")
        assert resp.status_code in (403, 404)
