"""Real PostgreSQL+pgvector tests for FEATURE_RLS and FEATURE_LANGGRAPH_CHECKPOINTS.

The engines here are built explicitly with Features objects, so the default (flags OFF) app engine is untouched.
"""

from __future__ import annotations

import asyncio
import importlib.util
from pathlib import Path

import pytest
from conftest import NORTH, SOUTH, TEST_URL
from langgraph.errors import NodeCancelledError
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.core.features import load_features
from app.db.models import WorkflowRun
from app.db.rls import TENANT_TABLES, install_rls
from app.db.session import make_session_factory, tenant_session
from app.workflows import incident_graph, runner

pytestmark = pytest.mark.integration

RLS_ON = load_features({"FEATURE_RLS": "true"})
RLS_OFF = load_features({"FEATURE_RLS": "false"})
ALEMBIC_DIR = Path(__file__).resolve().parents[2] / "alembic" / "versions"


def _engine(features):  # type: ignore[no-untyped-def]
    engine = create_async_engine(TEST_URL, poolclass=NullPool)
    install_rls(engine, features)
    return engine


async def _count(factory, tenant, sql: str = "SELECT count(*) FROM telemetry_samples") -> int:  # type: ignore[no-untyped-def]
    async with tenant_session(factory, tenant) as session:
        return int((await session.execute(text(sql))).scalar_one())


async def test_rls_on_tenant_sees_only_its_rows_and_others_see_none():
    engine = _engine(RLS_ON)
    factory = make_session_factory(engine)
    try:
        north = await _count(factory, NORTH)
        south = await _count(factory, SOUTH)
        nobody = await _count(factory, None)
        assert north > 0 and south > 0
        assert nobody == 0
        # Explicit cross-tenant filter under the South binding still returns nothing from North.
        cross = await _count(factory, SOUTH, f"SELECT count(*) FROM telemetry_samples WHERE tenant_id = '{NORTH}'")
        assert cross == 0
    finally:
        await engine.dispose()


async def test_rls_blocks_cross_tenant_writes():
    engine = _engine(RLS_ON)
    factory = make_session_factory(engine)
    try:
        async with tenant_session(factory, SOUTH) as session:
            updated = await session.execute(text(f"UPDATE telemetry_samples SET value = value WHERE tenant_id = '{NORTH}'"))
            assert updated.rowcount == 0
        async with tenant_session(factory, SOUTH) as session:
            with pytest.raises(DBAPIError, match="row-level security"):
                await session.execute(text(
                    "INSERT INTO system_state (tenant_id, emergency_stop, reason, updated_by, updated_at) "
                    f"VALUES ('{NORTH}', false, 'x', 'x', now())"
                ))
    finally:
        await engine.dispose()


async def test_rls_off_keeps_the_owner_view_unchanged():
    engine = _engine(RLS_OFF)
    factory = make_session_factory(engine)
    try:
        assert await _count(factory, None) > 0
    finally:
        await engine.dispose()


async def test_every_tenant_table_has_rls_enabled_and_a_policy():
    engine = _engine(RLS_OFF)
    try:
        async with engine.connect() as conn:
            rows = (await conn.execute(text(
                "SELECT relname, relrowsecurity FROM pg_class WHERE relname = ANY(:names)"
            ), {"names": list(TENANT_TABLES)})).all()
            policies = (await conn.execute(text(
                "SELECT tablename FROM pg_policies WHERE policyname = 'tenant_isolation'"
            ))).scalars().all()
        assert {name for name, enabled in rows if enabled} == set(TENANT_TABLES)
        assert set(TENANT_TABLES) <= set(policies)
    finally:
        await engine.dispose()


