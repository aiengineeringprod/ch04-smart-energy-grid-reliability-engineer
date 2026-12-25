"""Runtime configuration loaded from environment variables (12-factor style).

Demo defaults are deliberately labelled. ``validate_for_environment`` refuses to start:

* in any environment, when a flag that needs an external account has no configuration;
* in production (``APP_ENV=production``), when a demo credential, the dev token issuer, demo seed data or
  a missing TLS requirement is present. Each refusal has a unit test in ``tests/unit/test_production_guards.py``.
"""

from __future__ import annotations

from functools import lru_cache
from urllib.parse import parse_qs, urlsplit

from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.features import Features, get_features

DEV_ISSUER = "urn:smart-energy-grid:dev-issuer"  # DEMO ONLY - refused in production
DEMO_JWT_SECRET = "demo-only-hs256-secret-change-me-0123456789"  # DEMO ONLY
DEMO_DB_PASSWORD = "grid_dev_password"  # DEMO ONLY
FAULT_MODES = frozenset({"none", "timeout", "error"})
AUTH_MODES = frozenset({"dev", "oidc"})
TLS_MODES = frozenset({"require", "verify-ca", "verify-full", "true"})
MIN_SECRET_LENGTH = 32


class ConfigurationError(RuntimeError, ValueError):
    """Startup refusal. The message names the variable or flag to fix. Subclasses RuntimeError (production
    guards) and ValueError (invalid values), so callers may catch either."""


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore", case_sensitive=False)

    app_env: str = "development"
    auth_mode: str = "dev"  # dev (demo HS256 issuer) | oidc (RS256 via JWKS; needs FEATURE_OIDC_JWKS)
    database_url: str = f"postgresql+asyncpg://grid:{DEMO_DB_PASSWORD}@localhost:5504/grid"
    jwt_secret: str = DEMO_JWT_SECRET
    jwt_audience: str = "smart-energy-grid-api"
    oidc_issuer: str | None = None
    oidc_jwks_url: str | None = None
    token_ttl_minutes: int = 60
    rate_limit_per_minute: int = 600
    redis_url: str | None = None  # used only with FEATURE_SHARED_RATE_LIMIT
    workflow_timeout_seconds: float = 30.0
    embedding_dim: int = 256
    azure_openai_endpoint: str | None = None
    azure_openai_api_key: str | None = None
    azure_openai_embedding_deployment: str = "text-embedding-3-small"
    azure_openai_chat_deployment: str = "gpt-4o-mini"
    otel_exporter_otlp_endpoint: str | None = None  # standard OpenTelemetry variable, used with FEATURE_OTEL_EXPORTER
    seed_demo_data: bool = True
    stale_telemetry_minutes: int = 60
    max_clock_skew_minutes: int = 5
    approval_ttl_minutes: int = 60
    adapter_fault_mode: str = "none"  # failure injection for the simulated CMMS adapter
    otel_console: bool = False
    log_level: str = "INFO"

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() == "production"

    def validate_for_environment(self, features: Features | None = None) -> None:
        features = features or get_features()
        self._validate_values()
        self._validate_flag_configuration(features)
        if self.is_production:
            self._validate_production(features)

    def _validate_values(self) -> None:
        if self.adapter_fault_mode not in FAULT_MODES:
            raise ConfigurationError(f"ADAPTER_FAULT_MODE must be one of {sorted(FAULT_MODES)}")
        if self.auth_mode.lower() not in AUTH_MODES:
            raise ConfigurationError(f"AUTH_MODE must be one of {sorted(AUTH_MODES)}")

    def _validate_flag_configuration(self, features: Features) -> None:
        """A flag that needs an external account must come with its configuration."""
        if features.oidc_jwks and not (self.oidc_issuer and self.oidc_jwks_url):
            raise ConfigurationError("FEATURE_OIDC_JWKS requires OIDC_ISSUER and OIDC_JWKS_URL")
        if self.auth_mode.lower() == "oidc" and not features.oidc_jwks:
            raise ConfigurationError("AUTH_MODE=oidc requires FEATURE_OIDC_JWKS=true")
        azure_on = features.azure_openai_embeddings or features.azure_openai_chat
        if azure_on and not (self.azure_openai_endpoint and self.azure_openai_api_key):
            raise ConfigurationError("Azure OpenAI flags require AZURE_OPENAI_ENDPOINT and AZURE_OPENAI_API_KEY")
        if features.otel_exporter and not self.otel_exporter_otlp_endpoint:
            raise ConfigurationError("FEATURE_OTEL_EXPORTER requires OTEL_EXPORTER_OTLP_ENDPOINT")
        if features.shared_rate_limit and not self.redis_url:
            raise ConfigurationError("FEATURE_SHARED_RATE_LIMIT requires REDIS_URL")
        if features.require_db_tls and not database_url_requires_tls(self.database_url):
            raise ConfigurationError("FEATURE_REQUIRE_DB_TLS requires ssl=require (or sslmode=require/verify-full) in DATABASE_URL")

    def _validate_production(self, features: Features) -> None:
        if self.auth_mode.lower() != "oidc" or not features.oidc_jwks:
            raise ConfigurationError("production requires AUTH_MODE=oidc and FEATURE_OIDC_JWKS=true (dev issuer is disabled)")
        if self.jwt_secret == DEMO_JWT_SECRET or "change-me" in self.jwt_secret.lower() or len(self.jwt_secret) < MIN_SECRET_LENGTH:
            raise ConfigurationError("production refuses the demo, placeholder or short JWT secret")
        if DEMO_DB_PASSWORD in self.database_url:
            raise ConfigurationError("production refuses the demo database password in DATABASE_URL")
        if self.seed_demo_data:
            raise ConfigurationError("production requires SEED_DEMO_DATA=false")
        if not features.require_db_tls:
            raise ConfigurationError("production requires FEATURE_REQUIRE_DB_TLS=true")


def database_url_requires_tls(url: str) -> bool:
    query = parse_qs(urlsplit(url).query)
    for key in ("ssl", "sslmode"):
        for value in query.get(key, []):
            if value.lower() in TLS_MODES:
                return True
    return False


@lru_cache
def get_settings() -> Settings:
    return Settings()
