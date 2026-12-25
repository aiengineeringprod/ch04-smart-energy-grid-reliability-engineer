"""Durable workflow runner: creates runs, executes the LangGraph graph with a timeout, and
persists every node transition. Pause, resume, cancel and timeout are implemented on the run row,
so they survive process restarts (PostgreSQL is the source of truth; PRD section 11)."""

from __future__ import annotations

import asyncio
import datetime as dt
import json
import logging
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.audit import append_audit
from app.core.config import get_settings
from app.core.errors import ProblemError
from app.core.features import get_features
from app.core.security import Principal
from app.core.telemetry import AGENT_TRANSITIONS, WORKFLOW_DURATION
from app.db.models import WorkflowRun, WorkflowTransition, utcnow
from app.db.session import tenant_session
from app.domain.state_machines import (
    NODE_ORDER,
    NODE_TO_STATUS,
    RUN_TERMINAL,
    assert_run_transition,
)

log = logging.getLogger("workflow")
KIND = "incident-diagnosis"


def _jsonable(value: Any) -> Any:
    return json.loads(json.dumps(value, default=str))


def _summary(patch: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in patch.items():
        if isinstance(value, list):
            out[key] = f"{len(value)} items"
        elif isinstance(value, dict):
            out[key] = sorted(value.keys())[:6]
        else:
            out[key] = value if isinstance(value, (str, int, float)) else str(type(value))
    return out


async def _transition(session: AsyncSession, run: WorkflowRun, to: str, node: str | None, detail: dict[str, Any]) -> None:
    if run.status in RUN_TERMINAL:
        raise ProblemError(409, "workflow_terminal", "Workflow run is already terminal", run.status)
    assert_run_transition(run.status, to)
    session.add(WorkflowTransition(id=uuid.uuid4(), tenant_id=run.tenant_id, run_id=run.id, from_status=run.status,
                                   to_status=to, node=node, detail=detail, at=utcnow()))
    AGENT_TRANSITIONS.labels(run.status, to).inc()
    run.status = to
    run.version += 1
    run.updated_at = utcnow()


async def create_run(
    session: AsyncSession,
    principal: Principal,
    feeder_code: str,
    as_of: dt.datetime,
    window_hours: int,
    correlation_id: str,
    trace_id: str,
    paused: bool = False,
) -> WorkflowRun:
    run = WorkflowRun(
        id=uuid.uuid4(),
        tenant_id=principal.tenant_id,
        kind=KIND,
        status="created",
        current_node=None,
        next_node=NODE_ORDER[0],
        state={"window_hours": window_hours},
        paused=paused,
        cancel_requested=False,
        requested_by=principal.subject,
        feeder_code=feeder_code,
        correlation_id=correlation_id,
        trace_id=trace_id,
        version=0,
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    session.add(run)
    await session.flush()
    await append_audit(
        session, tenant_id=principal.tenant_id, actor=principal.subject, action="workflow.created",
        resource_type="workflow_run", resource_id=str(run.id), policy_decision="allow:incident:diagnose",
        outcome="created", correlation_id=correlation_id,
        details={"feeder_code": feeder_code, "as_of": as_of.isoformat(), "paused": paused},
    )
    run.state = {**run.state, "as_of": as_of.isoformat()}
    await session.flush()
    return run


async def step(factory: async_sessionmaker[AsyncSession], name: str, state: dict[str, Any], work) -> dict[str, Any]:  # type: ignore[no-untyped-def]
    """Run one node inside its own transaction. Returns a LangGraph state patch."""
    run_id = uuid.UUID(state["run_id"])
    async with tenant_session(factory, state["tenant_id"]) as session:
        run = await session.get(WorkflowRun, run_id, with_for_update=True)
        if run is None:
            return {"halt": "failed", "error": "run not found", "next_node": None}
        if run.cancel_requested:
            await _transition(session, run, "cancelled", name, {"reason": "cancel_requested"})
            run.next_node = None
            await append_audit(
                session, tenant_id=run.tenant_id, actor=run.requested_by, action="workflow.cancelled",
                resource_type="workflow_run", resource_id=str(run.id), policy_decision="allow:workflow:control",
                outcome="cancelled", correlation_id=run.correlation_id, details={"node": name},
            )
            await session.commit()
            return {"halt": "cancelled", "next_node": None}
        if run.paused:
            return {"halt": "paused", "next_node": name}
        try:
            patch = await work(session, state)
        except Exception as exc:
            await session.rollback()
            log.exception("workflow node failed", extra={"workflow_id": str(run_id), "event": "node_failed"})
            run = await session.get(WorkflowRun, run_id, with_for_update=True)
            if run.status not in RUN_TERMINAL:
                await _transition(session, run, "failed", name, {"error": type(exc).__name__})
            run.error = f"{name}: {type(exc).__name__}"
            run.next_node = None
            await session.commit()
            return {"halt": "failed", "error": run.error, "next_node": None}
        target = NODE_TO_STATUS[name]
        await _transition(session, run, target, name, {"summary": _summary(patch)})
        index = NODE_ORDER.index(name)
        run.current_node = name
        run.next_node = NODE_ORDER[index + 1] if index + 1 < len(NODE_ORDER) else None
        run.state = _jsonable({**(run.state or {}), **patch})
        await session.commit()
    log.info("node completed", extra={"workflow_id": str(run_id), "agent_name": name, "outcome": target})
    return {**patch, "next_node": run.next_node, "halt": None}


async def execute(
    factory: async_sessionmaker[AsyncSession], run_id: uuid.UUID, tenant_id: uuid.UUID, checkpointer=None,  # type: ignore[no-untyped-def]
) -> WorkflowRun:
    """Run or resume a workflow. With FEATURE_LANGGRAPH_CHECKPOINTS the LangGraph checkpoint for the run's thread
    decides the resume point: a pending node in an interrupted run is re-entered from its checkpoint; otherwise the
    graph starts at the run's next node. Without the flag the durable run row alone decides (default)."""
    from app.workflows.checkpoints import thread_config
    from app.workflows.incident_graph import build_graph

    settings = get_settings()
    features = get_features()
    async with tenant_session(factory, tenant_id) as session:
        run = await session.get(WorkflowRun, run_id)
        if run is None:
            raise ProblemError(404, "not_found", "Workflow run not found")
        if run.status in RUN_TERMINAL or run.status == "awaiting_review":
            return run
        state = {
            "run_id": str(run.id),
            "tenant_id": str(run.tenant_id),
            "subject": run.requested_by,
            "roles": ["operator"],
            "feeder_code": run.feeder_code,
            "as_of": run.state["as_of"],
            "window_hours": run.state.get("window_hours", 24),
            "correlation_id": run.correlation_id,
            "next_node": run.next_node,
            **{k: v for k, v in run.state.items() if k not in ("as_of", "window_hours")},
        }
    started = dt.datetime.now(dt.UTC)
    use_checkpoints = features.langgraph_checkpoints
    if use_checkpoints and checkpointer is None:
        raise ProblemError(503, "checkpointer_unavailable", "LangGraph checkpointer is not initialised")
    graph = build_graph(factory, checkpointer=checkpointer if use_checkpoints else None)
    config = thread_config(str(run_id))
    try:
        if use_checkpoints:
            pending = (await graph.aget_state(config)).next
            payload = None if pending else state
            await asyncio.wait_for(graph.ainvoke(payload, config), timeout=settings.workflow_timeout_seconds)
        else:
            await asyncio.wait_for(graph.ainvoke(state), timeout=settings.workflow_timeout_seconds)
    except TimeoutError:
        async with tenant_session(factory, tenant_id) as session:
            run = await session.get(WorkflowRun, run_id, with_for_update=True)
            if run.status not in RUN_TERMINAL:
                await _transition(session, run, "timed_out", run.next_node, {"timeout_s": settings.workflow_timeout_seconds})
                run.error = "workflow timed out"
                run.next_node = None
                await append_audit(
                    session, tenant_id=run.tenant_id, actor=run.requested_by, action="workflow.timed_out",
                    resource_type="workflow_run", resource_id=str(run.id), policy_decision="system",
                    outcome="timed_out", correlation_id=run.correlation_id, details={},
                )
                await session.commit()
    async with tenant_session(factory, tenant_id) as session:
        run = await session.get(WorkflowRun, run_id)
        WORKFLOW_DURATION.labels(KIND, run.status).observe((dt.datetime.now(dt.UTC) - started).total_seconds())
        return run


async def pause(session: AsyncSession, run: WorkflowRun) -> WorkflowRun:
    if run.status in RUN_TERMINAL:
        raise ProblemError(409, "workflow_terminal", "Workflow run is already terminal", run.status)
    run.paused = True
    run.updated_at = utcnow()
    await session.commit()
    return run


async def cancel(session: AsyncSession, run: WorkflowRun) -> WorkflowRun:
    if run.status in RUN_TERMINAL:
        raise ProblemError(409, "workflow_terminal", "Workflow run is already terminal", run.status)
    run.cancel_requested = True
    if run.paused:
        # Nothing is executing, so the cancellation can be recorded now.
        await _transition(session, run, "cancelled", run.next_node, {"reason": "cancelled_while_paused"})
        run.next_node = None
        await append_audit(
            session, tenant_id=run.tenant_id, actor=run.requested_by, action="workflow.cancelled",
            resource_type="workflow_run", resource_id=str(run.id), policy_decision="allow:workflow:control",
            outcome="cancelled", correlation_id=run.correlation_id, details={"node": run.next_node},
        )
    await session.commit()
    return run


async def transitions(session: AsyncSession, run_id: uuid.UUID) -> list[WorkflowTransition]:
    rows = await session.scalars(
        select(WorkflowTransition).where(WorkflowTransition.run_id == run_id).order_by(WorkflowTransition.at)
    )
    return list(rows)
