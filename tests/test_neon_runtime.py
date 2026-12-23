"""TDD tests for Neon Ohio deployment safeguards, trigger auth, pooling, and staging."""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import uuid
from pathlib import Path
from typing import Any

import psycopg
import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from conftest import make_jwt, replace_dsn_credentials

REPO_ROOT = Path(__file__).resolve().parent.parent


def _valid_deploy_env() -> dict[str, str]:
    return {
        "NEON_BRANCH_ID": "br-ohio-synth-123",
        "MIXI_EXPECTED_NEON_BRANCH_ID": "br-ohio-synth-123",
        "DATABASE_URL": "postgresql://mixi_planning_role:supersecret_plan@ep-synth-pooler.us-east-2.aws.neon.tech/mixi?sslmode=require",
        "DATABASE_URL_UNPOOLED": "postgresql://mixi_planning_role:supersecret_plan@ep-synth-pooler.us-east-2.aws.neon.tech/mixi?sslmode=require",
        "MIXI_PLANNING_DSN": "postgresql://mixi_planning_role:supersecret_plan@ep-synth-pooler.us-east-2.aws.neon.tech/mixi?sslmode=require",
        "MIXI_ECONOMY_DSN": "postgresql://mixi_economy_role:supersecret_econ@ep-synth-pooler.us-east-2.aws.neon.tech/mixi?sslmode=require",
        "MIXI_RELAY_DSN": "postgresql://mixi_outbox_relay_role:supersecret_relay@ep-synth-pooler.us-east-2.aws.neon.tech/mixi?sslmode=require",
        "MIXI_JWT_SECRET": "synthetic-jwt-secret-value-at-least-32-chars",
    }


def _schedule_payload(
    *,
    invocation_id: str = "inv-001",
    trigger_id: str = "trg-maint-001",
    trigger_name: str = "mixi-maintenance",
    trigger_type: str = "schedule",
    scheduled_at: str = "2026-12-22T21:00:00Z",
) -> dict[str, Any]:
    if trigger_type == "schedule":
        data: dict[str, Any] = {"scheduled_at": scheduled_at}
    else:
        data = {"bucket_name": "synthetic", "object_key": "obj.bin"}
    return {
        "version": 1,
        "invocation_id": invocation_id,
        "trigger": {
            "type": trigger_type,
            "id": trigger_id,
            "name": trigger_name,
        },
        "data": data,
    }


def test_validate_deployment_environment_accepts_restricted_branch_matched_dsns():
    from mixi.shared.config import validate_deployment_environment

    env = _valid_deploy_env()
    validate_deployment_environment(env, require_tls=True, require_pooled=True)


def test_validate_deployment_environment_rejects_wrong_branch():
    from mixi.shared.config import DeploymentConfigError, validate_deployment_environment

    env = _valid_deploy_env()
    env["NEON_BRANCH_ID"] = "br-wrong-999"
    with pytest.raises(DeploymentConfigError, match="branch"):
        validate_deployment_environment(env, require_tls=True, require_pooled=True)


