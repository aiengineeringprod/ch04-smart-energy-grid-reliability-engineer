"""Immutable, hash-chained audit trail. Each tenant has its own chain, serialised by an advisory lock.

The database trigger created in migration 0001 blocks UPDATE and DELETE on audit_events, so the
chain can only be extended. ``verify_chain`` recomputes hashes to detect tampering.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import uuid
from collections.abc import Iterable
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.redaction import redact_mapping
from app.db.models import AuditEvent

GENESIS = "0" * 64


def _canonical(prev_hash: str, fields: dict[str, Any]) -> str:
    return prev_hash + json.dumps(fields, sort_keys=True, separators=(",", ":"), default=str)


def compute_hash(prev_hash: str, fields: dict[str, Any]) -> str:
    return hashlib.sha256(_canonical(prev_hash, fields).encode()).hexdigest()


def _fields(event: AuditEvent | dict[str, Any]) -> dict[str, Any]:
    get = event.get if isinstance(event, dict) else (lambda k: getattr(event, k))
    created = get("created_at")
    return {
        "tenant_id": str(get("tenant_id")),
        "actor": get("actor"),
        "action": get("action"),
        "resource_type": get("resource_type"),
        "resource_id": str(get("resource_id")),
        "incident_id": str(get("incident_id")) if get("incident_id") else None,
        "policy_decision": get("policy_decision"),
        "approval_id": str(get("approval_id")) if get("approval_id") else None,
        "outcome": get("outcome"),
        "correlation_id": get("correlation_id"),
        "details": get("details"),
        "created_at": created.astimezone(dt.UTC).isoformat() if isinstance(created, dt.datetime) else created,
    }


async def append_audit(
    session: AsyncSession,
    *,
    tenant_id: uuid.UUID,
    actor: str,
    action: str,
    resource_type: str,
    resource_id: str,
    policy_decision: str,
    outcome: str,
    correlation_id: str,
    incident_id: uuid.UUID | None = None,
    approval_id: uuid.UUID | None = None,
    details: dict[str, Any] | None = None,
) -> AuditEvent:
    await session.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": f"audit:{tenant_id}"})
    prev = await session.scalar(
        select(AuditEvent.hash).where(AuditEvent.tenant_id == tenant_id).order_by(AuditEvent.id.desc()).limit(1)
    )
    prev_hash = prev or GENESIS
    now = dt.datetime.now(dt.UTC)
    event = AuditEvent(
        tenant_id=tenant_id,
        actor=actor,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        incident_id=incident_id,
        policy_decision=policy_decision,
        approval_id=approval_id,
        outcome=outcome,
        correlation_id=correlation_id,
        details=redact_mapping(details or {}),
        prev_hash=prev_hash,
        created_at=now,
        hash="",
    )
    event.hash = compute_hash(prev_hash, _fields(event))
    session.add(event)
    await session.flush()
    return event


def verify_chain(events: Iterable[AuditEvent]) -> bool:
    prev = GENESIS
    for event in events:
        if event.prev_hash != prev or compute_hash(prev, _fields(event)) != event.hash:
            return False
        prev = event.hash
    return True
