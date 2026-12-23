import logging
import subprocess
import uuid
from datetime import UTC, datetime

import psycopg
import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import BaseModel, ConfigDict, ValidationError
from sqlalchemy import text

from mixi.shared.app_composition import compose_app
from mixi.shared.config import DeploymentConfigError, Settings
from mixi.shared.db import DatabasePools, RoleIsolationError
from mixi.shared.reward_events import SanitizedRewardEvent


def test_parse_config():
    with open("neon.ts") as source:
        subprocess.run(["node", "--input-type=module", "--check"], stdin=source, check=True)


def test_log_output(caplog):
    compose_app()
    import io

    target = io.StringIO()
    parent = logging.getLogger("mixi")
    handler = logging.StreamHandler(target)
    parent.addHandler(handler)
    try:
        logging.getLogger("mixi.google").warning("oauth %s", {"refresh_token": "CANARY"})
    finally:
        parent.removeHandler(handler)
    assert "CANARY" not in target.getvalue()
    logging.getLogger("mixi.google").warning("oauth %s", {"refresh_token": "CANARY"})
    logging.getLogger("mixi").warning({"journal_text": "CANARY"})
    try:
        raise RuntimeError("CANARY")
    except RuntimeError:
        logging.getLogger("mixi.scan").exception("scan failed")
    assert "scan failed" in caplog.text
    assert "CANARY" not in caplog.text


async def test_validation_locations():
    class Body(BaseModel):
        model_config = ConfigDict(extra="forbid")
        count: int

    app = compose_app()

    @app.post("/test")
    def endpoint(body: Body):
        return body

    @app.post("/mapping")
    def mapping(body: dict[str, int]):
        return body

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/test", json={"CANARY": 1})
        assert "CANARY" not in response.text
        assert "count" in response.text
        response = await client.post("/mapping", json={"CANARY": "invalid"})
        assert response.status_code == 422 and "CANARY" not in response.text


def test_reward_boundaries():
    event = dict(
        event_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        reward_type="qualifying_scan",
        occurred_at=datetime(2026, 12, 22, 1, tzinfo=UTC),
        eligibility_timezone="America/Sao_Paulo",
        local_calendar_date="2026-12-21",
        source_dedup_key=f"scan:{uuid.uuid4()}:qualifying_scan",
    )
    SanitizedRewardEvent(**event)
    for change in (
        {"source_dedup_key": "scan:private title:qualifying_scan"},
        {"local_calendar_date": "2026-12-22"},
        {"reward_type": "note_written_down"},
    ):
        with pytest.raises(ValidationError):
            SanitizedRewardEvent(**(event | change))


async def test_gate_before_receive():
    app = compose_app(Settings(_env_file=None, scan_live_enabled=False))
    messages = []

    async def receive():
        pytest.fail("read disabled upload")

    async def send(message):
        messages.append(message)

    await app(
        dict(
            type="http",
            method="POST",
            path="/api/v1/scans/photo",
            headers=[],
            query_string=b"",
            scheme="https",
            http_version="1.1",
        ),
        receive,
        send,
    )
    assert messages[0]["status"] == 502


def test_requires_disposable_cluster():
    from conftest import check_test_target

    for dsn in (
        "postgresql://postgres@remote/mixi_test",
        "postgresql://postgres@localhost/live",
        "postgresql://postgres@127.0.0.1/mixi_test?host=remote",
    ):
        with pytest.raises(ValueError):
            check_test_target(dsn)