@pytest.mark.parametrize(
    ("var_name", "bad_dsn"),
    [
        ("DATABASE_URL", "postgresql://neondb_owner:ownerpw123@ep-synth-pooler.us-east-2.aws.neon.tech/mixi?sslmode=require"),
        ("DATABASE_URL_UNPOOLED", "postgresql://neondb_owner:ownerpw123@ep-synth.us-east-2.aws.neon.tech/mixi?sslmode=require"),
        ("MIXI_PLANNING_DSN", "postgresql://neondb_owner:ownerpw123@ep-synth-pooler.us-east-2.aws.neon.tech/mixi?sslmode=require"),
        ("MIXI_PLANNING_DSN", "postgresql://postgres:pgpw123@ep-synth-pooler.us-east-2.aws.neon.tech/mixi?sslmode=require"),
        ("MIXI_PLANNING_DSN", "postgresql://mixi_migration_role:migpw123@ep-synth-pooler.us-east-2.aws.neon.tech/mixi?sslmode=require"),
        ("MIXI_ECONOMY_DSN", "postgresql://mixi_planning_role:planpw123@ep-synth-pooler.us-east-2.aws.neon.tech/mixi?sslmode=require"),
        ("MIXI_RELAY_DSN", "postgresql://mixi_migration_role:migpw123@ep-synth.us-east-2.aws.neon.tech/mixi?sslmode=require"),
        ("MIXI_PLANNING_DSN", "postgresql://mixi_planning_role:nopoolpw123@ep-synth.us-east-2.aws.neon.tech/mixi?sslmode=require"),
        ("MIXI_PLANNING_DSN", "postgresql://mixi_planning_role:notlspw123@ep-synth-pooler.us-east-2.aws.neon.tech/mixi"),
    ],
)
def test_validate_deployment_environment_rejects_elevated_wrong_role_non_pooled_or_non_tls_without_leaking_dsn(
    var_name: str, bad_dsn: str
):
    from mixi.shared.config import DeploymentConfigError, validate_deployment_environment

    env = _valid_deploy_env()
    env[var_name] = bad_dsn
    with pytest.raises(DeploymentConfigError) as exc_info:
        validate_deployment_environment(env, require_tls=True, require_pooled=True)
    message = str(exc_info.value)
    assert "ownerpw123" not in message
    assert "pgpw123" not in message
    assert "migpw123" not in message
    assert "planpw123" not in message
    assert "nopoolpw123" not in message
    assert "notlspw123" not in message
    assert bad_dsn not in message


def test_sql_parameter_logging_cannot_be_enabled():
    from pydantic import ValidationError

    from mixi.shared.config import Settings

    s = Settings(_env_file=None)
    assert s.sql_echo is False
    assert s.scan_live_enabled is False
    assert s.maintenance_enabled is False
    assert s.maintenance_trusted_ingress is False

    with pytest.raises(ValidationError):
        Settings(_env_file=None, sql_echo=True)


async def test_verify_pool_identity_rejects_admin_and_membership_roles(migrated_db: dict[str, str]):
    from mixi.shared.db import RoleIsolationError, verify_pool_identity

    admin_dsn = migrated_db["admin_dsn"]
    bad_role = f"mixi_bad_{uuid.uuid4().hex[:8]}"
    member_role = f"mixi_mem_{uuid.uuid4().hex[:8]}"
    with psycopg.connect(admin_dsn, autocommit=True) as conn:
        conn.execute(f"CREATE ROLE {bad_role} LOGIN PASSWORD 'badpw' CREATEDB NOSUPERUSER")
        conn.execute(f"CREATE ROLE {member_role} LOGIN PASSWORD 'mempw' NOSUPERUSER")
        conn.execute(f"GRANT mixi_migration_role TO {member_role}")

    try:
        bad_dsn = replace_dsn_credentials(admin_dsn, user=bad_role, password="badpw")
        with pytest.raises(RoleIsolationError):
            await verify_pool_identity(bad_dsn, expected_role=bad_role, require_tls=False)

        mem_dsn = replace_dsn_credentials(admin_dsn, user=member_role, password="mempw")
        with pytest.raises(RoleIsolationError):
            await verify_pool_identity(mem_dsn, expected_role=member_role, require_tls=False)

        await verify_pool_identity(
            migrated_db["planning_dsn"], expected_role="mixi_planning_role", require_tls=False
        )
        await verify_pool_identity(
            migrated_db["economy_dsn"], expected_role="mixi_economy_role", require_tls=False
        )
        await verify_pool_identity(
            migrated_db["relay_dsn"], expected_role="mixi_outbox_relay_role", require_tls=False
        )
    finally:
        with psycopg.connect(admin_dsn, autocommit=True) as conn:
            conn.execute(f"DROP ROLE IF EXISTS {member_role}")
            conn.execute(f"DROP ROLE IF EXISTS {bad_role}")


async def test_maintenance_route_hidden_from_compose_app_and_openapi():
    from mixi.main import app as main_app
    from mixi.shared.app_composition import compose_app

    composed = compose_app()
    composed_paths = {getattr(r, "path", "") for r in composed.routes}
    assert "/_internal/maintenance" not in composed_paths
    assert "/_internal/maintenance" not in main_app.openapi().get("paths", {})


