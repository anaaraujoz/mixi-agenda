"""Shared pytest fixtures for Mixi Task 1 foundation and PostgreSQL tests."""

from __future__ import annotations

import os
import secrets
import subprocess
import time
import re
import uuid
from unittest.mock import patch
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlparse, urlunparse

import jwt
import psycopg
import pytest
from alembic import command
from alembic.config import Config
from psycopg import sql as psql

REPO_ROOT = Path(__file__).resolve().parent.parent
ROLES_SQL_PATH = REPO_ROOT / "deploy" / "neon" / "roles.sql"
ALEMBIC_INI_PATH = REPO_ROOT / "alembic.ini"

TEST_JWT_SECRET = "mixi-synthetic-test-jwt-secret-key-at-least-32-bytes"

ROLE_PASSWORDS = {
    "mixi_migration_role": secrets.token_hex(24),
    "mixi_planning_role": secrets.token_hex(24),
    "mixi_economy_role": secrets.token_hex(24),
    "mixi_outbox_relay_role": secrets.token_hex(24),
}


def replace_dsn_credentials(base_dsn: str, *, database: str | None = None, user: str | None = None, password: str | None = None) -> str:
    parsed = urlparse(base_dsn)
    netloc_user = quote(user, safe="") if user is not None else (parsed.username or "")
    netloc_pass = quote(password, safe="") if password is not None else (parsed.password or "")
    host = parsed.hostname or "127.0.0.1"
    port = f":{parsed.port}" if parsed.port else ""
    auth = f"{netloc_user}:{netloc_pass}@" if netloc_pass else f"{netloc_user}@"
    path = f"/{database}" if database is not None else parsed.path
    return urlunparse((parsed.scheme, f"{auth}{host}{port}", path, parsed.params, parsed.query, parsed.fragment))


def render_roles_sql(raw_sql: str, *, database: str, passwords: dict[str, str]) -> str:
    """Substitute psql variable syntax (:\"var\" / :'var') for programmatic execution."""
    replacements = {
        "db_name": database,
        "migration_password": passwords["mixi_migration_role"],
        "planning_password": passwords["mixi_planning_role"],
        "economy_password": passwords["mixi_economy_role"],
        "relay_password": passwords["mixi_outbox_relay_role"],
    }
    rendered = raw_sql
    for key, value in replacements.items():
        quoted_id = '"' + value.replace('"', '""') + '"'
        quoted_lit = "'" + value.replace("'", "''") + "'"
        rendered = rendered.replace(f':"{key}"', quoted_id)
        rendered = rendered.replace(f":'{key}'", quoted_lit)
    # Strip any psql meta-commands (e.g., \set, \if) if present.
    lines = [line for line in rendered.splitlines() if not line.lstrip().startswith("\\")]
    return "\n".join(lines)


def build_alembic_config(migration_dsn: str) -> Config:
    assert ALEMBIC_INI_PATH.exists(), f"Missing {ALEMBIC_INI_PATH}"
    cfg = Config(str(ALEMBIC_INI_PATH))
    cfg.set_main_option("script_location", str(REPO_ROOT / "alembic"))
    cfg.set_main_option("sqlalchemy.url", migration_dsn)
    return cfg


def run_alembic_upgrade(migration_dsn: str, revision: str = "head") -> None:
    with patch.dict(os.environ, MIXI_MIGRATION_DSN=migration_dsn):
        command.upgrade(build_alembic_config(migration_dsn), revision)


def run_alembic_downgrade(migration_dsn: str, revision: str = "base") -> None:
    with patch.dict(os.environ, MIXI_MIGRATION_DSN=migration_dsn):
        command.downgrade(build_alembic_config(migration_dsn), revision)


def make_jwt(
    user_id: uuid.UUID | str,
    *,
    secret: str = TEST_JWT_SECRET,
    expires_delta: timedelta = timedelta(minutes=30),
    algorithm: str = "HS256",
    extra_claims: dict[str, Any] | None = None,
) -> str:
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "iat": int(now.timestamp()),
        "exp": int((now + expires_delta).timestamp()),
    }
    if extra_claims:
        payload.update(extra_claims)
    return jwt.encode(payload, secret, algorithm=algorithm)


def check_test_target(dsn: str) -> None:
    target = urlparse(dsn)
    if (target.scheme != "postgresql" or target.hostname != "127.0.0.1"
            or target.path != "/mixi_test" or target.query or target.fragment or target.params):
        raise ValueError("Tests require a disposable loopback mixi_test cluster")


