"""Approval gate: list and decide. A decision is bound to the work order and returns a one-time token."""

from __future__ import annotations

import uuid

from fastapi import APIRouter
from sqlalchemy import func, select

from app.api.deps import (
    COMMON_ERRORS,
    PagingDep,
    PrincipalDep,
    SessionDep,
    correlation_id,
)
from app.core.errors import ProblemError
from app.core.guard import authorize
from app.db.models import Approval
from app.domain.schemas import (
    ApprovalDecisionIn,
    ApprovalDecisionOut,
    ApprovalOut,
    Page,
)
from app.services import work_orders as svc

router = APIRouter(prefix="/v1/approvals", tags=["Approvals"])


def _out(a: Approval) -> ApprovalOut:
    return ApprovalOut(
        id=a.id, work_order_id=a.work_order_id, action=a.action, target_id=a.target_id, params_hash=a.params_hash,
        requested_by=a.requested_by, status=a.status, approver=a.approver, decision_reason=a.decision_reason,  # type: ignore[arg-type]
        expires_at=a.expires_at, consumed=a.consumed_at is not None, created_at=a.created_at,
    )


@router.get("", response_model=Page[ApprovalOut], summary="List approval requests (paged)", responses=COMMON_ERRORS)
async def list_approvals(session: SessionDep, principal: PrincipalDep, paging: PagingDep) -> Page[ApprovalOut]:
    await authorize(session, principal, "approval:read", correlation_id=correlation_id(),
                    resource_type="approval", resource_id="*")
    base = select(Approval).where(Approval.tenant_id == principal.tenant_id)
    total = await session.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = (await session.scalars(base.order_by(Approval.created_at.desc()).limit(paging.limit).offset(paging.offset))).all()
    return Page[ApprovalOut](items=[_out(a) for a in rows], total=int(total), limit=paging.limit, offset=paging.offset)


@router.get("/{approval_id}", response_model=ApprovalOut, summary="Get one approval", responses=COMMON_ERRORS)
async def get_approval(approval_id: uuid.UUID, session: SessionDep, principal: PrincipalDep) -> ApprovalOut:
    await authorize(session, principal, "approval:read", correlation_id=correlation_id(),
                    resource_type="approval", resource_id=str(approval_id))
    a = await session.scalar(select(Approval).where(Approval.id == approval_id, Approval.tenant_id == principal.tenant_id))
    if a is None:
        raise ProblemError(404, "not_found", "Approval not found")
    return _out(a)


@router.post(
    "/{approval_id}/decision",
    response_model=ApprovalDecisionOut,
    summary="Approve or reject a work-order execution request (supervisor)",
    description="Separation of duties: the requester cannot decide. Approval issues a single-use token shown once.",
    responses=COMMON_ERRORS,
)
async def decide(approval_id: uuid.UUID, body: ApprovalDecisionIn, session: SessionDep, principal: PrincipalDep) -> ApprovalDecisionOut:
    await authorize(session, principal, "approval:decide", correlation_id=correlation_id(),
                    resource_type="approval", resource_id=str(approval_id))
    result = await svc.decide_approval(session, principal, approval_id, body.decision, body.reason, correlation_id())
    if result is None:
        raise ProblemError(404, "not_found", "Approval not found")
    approval, token = result
    await session.commit()
    return ApprovalDecisionOut(**_out(approval).model_dump(), approval_token=token)
