"""Application settings and Neon Ohio deployment safety validation."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Literal
from urllib.parse import parse_qs, urlparse

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

_PRIVILEGED_USERS = frozenset(
    {
        "postgres",
        "neondb_owner",
        "neon_superuser",
        "mixi_migration_role",
        "admin",
        "superuser",
        "root",
    }
)
_TLS_MODES = frozenset({"require", "verify-ca", "verify-full"})


class DeploymentConfigError(ValueError):
    """Raised when deployment environment or DSN configuration violates safety rules.

    Messages never include raw DSNs, passwords, tokens, or secret values.
    """


class Settings(BaseSettings):
    """Runtime configuration loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_prefix="MIXI_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
        populate_by_name=True,
    )

    environment: str = Field(
        default="development",
        validation_alias=AliasChoices("environment", "MIXI_ENVIRONMENT"),
    )
    neon_branch_id: str | None = Field(
        default=None,
        validation_alias=AliasChoices("neon_branch_id", "NEON_BRANCH_ID", "MIXI_NEON_BRANCH_ID"),
    )
    expected_neon_branch_id: str | None = Field(
        default=None,
        validation_alias=AliasChoices("expected_neon_branch_id", "MIXI_EXPECTED_NEON_BRANCH_ID"),
    )

    neon_endpoint_host: str | None = None
    maintenance_target_host: str | None = None
    maintenance_trigger_name: str = "mixi-maintenance"

    planning_dsn: str | None = Field(
        default=None,
        repr=False,
        validation_alias=AliasChoices("planning_dsn", "MIXI_PLANNING_DSN"),
    )
    economy_dsn: str | None = Field(
        default=None,
        repr=False,
        validation_alias=AliasChoices("economy_dsn", "MIXI_ECONOMY_DSN"),
    )
    relay_dsn: str | None = Field(
        default=None,
        repr=False,
        validation_alias=AliasChoices("relay_dsn", "MIXI_RELAY_DSN"),
    )
    require_tls: bool = Field(
        default=True,
        validation_alias=AliasChoices("require_tls", "MIXI_REQUIRE_TLS"),
    )
    require_pooled: bool = Field(
        default=False,
        validation_alias=AliasChoices("require_pooled", "MIXI_REQUIRE_POOLED"),
    )
    db_pool_size: int = Field(default=2, ge=1, le=20)
    db_max_overflow: int = Field(default=3, ge=0, le=20)
    db_pool_timeout_sec: float = Field(default=5.0, gt=0.0, le=60.0)

    # SQL parameter logging is permanently disabled to protect journal data (§6).
    sql_echo: Literal[False] = False

    jwt_secret: str | None = Field(
        default=None,
        repr=False,
        validation_alias=AliasChoices("jwt_secret", "MIXI_JWT_SECRET"),
    )
    jwt_algorithms: tuple[str, ...] = ("HS256",)

    # Live photo processing starts disabled independent of Gateway availability (§6).
    scan_live_enabled: bool = Field(
        default=False,
        validation_alias=AliasChoices("scan_live_enabled", "MIXI_SCAN_LIVE_ENABLED"),
    )
    neon_ai_gateway_base_url: str | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "neon_ai_gateway_base_url",
            "NEON_AI_GATEWAY_BASE_URL",
            "MIXI_NEON_AI_GATEWAY_BASE_URL",
        ),
    )
    neon_ai_gateway_token: str | None = Field(
        default=None,
        repr=False,
        validation_alias=AliasChoices(
            "neon_ai_gateway_token",
            "NEON_AI_GATEWAY_TOKEN",
            "MIXI_NEON_AI_GATEWAY_TOKEN",
        ),
    )

    # Scheduled maintenance endpoint starts disabled until hosted trigger binding is verified.
    maintenance_enabled: bool = Field(
        default=False,
        validation_alias=AliasChoices("maintenance_enabled", "MIXI_MAINTENANCE_ENABLED"),
    )
    maintenance_trusted_ingress: bool = Field(
        default=False,
        validation_alias=AliasChoices("maintenance_trusted_ingress", "MIXI_MAINTENANCE_TRUSTED_INGRESS"),
    )
    maintenance_trigger_id: str | None = Field(
        default=None,
        validation_alias=AliasChoices("maintenance_trigger_id", "MIXI_MAINTENANCE_TRIGGER_ID"),
    )
    maintenance_pass_timeout_sec: float = Field(
        default=20.0,
        gt=0.0,
        le=300.0,
        validation_alias=AliasChoices("maintenance_pass_timeout_sec", "MIXI_MAINTENANCE_PASS_TIMEOUT_SEC"),
    )

    # Versioned pt-BR cloud-vision processing disclosure identifier (§6).
    cloud_vision_consent_version: str = Field(
        default="2026-12-pt-br-v1",
        validation_alias=AliasChoices("cloud_vision_consent_version", "MIXI_CLOUD_VISION_CONSENT_VERSION"),
    )

    # Envelope encryption key ring for OAuth tokens and PKCE verifiers (§6).
    token_encryption_active_key_id: str | None = Field(
        default=None,
        validation_alias=AliasChoices("token_encryption_active_key_id", "MIXI_TOKEN_ENCRYPTION_ACTIVE_KEY_ID"),
    )
    token_encryption_keys: str | None = Field(
        default=None,
        repr=False,
        validation_alias=AliasChoices("token_encryption_keys", "MIXI_TOKEN_ENCRYPTION_KEYS"),
    )

    # Google OAuth2 PKCE and Calendar/Tasks API settings.
    google_client_id: str | None = Field(
        default=None,
        validation_alias=AliasChoices("google_client_id", "MIXI_GOOGLE_CLIENT_ID"),
    )
    google_client_secret: str | None = Field(
        default=None,
        repr=False,
        validation_alias=AliasChoices("google_client_secret", "MIXI_GOOGLE_CLIENT_SECRET"),
    )
    google_oauth_allowed_redirect_uris: tuple[str, ...] = Field(
        default=(),
        validation_alias=AliasChoices(
            "google_oauth_allowed_redirect_uris",
            "MIXI_GOOGLE_OAUTH_ALLOWED_REDIRECT_URIS",
        ),
    )
    google_oauth_authorize_url: str = Field(
        default="https://accounts.google.com/o/oauth2/v2/auth",
        validation_alias=AliasChoices("google_oauth_authorize_url", "MIXI_GOOGLE_OAUTH_AUTHORIZE_URL"),
    )
    google_oauth_token_url: str = Field(
        default="https://oauth2.googleapis.com/token",
        validation_alias=AliasChoices("google_oauth_token_url", "MIXI_GOOGLE_OAUTH_TOKEN_URL"),
    )
    google_oauth_revoke_url: str = Field(
        default="https://oauth2.googleapis.com/revoke",
        validation_alias=AliasChoices("google_oauth_revoke_url", "MIXI_GOOGLE_OAUTH_REVOKE_URL"),
    )
    google_oauth_userinfo_url: str = Field(
        default="https://openidconnect.googleapis.com/v1/userinfo",
        validation_alias=AliasChoices("google_oauth_userinfo_url", "MIXI_GOOGLE_OAUTH_USERINFO_URL"),
    )
    google_oauth_state_ttl_sec: int = Field(
        default=600,
        ge=60,
        le=3600,
        validation_alias=AliasChoices("google_oauth_state_ttl_sec", "MIXI_GOOGLE_OAUTH_STATE_TTL_SEC"),
    )
    google_calendar_api_base_url: str = Field(
        default="https://www.googleapis.com/calendar/v3",
        validation_alias=AliasChoices("google_calendar_api_base_url", "MIXI_GOOGLE_CALENDAR_API_BASE_URL"),
    )
    google_tasks_api_base_url: str = Field(
        default="https://tasks.googleapis.com/tasks/v1",
        validation_alias=AliasChoices("google_tasks_api_base_url", "MIXI_GOOGLE_TASKS_API_BASE_URL"),
    )
    google_http_timeout_sec: float = Field(
        default=10.0,
        gt=0.0,
        le=60.0,
        validation_alias=AliasChoices("google_http_timeout_sec", "MIXI_GOOGLE_HTTP_TIMEOUT_SEC"),
    )


