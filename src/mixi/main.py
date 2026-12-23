"""ASGI deployment wrapper entrypoint for Neon Functions (`mixi.main:app`)."""

from __future__ import annotations

import os

from mixi.maintenance import mount_maintenance_route
from mixi.shared.app_composition import compose_app
from mixi.shared.config import validate_deployment_environment

if "NEON_BRANCH_ID" in os.environ or "NEON_FUNCTION_HOST_SUFFIX" in os.environ:
    validate_deployment_environment(os.environ, runtime=True)

app = compose_app()
# Real worker callables are wired in Task 14; route remains default-disabled and schema-hidden.
mount_maintenance_route(app, settings=app.state.settings)
