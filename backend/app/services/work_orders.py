"""Approval-gated work orders.

Lifecycle: draft -> pending_approval -> approved -> executing -> succeeded | failed | unknown_outcome.
An Approval is bound to the exact action, target and parameters (params_hash), expires, requires a
different approver than the requester, and its token is single use. Unknown outcomes are reconciled
against the adapter ledger and never blindly retried.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import secrets
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.cmms_adapter import (
    AdapterRejected,
    AdapterTimeout,
    SimulatedCMMSAdapter,
)
from app.core.audit import append_audit
from app.core.config import get_settings
from app.core.errors import ProblemError
from app.core.security import Principal
from app.core.telemetry import APPROVALS, TOOL_FAILURES, UNKNOWN_OUTCOMES
from app.db.models import (
    Approval,
    Incident,
    MitigationProposal,
    WorkOrder,
    WorkOrderEvent,
    utcnow,
)
from app.domain.state_machines import assert_work_order_transition

ACTION = "work_order.execute"


def params_hash(work_order: WorkOrder) -> str:
    binding = {
        "action": ACTION,
        "target_id": str(work_order.id),
        "asset_code": work_order.asset_code,
        "payload": work_order.payload,
        "priority": work_order.priority,
    }
    return hashlib.sha256(json.dumps(binding, sort_keys=True, default=str).encode()).hexdigest()


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def _transition(session: AsyncSession, wo: WorkOrder, to: str, actor: str, detail: dict[str, Any] | None = None) -> None:
    assert_work_order_transition(wo.status, to)
    session.add(WorkOrderEvent(id=uuid.uuid4(), tenant_id=wo.tenant_id, work_order_id=wo.id, from_status=wo.status,
                               to_status=to, actor=actor, detail=detail or {}, at=utcnow()))
    wo.status = to
    wo.version += 1
    wo.updated_at = utcnow()


async def create_draft(
    session: AsyncSession,
    principal: Principal,
    mitigation_id: uuid.UUID,
    priority: str,
    idempotency_key: str,
    correlation_id: str,
) -> WorkOrder | None:
    mitigation = await session.scalar(
        select(MitigationProposal).where(
            MitigationProposal.id == mitigation_id, MitigationProposal.tenant_id == principal.tenant_id
        )
    )
    if mitigation is None:
        return None
    incident = await session.get(Incident, mitigation.incident_id)
    payload = {
        "mitigation_kind": mitigation.kind,
        "description": mitigation.description,
        "constraints": mitigation.constraints,
        "risks": mitigation.risks,
        "evidence_refs": mitigation.evidence_refs,
        "incident_id": str(mitigation.incident_id),
        "hypothesis_key": mitigation.hypothesis_key,
        "confidence": mitigation.confidence,
        "uncertainty": mitigation.uncertainty,
        "topology_version": incident.topology_version if incident else None,
    }
    wo = WorkOrder(
        id=uuid.uuid4(),
        tenant_id=principal.tenant_id,
        mitigation_id=mitigation.id,
        incident_id=mitigation.incident_id,
        asset_code=mitigation.asset_code,
        title=f"[{priority}] {mitigation.title}"[:200],
        priority=priority,
        status="draft",
        payload=payload,
        params_hash="",
        requested_by=principal.subject,
        idempotency_key=idempotency_key,
        version=0,
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    wo.params_hash = params_hash(wo)
    session.add(wo)
    await session.flush()
    session.add(WorkOrderEvent(id=uuid.uuid4(), tenant_id=wo.tenant_id, work_order_id=wo.id, from_status="",
                               to_status="draft", actor=principal.subject, detail={}, at=utcnow()))
    await _transition(session, wo, "pending_approval", principal.subject, {"reason": "approval_required"})
    settings = get_settings()
    approval = Approval(
        id=uuid.uuid4(),
        tenant_id=principal.tenant_id,
        work_order_id=wo.id,
        action=ACTION,
        target_id=str(wo.id),
        params_hash=wo.params_hash,
        requested_by=principal.subject,
        status="pending",
        expires_at=utcnow() + dt.timedelta(minutes=settings.approval_ttl_minutes),
        created_at=utcnow(),
    )
    session.add(approval)
    await append_audit(
        session, tenant_id=principal.tenant_id, actor=principal.subject, action="work_order.draft_created",
        resource_type="work_order", resource_id=str(wo.id), policy_decision="allow:workorder:draft",
        outcome="pending_approval", correlation_id=correlation_id, approval_id=approval.id,
        incident_id=wo.incident_id, details={"mitigation_id": str(mitigation.id), "priority": priority},
    )
    await session.flush()
    return wo


async def decide_approval(
    session: AsyncSession,
    principal: Principal,
    approval_id: uuid.UUID,
    decision: str,
    reason: str,
    correlation_id: str,
) -> tuple[Approval, str | None] | None:
    approval = await session.scalar(
        select(Approval).where(Approval.id == approval_id, Approval.tenant_id == principal.tenant_id)
    )
    if approval is None:
        return None
    now = utcnow()
    if approval.status != "pending":
        raise ProblemError(409, "approval_not_pending", "Approval is not pending", approval.status)
    if approval.expires_at <= now:
        approval.status = "expired"
        await session.commit()
        raise ProblemError(409, "approval_expired", "Approval expired; create a new draft")
    if principal.subject == approval.requested_by:
        raise ProblemError(403, "separation_of_duties", "Requester cannot approve their own request")
    wo = await session.get(WorkOrder, approval.work_order_id)
    token: str | None = None
    approval.approver = principal.subject
    approval.decision_reason = reason
    approval.decided_at = now
    if decision == "approve":
        if params_hash(wo) != approval.params_hash:
            raise ProblemError(409, "approval_binding_mismatch", "Work order changed after the approval was requested")
        token = secrets.token_urlsafe(32)
        approval.token_hash = token_hash(token)
        approval.status = "approved"
        await _transition(session, wo, "approved", principal.subject, {"approval_id": str(approval.id)})
    else:
        approval.status = "rejected"
        await _transition(session, wo, "rejected", principal.subject, {"reason": reason})
    APPROVALS.labels(decision).inc()
    await append_audit(
        session, tenant_id=principal.tenant_id, actor=principal.subject, action=f"approval.{decision}",
        resource_type="approval", resource_id=str(approval.id), policy_decision="allow:approval:decide",
        outcome=approval.status, correlation_id=correlation_id, approval_id=approval.id,
        incident_id=wo.incident_id, details={"requested_by": approval.requested_by, "reason": reason},
    )
    await session.flush()
    return approval, token


async def execute(
    session: AsyncSession,
    principal: Principal,
    work_order_id: uuid.UUID,
    approval_token: str,
    correlation_id: str,
    adapter: SimulatedCMMSAdapter | None = None,
) -> WorkOrder | None:
    wo = await session.scalar(select(WorkOrder).where(WorkOrder.id == work_order_id, WorkOrder.tenant_id == principal.tenant_id))
    if wo is None:
        return None
    if wo.status == "unknown_outcome":
        raise ProblemError(409, "reconcile_required", "Outcome unknown; reconcile before any further action")
    if wo.status != "approved":
        raise ProblemError(409, "not_approved", "Work order is not approved", wo.status)
    approval = await session.scalar(
        select(Approval).where(
            Approval.work_order_id == wo.id, Approval.tenant_id == principal.tenant_id, Approval.status == "approved"
        ).order_by(Approval.decided_at.desc()).limit(1)
    )
    if approval is None or approval.consumed_at is not None:
        raise ProblemError(403, "approval_consumed", "No unused approval for this work order")
    if approval.token_hash != token_hash(approval_token):
        raise ProblemError(403, "approval_token_invalid", "Approval token does not match")
    if approval.expires_at <= utcnow():
        raise ProblemError(403, "approval_expired", "Approval expired before execution")
    if approval.params_hash != params_hash(wo):
        raise ProblemError(409, "approval_binding_mismatch", "Action parameters differ from the approved action")
    if principal.subject == approval.requested_by:
        raise ProblemError(403, "separation_of_duties", "Requester cannot execute their own approved action")

    approval.consumed_at = utcnow()  # single use, even if the adapter fails
    idem = f"wo:{wo.id}:{approval.id}"
    await _transition(session, wo, "executing", principal.subject, {"approval_id": str(approval.id)})
    adapter = adapter or SimulatedCMMSAdapter()
    try:
        wo.ack_ref = await adapter.submit(session, principal.tenant_id, wo.id, idem)
        await _transition(session, wo, "succeeded", principal.subject, {"ack_ref": wo.ack_ref})
        outcome = "succeeded"
    except AdapterTimeout as exc:
        UNKNOWN_OUTCOMES.labels(adapter.name).inc()
        TOOL_FAILURES.labels("work_order_adapter", "timeout").inc()
        wo.last_error = "timeout: outcome unknown, reconciliation required"
        await _transition(session, wo, "unknown_outcome", principal.subject, {"error": type(exc).__name__})
        outcome = "unknown_outcome"
    except AdapterRejected as exc:
        TOOL_FAILURES.labels("work_order_adapter", "rejected").inc()
        wo.last_error = str(exc)[:300]
        await _transition(session, wo, "failed", principal.subject, {"error": type(exc).__name__})
        outcome = "failed"
    await append_audit(
        session, tenant_id=principal.tenant_id, actor=principal.subject, action="work_order.execute",
        resource_type="work_order", resource_id=str(wo.id), policy_decision="allow:workorder:execute",
        outcome=outcome, correlation_id=correlation_id, approval_id=approval.id, incident_id=wo.incident_id,
        details={"ack_ref": wo.ack_ref, "adapter": adapter.name},
    )
    await session.flush()
    return wo


async def reconcile(
    session: AsyncSession,
    principal: Principal,
    work_order_id: uuid.UUID,
    correlation_id: str,
    adapter: SimulatedCMMSAdapter | None = None,
) -> WorkOrder | None:
    wo = await session.scalar(select(WorkOrder).where(WorkOrder.id == work_order_id, WorkOrder.tenant_id == principal.tenant_id))
    if wo is None:
        return None
    if wo.status != "unknown_outcome":
        raise ProblemError(409, "not_unknown", "Only unknown-outcome work orders can be reconciled", wo.status)
    adapter = adapter or SimulatedCMMSAdapter()
    approval = await session.scalar(
        select(Approval).where(Approval.work_order_id == wo.id, Approval.tenant_id == principal.tenant_id)
        .order_by(Approval.decided_at.desc()).limit(1)
    )
    idem = f"wo:{wo.id}:{approval.id}" if approval else ""
    ack = await adapter.lookup(session, principal.tenant_id, idem) if idem else None
    if ack:
        wo.ack_ref = ack
        wo.last_error = None
        await _transition(session, wo, "succeeded", principal.subject, {"reconciled": True, "ack_ref": ack})
        detail = "external ledger confirms the action; marked succeeded"
    else:
        wo.last_error = "reconciled: no external record; not retried automatically"
        await _transition(session, wo, "failed", principal.subject, {"reconciled": True})
        detail = "no external record found; marked failed. Re-submission needs a new approval"
    await append_audit(
        session, tenant_id=principal.tenant_id, actor=principal.subject, action="work_order.reconcile",
        resource_type="work_order", resource_id=str(wo.id), policy_decision="allow:workorder:reconcile",
        outcome=wo.status, correlation_id=correlation_id, incident_id=wo.incident_id, details={"detail": detail},
    )
    await session.flush()
    return wo
