"""LangGraph orchestrator for the primary workflow (PRD section 7).

quality -> context -> forecast -> health -> diagnose -> mitigate -> finalize

Each node is a single agent call. The graph does not decide transitions on its own: every node
asks ``runner.step`` to validate and persist the transition in Postgres first. Pause, cancel and
timeout are honoured between nodes, and the run row holds the state needed to resume.
"""

from __future__ import annotations

import datetime as dt
import json
import logging
import uuid
from collections.abc import Awaitable, Callable
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.asset_health_agent import AssetHealthAgent
from app.agents.incident_diagnosis_agent import IncidentDiagnosisAgent
from app.agents.load_forecast_agent import LoadForecastAgent
from app.agents.mitigation_planner_agent import MitigationPlannerAgent
from app.agents.signal_quality_agent import SignalQualityAgent
from app.core.audit import append_audit
from app.core.config import get_settings
from app.core.security import Principal
from app.db.models import Incident, MitigationProposal, utcnow
from app.db.repositories import feeder_assets, get_feeder
from app.domain.state_machines import NODE_ORDER, NODE_TO_STATUS
from app.embeddings.factory import get_embedder
from app.llm.client import get_llm

log = logging.getLogger("workflow")
NEXT_NODE: dict[str, str | None] = {
    name: (NODE_ORDER[i + 1] if i + 1 < len(NODE_ORDER) else None) for i, name in enumerate(NODE_ORDER)
}


class IncidentState(TypedDict, total=False):
    run_id: str
    tenant_id: str
    subject: str
    roles: list[str]
    feeder_code: str
    as_of: str
    window_hours: int
    correlation_id: str
    next_node: str | None
    halt: str | None
    error: str | None
    quality: dict[str, Any]
    context: dict[str, Any]
    forecast: dict[str, Any] | None
    health: list[dict[str, Any]]
    diagnosis: dict[str, Any]
    proposals: list[dict[str, Any]]
    incident_id: str


Work = Callable[[AsyncSession, IncidentState], Awaitable[dict[str, Any]]]


def principal_of(state: IncidentState) -> Principal:
    return Principal(subject=state["subject"], tenant_id=uuid.UUID(state["tenant_id"]),
                     roles=frozenset(state.get("roles", [])))


async def _quality(session: AsyncSession, state: IncidentState) -> dict[str, Any]:
    principal = principal_of(state)
    feeder = await get_feeder(session, principal.tenant_id, state["feeder_code"])
    assets = await feeder_assets(session, principal.tenant_id, feeder.id)
    as_of = dt.datetime.fromisoformat(state["as_of"])
    report = await SignalQualityAgent().run(session, principal.tenant_id, assets, as_of, state["window_hours"])
    return {"quality": report}


async def _context(session: AsyncSession, state: IncidentState) -> dict[str, Any]:
    principal = principal_of(state)
    feeder = await get_feeder(session, principal.tenant_id, state["feeder_code"])
    assets = await feeder_assets(session, principal.tenant_id, feeder.id)
    return {"context": {
        "feeder_id": str(feeder.id),
        "feeder_code": feeder.code,
        "region": feeder.region,
        "rated_capacity_kw": feeder.rated_capacity_kw,
        "max_transfer_kw": feeder.max_transfer_kw,
        "min_voltage_pu": feeder.min_voltage_pu,
        "topology_version": feeder.topology_version,
        "asset_ids": {a.code: str(a.id) for a in assets},
        "asset_types": {a.code: a.asset_type for a in assets},
    }}


async def _forecast(session: AsyncSession, state: IncidentState) -> dict[str, Any]:
    principal = principal_of(state)
    as_of = dt.datetime.fromisoformat(state["as_of"])
    result = await LoadForecastAgent().run(session, principal, state["feeder_code"], 24, as_of,
                                           run_id=uuid.UUID(state["run_id"]))
    return {"forecast": result}


async def _health(session: AsyncSession, state: IncidentState) -> dict[str, Any]:
    principal = principal_of(state)
    feeder = await get_feeder(session, principal.tenant_id, state["feeder_code"])
    assets = await feeder_assets(session, principal.tenant_id, feeder.id)
    as_of = dt.datetime.fromisoformat(state["as_of"])
    results = await AssetHealthAgent().run(session, principal.tenant_id, assets, as_of,
                                           run_id=uuid.UUID(state["run_id"]))
    return {"health": results}


