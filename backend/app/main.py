"""FastAPI application factory. Modular monolith: one process, one database, one MCP sidecar."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import make_asgi_app

from app.api import (
    approvals,
    assets,
    audit,
    auth,
    forecasts,
    health,
    incidents,
    ingestion,
    meta,
    ops,
    telemetry,
    work_orders,
    workflows,
)
from app.core.config import get_settings
from app.core.errors import install_error_handlers
from app.core.features import get_features
from app.core.middleware import install_middleware
from app.core.telemetry import configure_logging, configure_tracing
from app.db.session import make_engine, make_session_factory
from app.tools import tool_names  # noqa: F401  (registers the allowlist)

DESCRIPTION = """
Decision-support API for grid reliability engineers. **Demo only, not production-ready.**

* Synthetic telemetry and assets only. No SCADA/OT write path exists.
* Every agent output is a typed schema with evidence references, confidence and provenance.
* Work orders stay drafts until a different supervisor approves; approval tokens are single use.
* Errors use problem+json with a `correlation_id` for log correlation.

Authenticate with `POST /v1/auth/dev-token` (demo issuer), then send `Authorization: Bearer <token>`.
"""

TAGS = [
    {"name": "Health", "description": "Liveness and readiness"},
    {"name": "Auth", "description": "Demo token issuer (disabled in production)"},
    {"name": "Assets", "description": "Feeders, assets, topology and health"},
    {"name": "Telemetry", "description": "Idempotent telemetry batch ingestion"},
    {"name": "Forecasts", "description": "Load forecasts with baseline comparison"},
    {"name": "Incidents", "description": "Diagnosis workflow, hypotheses, mitigation proposals"},
    {"name": "Workflows", "description": "Pause, resume, cancel and inspect durable runs"},
    {"name": "Work orders", "description": "Approval-gated drafts, execution and reconciliation"},
    {"name": "Approvals", "description": "Supervisor approval gate"},
    {"name": "Audit", "description": "Hash-chained immutable audit trail"},
    {"name": "Ingestion and knowledge", "description": "Document ingestion and pgvector search"},
    {"name": "Operations", "description": "Emergency stop and read-only mode"},
    {"name": "Meta", "description": "Tool allowlist"},
]


def create_app() -> FastAPI:
    settings = get_settings()
    features = get_features()
    settings.validate_for_environment(features)
    configure_logging()
    configure_tracing()
    # In production, API docs and metrics are served only when their flags are ON (default OFF -> 404).
    docs_enabled = not settings.is_production or features.expose_docs
    metrics_enabled = not settings.is_production or features.expose_metrics
    app = FastAPI(
        title="Smart Energy Grid Reliability Engineer API",
        version="1.0.0",
        description=DESCRIPTION,
        openapi_tags=TAGS,
        docs_url="/docs" if docs_enabled else None,
        redoc_url="/redoc" if docs_enabled else None,
        openapi_url="/openapi.json" if docs_enabled else None,
        lifespan=_lifespan,
    )
    engine = make_engine()
    app.state.engine = engine
    app.state.session_factory = make_session_factory(engine)
    app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:3004"], allow_methods=["*"], allow_headers=["*"])
    install_error_handlers(app)
    install_middleware(app)
    for module in (health, auth, assets, telemetry, forecasts, incidents, workflows, work_orders, approvals, audit,
                   ingestion, ops, meta):
        app.include_router(module.router)
    if metrics_enabled:
        app.mount("/metrics", make_asgi_app())
    return app


@asynccontextmanager
async def _lifespan(app: FastAPI):  # type: ignore[no-untyped-def]
    store = None
    app.state.checkpointer = None
    if get_features().langgraph_checkpoints:
        from app.workflows.checkpoints import open_checkpointer

        store = await open_checkpointer(get_settings().database_url)
        app.state.checkpointer = store.saver
    try:
        yield
    finally:
        if store is not None:
            await store.close()
        await app.state.engine.dispose()


app = create_app()
