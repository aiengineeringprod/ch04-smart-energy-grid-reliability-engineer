"""Liveness, readiness and Prometheus metrics."""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api.deps import SessionDep
from app.core.errors import problem_response

router = APIRouter(prefix="/v1/health", tags=["Health"])


@router.get("/live", summary="Liveness probe", responses={200: {"description": "Process is up"}})
async def live() -> dict[str, str]:
    return {"status": "ok"}


@router.get(
    "/ready",
    summary="Readiness probe (database and pgvector)",
    responses={200: {"description": "Database reachable and pgvector installed"},
               503: {"description": "Database or pgvector not ready"}},
)
async def ready(session: SessionDep):  # type: ignore[no-untyped-def]
    try:
        await session.execute(text("SELECT 1"))
        ext = await session.scalar(text("SELECT extversion FROM pg_extension WHERE extname = 'vector'"))
    except Exception:  # noqa: BLE001 - readiness must not leak driver details
        return problem_response(None, 503, "not_ready", "Database not ready", "database check failed")
    if not ext:
        return problem_response(None, 503, "not_ready", "pgvector not installed", None)
    return JSONResponse({"status": "ready", "pgvector": ext})
