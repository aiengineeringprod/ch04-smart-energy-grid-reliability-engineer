"""Single choke point for authorization on every mutating path.

Denials are audited and committed before the 403 is raised, so refusals are visible in the
immutable trail (PRD section 12: audit captures policy decision and outcome).
"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import append_audit
from app.core.errors import ProblemError
from app.core.policy import Decision, get_policy_engine
from app.core.security import Principal
from app.core.telemetry import POLICY_DENIALS
from app.db.models import SystemState


async def is_read_only(session: AsyncSession, tenant_id: uuid.UUID) -> bool:
    return bool(await session.scalar(select(SystemState.emergency_stop).where(SystemState.tenant_id == tenant_id)))


async def authorize(
    session: AsyncSession,
    principal: Principal,
    permission: str,
    *,
    correlation_id: str,
    resource_type: str,
    resource_id: str,
) -> Decision:
    read_only = await is_read_only(session, principal.tenant_id)
    decision = get_policy_engine().decide(principal, permission, read_only)
    if not decision.allowed:
        POLICY_DENIALS.labels(decision.rule).inc()
        await append_audit(
            session,
            tenant_id=principal.tenant_id,
            actor=principal.subject,
            action=f"{permission}.denied",
            resource_type=resource_type,
            resource_id=resource_id,
            policy_decision=f"deny:{permission}:{decision.rule}",
            outcome="denied",
            correlation_id=correlation_id,
            details={"reason": decision.reason},
        )
        await session.commit()
        status = 403
        raise ProblemError(status, decision.rule.replace(".", "_"), "Forbidden by policy", decision.reason)
    return decision
