"""Incident diagnosis (primary workflow), mitigation proposals and incident reads."""

from __future__ import annotations

import datetime as dt
import uuid

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select

from app.agents.mitigation_planner_agent import MitigationPlannerAgent
from app.api.deps import (
    COMMON_ERRORS,
    PagingDep,
    PrincipalDep,
    SessionDep,
    correlation_id,
    trace_id,
)
from app.api.workflows import run_out
from app.core.errors import ProblemError
from app.core.guard import authorize
from app.db.models import Feeder, Incident, MitigationProposal, utcnow
from app.db.repositories import get_feeder
from app.db.session import tenant_session
from app.domain.schemas import (
    Hypothesis,
    IncidentIn,
    IncidentOut,
    MitigationIn,
    MitigationOut,
    Page,
    WorkflowRunOut,
)
from app.workflows import runner

router = APIRouter(prefix="/v1/incidents", tags=["Incidents"])


def _incident_out(inc: Incident, feeder_code: str) -> IncidentOut:
    return IncidentOut(
        id=inc.id, run_id=inc.run_id, feeder_code=feeder_code, status=inc.status, as_of=inc.as_of,
        window_start=inc.window_start, topology_version=inc.topology_version,
        hypotheses=[Hypothesis(**h) for h in inc.hypotheses], data_quality=inc.data_quality,
        narrative=inc.narrative, provenance=inc.provenance, created_at=inc.created_at,
    )


def _mitigation_out(m: MitigationProposal) -> MitigationOut:
    return MitigationOut(
        id=m.id, incident_id=m.incident_id, hypothesis_key=m.hypothesis_key, kind=m.kind, title=m.title,
        description=m.description, asset_code=m.asset_code, constraints=m.constraints, risks=m.risks,
        evidence_refs=m.evidence_refs, confidence=m.confidence, uncertainty=m.uncertainty,
        requires_approval=m.requires_approval, status=m.status,
    )


@router.post(
    "/diagnose",
    summary="Run the incident diagnosis workflow (LangGraph) for a feeder",
    description="Runs quality -> context -> forecast -> health -> diagnose -> mitigate -> finalize. Returns "
                "201 with the incident (awaiting operator review). With start_paused=true returns 202 with the "
                "paused run; resume it with POST /v1/workflows/{id}/resume.",
    responses={201: {"model": IncidentOut, "description": "Incident created"},
               202: {"model": WorkflowRunOut, "description": "Run created and paused"},
               **COMMON_ERRORS},
    status_code=201,
)
async def diagnose(body: IncidentIn, request: Request, session: SessionDep, principal: PrincipalDep):  # type: ignore[no-untyped-def]
    await authorize(session, principal, "incident:diagnose", correlation_id=correlation_id(),
                    resource_type="feeder", resource_id=body.feeder_code)
    feeder = await get_feeder(session, principal.tenant_id, body.feeder_code)
    if feeder is None:
        raise ProblemError(404, "not_found", "Feeder not found")
    as_of = body.as_of or dt.datetime.now(dt.UTC)
    run = await runner.create_run(session, principal, body.feeder_code, as_of, body.window_hours,
                                  correlation_id(), trace_id(), paused=body.start_paused)
    await session.commit()
    factory = request.app.state.session_factory
    if body.start_paused:
        return JSONResponse(status_code=202, content=run_out(run, []).model_dump(mode="json"))
    run = await runner.execute(factory, run.id, principal.tenant_id, checkpointer=getattr(request.app.state, "checkpointer", None))
    async with tenant_session(factory, principal.tenant_id) as s:
        inc = await s.scalar(select(Incident).where(Incident.run_id == run.id))
        if inc is None:
            transitions = await runner.transitions(s, run.id)
            return JSONResponse(status_code=200, content=run_out(run, transitions).model_dump(mode="json"))
        return JSONResponse(status_code=201, content=_incident_out(inc, body.feeder_code).model_dump(mode="json"))


@router.get("", response_model=Page[IncidentOut], summary="List incidents (paged)", responses=COMMON_ERRORS)
async def list_incidents(session: SessionDep, principal: PrincipalDep, paging: PagingDep) -> Page[IncidentOut]:
    await authorize(session, principal, "incident:read", correlation_id=correlation_id(),
                    resource_type="incident", resource_id="*")
    from sqlalchemy import func

    total = await session.scalar(select(func.count()).select_from(Incident).where(Incident.tenant_id == principal.tenant_id)) or 0
    rows = (await session.execute(
        select(Incident, Feeder.code).join(Feeder, Feeder.id == Incident.feeder_id)
        .where(Incident.tenant_id == principal.tenant_id).order_by(Incident.created_at.desc())
        .limit(paging.limit).offset(paging.offset))).all()
    return Page[IncidentOut](items=[_incident_out(i, code) for i, code in rows], total=int(total),
                             limit=paging.limit, offset=paging.offset)


