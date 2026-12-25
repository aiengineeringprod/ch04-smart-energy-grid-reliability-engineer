"""Async engine and session factory.

NullPool is used so that connections are never shared across event loops (tests create
several loops). For a high-throughput deployment switch to the default pool and PgBouncer.

Tenant binding: ``tenant_session`` records the tenant on the session. With FEATURE_RLS=true the
``after_begin`` listener in ``app.db.rls`` runs every transaction as the non-owner role and sets
``app.tenant_id`` with ``SET LOCAL``, so PostgreSQL row-level security filters every query.
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.core.features import get_features
from app.db.rls import install_rls


def make_engine(url: str | None = None):  # type: ignore[no-untyped-def]
    engine = create_async_engine(url or get_settings().database_url, poolclass=NullPool, pool_pre_ping=True)
    install_rls(engine, get_features())
    return engine


def make_session_factory(engine) -> async_sessionmaker[AsyncSession]:  # type: ignore[no-untyped-def]
    return async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


@asynccontextmanager
async def tenant_session(
    factory: async_sessionmaker[AsyncSession], tenant_id: uuid.UUID | str | None = None, *, bypass_rls: bool = False
) -> AsyncIterator[AsyncSession]:
    """Open a session bound to a tenant. ``bypass_rls`` is for trusted maintenance code only (seed, migrations)."""
    async with factory() as session:
        session.info["tenant_id"] = str(tenant_id) if tenant_id is not None else None
        session.info["rls_bypass"] = bypass_rls
        yield session


async def session_scope(factory: async_sessionmaker[AsyncSession]) -> AsyncIterator[AsyncSession]:
    async with factory() as session:
        yield session