async def test_maintenance_route_rejects_disabled_untrusted_forged_and_jwt_requests():
    from mixi.maintenance import mount_maintenance_route
    from mixi.shared.config import Settings

    calls: list[str] = []

    async def fake_pass(name: str) -> int:
        calls.append(name)
        return 1

    # Disabled by default.
    disabled_app = FastAPI()
    mount_maintenance_route(
        disabled_app,
        settings=Settings(_env_file=None),
        sync_recovery=lambda: fake_pass("sync"),
        outbox_relay=lambda: fake_pass("relay"),
        draft_cleanup=lambda: fake_pass("cleanup"),
    )
    async with AsyncClient(transport=ASGITransport(app=disabled_app), base_url="http://test") as client:
        resp = await client.post(
            "/_internal/maintenance",
            headers={"x-neon-trigger-invocation-id": "inv-001"},
            json=_schedule_payload(),
        )
        assert resp.status_code in (403, 404)
        assert resp.text == ""
        assert calls == []

    # Enabled + trusted ingress checks.
    settings = Settings(
        _env_file=None,
        maintenance_enabled=True,
        maintenance_trusted_ingress=True,
        maintenance_trigger_id="trg-maint-001",
        maintenance_target_host="test",
        neon_branch_id="br-ohio-synth-123",
        expected_neon_branch_id="br-ohio-synth-123",
    )
    enabled_app = FastAPI()
    mount_maintenance_route(
        enabled_app,
        settings=settings,
        sync_recovery=lambda: fake_pass("sync"),
        outbox_relay=lambda: fake_pass("relay"),
        draft_cleanup=lambda: fake_pass("cleanup"),
    )
    async with AsyncClient(transport=ASGITransport(app=enabled_app), base_url="http://test") as client:
        wrong_target = await client.post(
            "/_internal/maintenance",
            headers={"host": "other.invalid", "x-neon-trigger-invocation-id": "inv-001"},
            json=_schedule_payload(),
        )
        assert wrong_target.status_code == 403
        # Missing trigger header.
        r1 = await client.post("/_internal/maintenance", json=_schedule_payload())
        assert r1.status_code == 401 and r1.text == ""

        # User JWT alone never authorizes maintenance.
        r_jwt = await client.post(
            "/_internal/maintenance",
            headers={"Authorization": f"Bearer {make_jwt(uuid.uuid4())}"},
            json=_schedule_payload(),
        )
        assert r_jwt.status_code == 401 and r_jwt.text == ""

        # Invalid body.
        r_bad = await client.post(
            "/_internal/maintenance",
            headers={"x-neon-trigger-invocation-id": "inv-001"},
            content=b"{not-json",
        )
        assert r_bad.status_code == 400 and r_bad.text == ""

        # Mismatched invocation ID.
        r_mis = await client.post(
            "/_internal/maintenance",
            headers={"x-neon-trigger-invocation-id": "inv-other"},
            json=_schedule_payload(invocation_id="inv-001"),
        )
        assert r_mis.status_code == 401 and r_mis.text == ""

        # Wrong trigger type (storage_object_created).
        r_type = await client.post(
            "/_internal/maintenance",
            headers={"x-neon-trigger-invocation-id": "inv-002"},
            json=_schedule_payload(invocation_id="inv-002", trigger_type="storage_object_created"),
        )
        assert r_type.status_code == 403 and r_type.text == ""

        # Wrong trigger ID.
        r_id = await client.post(
            "/_internal/maintenance",
            headers={"x-neon-trigger-invocation-id": "inv-003"},
            json=_schedule_payload(invocation_id="inv-003", trigger_id="trg-other"),
        )
        assert r_id.status_code == 403 and r_id.text == ""

        assert calls == []

    # Untrusted ingress flag blocks even with valid headers.
    untrusted_app = FastAPI()
    mount_maintenance_route(
        untrusted_app,
        settings=settings.model_copy(update={"maintenance_trusted_ingress": False}),
        sync_recovery=lambda: fake_pass("sync"),
        outbox_relay=lambda: fake_pass("relay"),
        draft_cleanup=lambda: fake_pass("cleanup"),
    )
    async with AsyncClient(transport=ASGITransport(app=untrusted_app), base_url="http://test") as client:
        r_untrusted = await client.post(
            "/_internal/maintenance",
            headers={"x-neon-trigger-invocation-id": "inv-004"},
            json=_schedule_payload(invocation_id="inv-004"),
        )
        assert r_untrusted.status_code == 403 and r_untrusted.text == ""
        assert calls == []

    # Wrong branch blocks before callable execution.
    wrong_branch_app = FastAPI()
    mount_maintenance_route(
        wrong_branch_app,
        settings=settings.model_copy(update={"neon_branch_id": "br-other"}),
        sync_recovery=lambda: fake_pass("sync"),
        outbox_relay=lambda: fake_pass("relay"),
        draft_cleanup=lambda: fake_pass("cleanup"),
    )
    async with AsyncClient(transport=ASGITransport(app=wrong_branch_app), base_url="http://test") as client:
        r_branch = await client.post(
            "/_internal/maintenance",
            headers={"x-neon-trigger-invocation-id": "inv-005"},
            json=_schedule_payload(invocation_id="inv-005"),
        )
        assert r_branch.status_code == 403 and r_branch.text == ""
        assert calls == []