def is_owner_or_privileged_username(username: str) -> bool:
    """Return True if a database role name looks like an owner, admin, or migration identity."""
    normalized = username.strip().lower()
    if not normalized:
        return True
    if normalized in _PRIVILEGED_USERS:
        return True
    return normalized.endswith("_owner") or normalized.endswith("_admin")


def validate_runtime_dsn(
    var_name: str,
    dsn: str | None,
    *,
    expected_role: str | None = None,
    expected_host: str | None = None,
    require_tls: bool = True,
    require_pooled: bool = True,
) -> None:
    """Validate a runtime PostgreSQL DSN without ever emitting credentials in error text."""
    if not dsn or not dsn.strip():
        raise DeploymentConfigError(f"{var_name} is required.")

    parsed = urlparse(dsn)
    scheme = parsed.scheme.lower()
    if scheme not in {"postgres", "postgresql", "postgresql+asyncpg", "postgresql+psycopg"}:
        raise DeploymentConfigError(f"{var_name} must use a PostgreSQL URI scheme.")

    username = parsed.username or ""
    if is_owner_or_privileged_username(username):
        raise DeploymentConfigError(
            f"{var_name} must not use an owner, admin, or migration database identity."
        )

    if expected_role is not None and username != expected_role:
        raise DeploymentConfigError(f"{var_name} does not match expected restricted role.")

    host = (parsed.hostname or "").lower()
    if not host:
        raise DeploymentConfigError(f"{var_name} must specify a database host.")

    if parsed.fragment or any(
        k not in {"sslmode", "channel_binding"} or len(v) != 1
        for k, v in parse_qs(parsed.query, keep_blank_values=True).items()
    ):
        raise DeploymentConfigError(f"{var_name} contains unsupported connection options.")
    if expected_host and host != expected_host:
        raise DeploymentConfigError(f"{var_name} does not match the selected endpoint.")
    if require_pooled and not host.split(".")[0].endswith("-pooler"):
        raise DeploymentConfigError(f"{var_name} must use a pooled database endpoint.")

    if require_tls:
        params = parse_qs(parsed.query)
        ssl_values = [v.strip().lower() for v in params.get("sslmode", [])]
        if not ssl_values or ssl_values[0] not in _TLS_MODES:
            raise DeploymentConfigError(f"{var_name} must enforce TLS (sslmode=require or stronger).")