async def _diagnose(session: AsyncSession, state: IncidentState) -> dict[str, Any]:
    principal = principal_of(state)
    feeder = await get_feeder(session, principal.tenant_id, state["feeder_code"])
    as_of = dt.datetime.fromisoformat(state["as_of"])
    asset_ids = {code: uuid.UUID(v) for code, v in state["context"]["asset_ids"].items()}
    result = await IncidentDiagnosisAgent().run(
        session, principal, feeder, asset_ids, as_of, state["window_hours"],
        quality=state["quality"], forecast=state.get("forecast"), health=state["health"],
        correlation_id=state["correlation_id"],
    )
    return {"diagnosis": result}


async def _mitigate(session: AsyncSession, state: IncidentState) -> dict[str, Any]:
    proposals = MitigationPlannerAgent().run(
        state["diagnosis"]["hypotheses"], state["context"], state.get("forecast"), state["as_of"]
    )
    return {"proposals": proposals}


async def _finalize(session: AsyncSession, state: IncidentState) -> dict[str, Any]:
    principal = principal_of(state)
    feeder = await get_feeder(session, principal.tenant_id, state["feeder_code"])
    run_id = uuid.UUID(state["run_id"])
    as_of = dt.datetime.fromisoformat(state["as_of"])
    diagnosis = state["diagnosis"]
    incident = Incident(
        id=uuid.uuid4(),
        tenant_id=principal.tenant_id,
        run_id=run_id,
        feeder_id=feeder.id,
        as_of=as_of,
        window_start=dt.datetime.fromisoformat(diagnosis["window"]["start"]),
        topology_version=diagnosis["topology_version"],
        status="awaiting_review",
        hypotheses=diagnosis["hypotheses"],
        data_quality=state["quality"],
        narrative=diagnosis["narrative"],
        provenance={
            "workflow_run_id": state["run_id"],
            "agents": ["signal_quality_agent", "load_forecast_agent", "asset_health_agent",
                       "incident_diagnosis_agent", "mitigation_planner_agent"],
            "llm": get_llm().name,
            "embedder": get_embedder(get_settings()).name,
            "topology_version": diagnosis["topology_version"],
            "observation_window": diagnosis["window"],
            "peak_p90_ratio": (state.get("forecast") or {}).get("peak_p90_ratio"),
        },
        created_at=utcnow(),
    )
    session.add(incident)
    await session.flush()
    for p in state.get("proposals", []):
        session.add(MitigationProposal(
            id=uuid.uuid4(), tenant_id=principal.tenant_id, incident_id=incident.id,
            hypothesis_key=p["hypothesis_key"], kind=p["kind"], title=p["title"], description=p["description"],
            asset_code=p["asset_code"], constraints=p["constraints"], risks=p["risks"],
            evidence_refs=p["evidence_refs"], confidence=p["confidence"], uncertainty=p["uncertainty"],
            requires_approval=True, status="proposed", created_at=utcnow(),
        ))
    await append_audit(
        session, tenant_id=principal.tenant_id, actor=principal.subject, action="incident.diagnosed",
        resource_type="incident", resource_id=str(incident.id), policy_decision="allow:incident:diagnose",
        outcome="awaiting_review", correlation_id=state["correlation_id"], incident_id=incident.id,
        details={"run_id": state["run_id"], "top_hypothesis": diagnosis["hypotheses"][0]["key"],
                 "hypotheses": len(diagnosis["hypotheses"])},
    )
    return {"incident_id": str(incident.id)}


WORK: dict[str, Work] = {
    "quality": _quality,
    "context": _context,
    "forecast": _forecast,
    "health": _health,
    "diagnose": _diagnose,
    "mitigate": _mitigate,
    "finalize": _finalize,
}


def _route_entry(state: IncidentState) -> str:
    nxt = state.get("next_node")
    return nxt if nxt in NODE_ORDER else "quality"


def _route_after(state: IncidentState) -> str:
    if state.get("halt"):
        return END
    nxt = state.get("next_node")
    return nxt if nxt in NODE_ORDER else END


def build_graph(factory: async_sessionmaker[AsyncSession], checkpointer=None):  # type: ignore[no-untyped-def]
    from app.workflows.runner import step  # local import avoids a cycle

    graph = StateGraph(IncidentState)
    for name in NODE_ORDER:
        async def node(state: IncidentState, _name: str = name) -> dict[str, Any]:
            return await step(factory, _name, state, WORK[_name])

        graph.add_node(name, node)
    mapping = {n: n for n in NODE_ORDER} | {END: END}
    graph.add_conditional_edges(START, _route_entry, mapping)
    for name in NODE_ORDER:
        graph.add_conditional_edges(name, _route_after, mapping)
    return graph.compile(checkpointer=checkpointer)


__all__ = ["NEXT_NODE", "NODE_TO_STATUS", "IncidentState", "build_graph", "json"]
