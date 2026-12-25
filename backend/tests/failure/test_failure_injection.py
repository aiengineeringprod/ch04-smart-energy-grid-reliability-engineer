"""Failure injection: adapter timeouts (unknown outcome), adapter rejection, workflow timeout,
node failure, cancellation, pause/resume, and database outage behaviour."""

import uuid

import pytest
from conftest import OPERATOR, SUPERVISOR, headers_for

from app.core.config import get_settings
from app.db.session import make_engine, make_session_factory, tenant_session
from app.workflows import incident_graph

pytestmark = pytest.mark.failure


async def _approved_wo(client):
    inc = (await client.post("/v1/incidents/diagnose", json={"feeder_code": "FDR-N1"}, headers=headers_for(OPERATOR))).json()
    mits = (await client.get(f"/v1/incidents/{inc['id']}/mitigations", headers=headers_for(OPERATOR))).json()
    mit = next(m for m in mits if m["kind"] == "inspection" and m["asset_code"] == "LS-N1-01")
    wo = (await client.post("/v1/work-orders/drafts", json={"mitigation_id": mit["id"]},
                            headers={**headers_for(OPERATOR), "Idempotency-Key": f"f-{uuid.uuid4().hex}"})).json()
    token = (await client.post(f"/v1/approvals/{wo['approval_id']}/decision", json={"decision": "approve"},
                               headers=headers_for(SUPERVISOR))).json()["approval_token"]
    return wo, token


async def test_adapter_timeout_yields_unknown_outcome_and_blocks_blind_retry(client, monkeypatch):
    settings = get_settings()
    wo, token = await _approved_wo(client)
    monkeypatch.setattr(settings, "adapter_fault_mode", "timeout")
    try:
        r = await client.post(f"/v1/work-orders/{wo['id']}/execute", json={"approval_token": token},
                              headers={**headers_for(SUPERVISOR), "Idempotency-Key": f"t-{uuid.uuid4().hex}"})
    finally:
        monkeypatch.setattr(settings, "adapter_fault_mode", "none")
    assert r.status_code == 202
    assert r.json()["status"] == "unknown_outcome"
    retry = await client.post(f"/v1/work-orders/{wo['id']}/execute", json={"approval_token": token},
                              headers={**headers_for(SUPERVISOR), "Idempotency-Key": f"t2-{uuid.uuid4().hex}"})
    assert retry.status_code == 409
    assert retry.json()["code"] == "reconcile_required"


async def test_reconcile_confirms_action_recorded_in_external_ledger(client, monkeypatch):
    settings = get_settings()
    wo, token = await _approved_wo(client)
    monkeypatch.setattr(settings, "adapter_fault_mode", "timeout")
    try:
        await client.post(f"/v1/work-orders/{wo['id']}/execute", json={"approval_token": token},
                          headers={**headers_for(SUPERVISOR), "Idempotency-Key": f"t-{uuid.uuid4().hex}"})
    finally:
        monkeypatch.setattr(settings, "adapter_fault_mode", "none")
    rec = await client.post(f"/v1/work-orders/{wo['id']}/reconcile", headers=headers_for(SUPERVISOR))
    assert rec.status_code == 200
    assert rec.json()["status"] == "succeeded"
    assert rec.json()["detail"].startswith("ack")


async def test_reconcile_of_non_unknown_work_order_is_conflict(client):
    wo, _ = await _approved_wo(client)
    r = await client.post(f"/v1/work-orders/{wo['id']}/reconcile", headers=headers_for(SUPERVISOR))
    assert r.status_code == 409


async def test_adapter_rejection_marks_failed_without_side_effect(client, monkeypatch):
    settings = get_settings()
    wo, token = await _approved_wo(client)
    monkeypatch.setattr(settings, "adapter_fault_mode", "error")
    try:
        r = await client.post(f"/v1/work-orders/{wo['id']}/execute", json={"approval_token": token},
                              headers={**headers_for(SUPERVISOR), "Idempotency-Key": f"e-{uuid.uuid4().hex}"})
    finally:
        monkeypatch.setattr(settings, "adapter_fault_mode", "none")
    assert r.status_code == 200
    assert r.json()["status"] == "failed"
    assert "simulated permanent error" in r.json()["last_error"]


