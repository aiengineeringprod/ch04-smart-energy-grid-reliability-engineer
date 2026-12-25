"""Work orders: approval-gated drafts, execution through the adapter, and reconciliation."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse
from sqlalchemy import func, select

from app.adapters.cmms_adapter import SimulatedCMMSAdapter
from app.agents.work_order_agent import WorkOrderAgent
from app.api.deps import (
    COMMON_ERRORS,
    IdempotencyKeyDep,
    PagingDep,
    PrincipalDep,
    SessionDep,
    correlation_id,
)
from app.core.errors import ProblemError
from app.core.guard import authorize
from app.core.idempotency import run_idempotent
from app.db.models import Approval, WorkOrder, WorkOrderEvent
from app.domain.schemas import (
    ExecuteIn,
    Page,
    ReconcileOut,
    WorkOrderDraftIn,
    WorkOrderOut,
)
from app.services import work_orders as svc

router = APIRouter(prefix="/v1/work-orders", tags=["Work orders"])


async def _out(session, wo: WorkOrder) -> WorkOrderOut:  # type: ignore[no-untyped-def]
    approval = await session.scalar(select(Approval).where(Approval.work_order_id == wo.id).order_by(Approval.created_at.desc()).limit(1))
    return WorkOrderOut(
        id=wo.id, mitigation_id=wo.mitigation_id, incident_id=wo.incident_id, title=wo.title, asset_code=wo.asset_code,
        priority=wo.priority, status=wo.status, ack_ref=wo.ack_ref, last_error=wo.last_error,  # type: ignore[arg-type]
        requested_by=wo.requested_by, approval_id=approval.id if approval else None,
        created_at=wo.created_at, updated_at=wo.updated_at,
    )


@router.post(
    "/drafts",
    summary="Create a DRAFT work order from a mitigation and request approval",
    description="Requires an Idempotency-Key header. The work order stays a draft in pending_approval until a "
                "different supervisor approves it. Nothing is executed by this call.",
    responses={201: {"model": WorkOrderOut, "description": "Draft created, approval requested"}, **COMMON_ERRORS},
    status_code=201,
)
async def create_draft(
    body: WorkOrderDraftIn, session: SessionDep, principal: PrincipalDep,
    key: IdempotencyKeyDep,
) -> JSONResponse:
    await authorize(session, principal, "workorder:draft", correlation_id=correlation_id(),
                    resource_type="mitigation", resource_id=str(body.mitigation_id))

    async def handler():  # type: ignore[no-untyped-def]
        agent = WorkOrderAgent()
        result = await agent.draft(session, principal, body.mitigation_id, body.priority, key, correlation_id())
        return 201, result

    status, payload, _ = await run_idempotent(session, principal.tenant_id, "work_orders.draft", key,
                                              body.model_dump(mode="json"), handler)
    wo_id = uuid.UUID(payload["work_order_id"])
    wo = await session.get(WorkOrder, wo_id)
    return JSONResponse(status_code=status, content=(await _out(session, wo)).model_dump(mode="json"))


@router.get("", response_model=Page[WorkOrderOut], summary="List work orders (paged)", responses=COMMON_ERRORS)
async def list_work_orders(session: SessionDep, principal: PrincipalDep, paging: PagingDep,
                           status: Annotated[str | None, Query(max_length=24)] = None) -> Page[WorkOrderOut]:
    await authorize(session, principal, "workorder:read", correlation_id=correlation_id(),
                    resource_type="work_order", resource_id="*")
    base = select(WorkOrder).where(WorkOrder.tenant_id == principal.tenant_id)
    if status:
        base = base.where(WorkOrder.status == status)
    total = await session.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = (await session.scalars(base.order_by(WorkOrder.created_at.desc()).limit(paging.limit).offset(paging.offset))).all()
    return Page[WorkOrderOut](items=[await _out(session, w) for w in rows], total=int(total),
                              limit=paging.limit, offset=paging.offset)


@router.get("/{work_order_id}", response_model=WorkOrderOut, summary="Get one work order", responses=COMMON_ERRORS)
async def get_work_order(work_order_id: uuid.UUID, session: SessionDep, principal: PrincipalDep) -> WorkOrderOut:
    await authorize(session, principal, "workorder:read", correlation_id=correlation_id(),
                    resource_type="work_order", resource_id=str(work_order_id))
    wo = await session.scalar(select(WorkOrder).where(WorkOrder.id == work_order_id, WorkOrder.tenant_id == principal.tenant_id))
    if wo is None:
        raise ProblemError(404, "not_found", "Work order not found")
    return await _out(session, wo)


@router.get("/{work_order_id}/events", summary="Status history of a work order", responses=COMMON_ERRORS)
async def work_order_events(work_order_id: uuid.UUID, session: SessionDep, principal: PrincipalDep) -> list[dict]:  # type: ignore[type-arg]
    await authorize(session, principal, "workorder:read", correlation_id=correlation_id(),
                    resource_type="work_order", resource_id=str(work_order_id))
    rows = await session.scalars(select(WorkOrderEvent).where(
        WorkOrderEvent.work_order_id == work_order_id, WorkOrderEvent.tenant_id == principal.tenant_id
    ).order_by(WorkOrderEvent.at))
    return [{"from_status": e.from_status, "to_status": e.to_status, "actor": e.actor, "at": e.at.isoformat(),
             "detail": e.detail} for e in rows.all()]


@router.post(
    "/{work_order_id}/execute",
    response_model=WorkOrderOut,
    summary="Execute an APPROVED work order through the maintenance adapter",
    description="Requires Idempotency-Key and the single-use approval token returned to the approver. The token is "
                "bound to the exact work-order parameters and expires. Returns status unknown_outcome when the "
                "adapter times out; reconcile instead of retrying.",
    responses=COMMON_ERRORS,
)
async def execute(work_order_id: uuid.UUID, body: ExecuteIn, request: Request, session: SessionDep,
                  principal: PrincipalDep, key: IdempotencyKeyDep) -> JSONResponse:
    await authorize(session, principal, "workorder:execute", correlation_id=correlation_id(),
                    resource_type="work_order", resource_id=str(work_order_id))

    async def handler():  # type: ignore[no-untyped-def]
        wo = await svc.execute(session, principal, work_order_id, body.approval_token, correlation_id(),
                               adapter=SimulatedCMMSAdapter())
        if wo is None:
            raise ProblemError(404, "not_found", "Work order not found")
        await session.commit()
        return (202 if wo.status == "unknown_outcome" else 200), (await _out(session, wo)).model_dump(mode="json")

    status, payload, _ = await run_idempotent(session, principal.tenant_id, "work_orders.execute", key,
                                              {"work_order_id": str(work_order_id), "token_sha": body.approval_token[-8:]},
                                              handler)
    return JSONResponse(status_code=status, content=payload)


@router.post(
    "/{work_order_id}/reconcile",
    response_model=ReconcileOut,
    summary="Reconcile an UNKNOWN_OUTCOME work order against the adapter ledger",
    description="Never re-submits. Marks succeeded when the external ledger holds the action, otherwise failed.",
    responses=COMMON_ERRORS,
)
async def reconcile(work_order_id: uuid.UUID, session: SessionDep, principal: PrincipalDep) -> ReconcileOut:
    await authorize(session, principal, "workorder:reconcile", correlation_id=correlation_id(),
                    resource_type="work_order", resource_id=str(work_order_id))
    wo = await svc.reconcile(session, principal, work_order_id, correlation_id(), adapter=SimulatedCMMSAdapter())
    if wo is None:
        raise ProblemError(404, "not_found", "Work order not found")
    await session.commit()
    return ReconcileOut(work_order_id=wo.id, status=wo.status, reconciled=True,  # type: ignore[arg-type]
                        detail=wo.last_error or (f"ack {wo.ack_ref}" if wo.ack_ref else "reconciled"))
