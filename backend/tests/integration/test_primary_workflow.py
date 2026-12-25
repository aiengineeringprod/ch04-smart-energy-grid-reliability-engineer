"""Primary workflow against the real PostgreSQL+pgvector database (PRD section 7)."""

import uuid

import pytest
from conftest import NORTH, OPERATOR, SOUTH, SUPERVISOR, headers_for
from sqlalchemy import select

from app.db.models import WorkOrder
from app.db.session import tenant_session

pytestmark = pytest.mark.integration


async def _diagnose(client, feeder="FDR-N1", tenant=NORTH):
    return await client.post("/v1/incidents/diagnose", json={"feeder_code": feeder},
                             headers=headers_for(OPERATOR, tenant))


async def _draft(client, mitigation_id, key=None):
    return await client.post("/v1/work-orders/drafts", json={"mitigation_id": mitigation_id, "priority": "routine"},
                             headers={**headers_for(OPERATOR), "Idempotency-Key": key or f"draft-{uuid.uuid4().hex}"})


async def _mitigation(client, incident_id, kind="inspection", asset="TX-N1-01"):
    rows = (await client.get(f"/v1/incidents/{incident_id}/mitigations", headers=headers_for(OPERATOR))).json()
    return next(m for m in rows if m["kind"] == kind and m["asset_code"] == asset)


async def test_primary_workflow_end_to_end(client):
    r = await _diagnose(client)
    assert r.status_code == 201
    inc = r.json()
    assert inc["status"] == "awaiting_review"
    assert inc["topology_version"] == 3
    keys = {h["key"] for h in inc["hypotheses"]}
    assert {"thermal_stress", "line_fault_weather", "telemetry_quality"} <= keys
    ranks = [h["rank"] for h in inc["hypotheses"]]
    assert ranks == sorted(ranks)
    for h in inc["hypotheses"]:
        assert h["evidence"], "every hypothesis links evidence"
        assert h["topology_version"] == 3
        assert "start" in h["observation_window"] and "end" in h["observation_window"]
    assert inc["provenance"]["workflow_run_id"]

    mit = await _mitigation(client, inc["id"])
    assert mit["requires_approval"] is True and mit["status"] == "proposed"
    draft = await _draft(client, mit["id"])
    assert draft.status_code == 201
    wo = draft.json()
    assert wo["status"] == "pending_approval"
    assert wo["approval_id"]

    dec = await client.post(f"/v1/approvals/{wo['approval_id']}/decision",
                            json={"decision": "approve", "reason": "inspection justified"}, headers=headers_for(SUPERVISOR))
    assert dec.status_code == 200
    token = dec.json()["approval_token"]
    assert token

    ex = await client.post(f"/v1/work-orders/{wo['id']}/execute", json={"approval_token": token},
                           headers={**headers_for(SUPERVISOR), "Idempotency-Key": f"exec-{uuid.uuid4().hex}"})
    assert ex.status_code == 200
    assert ex.json()["status"] == "succeeded"
    assert ex.json()["ack_ref"].startswith("CMMS-")

    audit = await client.get(f"/v1/audit/incidents/{inc['id']}", headers=headers_for(SUPERVISOR))
    body = audit.json()
    assert body["chain_valid"] is True
    actions = [e["action"] for e in body["events"]]
    assert "incident.diagnosed" in actions and "approval.approve" in actions and "work_order.execute" in actions


async def test_workflow_run_exposes_steps_and_validated_transitions(client):
    inc = (await _diagnose(client)).json()
    run_id = inc["run_id"]
    run = (await client.get(f"/v1/workflows/{run_id}", headers=headers_for(OPERATOR))).json()
    assert run["status"] == "awaiting_review"
    assert [s["status"] for s in run["steps"]] == ["succeeded"] * 7
    trans = (await client.get(f"/v1/workflows/{run_id}/transitions", headers=headers_for(OPERATOR))).json()
    assert [t["to_status"] for t in trans] == [
        "quality_checked", "context_loaded", "forecast_ready", "health_scored",
        "diagnosed", "mitigations_proposed", "awaiting_review",
    ]


async def test_diagnosis_triage_matches_golden_labels(client):
    """Golden scenario labels for the synthetic fixtures (precision and recall on hypothesis keys)."""
    golden = {
        "FDR-N1": {"thermal_stress", "line_fault_weather", "telemetry_quality"},
        "FDR-S1": set(),
    }
    tp = fp = fn = 0
    for feeder, expected in golden.items():
        tenant = NORTH if feeder == "FDR-N1" else SOUTH
        r = await _diagnose(client, feeder=feeder, tenant=tenant)
        assert r.status_code == 201, r.text
        predicted = {h["key"] for h in r.json()["hypotheses"]} & {"thermal_stress", "line_fault_weather", "telemetry_quality"}
        tp += len(predicted & expected)
        fp += len(predicted - expected)
        fn += len(expected - predicted)
    precision = tp / (tp + fp) if tp + fp else 1.0
    recall = tp / (tp + fn) if tp + fn else 1.0
    print(f"\nEVAL triage precision={precision:.2f} recall={recall:.2f} tp={tp} fp={fp} fn={fn}")
    assert recall == 1.0
    assert precision == 1.0


async def test_mitigation_endpoint_is_idempotent(client):
    inc = (await _diagnose(client)).json()
    first = (await client.post(f"/v1/incidents/{inc['id']}/mitigations", json={}, headers=headers_for(OPERATOR))).json()
    second = (await client.post(f"/v1/incidents/{inc['id']}/mitigations", json={}, headers=headers_for(OPERATOR))).json()
    assert len(first) == len(second)
    assert {m["id"] for m in first} == {m["id"] for m in second}


async def test_incident_list_and_get(client):
    inc = (await _diagnose(client)).json()
    got = (await client.get(f"/v1/incidents/{inc['id']}", headers=headers_for(OPERATOR))).json()
    assert got["id"] == inc["id"]
    listing = (await client.get("/v1/incidents?limit=5", headers=headers_for(OPERATOR))).json()
    assert listing["limit"] == 5 and listing["total"] >= 1
    assert any(i["id"] == inc["id"] for i in listing["items"])


async def test_work_order_list_filter_and_events(client):
    inc = (await _diagnose(client)).json()
    mit = await _mitigation(client, inc["id"], kind="maintenance_window")
    wo = (await _draft(client, mit["id"])).json()
    listing = (await client.get("/v1/work-orders?status=pending_approval", headers=headers_for(OPERATOR))).json()
    assert any(w["id"] == wo["id"] for w in listing["items"])
    events = (await client.get(f"/v1/work-orders/{wo['id']}/events", headers=headers_for(OPERATOR))).json()
    assert [e["to_status"] for e in events] == ["draft", "pending_approval"]
    approvals = (await client.get("/v1/approvals", headers=headers_for(SUPERVISOR))).json()
    assert approvals["total"] >= 1
    single = (await client.get(f"/v1/approvals/{wo['approval_id']}", headers=headers_for(SUPERVISOR))).json()
    assert single["status"] == "pending" and single["consumed"] is False


async def test_draft_persists_work_order_row(client, session_factory):
    inc = (await _diagnose(client)).json()
    mit = await _mitigation(client, inc["id"], kind="inspection", asset="LS-N1-01")
    wo = (await _draft(client, mit["id"])).json()
    async with tenant_session(session_factory, NORTH) as s:
        row = await s.scalar(select(WorkOrder).where(WorkOrder.id == uuid.UUID(wo["id"])))
        assert row.status == "pending_approval"
        assert row.params_hash and len(row.params_hash) == 64
        assert row.payload["hypothesis_key"]
