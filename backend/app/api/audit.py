"""Immutable audit trail reads, with hash-chain verification."""

from __future__ import annotations

import uuid

from fastapi import APIRouter
from sqlalchemy import select

from app.api.deps import (
    COMMON_ERRORS,
    PagingDep,
    PrincipalDep,
    SessionDep,
    correlation_id,
)
from app.core.audit import verify_chain
from app.core.guard import authorize
from app.db.models import AuditEvent
from app.domain.schemas import AuditEventOut, AuditIncidentOut, Page

router = APIRouter(prefix="/v1/audit", tags=["Audit"])


def _event(e: AuditEvent) -> AuditEventOut:
    return AuditEventOut(id=e.id, actor=e.actor, action=e.action, resource_type=e.resource_type, resource_id=e.resource_id,
                         policy_decision=e.policy_decision, approval_id=e.approval_id, outcome=e.outcome,
                         correlation_id=e.correlation_id, details=e.details, prev_hash=e.prev_hash, hash=e.hash,
                         created_at=e.created_at)


@router.get("/incidents/{incident_id}", response_model=AuditIncidentOut, summary="Audit trail for one incident with chain verification", responses=COMMON_ERRORS)
async def incident_audit(incident_id: uuid.UUID, session: SessionDep, principal: PrincipalDep) -> AuditIncidentOut:
    await authorize(session, principal, "audit:read", correlation_id=correlation_id(),
                    resource_type="incident", resource_id=str(incident_id))
    rows = (await session.scalars(select(AuditEvent).where(
        AuditEvent.tenant_id == principal.tenant_id, AuditEvent.incident_id == incident_id
    ).order_by(AuditEvent.id))).all()
    chain = (await session.scalars(select(AuditEvent).where(AuditEvent.tenant_id == principal.tenant_id).order_by(AuditEvent.id))).all()
    return AuditIncidentOut(incident_id=incident_id, chain_valid=verify_chain(chain), events=[_event(e) for e in rows])


@router.get("/events", response_model=Page[AuditEventOut], summary="Tenant audit events (paged)", responses=COMMON_ERRORS)
async def events(session: SessionDep, principal: PrincipalDep, paging: PagingDep) -> Page[AuditEventOut]:
    from sqlalchemy import func

    await authorize(session, principal, "audit:read", correlation_id=correlation_id(),
                    resource_type="audit", resource_id="*")
    base = select(AuditEvent).where(AuditEvent.tenant_id == principal.tenant_id)
    total = await session.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = (await session.scalars(base.order_by(AuditEvent.id.desc()).limit(paging.limit).offset(paging.offset))).all()
    return Page[AuditEventOut](items=[_event(e) for e in rows], total=int(total), limit=paging.limit, offset=paging.offset)
