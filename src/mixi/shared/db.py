"""Least-privilege async PostgreSQL session pools and role identity checks."""

from __future__ import annotations

import ssl
from collections.abc import AsyncIterator
from typing import Any
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

from fastapi import Request
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from mixi.shared.config import DeploymentConfigError, Settings

_FORBIDDEN_ROLE_MEMBERSHIPS = frozenset(
    {
        "mixi_migration_role",
        "neon_superuser",
        "pg_read_all_data",
        "pg_write_all_data",
        "pg_execute_server_program",
        "pg_signal_backend",
        "rds_superuser",
    }
)
_TLS_MODES = frozenset({"require", "verify-ca", "verify-full"})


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


async def verify_pool_identity(
    dsn: str,
    *,
    expected_role: str,
    require_tls: bool = True,
) -> None:
    """Verify the effective PostgreSQL role is restricted and has no elevated memberships."""
    url, connect_args = normalize_asyncpg_dsn(dsn, require_tls=require_tls)
    engine = create_async_engine(
        url,
        echo=False,
        echo_pool=False,
        pool_pre_ping=True,
        connect_args=connect_args,
    )
    try:
        async with engine.connect() as conn:
            row = (
                await conn.execute(
                    text(
                        """
                        SELECT
                            current_user,
                            r.rolsuper,
                            r.rolcreaterole,
                            r.rolcreatedb,
                            r.rolbypassrls
                        FROM pg_roles r
                        WHERE r.rolname = current_user
                        """
                    )
                )
            ).mappings().one()

            current_user = row["current_user"]
            if current_user != expected_role:
                raise RoleIsolationError("Database pool authenticated as unexpected role.")
            if row["rolsuper"] or row["rolcreaterole"] or row["rolcreatedb"] or row["rolbypassrls"]:
                raise RoleIsolationError("Database runtime role has forbidden elevated attributes.")

            memberships = (
                await conn.execute(
                    text(
                        """
                        SELECT parent.rolname
                        FROM pg_auth_members m
                        JOIN pg_roles member ON member.oid = m.member
                        JOIN pg_roles parent ON parent.oid = m.roleid
                        WHERE member.rolname = current_user
                        """
                    )
                )
            ).scalars().all()
            forbidden_found = _FORBIDDEN_ROLE_MEMBERSHIPS.intersection(memberships)
            if forbidden_found:
                raise RoleIsolationError("Database runtime role belongs to a privileged role.")
    except (RoleIsolationError, DeploymentConfigError):
        raise
    except (OSError, SQLAlchemyError):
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
        url, connect_args = normalize_asyncpg_dsn(dsn, require_tls=self._settings.require_tls)
        engine = create_async_engine(
            url,
            echo=False,
            echo_pool=False,
            pool_pre_ping=True,
            pool_size=self._settings.db_pool_size,
            max_overflow=self._settings.db_max_overflow,
            pool_timeout=self._settings.db_pool_timeout_sec,
            connect_args=connect_args,
        )
        maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        self._engines[key] = engine
        self._makers[key] = maker
        return maker

    async def _yield_session(self, key: str, dsn: str | None) -> AsyncIterator[AsyncSession]:
        try:
            maker = self._get_sessionmaker(key, dsn)
            session = maker()
            # Probe connectivity inside pool boundary so optional pool outages surface cleanly.
            await session.connection()
        except DeploymentConfigError:
            raise
        except PoolUnavailableError:
            raise
        except (OSError, SQLAlchemyError):
            raise PoolUnavailableError(f"Database pool '{key}' is unavailable.") from None

        try:
            yield session
        except BaseException:
            if session.in_transaction():
                await session.rollback()
            raise
        finally:
            await session.close()

    async def get_planning_session(self) -> AsyncIterator[AsyncSession]:
        async for session in self._yield_session("planning", self._settings.planning_dsn):
            yield session

    async def get_economy_session(self) -> AsyncIterator[AsyncSession]:
        async for session in self._yield_session("economy", self._settings.economy_dsn):
            yield session

    async def get_outbox_relay_session(self) -> AsyncIterator[AsyncSession]:
        async for session in self._yield_session("relay", self._settings.relay_dsn):
            yield session

    async def dispose(self) -> None:
        engines = list(self._engines.values())
        self._engines.clear()
        self._makers.clear()
        for engine in engines:
            await engine.dispose()


async def get_planning_session(request: Request) -> AsyncIterator[AsyncSession]:
    """FastAPI dependency yielding a session authenticated as mixi_planning_role."""
    pools: DatabasePools = request.app.state.pools
    async for session in pools.get_planning_session():
        yield session


async def get_economy_session(request: Request) -> AsyncIterator[AsyncSession]:
    """FastAPI dependency yielding a session authenticated as mixi_economy_role."""
    pools: DatabasePools = request.app.state.pools
    async for session in pools.get_economy_session():
        yield session


async def get_outbox_relay_session(request: Request) -> AsyncIterator[AsyncSession]:
    """FastAPI dependency yielding a session authenticated as mixi_outbox_relay_role."""
    pools: DatabasePools = request.app.state.pools
    async for session in pools.get_outbox_relay_session():
        yield session
