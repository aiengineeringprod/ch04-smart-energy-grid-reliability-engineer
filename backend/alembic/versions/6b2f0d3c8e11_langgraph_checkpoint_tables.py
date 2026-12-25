"""LangGraph PostgreSQL checkpoint tables (FEATURE_LANGGRAPH_CHECKPOINTS).

The DDL is taken from the pinned library (``langgraph.checkpoint.postgres.base.MIGRATIONS``), so the schema is the
one the library expects. It is applied here under Alembic, and each library version is recorded in
``checkpoint_migrations``, so a later ``setup()`` call finds nothing to do. Index statements use CONCURRENTLY and
therefore run in an autocommit block.

Checkpoint rows are keyed by workflow run id, not by tenant. They are not row-level-secured. Access is only
possible through the runner, which is why the risk is listed in docs/threat-model.md.

Revision ID: 6b2f0d3c8e11
Revises: 5a1c7e9b2d40
"""

from __future__ import annotations

from langgraph.checkpoint.postgres.base import MIGRATIONS

from alembic import op

revision = "6b2f0d3c8e11"
down_revision = "5a1c7e9b2d40"
branch_labels = None
depends_on = None

TABLES = ("checkpoint_writes", "checkpoint_blobs", "checkpoints", "checkpoint_migrations")


def upgrade() -> None:
    for version, sql in enumerate(MIGRATIONS):
        if "CONCURRENTLY" in sql:
            with op.get_context().autocommit_block():
                op.execute(sql)
        else:
            op.execute(sql)
        op.execute(f"INSERT INTO checkpoint_migrations (v) VALUES ({version}) ON CONFLICT DO NOTHING")


def downgrade() -> None:
    op.execute(f"DROP TABLE IF EXISTS {', '.join(TABLES)} CASCADE")
