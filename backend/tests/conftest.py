"""Test harness. Integration tests use a real PostgreSQL+pgvector database named grid_test.

The session fixture drops and recreates grid_test, applies Alembic migrations and loads the
synthetic demo fixtures, so every test run starts from the same known state. The demo database
(grid) is never touched by tests.
"""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import uuid
from pathlib import Path

import asyncpg
import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
ADMIN_URL = os.environ.get("DATABASE_URL", "postgresql+asyncpg://grid:grid_dev_password@localhost:5504/grid")
TEST_DB = "grid_test"


def _with_db(url: str, db: str) -> str:
    base, _ = url.rsplit("/", 1)
    return f"{base}/{db}"


TEST_URL = _with_db(ADMIN_URL, TEST_DB)
os.environ["DATABASE_URL"] = TEST_URL
os.environ.setdefault("APP_ENV", "development")
os.environ["RATE_LIMIT_PER_MINUTE"] = "100000"
os.environ["SEED_DEMO_DATA"] = "true"
os.environ["ADAPTER_FAULT_MODE"] = "none"
os.environ["WORKFLOW_TIMEOUT_SECONDS"] = "60"
os.environ["APPROVAL_TTL_MINUTES"] = "60"

from app.core.config import get_settings
from app.core.security import create_dev_token
from app.main import app
from app.seed import TENANTS

NORTH = TENANTS["north-utility"]["tenant_id"]
SOUTH = TENANTS["south-utility"]["tenant_id"]


def _prepare_database() -> None:
    async def recreate() -> None:
        admin = _with_db(ADMIN_URL, "postgres").replace("postgresql+asyncpg://", "postgresql://")
        conn = await asyncpg.connect(admin)
        await conn.execute(f"DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)")
        await conn.execute(f"CREATE DATABASE {TEST_DB}")
        await conn.close()
        conn = await asyncpg.connect(TEST_URL.replace("postgresql+asyncpg://", "postgresql://"))
        await conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
        await conn.close()

    asyncio.run(recreate())
    env = {**os.environ, "DATABASE_URL": TEST_URL}
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=BACKEND_DIR, env=env, check=True)

    async def seed() -> None:
        from app.db.session import make_engine, make_session_factory
        from app.seed import seed_demo

        engine = make_engine(TEST_URL)
        await seed_demo(make_session_factory(engine))
        await engine.dispose()

    asyncio.run(seed())


@pytest.fixture(scope="session", autouse=True)
def prepared_db():
    _prepare_database()
    yield


def auth(subject: str = "ana.operator@demo.local", tenant=NORTH, roles=("operator",)) -> dict[str, str]:  # type: ignore[no-untyped-def]
    token = create_dev_token(subject, tenant, list(roles))
    return {"authorization": f"Bearer {token}"}


OPERATOR = {"subject": "ana.operator@demo.local", "roles": ("operator",)}
SUPERVISOR = {"subject": "sam.supervisor@demo.local", "roles": ("supervisor",)}
ADMIN = {"subject": "root.admin@demo.local", "roles": ("admin",)}
VIEWER = {"subject": "vic.viewer@demo.local", "roles": ("viewer",)}


def headers_for(actor: dict, tenant=NORTH) -> dict[str, str]:  # type: ignore[no-untyped-def]
    return auth(actor["subject"], tenant, actor["roles"])


@pytest.fixture
async def client():
    import httpx

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as c:
        yield c


@pytest.fixture
async def safe_client():
    """Client that returns server errors as responses instead of re-raising them."""
    import httpx

    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as c:
        yield c


@pytest.fixture
def settings():
    return get_settings()


@pytest.fixture
def session_factory():
    return app.state.session_factory


@pytest.fixture
def fresh_key():
    return lambda: f"key-{uuid.uuid4().hex}"
