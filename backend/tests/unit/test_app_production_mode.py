"""create_app in production: refuses an invalid configuration, and serves /docs, /openapi.json and /metrics
only when their flags are ON. Builds the app without starting its lifespan, so no database is contacted."""

from __future__ import annotations

import httpx
import pytest

from app.core.config import ConfigurationError, get_settings
from app.core.features import get_features
from app.main import create_app

pytestmark = pytest.mark.unit

PROD_ENV = {
    "APP_ENV": "production",
    "AUTH_MODE": "oidc",
    "JWT_SECRET": "prod-secret-0123456789abcdefghijklmnop-XYZ",
    "DATABASE_URL": "postgresql+asyncpg://svc:not-the-demo@db.example.internal:5432/grid?ssl=require",
    "SEED_DEMO_DATA": "false",
    "OIDC_ISSUER": "https://idp.example.internal/",
    "OIDC_JWKS_URL": "https://idp.example.internal/jwks",
    "FEATURE_OIDC_JWKS": "true",
    "FEATURE_REQUIRE_DB_TLS": "true",
}


@pytest.fixture
def production_env(monkeypatch):  # type: ignore[no-untyped-def]
    for key in list(PROD_ENV) + [k for k in ("FEATURE_EXPOSE_DOCS", "FEATURE_EXPOSE_METRICS")]:
        monkeypatch.delenv(key, raising=False)
    yield monkeypatch
    monkeypatch.undo()
    get_settings.cache_clear()
    get_features.cache_clear()


def _set(monkeypatch, env: dict[str, str]) -> None:  # type: ignore[no-untyped-def]
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    get_settings.cache_clear()
    get_features.cache_clear()


async def _status(app, path: str) -> int:  # type: ignore[no-untyped-def]
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
        return (await client.get(path)).status_code


async def test_production_hides_docs_and_metrics_by_default(production_env):
    _set(production_env, PROD_ENV)
    app = create_app()
    assert app.openapi_url is None and app.docs_url is None
    assert await _status(app, "/docs") == 404
    assert await _status(app, "/openapi.json") == 404
    assert await _status(app, "/metrics") == 404


async def test_production_serves_docs_and_metrics_when_flags_are_on(production_env):
    _set(production_env, {**PROD_ENV, "FEATURE_EXPOSE_DOCS": "true", "FEATURE_EXPOSE_METRICS": "true"})
    app = create_app()
    assert await _status(app, "/openapi.json") == 200
    assert await _status(app, "/metrics/") in (200, 307)


async def test_development_always_serves_docs(production_env):
    _set(production_env, {"APP_ENV": "development"})
    app = create_app()
    assert await _status(app, "/openapi.json") == 200


def test_create_app_refuses_an_invalid_production_configuration(production_env):
    _set(production_env, {**PROD_ENV, "FEATURE_OIDC_JWKS": "false"})
    with pytest.raises(ConfigurationError, match="FEATURE_OIDC_JWKS"):
        create_app()


def test_create_app_refuses_a_malformed_flag(production_env):
    from app.core.features import FeatureFlagError

    _set(production_env, {"FEATURE_RLS": "sometimes"})
    with pytest.raises(FeatureFlagError):
        create_app()
