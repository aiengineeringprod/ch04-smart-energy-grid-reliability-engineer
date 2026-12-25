"""LangGraph PostgreSQL checkpointer (FEATURE_LANGGRAPH_CHECKPOINTS).

The checkpoint tables are created by the Alembic migration ``6b2f0d3c8e11`` (the library's own DDL, recorded
in its version table), so schema changes stay under Alembic. ``setup()`` is still called at start-up and does
nothing when the tables are current.

When the flag is OFF the runner keeps the table-based durability described in docs/build-log.md.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


def libpq_conninfo(database_url: str) -> str:
    """SQLAlchemy asyncpg URL to a libpq/psycopg connection string."""
    return database_url.replace("postgresql+asyncpg://", "postgresql://", 1).replace("postgresql+psycopg://", "postgresql://", 1)


@dataclass
class CheckpointStore:
    saver: Any
    pool: Any

    async def close(self) -> None:
        await self.pool.close()


async def open_checkpointer(database_url: str, max_size: int = 5) -> CheckpointStore:
    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
    from psycopg.rows import dict_row
    from psycopg_pool import AsyncConnectionPool

    pool = AsyncConnectionPool(
        conninfo=libpq_conninfo(database_url),
        max_size=max_size,
        open=False,
        kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
    )
    await pool.open(wait=True, timeout=10)
    saver = AsyncPostgresSaver(pool)
    await saver.setup()
    return CheckpointStore(saver=saver, pool=pool)


def thread_config(run_id: str) -> dict[str, Any]:
    return {"configurable": {"thread_id": run_id}}