async def test_maintenance_route_isolates_pass_failure_and_handles_sweep_failure():
    from mixi.maintenance import mount_maintenance_route
    from mixi.shared.config import Settings

    settings = Settings(
        _env_file=None,
        maintenance_enabled=True,
        maintenance_trusted_ingress=True,
        maintenance_trigger_id="trg-maint-001",
        maintenance_target_host="test",
        neon_branch_id="br-ohio-synth-123",
        expected_neon_branch_id="br-ohio-synth-123",
        maintenance_pass_timeout_sec=0.2,
    )
    executed: list[str] = []

    async def ok_sync() -> int:
        executed.append("sync")
        return 2

    async def failing_relay() -> int:
        executed.append("relay")
        raise RuntimeError("economy pool offline sentinel-secret")

    async def ok_cleanup() -> int:
        executed.append("cleanup")
        return 1

    app = FastAPI()
    mount_maintenance_route(
        app,
        settings=settings,
        sync_recovery=ok_sync,
        outbox_relay=failing_relay,
        draft_cleanup=ok_cleanup,
    )
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(
            "/_internal/maintenance",
            headers={"x-neon-trigger-invocation-id": "inv-ok"},
            json=_schedule_payload(invocation_id="inv-ok"),
        )
        assert resp.status_code == 204
        assert resp.text == ""
        assert executed == ["sync", "relay", "cleanup"]

    # Timeout on one pass still lets the remaining pass run.
    timed_executed: list[str] = []

    async def slow_sync() -> int:
        timed_executed.append("slow_sync")
        await asyncio.sleep(5)
        return 0

    async def fast_cleanup() -> int:
        timed_executed.append("cleanup")
        return 1

    timeout_app = FastAPI()
    mount_maintenance_route(
        timeout_app,
        settings=settings.model_copy(update={"maintenance_pass_timeout_sec": 0.05}),
        sync_recovery=slow_sync,
        outbox_relay=lambda: asyncio.sleep(0, result=0),
        draft_cleanup=fast_cleanup,
    )
    async with AsyncClient(transport=ASGITransport(app=timeout_app), base_url="http://test") as client:
        r_to = await client.post(
            "/_internal/maintenance",
            headers={"x-neon-trigger-invocation-id": "inv-to"},
            json=_schedule_payload(invocation_id="inv-to"),
        )
        assert r_to.status_code == 204
        assert "cleanup" in timed_executed

    # Sweep-level failure (no passes configured or all failed) returns empty 503.
    all_fail_app = FastAPI()

    async def boom() -> int:
        raise RuntimeError("sensitive internal detail")

    mount_maintenance_route(
        all_fail_app,
        settings=settings,
        sync_recovery=boom,
        outbox_relay=boom,
        draft_cleanup=boom,
    )
    async with AsyncClient(transport=ASGITransport(app=all_fail_app), base_url="http://test") as client:
        r_fail = await client.post(
            "/_internal/maintenance",
            headers={"x-neon-trigger-invocation-id": "inv-fail"},
            json=_schedule_payload(invocation_id="inv-fail"),
        )
        assert r_fail.status_code == 503
        assert r_fail.text == ""


