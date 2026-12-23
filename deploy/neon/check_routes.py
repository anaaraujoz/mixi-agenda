"""Fail promotion if the public API or its authentication boundary is incomplete."""

from pathlib import Path

from fastapi import FastAPI

from mixi.shared.app_composition import FEATURE_ROUTER_REGISTRY, compose_app
from mixi.shared.auth import get_current_principal, is_webhook_path

EXPECTED = set(Path(__file__).with_name("public-routes.txt").read_text().splitlines())


def has_principal(dependant):
    return dependant.call is get_current_principal or any(
        has_principal(child) for child in dependant.dependencies
    )


def check_routes(app: FastAPI, *, complete: bool) -> None:
    seen = set()
    for router in app.routes:
        contexts = getattr(router, "effective_route_contexts", None)
        for route in contexts() if contexts else [router]:
            if route.path in {"/openapi.json", "/docs", "/docs/oauth2-redirect", "/redoc"}:
                continue
            for method in route.methods or ():
                if method in {"HEAD", "OPTIONS"}:
                    continue
                key = f"{method} {route.path}"
                if key in seen or key not in EXPECTED:
                    raise ValueError(f"Unexpected or duplicate route {key}")
                if has_principal(route.dependant) == is_webhook_path(route.path):
                    raise ValueError(f"Unexpected JWT policy for {key}")
                seen.add(key)
    if complete and (len(FEATURE_ROUTER_REGISTRY) != 13 or len(EXPECTED) != 47 or seen != EXPECTED):
        raise ValueError(f"Incomplete route inventory. Missing {sorted(EXPECTED - seen)}")


if __name__ == "__main__":
    names = [spec.name for spec in FEATURE_ROUTER_REGISTRY]
    check_routes(compose_app(enabled_routers=names), complete=True)