def validate_deployment_environment(
    env: Mapping[str, str],
    *,
    require_tls: bool = True,
    require_pooled: bool = True,
    runtime: bool = False,
) -> None:
    """Validate effective Neon Function environment overrides before promotion."""
    branch_id = (env.get("NEON_BRANCH_ID") or "").strip()
    expected_branch = (env.get("MIXI_EXPECTED_NEON_BRANCH_ID") or "").strip()
    if not branch_id or not expected_branch:
        raise DeploymentConfigError("Both NEON_BRANCH_ID and MIXI_EXPECTED_NEON_BRANCH_ID must be set.")
    if branch_id != expected_branch:
        raise DeploymentConfigError("NEON_BRANCH_ID does not match expected branch.")

    if runtime and not env.get("MIXI_NEON_ENDPOINT_HOST"):
        raise DeploymentConfigError("Missing deployment endpoint.")
    # Neon injects owner DATABASE_URL and DATABASE_URL_UNPOOLED by default; both must be overridden.
    for injected_var in ("DATABASE_URL", "DATABASE_URL_UNPOOLED"):
        validate_runtime_dsn(
            injected_var,
            env.get(injected_var),
            expected_role="mixi_planning_role",
            require_tls=require_tls,
            require_pooled=require_pooled and injected_var == "DATABASE_URL",
        )

    validate_runtime_dsn(
        "MIXI_PLANNING_DSN",
        env.get("MIXI_PLANNING_DSN"),
        expected_role="mixi_planning_role",
        require_tls=require_tls,
        require_pooled=require_pooled,
    )
    # Optional pools validate independently on checkout in the Function.
    # Promotion, in contrast, requires all three roles to pass.
    optional = (
        {}
        if runtime
        else {
            "MIXI_ECONOMY_DSN": "mixi_economy_role",
            "MIXI_RELAY_DSN": "mixi_outbox_relay_role",
        }
    )
    for key, expected_role in optional.items():
        validate_runtime_dsn(
            key,
            env.get(key),
            expected_role=expected_role,
            require_tls=require_tls,
            require_pooled=require_pooled,
        )

    pooled_host = urlparse(env["MIXI_PLANNING_DSN"]).hostname
    if not pooled_host or not pooled_host.endswith(".us-east-2.aws.neon.tech"):
        raise DeploymentConfigError("Expected an Ohio endpoint.")
    if env.get("MIXI_NEON_ENDPOINT_HOST", pooled_host) != pooled_host:
        raise DeploymentConfigError("Unexpected Neon endpoint.")
    for key in ("DATABASE_URL", "DATABASE_URL_UNPOOLED", *optional):
        parsed = urlparse(env[key])
        allowed = {pooled_host}
        if key == "DATABASE_URL_UNPOOLED":
            allowed.add(pooled_host.replace("-pooler.", ".", 1))
        if parsed.hostname not in allowed or parsed.path != urlparse(env["MIXI_PLANNING_DSN"]).path:
            raise DeploymentConfigError("Deployment credentials target different databases.")
    if env.get("MIXI_MIGRATION_DSN"):
        raise DeploymentConfigError("Migration credentials forbidden in runtime.")

    jwt_secret = (env.get("MIXI_JWT_SECRET") or "").strip()
    if len(jwt_secret) < 32:
        raise DeploymentConfigError("MIXI_JWT_SECRET must be set to at least 32 characters.")