@pytest.fixture(scope="session")
def admin_dsn():
    configured = os.environ.get("MIXI_TEST_ADMIN_DSN")
    if configured:
        check_test_target(configured)
        if os.environ.get("MIXI_TEST_DISPOSABLE") != "1":
            pytest.fail("MIXI_TEST_ADMIN_DSN requires MIXI_TEST_DISPOSABLE=1 on a fresh cluster")
        yield configured
        return

    password = secrets.token_hex(24)
    container = subprocess.check_output([
        "podman", "run", "--rm", "-d", "-p", "127.0.0.1::5432",
        "-e", "POSTGRES_PASSWORD", "-e", "POSTGRES_DB=mixi_test",
        "docker.io/library/postgres:17-alpine",
    ], env={**os.environ, "POSTGRES_PASSWORD": password}, text=True).strip()
    try:
        address = subprocess.check_output(["podman", "port", container, "5432/tcp"], text=True).strip()
        dsn = f"postgresql://postgres:{password}@{address}/mixi_test"
        check_test_target(dsn)
        for _ in range(60):
            try:
                with psycopg.connect(dsn, connect_timeout=2):
                    break
            except psycopg.OperationalError:
                time.sleep(0.5)
        else:
            pytest.fail("Disposable Postgres failed to start")
        yield dsn
    finally:
        subprocess.run(["podman", "stop", container], check=True)


@pytest.fixture(scope="session")
def isolated_db(admin_dsn: str) -> dict[str, str]:
    assert ROLES_SQL_PATH.exists(), f"Missing {ROLES_SQL_PATH}"
    db_name = f"mixi_test_{uuid.uuid4().hex[:10]}"
    assert re.fullmatch(r"mixi_test_[a-f0-9]{10}", db_name)

    with psycopg.connect(admin_dsn, autocommit=True) as conn:
        if conn.execute("SELECT 1 FROM pg_roles WHERE rolname = ANY(%s)", (list(ROLE_PASSWORDS),)).fetchone():
            pytest.fail("Refusing to provision over existing Mixi roles")
        conn.execute(psql.SQL("CREATE DATABASE {}").format(psql.Identifier(db_name)))

    db_admin_dsn = replace_dsn_credentials(admin_dsn, database=db_name)
    roles_sql = render_roles_sql(
        ROLES_SQL_PATH.read_text(encoding="utf-8"),
        database=db_name,
        passwords=ROLE_PASSWORDS,
    )
    try:
        with psycopg.connect(db_admin_dsn, autocommit=True) as conn:
            conn.execute(roles_sql)

        migration_dsn = replace_dsn_credentials(
            admin_dsn,
            database=db_name,
            user="mixi_migration_role",
            password=ROLE_PASSWORDS["mixi_migration_role"],
        )
        planning_dsn = replace_dsn_credentials(
            admin_dsn,
            database=db_name,
            user="mixi_planning_role",
            password=ROLE_PASSWORDS["mixi_planning_role"],
        )
        economy_dsn = replace_dsn_credentials(
            admin_dsn,
            database=db_name,
            user="mixi_economy_role",
            password=ROLE_PASSWORDS["mixi_economy_role"],
        )
        relay_dsn = replace_dsn_credentials(
            admin_dsn,
            database=db_name,
            user="mixi_outbox_relay_role",
            password=ROLE_PASSWORDS["mixi_outbox_relay_role"],
        )
        yield {
            "db_name": db_name,
            "admin_dsn": db_admin_dsn,
            "migration_dsn": migration_dsn,
            "planning_dsn": planning_dsn,
            "economy_dsn": economy_dsn,
            "relay_dsn": relay_dsn,
        }
    finally:
        with psycopg.connect(admin_dsn, autocommit=True) as conn:
            conn.execute(
                """
                SELECT pg_terminate_backend(pid)
                FROM pg_stat_activity
                WHERE datname = %s AND pid <> pg_backend_pid()
                """,
                (db_name,),
            )
            conn.execute(psql.SQL("DROP DATABASE IF EXISTS {}").format(psql.Identifier(db_name)))


@pytest.fixture(scope="session")
def migrated_db(isolated_db: dict[str, str]) -> dict[str, str]:
    run_alembic_upgrade(isolated_db["migration_dsn"], "head")
    return isolated_db


@pytest.fixture
def jwt_secret() -> str:
    return TEST_JWT_SECRET
