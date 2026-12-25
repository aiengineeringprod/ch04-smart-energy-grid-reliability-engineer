"""Production guards: each refusal has its own test. Settings are built explicitly so the host environment
cannot leak into the result."""

from __future__ import annotations

import pytest

from app.core.config import (
    DEMO_DB_PASSWORD,
    DEMO_JWT_SECRET,
    ConfigurationError,
    Settings,
    database_url_requires_tls,
)
from app.core.features import load_features

pytestmark = pytest.mark.unit

STRONG_SECRET = "prod-secret-0123456789abcdefghijklmnop-XYZ"
TLS_URL = "postgresql+asyncpg://svc:not-the-demo@db.example.internal:5432/grid?ssl=require"
OIDC = {"oidc_issuer": "https://idp.example.internal/", "oidc_jwks_url": "https://idp.example.internal/jwks"}


def production(**overrides):  # type: ignore[no-untyped-def]
    base = {
        "app_env": "production", "auth_mode": "oidc", "jwt_secret": STRONG_SECRET, "database_url": TLS_URL,
        "seed_demo_data": False, **OIDC,
    }
    base.update(overrides)
    return Settings(**base)


def flags(**env):  # type: ignore[no-untyped-def]
    return load_features({f"FEATURE_{k}": v for k, v in env.items()})


PROD_FLAGS = {"OIDC_JWKS": "true", "REQUIRE_DB_TLS": "true"}


def test_a_complete_production_configuration_starts():
    production().validate_for_environment(flags(**PROD_FLAGS))


def test_refuses_dev_token_issuer_in_production():
    with pytest.raises(ConfigurationError, match="dev issuer is disabled"):
        production(auth_mode="dev").validate_for_environment(flags(**PROD_FLAGS))


def test_refuses_production_without_the_oidc_flag():
    with pytest.raises(ConfigurationError, match="FEATURE_OIDC_JWKS"):
        production().validate_for_environment(flags(REQUIRE_DB_TLS="true"))


def test_refuses_demo_jwt_secret():
    with pytest.raises(ConfigurationError, match="placeholder"):
        production(jwt_secret=DEMO_JWT_SECRET).validate_for_environment(flags(**PROD_FLAGS))


def test_refuses_placeholder_secret_and_short_secret():
    with pytest.raises(ConfigurationError, match="placeholder"):
        production(jwt_secret="please-change-me-now-0123456789abcdef").validate_for_environment(flags(**PROD_FLAGS))
    with pytest.raises(ConfigurationError, match="placeholder"):
        production(jwt_secret="short").validate_for_environment(flags(**PROD_FLAGS))


def test_refuses_demo_database_password():
    url = f"postgresql+asyncpg://grid:{DEMO_DB_PASSWORD}@db.example.internal:5432/grid?ssl=require"
    with pytest.raises(ConfigurationError, match="demo database password"):
        production(database_url=url).validate_for_environment(flags(**PROD_FLAGS))


def test_refuses_demo_seed_data_in_production():
    with pytest.raises(ConfigurationError, match="SEED_DEMO_DATA=false"):
        production(seed_demo_data=True).validate_for_environment(flags(**PROD_FLAGS))


def test_refuses_production_without_db_tls_flag():
    with pytest.raises(ConfigurationError, match="FEATURE_REQUIRE_DB_TLS"):
        production().validate_for_environment(flags(OIDC_JWKS="true"))


def test_refuses_unknown_auth_mode_anywhere():
    with pytest.raises(ConfigurationError, match="AUTH_MODE"):
        Settings(auth_mode="magic").validate_for_environment(flags())


def test_refuses_oidc_auth_mode_without_the_flag_outside_production():
    with pytest.raises(ConfigurationError, match="AUTH_MODE=oidc requires FEATURE_OIDC_JWKS"):
        Settings(auth_mode="oidc", **OIDC).validate_for_environment(flags())


@pytest.mark.parametrize(
    ("settings_kwargs", "env", "message"),
    [
        ({}, {"OIDC_JWKS": "true"}, "OIDC_ISSUER and OIDC_JWKS_URL"),
        ({}, {"AZURE_OPENAI_EMBEDDINGS": "true"}, "AZURE_OPENAI_ENDPOINT"),
        ({}, {"AZURE_OPENAI_CHAT": "true"}, "AZURE_OPENAI_ENDPOINT"),
        ({}, {"OTEL_EXPORTER": "true"}, "OTEL_EXPORTER_OTLP_ENDPOINT"),
        ({}, {"SHARED_RATE_LIMIT": "true"}, "REDIS_URL"),
        ({}, {"REQUIRE_DB_TLS": "true"}, "ssl=require"),
    ],
)
def test_flag_that_needs_an_external_account_refuses_without_configuration(settings_kwargs, env, message):
    with pytest.raises(ConfigurationError, match=message):
        Settings(
            database_url="postgresql+asyncpg://u:p@localhost/grid", redis_url=None, oidc_issuer=None,
            oidc_jwks_url=None, azure_openai_endpoint=None, azure_openai_api_key=None,
            otel_exporter_otlp_endpoint=None, **settings_kwargs,
        ).validate_for_environment(
            load_features({f"FEATURE_{k}": v for k, v in env.items()})
        )


def test_azure_flags_start_when_configured():
    settings = Settings(azure_openai_endpoint="https://aoai.example.internal", azure_openai_api_key="k-test")
    settings.validate_for_environment(flags(AZURE_OPENAI_EMBEDDINGS="true", AZURE_OPENAI_CHAT="true"))


@pytest.mark.parametrize(
    "url",
    ["postgresql+asyncpg://u:p@h/db?ssl=require", "postgresql://u:p@h/db?sslmode=verify-full", "postgresql://u:p@h/db"],
)
def test_tls_detection_reads_ssl_and_sslmode(url):
    assert database_url_requires_tls(url) is ("require" in url or "verify-full" in url)