async def test_real_runtime_boundary(migrated_db):
    def pools(dsn, **kwargs):
        return DatabasePools(Settings(_env_file=None, planning_dsn=dsn, require_tls=False, **kwargs))

    for key in ("admin_dsn", "economy_dsn"):
        with pytest.raises(DeploymentConfigError):
            await anext(pools(migrated_db[key]).get_planning_session())
    with pytest.raises(DeploymentConfigError):
        await anext(
            pools(
                migrated_db["planning_dsn"], neon_branch_id="a", expected_neon_branch_id="b"
            ).get_planning_session()
        )
    db = pools(migrated_db["planning_dsn"])
    with psycopg.connect(migrated_db["admin_dsn"], autocommit=True) as admin:
        try:
            async for s in db.get_planning_session():
                assert not s.in_transaction()
                assert s.bind.sync_engine.hide_parameters
                async with s.begin():
                    assert await s.scalar(text("SELECT current_user")) == "mixi_planning_role"
            admin.execute("GRANT SELECT ON economy.credit_wallets TO mixi_planning_role")
            with pytest.raises(RoleIsolationError):
                async for s in db.get_planning_session():
                    await s.scalar(text("SELECT 1"))
        finally:
            admin.execute("REVOKE SELECT ON economy.credit_wallets FROM mixi_planning_role")
            await db.dispose()


def test_incremental_routes_and_release_gate():
    from fastapi import Depends

    from deploy.neon.check_routes import EXPECTED, check_routes
    from mixi.shared.auth import get_current_principal

    app = compose_app()
    assert len(EXPECTED) == 47
    check_routes(app, complete=False)
    incomplete = compose_app(enabled_routers=[])
    with pytest.raises(ValueError, match="Incomplete"):
        check_routes(incomplete, complete=True)
    incomplete.add_api_route(
        "/api/v1/settings", lambda: {}, methods=["GET"], dependencies=[Depends(get_current_principal)]
    )
    check_routes(incomplete, complete=False)
    incomplete.add_api_route("/api/v1/settings", lambda: {}, methods=["PATCH"])
    with pytest.raises(ValueError, match="JWT policy"):
        check_routes(incomplete, complete=False)


async def test_session_commit_and_rollback(migrated_db):
    import asyncio
    from contextlib import aclosing

    from mixi.shared.db import verify_pool_identity

    for role, key in [("mixi_economy_role", "economy_dsn"), ("mixi_outbox_relay_role", "relay_dsn")]:
        await verify_pool_identity(migrated_db[key], expected_role=role, require_tls=False)
    db = DatabasePools(
        Settings(
            _env_file=None,
            planning_dsn=migrated_db["planning_dsn"],
            require_tls=False,
            db_pool_size=1,
            db_max_overflow=0,
        )
    )
    uid = uuid.uuid4()
    with psycopg.connect(migrated_db["admin_dsn"], autocommit=True) as admin:
        admin.execute(
            """INSERT INTO core.users (id,status,timezone,created_at,updated_at)
                         VALUES (%s,'active','UTC',now(),now())""",
            (uid,),
        )
        try:
            for cancel in (False, True):
                async with aclosing(db.get_planning_session()) as sessions:
                    session = await anext(sessions)
                    try:
                        async with session.begin():
                            await session.execute(
                                text("UPDATE core.users SET timezone=:tz WHERE id=:id"),
                                {"tz": "UTC" if cancel else "America/Manaus", "id": uid},
                            )
                            if cancel:
                                raise asyncio.CancelledError
                    except asyncio.CancelledError:
                        assert cancel
                assert admin.execute("SELECT timezone FROM core.users WHERE id=%s", (uid,)).fetchone() == (
                    "America/Manaus",
                )
        finally:
            await db.dispose()


async def test_indirect_membership_is_rejected(migrated_db):
    db = DatabasePools(Settings(_env_file=None, planning_dsn=migrated_db["planning_dsn"], require_tls=False))
    with psycopg.connect(migrated_db["admin_dsn"], autocommit=True) as admin:
        admin.execute("CREATE ROLE mixi_test_parent NOLOGIN")
        try:
            admin.execute("GRANT pg_read_all_data TO mixi_test_parent")
            admin.execute("GRANT mixi_test_parent TO mixi_planning_role")
            with pytest.raises(RoleIsolationError):
                await anext(db.get_planning_session())
        finally:
            await db.dispose()
            admin.execute("DROP ROLE mixi_test_parent")