async def test_workflow_timeout_marks_run_timed_out(client, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "workflow_timeout_seconds", 0.0001)
    try:
        r = await client.post("/v1/incidents/diagnose", json={"feeder_code": "FDR-N1"}, headers=headers_for(OPERATOR))
    finally:
        monkeypatch.setattr(settings, "workflow_timeout_seconds", 60.0)
    assert r.status_code == 200
    assert r.json()["status"] == "timed_out"
    assert r.json()["error"] == "workflow timed out"


async def test_node_failure_is_recorded_and_halts_the_graph(client, monkeypatch):
    async def broken(session, state):
        raise RuntimeError("forecast backend unavailable")

    monkeypatch.setitem(incident_graph.WORK, "forecast", broken)
    r = await client.post("/v1/incidents/diagnose", json={"feeder_code": "FDR-N1"}, headers=headers_for(OPERATOR))
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "failed"
    assert body["error"] == "forecast: RuntimeError"
    steps = {s["name"]: s["status"] for s in body["steps"]}
    assert steps["quality"] == "succeeded" and steps["forecast"] != "succeeded"


async def test_pause_resume_completes_run(client):
    r = await client.post("/v1/incidents/diagnose", json={"feeder_code": "FDR-N1", "start_paused": True},
                          headers=headers_for(OPERATOR))
    assert r.status_code == 202
    run = r.json()
    assert run["paused"] is True and run["status"] == "created"
    resumed = await client.post(f"/v1/workflows/{run['id']}/resume", headers=headers_for(OPERATOR))
    assert resumed.status_code == 200
    assert resumed.json()["status"] == "awaiting_review"
    assert resumed.json()["paused"] is False
    again = await client.post(f"/v1/workflows/{run['id']}/resume", headers=headers_for(OPERATOR))
    assert again.status_code == 409


async def test_cancel_while_paused_is_immediate_and_terminal(client):
    run = (await client.post("/v1/incidents/diagnose", json={"feeder_code": "FDR-N1", "start_paused": True},
                             headers=headers_for(OPERATOR))).json()
    cancelled = await client.post(f"/v1/workflows/{run['id']}/cancel", headers=headers_for(OPERATOR))
    assert cancelled.json()["status"] == "cancelled"
    resume = await client.post(f"/v1/workflows/{run['id']}/resume", headers=headers_for(OPERATOR))
    assert resume.status_code == 409


async def test_cancel_requested_before_execution_stops_at_next_node(session_factory):
    import datetime as dt

    from conftest import NORTH

    from app.core.security import Principal
    from app.workflows import runner

    principal = Principal("ana.operator@demo.local", NORTH, frozenset({"operator"}))
    async with tenant_session(session_factory, NORTH) as s:
        run = await runner.create_run(s, principal, "FDR-N1", dt.datetime.now(dt.UTC), 24, "cx", "tx")
        run.cancel_requested = True
        await s.commit()
        run_id = run.id
    result = await runner.execute(session_factory, run_id, NORTH)
    assert result.status == "cancelled"


async def test_database_outage_is_reported_by_readiness(client):
    from app.main import app

    broken = make_session_factory(make_engine("postgresql+asyncpg://grid:x@127.0.0.1:1/none"))
    original = app.state.session_factory
    app.state.session_factory = broken
    try:
        r = await client.get("/v1/health/ready")
    finally:
        app.state.session_factory = original
    assert r.status_code == 503
    assert r.json()["code"] == "not_ready"
    assert "127.0.0.1" not in r.text


async def test_readiness_when_database_healthy(client):
    r = await client.get("/v1/health/ready")
    assert r.status_code == 200
    assert r.json()["status"] == "ready"
