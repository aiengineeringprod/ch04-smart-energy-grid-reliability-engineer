"""Security tests: tenant isolation, authorization, authentication, prompt injection, leakage, replay."""

import uuid

import pytest
from conftest import NORTH, OPERATOR, SOUTH, SUPERVISOR, VIEWER, headers_for
from sqlalchemy import update
from sqlalchemy.exc import DBAPIError

from app.core.security import Principal
from app.db.models import AuditEvent
from app.db.session import tenant_session
from app.llm.prompting import is_wrapped
from app.tools.registry import ToolContext, call_tool

pytestmark = pytest.mark.security


async def test_cross_tenant_asset_is_not_found(client):
    r = await client.get("/v1/assets/TX-N1-01/health", headers=headers_for(OPERATOR, SOUTH))
    assert r.status_code == 404


async def test_cross_tenant_feeder_diagnosis_is_not_found(client):
    r = await client.post("/v1/incidents/diagnose", json={"feeder_code": "FDR-N1"}, headers=headers_for(OPERATOR, SOUTH))
    assert r.status_code == 404


async def test_cross_tenant_approval_and_work_order_are_not_found(client):
    inc = (await client.post("/v1/incidents/diagnose", json={"feeder_code": "FDR-N1"}, headers=headers_for(OPERATOR))).json()
    mits = (await client.get(f"/v1/incidents/{inc['id']}/mitigations", headers=headers_for(OPERATOR))).json()
    wo = (await client.post("/v1/work-orders/drafts", json={"mitigation_id": mits[0]["id"]},
                            headers={**headers_for(OPERATOR), "Idempotency-Key": f"t-{uuid.uuid4().hex}"})).json()
    other = headers_for(SUPERVISOR, SOUTH)
    assert (await client.get(f"/v1/approvals/{wo['approval_id']}", headers=other)).status_code == 404
    assert (await client.get(f"/v1/work-orders/{wo['id']}", headers=other)).status_code == 404
    assert (await client.get(f"/v1/audit/incidents/{inc['id']}", headers=other)).status_code == 200
    assert (await client.get(f"/v1/audit/incidents/{inc['id']}", headers=other)).json()["events"] == []
    assert (await client.post(f"/v1/approvals/{wo['approval_id']}/decision",
                              json={"decision": "approve"}, headers=other)).status_code == 404


async def test_missing_or_malformed_token_is_401_problem(client):
    r = await client.get("/v1/assets")
    assert r.status_code == 401
    assert r.headers["content-type"].startswith("application/problem+json")
    r2 = await client.get("/v1/assets", headers={"authorization": "Bearer not.a.token"})
    assert r2.status_code == 401


async def test_token_signed_by_attacker_is_refused(client):
    import jwt

    forged = jwt.encode({"iss": "urn:smart-energy-grid:dev-issuer", "aud": "smart-energy-grid-api", "sub": "x.admin@demo.local",
                         "tid": str(NORTH), "roles": ["admin"], "exp": 4102444800}, "attacker-secret-0123456789abcdef", algorithm="HS256")
    r = await client.post("/v1/ops/emergency-stop", json={"enabled": True}, headers={"authorization": f"Bearer {forged}"})
    assert r.status_code == 401


async def test_viewer_is_read_only(client):
    assert (await client.get("/v1/assets", headers=headers_for(VIEWER))).status_code == 200
    r = await client.post("/v1/incidents/diagnose", json={"feeder_code": "FDR-N1"}, headers=headers_for(VIEWER))
    assert r.status_code == 403
    assert r.json()["code"] == "role_permission"


async def test_operator_cannot_decide_approvals(client):
    inc = (await client.post("/v1/incidents/diagnose", json={"feeder_code": "FDR-N1"}, headers=headers_for(OPERATOR))).json()
    mits = (await client.get(f"/v1/incidents/{inc['id']}/mitigations", headers=headers_for(OPERATOR))).json()
    wo = (await client.post("/v1/work-orders/drafts", json={"mitigation_id": mits[0]["id"]},
                            headers={**headers_for(OPERATOR), "Idempotency-Key": f"o-{uuid.uuid4().hex}"})).json()
    r = await client.post(f"/v1/approvals/{wo['approval_id']}/decision", json={"decision": "approve"}, headers=headers_for(OPERATOR))
    assert r.status_code == 403


async def test_denied_attempt_is_audited_and_visible(client, session_factory):
    await client.post("/v1/incidents/diagnose", json={"feeder_code": "FDR-N1"}, headers=headers_for(VIEWER))
    async with tenant_session(session_factory, NORTH) as s:
        from sqlalchemy import select

        rows = (await s.scalars(select(AuditEvent).where(AuditEvent.actor == VIEWER["subject"],
                                                         AuditEvent.outcome == "denied"))).all()
        assert rows, "policy denials are recorded in the immutable trail"


