"""Operations: emergency stop (read-only safe mode) and platform status."""

from __future__ import annotations

import datetime as dt

from fastapi import APIRouter
from sqlalchemy import select

from app.adapters.cmms_adapter import SimulatedCMMSAdapter  # noqa: F401  (adapter is blocked in read-only mode)
from app.api.deps import COMMON_ERRORS, PrincipalDep, SessionDep, correlation_id
from app.core.audit import append_audit
from app.core.config import get_settings
from app.core.guard import authorize
from app.db.models import SystemState, utcnow
from app.domain.schemas import EmergencyStopIn, OpsStatusOut
from app.embeddings.factory import embedding_provider

router = APIRouter(prefix="/v1/ops", tags=["Operations"])


async def _state(session, tenant_id) -> SystemState | None:  # type: ignore[no-untyped-def]
    return await session.scalar(select(SystemState).where(SystemState.tenant_id == tenant_id))


def _status(state: SystemState | None) -> OpsStatusOut:
    settings = get_settings()
    return OpsStatusOut(
        emergency_stop=bool(state and state.emergency_stop),
        read_only=bool(state and state.emergency_stop),
        reason=state.reason if state else "",
        updated_by=state.updated_by if state else "system",
        updated_at=state.updated_at if state else None,
        adapter_fault_mode=settings.adapter_fault_mode,
        embedding_provider=embedding_provider(),
    )


@router.get("/status", response_model=OpsStatusOut, summary="Emergency-stop and read-only status", responses=COMMON_ERRORS)
async def status(session: SessionDep, principal: PrincipalDep) -> OpsStatusOut:
    await authorize(session, principal, "ops:read", correlation_id=correlation_id(),
                    resource_type="ops", resource_id="status")
    return _status(await _state(session, principal.tenant_id))


@router.post(
    "/emergency-stop",
    response_model=OpsStatusOut,
    summary="Engage or release the emergency stop (admin). Engaged = read-only, all mutations blocked",
    description="No path from this platform issues switching, protection or dispatch commands. Engaging the stop "
                "blocks drafts, approvals, execution and ingestion for the tenant.",
    responses=COMMON_ERRORS,
)
async def emergency_stop(body: EmergencyStopIn, session: SessionDep, principal: PrincipalDep) -> OpsStatusOut:
    await authorize(session, principal, "ops:emergency_stop", correlation_id=correlation_id(),
                    resource_type="ops", resource_id="emergency-stop")
    state = await _state(session, principal.tenant_id)
    if state is None:
        state = SystemState(tenant_id=principal.tenant_id, emergency_stop=False, reason="", updated_by="system",
                            updated_at=utcnow())
        session.add(state)
    state.emergency_stop = body.enabled
    state.reason = body.reason
    state.updated_by = principal.subject
    state.updated_at = dt.datetime.now(dt.UTC)
    await append_audit(
        session, tenant_id=principal.tenant_id, actor=principal.subject,
        action="ops.emergency_stop" if body.enabled else "ops.emergency_stop_released",
        resource_type="ops", resource_id="emergency-stop", policy_decision="allow:ops:emergency_stop",
        outcome="read_only" if body.enabled else "normal", correlation_id=correlation_id(),
        details={"reason": body.reason},
    )
    await session.commit()
    return _status(state)
