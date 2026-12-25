import datetime as dt
import uuid

import pytest
from conftest import NORTH, OPERATOR, SUPERVISOR, headers_for
from sqlalchemy import update

from app.db.models import Approval
from app.db.session import tenant_session

pytestmark = pytest.mark.integration


async def _pending_wo(client, kind="inspection", asset="TX-N1-01", actor=OPERATOR):
    inc = (await client.post("/v1/incidents/diagnose", json={"feeder_code": "FDR-N1"}, headers=headers_for(OPERATOR))).json()
    mits = (await client.get(f"/v1/incidents/{inc['id']}/mitigations", headers=headers_for(OPERATOR))).json()
    mit = next(m for m in mits if m["kind"] == kind and m["asset_code"] == asset)
    wo = (await client.post("/v1/work-orders/drafts", json={"mitigation_id": mit["id"]},
                            headers={**headers_for(actor), "Idempotency-Key": f"d-{uuid.uuid4().hex}"})).json()
    return wo


async def _approve(client, wo, approver=SUPERVISOR):
    return await client.post(f"/v1/approvals/{wo['approval_id']}/decision", json={"decision": "approve", "reason": "ok"},
                             headers=headers_for(approver))


async def _execute(client, wo, token, actor=SUPERVISOR):
    return await client.post(f"/v1/work-orders/{wo['id']}/execute", json={"approval_token": token},
                             headers={**headers_for(actor), "Idempotency-Key": f"x-{uuid.uuid4().hex}"})


async def test_rejected_approval_blocks_execution(client):
    wo = await _pending_wo(client)
    dec = await client.post(f"/v1/approvals/{wo['approval_id']}/decision",
                            json={"decision": "reject", "reason": "not justified"}, headers=headers_for(SUPERVISOR))
    assert dec.json()["status"] == "rejected"
    assert dec.json()["approval_token"] is None
    ex = await _execute(client, wo, "x" * 32)
    assert ex.status_code == 409
    assert ex.json()["code"] == "not_approved"


async def test_requester_cannot_approve_their_own_request(client):
    wo = await _pending_wo(client, actor=SUPERVISOR)
    r = await _approve(client, wo, approver=SUPERVISOR)
    assert r.status_code == 403
    assert r.json()["code"] == "separation_of_duties"


async def test_wrong_approval_token_is_refused(client):
    wo = await _pending_wo(client)
    await _approve(client, wo)
    r = await _execute(client, wo, "not-the-token-value-123")
    assert r.status_code == 403
    assert r.json()["code"] == "approval_token_invalid"


async def test_approval_token_is_single_use(client):
    wo = await _pending_wo(client)
    token = (await _approve(client, wo)).json()["approval_token"]
    first = await _execute(client, wo, token)
    assert first.status_code == 200
    second = await _execute(client, wo, token)
    assert second.status_code in (403, 409)


async def test_expired_approval_cannot_be_decided(client, session_factory):
    wo = await _pending_wo(client)
    async with tenant_session(session_factory, NORTH) as s:
        await s.execute(update(Approval).where(Approval.id == uuid.UUID(wo["approval_id"]))
                        .values(expires_at=dt.datetime.now(dt.UTC) - dt.timedelta(minutes=1)))
        await s.commit()
    r = await _approve(client, wo)
    assert r.status_code == 409
    assert r.json()["code"] == "approval_expired"


async def test_approval_bound_to_parameters_detects_tampering(client, session_factory):
    from app.db.models import WorkOrder

    wo = await _pending_wo(client)
    async with tenant_session(session_factory, NORTH) as s:
        await s.execute(update(WorkOrder).where(WorkOrder.id == uuid.UUID(wo["id"])).values(asset_code="BR-N1-01"))
        await s.commit()
    r = await _approve(client, wo)
    assert r.status_code == 409
    assert r.json()["code"] == "approval_binding_mismatch"


async def test_draft_creation_is_idempotent(client):
    inc = (await client.post("/v1/incidents/diagnose", json={"feeder_code": "FDR-N1"}, headers=headers_for(OPERATOR))).json()
    mits = (await client.get(f"/v1/incidents/{inc['id']}/mitigations", headers=headers_for(OPERATOR))).json()
    mid = mits[0]["id"]
    key = f"idem-{uuid.uuid4().hex}"
    first = await client.post("/v1/work-orders/drafts", json={"mitigation_id": mid},
                              headers={**headers_for(OPERATOR), "Idempotency-Key": key})
    replay = await client.post("/v1/work-orders/drafts", json={"mitigation_id": mid},
                               headers={**headers_for(OPERATOR), "Idempotency-Key": key})
    assert first.json()["id"] == replay.json()["id"]
    other = next(m for m in mits if m["id"] != mid)["id"]
    clash = await client.post("/v1/work-orders/drafts", json={"mitigation_id": other},
                              headers={**headers_for(OPERATOR), "Idempotency-Key": key})
    assert clash.status_code == 409
    assert clash.json()["code"] == "idempotency_key_reused"


async def test_draft_requires_idempotency_key(client):
    r = await client.post("/v1/work-orders/drafts", json={"mitigation_id": str(uuid.uuid4())}, headers=headers_for(OPERATOR))
    assert r.status_code == 422


async def test_unknown_mitigation_is_404(client):
    r = await client.post("/v1/work-orders/drafts", json={"mitigation_id": str(uuid.uuid4())},
                          headers={**headers_for(OPERATOR), "Idempotency-Key": f"k-{uuid.uuid4().hex}"})
    assert r.status_code == 404
