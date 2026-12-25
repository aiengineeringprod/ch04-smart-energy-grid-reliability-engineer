"""PostgreSQL row-level security (FEATURE_RLS).

Design:
* Every tenant-scoped table has ``ENABLE ROW LEVEL SECURITY`` and one policy that compares ``tenant_id``
  with ``current_setting('app.tenant_id')``. Without a tenant the setting is empty, so no row matches.
* The superuser or table owner bypasses RLS in PostgreSQL. So when the flag is on, every transaction runs
  ``SET LOCAL ROLE grid_rls_app`` (a NOLOGIN, non-owner role created by the Alembic migration) and sets
  ``app.tenant_id`` with ``set_config(..., true)``, which is transaction-local.
* The migration is idempotent. With the flag off nothing changes for the connection role.
"""

from __future__ import annotations

import uuid

from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from sqlalchemy.orm import Session

from app.core.features import Features

RLS_ROLE = "grid_rls_app"
TENANT_SETTING = "app.tenant_id"
POLICY_NAME = "tenant_isolation"

# Every table with a tenant_id column. The Alembic migration applies the policy to each of them.
TENANT_TABLES: tuple[str, ...] = (
    "substations", "feeders", "grid_assets", "topology_snapshots", "telemetry_samples", "weather_observations",
    "alarms", "maintenance_records", "forecasts", "risk_assessments", "workflow_runs", "workflow_transitions",
    "incidents", "mitigation_proposals", "work_orders", "work_order_events", "approvals", "adapter_ledger",
    "audit_events", "document_chunks", "ingestion_jobs", "system_state", "idempotency_records",
)


def apply_tenant_statements(connection, tenant: str | None) -> None:  # type: ignore[no-untyped-def]
    connection.execute(text(f"SET LOCAL ROLE {RLS_ROLE}"))
    connection.execute(text("SELECT set_config(:name, :value, true)"), {"name": TENANT_SETTING, "value": tenant or ""})


_FEATURES_BY_ENGINE: dict[object, Features] = {}


@event.listens_for(Session, "after_begin")
def _bind_tenant(session, transaction, connection):  # type: ignore[no-untyped-def]
    """Runs at the start of every transaction. Acts only for engines registered with ``install_rls``."""
    features = _FEATURES_BY_ENGINE.get(connection.engine)
    if features is None or not features.rls or session.info.get("rls_bypass"):
        return
    apply_tenant_statements(connection, session.info.get("tenant_id"))


def install_rls(engine: AsyncEngine, features: Features) -> None:
    """Register an engine for per-transaction tenant binding. Inert unless ``features.rls`` is on."""
    _FEATURES_BY_ENGINE[engine.sync_engine] = features


async def bind_tenant_now(session: AsyncSession, tenant_id: uuid.UUID | str | None) -> None:
    """Change the tenant of a session whose transaction has already started."""
    session.info["tenant_id"] = str(tenant_id) if tenant_id is not None else None
    if session.in_transaction():
        connection = await session.connection()
        await connection.run_sync(lambda sync_conn: apply_tenant_statements(sync_conn, session.info["tenant_id"]))
