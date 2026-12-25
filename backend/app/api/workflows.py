"""Workflow run control: inspect, pause, resume and cancel durable runs."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import COMMON_ERRORS, PrincipalDep, SessionDep, correlation_id
from app.core.errors import ProblemError
from app.core.guard import authorize
from app.db.models import WorkflowRun, WorkflowTransition
from app.domain.schemas import StepOut, TransitionOut, WorkflowRunOut
from app.domain.state_machines import NODE_ORDER, RUN_TERMINAL
from app.workflows import runner

router = APIRouter(prefix="/v1/workflows", tags=["Workflows"])


def run_out(run: WorkflowRun, transitions: list[WorkflowTransition]) -> WorkflowRunOut:
    done = {t.node for t in transitions if t.node and t.to_status not in ("failed", "cancelled", "timed_out")}
    steps = [StepOut(name=n, status=("succeeded" if n in done else ("current" if n == run.next_node else "pending")),
                     started_at=None, finished_at=None) for n in NODE_ORDER]
    for step in steps:
        matching = [t for t in transitions if t.node == step.name]
        if matching:
            step.started_at = matching[0].at
            step.finished_at = matching[-1].at
    return WorkflowRunOut(
        id=run.id, kind=run.kind, status=run.status, current_node=run.current_node, paused=run.paused,  # type: ignore[arg-type]
        cancel_requested=run.cancel_requested, feeder_code=run.feeder_code, steps=steps, error=run.error,
        correlation_id=run.correlation_id, trace_id=run.trace_id, created_at=run.created_at, updated_at=run.updated_at,
    )


async def _get_run(session: AsyncSession, principal, run_id: uuid.UUID) -> WorkflowRun:  # type: ignore[no-untyped-def]
    from sqlalchemy import select

    run = await session.scalar(select(WorkflowRun).where(WorkflowRun.id == run_id, WorkflowRun.tenant_id == principal.tenant_id))
    if run is None:
        raise ProblemError(404, "not_found", "Workflow run not found")
    return run


@router.get("/{run_id}", response_model=WorkflowRunOut, summary="Get a workflow run with node steps", responses=COMMON_ERRORS)
async def get_run(run_id: uuid.UUID, session: SessionDep, principal: PrincipalDep) -> WorkflowRunOut:
    await authorize(session, principal, "incident:read", correlation_id=correlation_id(),
                    resource_type="workflow_run", resource_id=str(run_id))
    run = await _get_run(session, principal, run_id)
    return run_out(run, await runner.transitions(session, run.id))


@router.get("/{run_id}/transitions", response_model=list[TransitionOut], summary="Validated state transitions for a run", responses=COMMON_ERRORS)
async def get_transitions(run_id: uuid.UUID, session: SessionDep, principal: PrincipalDep) -> list[TransitionOut]:
    await authorize(session, principal, "incident:read", correlation_id=correlation_id(),
                    resource_type="workflow_run", resource_id=str(run_id))
    run = await _get_run(session, principal, run_id)
    return [TransitionOut(from_status=t.from_status, to_status=t.to_status, node=t.node, at=t.at, detail=t.detail)
            for t in await runner.transitions(session, run.id)]


@router.post("/{run_id}/pause", response_model=WorkflowRunOut, summary="Pause a run before its next node", responses=COMMON_ERRORS)
async def pause(run_id: uuid.UUID, session: SessionDep, principal: PrincipalDep) -> WorkflowRunOut:
    await authorize(session, principal, "workflow:control", correlation_id=correlation_id(),
                    resource_type="workflow_run", resource_id=str(run_id))
    run = await _get_run(session, principal, run_id)
    run = await runner.pause(session, run)
    return run_out(run, await runner.transitions(session, run.id))


@router.post("/{run_id}/cancel", response_model=WorkflowRunOut, summary="Cancel a run (immediate when paused, else before the next node)", responses=COMMON_ERRORS)
async def cancel(run_id: uuid.UUID, session: SessionDep, principal: PrincipalDep) -> WorkflowRunOut:
    await authorize(session, principal, "workflow:control", correlation_id=correlation_id(),
                    resource_type="workflow_run", resource_id=str(run_id))
    run = await _get_run(session, principal, run_id)
    run = await runner.cancel(session, run)
    return run_out(run, await runner.transitions(session, run.id))


@router.post("/{run_id}/resume", response_model=WorkflowRunOut, summary="Resume a paused run from its next node", responses=COMMON_ERRORS)
async def resume(run_id: uuid.UUID, request: Request, session: SessionDep, principal: PrincipalDep) -> WorkflowRunOut:
    await authorize(session, principal, "workflow:control", correlation_id=correlation_id(),
                    resource_type="workflow_run", resource_id=str(run_id))
    run = await _get_run(session, principal, run_id)
    if run.status in RUN_TERMINAL or run.status == "awaiting_review":
        raise ProblemError(409, "nothing_to_resume", "Workflow run has already finished its graph", run.status)
    run.paused = False
    await session.commit()
    run = await runner.execute(request.app.state.session_factory, run.id, principal.tenant_id,
                             checkpointer=getattr(request.app.state, "checkpointer", None))
    return run_out(run, await runner.transitions(session, run.id))