@router.get("/{incident_id}", response_model=IncidentOut, summary="Get one incident with hypotheses and evidence", responses=COMMON_ERRORS)
async def get_incident(incident_id: uuid.UUID, session: SessionDep, principal: PrincipalDep) -> IncidentOut:
    await authorize(session, principal, "incident:read", correlation_id=correlation_id(),
                    resource_type="incident", resource_id=str(incident_id))
    row = await session.execute(select(Incident, Feeder.code).join(Feeder, Feeder.id == Incident.feeder_id)
                                .where(Incident.id == incident_id, Incident.tenant_id == principal.tenant_id))
    found = row.first()
    if found is None:
        raise ProblemError(404, "not_found", "Incident not found")
    return _incident_out(found[0], found[1])


@router.post(
    "/{incident_id}/mitigations",
    response_model=list[MitigationOut],
    summary="Generate constrained mitigation proposals for an incident (idempotent)",
    description="Runs the Mitigation Planner on the stored hypotheses and persists proposals that do not already "
                "exist. Every proposal requires approval. Control language is rejected, never emitted.",
    responses=COMMON_ERRORS,
)
async def propose_mitigations(incident_id: uuid.UUID, body: MitigationIn, session: SessionDep, principal: PrincipalDep) -> list[MitigationOut]:
    await authorize(session, principal, "mitigation:propose", correlation_id=correlation_id(),
                    resource_type="incident", resource_id=str(incident_id))
    found = await session.execute(select(Incident, Feeder).join(Feeder, Feeder.id == Incident.feeder_id)
                                  .where(Incident.id == incident_id, Incident.tenant_id == principal.tenant_id))
    row = found.first()
    if row is None:
        raise ProblemError(404, "not_found", "Incident not found")
    inc, feeder = row
    hyps = [h for h in inc.hypotheses if not body.hypothesis_key or h["key"] == body.hypothesis_key]
    if body.hypothesis_key and not hyps:
        raise ProblemError(404, "not_found", "Hypothesis not found on this incident")
    constraints = {"max_transfer_kw": feeder.max_transfer_kw, "min_voltage_pu": feeder.min_voltage_pu}
    proposals = MitigationPlannerAgent().run(hyps, constraints, _forecast_for(inc, feeder), inc.as_of.isoformat())
    existing = {(m.hypothesis_key, m.kind, m.title) for m in (await session.scalars(
        select(MitigationProposal).where(MitigationProposal.incident_id == inc.id))).all()}
    for p in proposals:
        key = (p["hypothesis_key"], p["kind"], p["title"])
        if key in existing:
            continue
        session.add(MitigationProposal(
            id=uuid.uuid4(), tenant_id=principal.tenant_id, incident_id=inc.id, hypothesis_key=p["hypothesis_key"],
            kind=p["kind"], title=p["title"], description=p["description"], asset_code=p["asset_code"],
            constraints=p["constraints"], risks=p["risks"], evidence_refs=p["evidence_refs"],
            confidence=p["confidence"], uncertainty=p["uncertainty"], requires_approval=True,
            status="proposed", created_at=utcnow(),
        ))
    await session.commit()
    rows = await session.scalars(select(MitigationProposal).where(MitigationProposal.incident_id == inc.id)
                                 .order_by(MitigationProposal.created_at))
    return [_mitigation_out(m) for m in rows.all() if not body.hypothesis_key or m.hypothesis_key == body.hypothesis_key]


def _forecast_for(inc: Incident, feeder: Feeder) -> dict | None:  # type: ignore[type-arg]
    ratio = inc.provenance.get("peak_p90_ratio")
    if ratio is None:
        return None
    return {"peak_p90_ratio": ratio, "metrics": {"provenance": {"rated_capacity_kw": feeder.rated_capacity_kw}}}


@router.get("/{incident_id}/mitigations", response_model=list[MitigationOut], summary="List mitigation proposals", responses=COMMON_ERRORS)
async def list_mitigations(incident_id: uuid.UUID, session: SessionDep, principal: PrincipalDep) -> list[MitigationOut]:
    await authorize(session, principal, "mitigation:read", correlation_id=correlation_id(),
                    resource_type="incident", resource_id=str(incident_id))
    inc = await session.scalar(select(Incident).where(Incident.id == incident_id, Incident.tenant_id == principal.tenant_id))
    if inc is None:
        raise ProblemError(404, "not_found", "Incident not found")
    rows = await session.scalars(select(MitigationProposal).where(MitigationProposal.incident_id == inc.id)
                                 .order_by(MitigationProposal.created_at))
    return [_mitigation_out(m) for m in rows.all()]
