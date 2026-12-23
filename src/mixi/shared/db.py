"""Least-privilege async PostgreSQL session pools and role identity checks."""

from __future__ import annotations

import ssl
from collections.abc import AsyncGenerator, AsyncIterator
from contextlib import aclosing
from typing import Any
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

from fastapi import Request
from sqlalchemy import event
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from mixi.shared.config import DeploymentConfigError, Settings, validate_runtime_dsn

_ROLES = {"planning": "mixi_planning_role", "economy": "mixi_economy_role", "relay": "mixi_outbox_relay_role"}

# Check privileges even if schema USAGE currently masks an accidental grant.
_IDENTITY_SQL = """
WITH objects AS (
    SELECT c.oid, n.nspname AS ns, c.relname,
           (n.nspname = 'planning' AND $1 = 'mixi_planning_role'
            OR n.nspname = 'economy' AND $1 = 'mixi_economy_role') AS writable,
           (n.nspname = 'planning' AND c.relname = 'reward_outbox_events'
            AND $1 = 'mixi_outbox_relay_role') AS relay,
           (n.nspname = 'core' AND c.relname = 'users'
            AND $1 IN ('mixi_planning_role','mixi_economy_role')) AS users
    FROM pg_class c JOIN pg_namespace n ON c.relnamespace = n.oid
    WHERE n.nspname IN ('planning','economy','core') AND c.relkind IN ('r','p','v','m','f')
)
SELECT current_user = $1 AND session_user = $1
    AND NOT (rolsuper OR rolcreaterole OR rolcreatedb OR rolbypassrls OR rolreplication)
    AND NOT EXISTS (SELECT FROM pg_auth_members WHERE member = r.oid)
    AND NOT has_database_privilege(current_database(), 'CREATE')
    AND NOT EXISTS (
        SELECT FROM pg_namespace n WHERE nspname IN ('planning','economy','core','public')
        AND has_schema_privilege(n.oid,'CREATE'))
    AND NOT EXISTS (
        SELECT FROM pg_namespace n WHERE nspname IN ('planning','economy','core')
        AND has_schema_privilege(n.oid,'USAGE') <> CASE nspname
            WHEN 'planning' THEN $1 IN ('mixi_planning_role','mixi_outbox_relay_role')
            WHEN 'economy' THEN $1 = 'mixi_economy_role'
            ELSE $1 IN ('mixi_planning_role','mixi_economy_role') END)
    AND (SELECT count(*) FROM objects) >= 22
    AND NOT EXISTS (
        SELECT FROM objects o
        WHERE has_table_privilege(o.oid, 'TRUNCATE,REFERENCES,TRIGGER')
           OR has_any_column_privilege(o.oid, 'REFERENCES')
           OR has_any_column_privilege(o.oid, 'SELECT') <> (writable OR relay OR users)
           OR has_table_privilege(o.oid, 'SELECT') <> (writable OR relay OR users)
           OR has_any_column_privilege(o.oid, 'INSERT') <> writable
           OR has_table_privilege(o.oid, 'INSERT') <> writable
           OR has_table_privilege(o.oid, 'DELETE') <> writable
           OR has_table_privilege(o.oid, 'UPDATE') <> (writable OR relay)
           OR EXISTS (
               SELECT FROM pg_attribute a WHERE a.attrelid = o.oid AND a.attnum > 0
               AND NOT a.attisdropped AND has_column_privilege(o.oid,a.attnum,'UPDATE')
                   <> (writable OR relay OR (users AND $1 = 'mixi_planning_role'
                                            AND a.attname IN ('timezone','updated_at')))))
FROM pg_roles r WHERE rolname = current_user
"""


class PoolUnavailableError(RuntimeError):
    """Raised when a role-scoped database pool is unconfigured or unreachable."""


class RoleIsolationError(RuntimeError):
    """Raised when a live database connection fails least-privilege identity checks."""


def normalize_asyncpg_dsn(dsn: str, *, require_tls: bool = True) -> tuple[str, dict[str, Any]]:
    """Convert a PostgreSQL URI into SQLAlchemy asyncpg URL + safe connect_args."""
    parsed = urlparse(dsn)
    scheme = parsed.scheme.lower()
    if scheme in {"postgres", "postgresql", "postgresql+psycopg"}:
        async_scheme = "postgresql+asyncpg"
    elif scheme == "postgresql+asyncpg":
        async_scheme = scheme
    else:
        raise DeploymentConfigError("Database DSN must use a PostgreSQL URI scheme.")

    query_params = parse_qs(parsed.query, keep_blank_values=False)
    ssl_modes = [v.strip().lower() for v in query_params.pop("sslmode", [])]
    # asyncpg rejects libpq-only channel_binding URL parameters.
    query_params.pop("channel_binding", None)

    connect_args: dict[str, Any] = {}
    if ssl_modes:
        mode = ssl_modes[0]
        if mode in {"verify-ca", "verify-full"}:
            ctx = ssl.create_default_context()
            ctx.check_hostname = mode == "verify-full"
            connect_args["ssl"] = ctx
        elif mode == "require":
            connect_args["ssl"] = "require"
        elif require_tls:
            raise DeploymentConfigError("Database DSN must enforce TLS (sslmode=require or stronger).")
    elif require_tls:
        raise DeploymentConfigError("Database DSN must enforce TLS (sslmode=require or stronger).")

    clean_query = urlencode(query_params, doseq=True)
    normalized_url = urlunparse(
        (async_scheme, parsed.netloc, parsed.path, parsed.params, clean_query, parsed.fragment)
    )
    return normalized_url, connect_args