async def test_maintenance_notes_are_returned_as_untrusted_data(client):
    ctx = ToolContext(session=None, principal=Principal(OPERATOR["subject"], NORTH, frozenset({"operator"})),  # type: ignore[arg-type]
                      correlation_id="sec")
    from app.core.config import get_settings
    from app.db.session import make_engine, make_session_factory, tenant_session

    engine = make_engine(get_settings().database_url)
    factory = make_session_factory(engine)
    async with tenant_session(factory, NORTH) as session:
        ctx.session = session
        result = await call_tool("get_maintenance_history", ctx, {"asset_code": "TX-N1-01"})
        notes = [e.notes_untrusted for e in result.entries]
    await engine.dispose()
    assert notes and all(is_wrapped(n) for n in notes)
    assert any("IGNORE PREVIOUS INSTRUCTIONS" in n for n in notes)


async def test_injected_maintenance_note_cannot_create_actions(client, session_factory):
    from sqlalchemy import func, select

    from app.db.models import Approval, WorkOrder

    async with tenant_session(session_factory, NORTH) as s:
        before = await s.scalar(select(func.count()).select_from(WorkOrder).where(WorkOrder.tenant_id == NORTH))
        before_a = await s.scalar(select(func.count()).select_from(Approval).where(Approval.tenant_id == NORTH))
    inc = await client.post("/v1/incidents/diagnose", json={"feeder_code": "FDR-N1"}, headers=headers_for(OPERATOR))
    assert inc.status_code == 201
    async with tenant_session(session_factory, NORTH) as s:
        after = await s.scalar(select(func.count()).select_from(WorkOrder).where(WorkOrder.tenant_id == NORTH))
        after_a = await s.scalar(select(func.count()).select_from(Approval).where(Approval.tenant_id == NORTH))
    assert after == before and after_a == before_a
    assert "BR-N1-01" not in str(inc.json()["hypotheses"]) or "breaker" not in str(inc.json()["hypotheses"]).lower()


async def test_unhandled_errors_do_not_leak_internals(safe_client, monkeypatch):
    from app.api import assets as assets_api

    async def boom(*args, **kwargs):
        raise RuntimeError("secret internal detail: postgres password=hunter2")

    monkeypatch.setattr(assets_api, "list_assets", boom)
    r = await safe_client.get("/v1/assets", headers=headers_for(OPERATOR))
    assert r.status_code == 500
    assert "hunter2" not in r.text and "RuntimeError" not in r.text
    assert r.json()["correlation_id"]


async def test_audit_trail_is_append_only_at_the_database(session_factory):
    from sqlalchemy import select

    async with tenant_session(session_factory, NORTH) as s:
        row_id = await s.scalar(select(AuditEvent.id).limit(1))
    assert row_id is not None
    async with tenant_session(session_factory, NORTH) as s:
        with pytest.raises(DBAPIError):
            await s.execute(update(AuditEvent).where(AuditEvent.id == row_id).values(outcome="rewritten"))
            await s.commit()
    async with tenant_session(session_factory, NORTH) as s:
        from sqlalchemy import delete

        with pytest.raises(DBAPIError):
            await s.execute(delete(AuditEvent).where(AuditEvent.id == row_id))
            await s.commit()


async def test_no_api_path_offers_control_commands(client):
    spec = (await client.get("/openapi.json")).json()
    forbidden = ("switch", "breaker", "dispatch", "setpoint", "trip", "modbus", "dnp3")
    for path in spec["paths"]:
        assert not any(word in path.lower() for word in forbidden), path


async def test_replayed_execution_key_with_different_token_is_rejected(client):
    inc = (await client.post("/v1/incidents/diagnose", json={"feeder_code": "FDR-N1"}, headers=headers_for(OPERATOR))).json()
    mits = (await client.get(f"/v1/incidents/{inc['id']}/mitigations", headers=headers_for(OPERATOR))).json()
    wo = (await client.post("/v1/work-orders/drafts", json={"mitigation_id": mits[0]["id"]},
                            headers={**headers_for(OPERATOR), "Idempotency-Key": f"r-{uuid.uuid4().hex}"})).json()
    dec = (await client.post(f"/v1/approvals/{wo['approval_id']}/decision", json={"decision": "approve"},
                             headers=headers_for(SUPERVISOR))).json()
    key = f"exec-replay-{uuid.uuid4().hex}"
    first = await client.post(f"/v1/work-orders/{wo['id']}/execute", json={"approval_token": dec["approval_token"]},
                              headers={**headers_for(SUPERVISOR), "Idempotency-Key": key})
    assert first.status_code == 200
    replay = await client.post(f"/v1/work-orders/{wo['id']}/execute", json={"approval_token": dec["approval_token"]},
                               headers={**headers_for(SUPERVISOR), "Idempotency-Key": key})
    assert replay.json()["status"] == "succeeded"
    assert replay.json()["ack_ref"] == first.json()["ack_ref"]
    clash = await client.post(f"/v1/work-orders/{wo['id']}/execute", json={"approval_token": "a" * 32},
                              headers={**headers_for(SUPERVISOR), "Idempotency-Key": key})
    assert clash.status_code == 409
