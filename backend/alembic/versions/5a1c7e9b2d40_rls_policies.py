"""Row-level security roles and tenant policies (FEATURE_RLS). Idempotent.

Creates the NOLOGIN role ``grid_rls_app`` (no password is stored in the schema), grants it DML, enables RLS on
every tenant table and creates one tenant_isolation policy per table. Table owners and superusers are not
affected by RLS unless the application switches to this role, which happens only when FEATURE_RLS=true.

Revision ID: 5a1c7e9b2d40
Revises: 28e6304f4d9a
"""

from __future__ import annotations

from alembic import op

revision = "5a1c7e9b2d40"
down_revision = "28e6304f4d9a"
branch_labels = None
depends_on = None

RLS_ROLE = "grid_rls_app"
TENANT_TABLES = (
    "substations", "feeders", "grid_assets", "topology_snapshots", "telemetry_samples", "weather_observations",
    "alarms", "maintenance_records", "forecasts", "risk_assessments", "workflow_runs", "workflow_transitions",
    "incidents", "mitigation_proposals", "work_orders", "work_order_events", "approvals", "adapter_ledger",
    "audit_events", "document_chunks", "ingestion_jobs", "system_state", "idempotency_records",
)
USING = "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"


def upgrade() -> None:
    op.execute(
        f"""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{RLS_ROLE}') THEN
                CREATE ROLE {RLS_ROLE} NOLOGIN;
            END IF;
        END
        $$;
        """
    )
    op.execute(f"GRANT USAGE ON SCHEMA public TO {RLS_ROLE}")
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {RLS_ROLE}")
    op.execute(f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {RLS_ROLE}")
    op.execute(f"ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO {RLS_ROLE}")
    op.execute(
        f"""
        DO $$
        BEGIN
            IF NOT pg_has_role(current_user, '{RLS_ROLE}', 'MEMBER') THEN
                EXECUTE format('GRANT {RLS_ROLE} TO %I', current_user);
            END IF;
        END
        $$;
        """
    )
    for table in TENANT_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {table}")
        op.execute(f"CREATE POLICY tenant_isolation ON {table} USING ({USING}) WITH CHECK ({USING})")


def downgrade() -> None:
    for table in TENANT_TABLES:
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {table}")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
    # The role is left in place: it may own grants or be in use by other databases.