def _guard_checkouts(engine: AsyncEngine, expected_role: str) -> None:
    async def check(connection):
        valid = await connection.fetchval(_IDENTITY_SQL, expected_role)
        if not valid or expected_role not in _ROLES.values():
            raise RoleIsolationError("Unexpected database identity or effective privileges.")

    @event.listens_for(engine.sync_engine, "checkout")
    def verify(connection, _record, _proxy):
        # A raw asyncpg statement finishes before SQLAlchemy starts a transaction.
        connection.run_async(check)


async def verify_pool_identity(dsn: str, *, expected_role: str, require_tls: bool = True) -> None:
    url, args = normalize_asyncpg_dsn(dsn, require_tls=require_tls)
    engine = create_async_engine(url, hide_parameters=True, connect_args=args)
    _guard_checkouts(engine, expected_role)
    try:
        async with engine.connect():
            pass
    except OSError, SQLAlchemyError:
        raise PoolUnavailableError("Unable to verify database role identity.") from None
    finally:
        await engine.dispose()


class DatabasePools:
    """Lazily initialized, role-isolated async SQLAlchemy pools (echo always False)."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self.echo: bool = False
        self._engines: dict[str, AsyncEngine] = {}
        self._makers: dict[str, async_sessionmaker[AsyncSession]] = {}

    def _get_sessionmaker(self, key: str, dsn: str | None) -> async_sessionmaker[AsyncSession]:
        if not dsn:
            raise PoolUnavailableError(f"Database pool '{key}' is not configured.")
        maker = self._makers.get(key)
        if maker is not None:
            return maker
        settings = self._settings
        hosted = bool(
            settings.neon_branch_id
            or settings.expected_neon_branch_id
            or settings.environment not in {"development", "test"}
            or urlparse(dsn).hostname not in {"localhost", "127.0.0.1", "::1"}
        )
        if hosted and (
            not settings.expected_neon_branch_id
            or settings.neon_branch_id != settings.expected_neon_branch_id
            or not settings.neon_endpoint_host
        ):
            raise DeploymentConfigError("Missing or mismatched Neon branch or endpoint.")
        validate_runtime_dsn(
            key,
            dsn,
            expected_role=_ROLES[key],
            require_tls=hosted or settings.require_tls,
            require_pooled=hosted or settings.require_pooled,
            expected_host=settings.neon_endpoint_host,
        )
        url, connect_args = normalize_asyncpg_dsn(dsn, require_tls=self._settings.require_tls)
        engine = create_async_engine(
            url,
            hide_parameters=True,
            echo=False,
            echo_pool=False,
            pool_pre_ping=True,
            pool_size=self._settings.db_pool_size,
            max_overflow=self._settings.db_max_overflow,
            pool_timeout=self._settings.db_pool_timeout_sec,
            connect_args=connect_args,
        )
        _guard_checkouts(engine, _ROLES[key])
        maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        self._engines[key] = engine
        self._makers[key] = maker
        return maker

    async def _yield_session(self, key: str, dsn: str | None) -> AsyncGenerator[AsyncSession]:
        maker = self._get_sessionmaker(key, dsn)
        # Probe availability without autobegin on the service-owned session.
        try:
            async with self._engines[key].connect():
                pass
        except OSError, SQLAlchemyError:
            raise PoolUnavailableError(f"Database pool '{key}' is unavailable.") from None

        async with maker() as session:
            yield session

    def get_planning_session(self) -> AsyncGenerator[AsyncSession]:
        return self._yield_session("planning", self._settings.planning_dsn)

    def get_economy_session(self) -> AsyncGenerator[AsyncSession]:
        return self._yield_session("economy", self._settings.economy_dsn)

    def get_outbox_relay_session(self) -> AsyncGenerator[AsyncSession]:
        return self._yield_session("relay", self._settings.relay_dsn)

    async def dispose(self) -> None:
        engines = list(self._engines.values())
        self._engines.clear()
        self._makers.clear()
        for engine in engines:
            await engine.dispose()


async def get_planning_session(request: Request) -> AsyncIterator[AsyncSession]:
    """FastAPI dependency yielding a session authenticated as mixi_planning_role."""
    pools: DatabasePools = request.app.state.pools
    async with aclosing(pools.get_planning_session()) as sessions:
        yield await anext(sessions)


async def get_economy_session(request: Request) -> AsyncIterator[AsyncSession]:
    """FastAPI dependency yielding a session authenticated as mixi_economy_role."""
    pools: DatabasePools = request.app.state.pools
    async with aclosing(pools.get_economy_session()) as sessions:
        yield await anext(sessions)


async def get_outbox_relay_session(request: Request) -> AsyncIterator[AsyncSession]:
    """FastAPI dependency yielding a session authenticated as mixi_outbox_relay_role."""
    pools: DatabasePools = request.app.state.pools
    async with aclosing(pools.get_outbox_relay_session()) as sessions:
        yield await anext(sessions)
