"""ASGI deployment wrapper entrypoint for Neon Functions (`mixi.main:app`)."""

from __future__ import annotations

from mixi.maintenance import mount_maintenance_route
from mixi.shared.app_composition import compose_app

app = compose_app()
# Real worker callables are wired in Task 14; route remains default-disabled and schema-hidden.
mount_maintenance_route(app, settings=app.state.settings)