async def test_live_scan_switch_defaults_off_without_blocking_non_scan_routes():
    from fastapi import Depends

    from mixi.shared.app_composition import compose_app, require_live_scan_enabled
    from mixi.shared.config import Settings

    settings = Settings(
        _env_file=None,
        scan_live_enabled=False,
        neon_ai_gateway_base_url="https://gateway.example.invalid",
        neon_ai_gateway_token="synthetic-token",
    )
    app = compose_app(settings=settings)

    @app.post("/test-scan-gate", dependencies=[Depends(require_live_scan_enabled)])
    async def scan_gate() -> dict[str, bool]:
        return {"ok": True}

    @app.get("/test-non-scan")
    async def non_scan() -> dict[str, bool]:
        return {"ok": True}

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        r_scan = await client.post("/test-scan-gate")
        assert r_scan.status_code == 502
        body = r_scan.json()
        assert body["code"] == "UPSTREAM_UNAVAILABLE"
        assert "synthetic-token" not in r_scan.text

        r_ok = await client.get("/test-non-scan")
        assert r_ok.status_code == 200
        assert r_ok.json() == {"ok": True}


async def test_database_pools_reconnect_cancellation_and_optional_pool_isolation(migrated_db: dict[str, str]):
    from mixi.shared.config import Settings
    from mixi.shared.db import DatabasePools, PoolUnavailableError

    settings = Settings(
        _env_file=None,
        planning_dsn=migrated_db["planning_dsn"],
        economy_dsn="postgresql://mixi_economy_role:bad@127.0.0.1:1/mixi",
        relay_dsn=None,
        require_tls=False,
    )
    pools = DatabasePools(settings)
    assert pools.echo is False

    # Planning pool connects and reconnects after disposal (simulating suspend/resume).
    async for session in pools.get_planning_session():
        val = await session.scalar(text("SELECT current_user"))
        assert val == "mixi_planning_role"
    await pools.dispose()

    async for session in pools.get_planning_session():
        val = await session.scalar(text("SELECT current_user"))
        assert val == "mixi_planning_role"

    # Unavailable optional economy/relay pools fail only themselves.
    with pytest.raises(PoolUnavailableError):
        async for _ in pools.get_economy_session():
            pass
    with pytest.raises(PoolUnavailableError):
        async for _ in pools.get_outbox_relay_session():
            pass

    # Cancellation during cleanup still disposes cleanly.
    async def cancelled_consumer() -> None:
        async for _ in pools.get_planning_session():
            await asyncio.sleep(10)

    task = asyncio.create_task(cancelled_consumer())
    await asyncio.sleep(0.05)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    await pools.dispose()