async def test_rls_migration_is_idempotent_when_applied_twice():
    spec = importlib.util.spec_from_file_location("rls_migration", ALEMBIC_DIR / "5a1c7e9b2d40_rls_policies.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)

    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    engine = create_async_engine(TEST_URL, poolclass=NullPool)

    def apply_twice(sync_conn):  # type: ignore[no-untyped-def]
        ctx = MigrationContext.configure(sync_conn)
        with Operations.context(ctx):
            module.upgrade()
            module.upgrade()

    try:
        async with engine.begin() as conn:
            await conn.run_sync(apply_twice)
            roles = (await conn.execute(text("SELECT count(*) FROM pg_roles WHERE rolname = 'grid_rls_app'"))).scalar_one()
        assert roles == 1
    finally:
        await engine.dispose()


async def test_workflow_run_is_invisible_without_its_tenant_under_rls():
    engine = _engine(RLS_ON)
    factory = make_session_factory(engine)
    try:
        async with tenant_session(factory, None) as session:
            assert await session.scalar(select(func.count()).select_from(WorkflowRun)) == 0
    finally:
        await engine.dispose()


async def _new_run(factory, feeder: str = "FDR-N1") -> WorkflowRun:  # type: ignore[no-untyped-def]
    import datetime as dt

    from app.core.security import Principal

    principal = Principal(subject="ana.operator@demo.local", tenant_id=NORTH, roles=frozenset({"operator"}))
    as_of = dt.datetime(2026, 12, 24, 12, tzinfo=dt.UTC)
    async with tenant_session(factory, NORTH) as session:
        run = await runner.create_run(session, principal, feeder, as_of, 24, "corr-test", "trace-test")
        await session.commit()
        return run


async def test_checkpointed_run_resumes_from_its_pending_node(monkeypatch):
    from app.workflows.checkpoints import open_checkpointer, thread_config

    features = load_features({"FEATURE_LANGGRAPH_CHECKPOINTS": "true"})
    monkeypatch.setattr(runner, "get_features", lambda: features)
    engine = create_async_engine(TEST_URL, poolclass=NullPool)
    factory = make_session_factory(engine)
    store = await open_checkpointer(TEST_URL)
    try:
        run = await _new_run(factory)
        original = incident_graph.WORK["diagnose"]

        async def interrupted(session, state):  # type: ignore[no-untyped-def]
            # Simulates the process dying inside the diagnose node: BaseException bypasses step()'s handler.
            raise asyncio.CancelledError()

        monkeypatch.setitem(incident_graph.WORK, "diagnose", interrupted)
        # LangGraph reports a node that raised CancelledError as NodeCancelledError.
        with pytest.raises(NodeCancelledError):
            await runner.execute(factory, run.id, NORTH, checkpointer=store.saver)

        graph = incident_graph.build_graph(factory, checkpointer=store.saver)
        snapshot = await graph.aget_state(thread_config(str(run.id)))
        assert snapshot.next == ("diagnose",)

        monkeypatch.setitem(incident_graph.WORK, "diagnose", original)
        finished = await runner.execute(factory, run.id, NORTH, checkpointer=store.saver)
        assert finished.status == "awaiting_review"

        async with tenant_session(factory, NORTH) as session:
            transitions = await runner.transitions(session, run.id)
        per_node = {}
        for t in transitions:
            if t.node and t.to_status not in ("failed", "cancelled", "timed_out"):
                per_node[t.node] = per_node.get(t.node, 0) + 1
        assert per_node == {name: 1 for name in incident_graph.NEXT_NODE}, "each node must run exactly once"
    finally:
        await store.close()
        await engine.dispose()


async def test_checkpoints_flag_off_path_does_not_touch_the_checkpointer(monkeypatch):
    features = load_features({})
    monkeypatch.setattr(runner, "get_features", lambda: features)
    engine = create_async_engine(TEST_URL, poolclass=NullPool)
    factory = make_session_factory(engine)
    try:
        run = await _new_run(factory)
        finished = await runner.execute(factory, run.id, NORTH)
        assert finished.status == "awaiting_review"
    finally:
        await engine.dispose()
