"""Isolated policy interface.

``PolicyEngine`` is the only place that decides authorization. The default implementation is
built-in Python (role -> permission table). An OPA adapter could implement the same
``decide`` signature. Policy is enforced in code and in the MCP server, never only in prompts.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from app.core.security import Principal

READ_PERMISSIONS = frozenset(
    {
        "asset:read",
        "forecast:read",
        "incident:read",
        "mitigation:read",
        "workorder:read",
        "approval:read",
        "audit:read",
        "ingestion:read",
        "knowledge:read",
        "ops:read",
    }
)
OPERATOR_PERMISSIONS = READ_PERMISSIONS | frozenset(
    {
        "telemetry:ingest",
        "forecast:run",
        "incident:diagnose",
        "workflow:control",
        "mitigation:propose",
        "workorder:draft",
        "ingestion:run",
    }
)
SUPERVISOR_PERMISSIONS = OPERATOR_PERMISSIONS | frozenset({"approval:decide", "workorder:execute", "workorder:reconcile"})
ADMIN_PERMISSIONS = SUPERVISOR_PERMISSIONS | frozenset({"ops:emergency_stop"})

ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "viewer": READ_PERMISSIONS,
    "operator": OPERATOR_PERMISSIONS,
    "supervisor": SUPERVISOR_PERMISSIONS,
    "admin": ADMIN_PERMISSIONS,
}

# Actions that change state. Blocked in read-only mode (emergency stop / safe mode).
MUTATING_PERMISSIONS = frozenset(
    {
        "telemetry:ingest",
        "forecast:run",
        "incident:diagnose",
        "workflow:control",
        "mitigation:propose",
        "workorder:draft",
        "ingestion:run",
        "approval:decide",
        "workorder:execute",
        "workorder:reconcile",
    }
)
# Permissions that must still work while read-only so operators can recover.
READ_ONLY_EXEMPT = frozenset({"ops:emergency_stop"})


@dataclass(frozen=True)
class Decision:
    allowed: bool
    rule: str
    reason: str


class PolicyEngine(Protocol):
    def decide(self, principal: Principal, permission: str, read_only: bool) -> Decision: ...


class BuiltinPolicyEngine:
    def decide(self, principal: Principal, permission: str, read_only: bool) -> Decision:
        granted = any(permission in ROLE_PERMISSIONS.get(role, frozenset()) for role in principal.roles)
        if not granted:
            return Decision(False, "role.permission", f"role lacks '{permission}'")
        if read_only and permission in MUTATING_PERMISSIONS and permission not in READ_ONLY_EXEMPT:
            return Decision(False, "safety.read_only", "system is in read-only mode (emergency stop)")
        if permission == "workorder:execute" and "approver" not in principal.roles and "supervisor" not in principal.roles and "admin" not in principal.roles:
            return Decision(False, "separation.duties", "execution requires supervisor authority")
        return Decision(True, "role.permission", "allowed")


_default_engine: PolicyEngine = BuiltinPolicyEngine()


def get_policy_engine() -> PolicyEngine:
    return _default_engine


def set_policy_engine(engine: PolicyEngine) -> None:
    global _default_engine
    _default_engine = engine
