import datetime as dt
import uuid
from types import SimpleNamespace

from app.core.audit import GENESIS, compute_hash, verify_chain
from app.core.middleware import check_rate_limit, reset_rate_limits


def _event(prev, tenant, actor, action, created):
    fields = {"tenant_id": str(tenant), "actor": actor, "action": action, "resource_type": "t", "resource_id": "1",
              "incident_id": None, "policy_decision": "allow", "approval_id": None, "outcome": "ok",
              "correlation_id": "c", "details": {}, "created_at": created.isoformat()}
    return SimpleNamespace(tenant_id=tenant, actor=actor, action=action, resource_type="t", resource_id="1",
                           incident_id=None, policy_decision="allow", approval_id=None, outcome="ok",
                           correlation_id="c", details={}, created_at=created, prev_hash=prev,
                           hash=compute_hash(prev, fields))


def test_chain_verifies_and_detects_tampering():
    tenant = uuid.uuid4()
    t0 = dt.datetime(2026, 1, 1, tzinfo=dt.UTC)
    e1 = _event(GENESIS, tenant, "a", "x", t0)
    e2 = _event(e1.hash, tenant, "b", "y", t0 + dt.timedelta(seconds=1))
    assert verify_chain([e1, e2])
    e2.outcome = "tampered"
    assert not verify_chain([e1, e2])


def test_chain_detects_broken_link():
    tenant = uuid.uuid4()
    t0 = dt.datetime(2026, 1, 1, tzinfo=dt.UTC)
    e1 = _event(GENESIS, tenant, "a", "x", t0)
    e2 = _event("f" * 64, tenant, "b", "y", t0)
    assert not verify_chain([e1, e2])


def test_rate_limit_allows_then_blocks_then_recovers():
    reset_rate_limits()
    base = 1000.0
    assert all(check_rate_limit("k", 3, now=base + i) is None for i in range(3))
    wait = check_rate_limit("k", 3, now=base + 3)
    assert wait is not None and wait > 0
    assert check_rate_limit("k", 3, now=base + 100) is None