def test_stage_script_produces_clean_bundle_and_isolated_smoke_import(tmp_path: Path):
    stage_script = REPO_ROOT / "deploy" / "neon" / "stage.py"
    assert stage_script.exists(), f"Missing {stage_script}"

    out_dir = tmp_path / "staged" / "mixi"
    result = subprocess.run(
        [sys.executable, str(stage_script), "--output", str(out_dir), "--smoke-import"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, f"stage.py failed: {result.stderr}\n{result.stdout}"

    assert (out_dir / "mixi" / "main.py").is_file()
    assert (out_dir / "pyproject.toml").is_file()
    assert (out_dir / "uv.lock").is_file()
    subprocess.run(["uv", "lock", "--check", "--offline"], cwd=out_dir, check=True)

    # Forbidden files/directories must never leak into the bundle.
    all_rel_paths = [str(p.relative_to(out_dir)) for p in out_dir.rglob("*")]
    forbidden_fragments = (
        "tests",
        "fixtures",
        "mobile",
        ".sddw",
        ".agents",
        "alembic",
        ".env",
        "credentials",
        "Mixi-hosting.xlsx",
        "Mixi-Neon-Ohio.xlsx",
        "functional-requirements.md",
        "hosting-financials.md",
    )
    for rel in all_rel_paths:
        for frag in forbidden_fragments:
            assert frag not in rel, f"Forbidden path leaked into bundle: {rel}"

    # Verify isolated import with empty environment and zero gateway/DB credentials.
    smoke = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "import socket, sys; "
                "orig = socket.socket.connect; "
                "socket.socket.connect = lambda *a, **k: (_ for _ in ()).throw(AssertionError('network call on import')); "
                f"sys.path.insert(0, {str(out_dir)!r}); "
                "import mixi.main as m; "
                "assert m.app is not None; "
                "print('SMOKE_OK')"
            ),
        ],
        env={"PATH": os.environ.get("PATH", ""), "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert smoke.returncode == 0, f"Isolated smoke import failed: {smoke.stderr}\n{smoke.stdout}"
    assert "SMOKE_OK" in smoke.stdout


def test_neon_ts_configures_python314_mixi_entrypoint_without_secrets():
    neon_ts = REPO_ROOT / "neon.ts"
    assert neon_ts.exists(), f"Missing {neon_ts}"
    text_content = neon_ts.read_text(encoding="utf-8")
    assert "mixi" in text_content
    assert "./build/neon/mixi" in text_content
    assert "python314" in text_content
    assert "mixi.main:app" in text_content
    assert "postgresql://" not in text_content
    assert "neondb_owner" not in text_content
    assert "BEGIN PRIVATE KEY" not in text_content


async def test_synthetic_release_verification():
    import json
    from unittest.mock import AsyncMock
    import httpx
    from deploy.neon.verify import verify

    env = _valid_deploy_env()
    env.update(MIXI_NEON_PROJECT_ID="synthetic", NEON_API_KEY="marker", GITHUB_SHA="commit",
               MIXI_NEON_ENDPOINT_HOST="ep-synth-pooler.us-east-2.aws.neon.tech",
               MIXI_SYNTHETIC_ORIGINS="https://synthetic.invalid")
    evidence = dict(commit="commit", project="synthetic", function="mixi",
                    branch=env["NEON_BRANCH_ID"], origins=[env["MIXI_SYNTHETIC_ORIGINS"]],
                    synthetic_only=True, restricted_runtime=True, streaming=True, no_disk=True,
                    no_payload_capture=True, trigger_headers_stripped=True, schedule_disabled=True,
                    retention_reviewed=True)
    env["MIXI_HOSTED_EVIDENCE"] = json.dumps(evidence)
    endpoint = dict(id="ep-synth", branch_id=env["NEON_BRANCH_ID"], project_id="synthetic",
                    region_id="aws-us-east-2", host="ep-synth.us-east-2.aws.neon.tech")

    def handler(request):
        if request.url.host == "console.neon.tech":
            assert request.url.path == "/api/v2/projects/synthetic/endpoints/ep-synth"
            return httpx.Response(200, json={"endpoint": endpoint})
        assert "authorization" not in request.headers
        if request.url.path == "/api/v1/scans/photo":
            return httpx.Response(502, json={"code": "UPSTREAM_UNAVAILABLE"})
        assert request.url.path == "/_internal/maintenance"
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        check = AsyncMock()
        await verify(env, client, check)
        assert check.await_count == 5
        with pytest.raises(ValueError):
            await verify(env | {"GITHUB_SHA": "different"}, client, check)
        endpoint["branch_id"] = "other"
        with pytest.raises(ValueError):
            await verify(env, client, check)


def test_runtime_checks_injected_credentials_independently_of_optional_pools():
    from mixi.shared.config import DeploymentConfigError, validate_deployment_environment

    env = _valid_deploy_env()
    env["MIXI_NEON_ENDPOINT_HOST"] = "ep-synth-pooler.us-east-2.aws.neon.tech"
    del env["MIXI_ECONOMY_DSN"]
    validate_deployment_environment(env, runtime=True)
    for change in ({"DATABASE_URL": env["DATABASE_URL"].replace("mixi_planning_role", "owner")},
                   {"MIXI_NEON_ENDPOINT_HOST": "other"},
                   {"MIXI_MIGRATION_DSN": "invalid"},
                   {"MIXI_PLANNING_DSN": env["MIXI_PLANNING_DSN"] + "&host=other"}):
        with pytest.raises(DeploymentConfigError):
            validate_deployment_environment(env | change, runtime=True)
