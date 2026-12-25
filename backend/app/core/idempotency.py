"""Idempotency keys for mutating commands.

Same key + same body replays the stored response without repeating the side effect. Same key +
different body is a conflict (409). Failed requests are not cached, so they may be retried safely.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Awaitable, Callable
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ProblemError
from app.db.models import IdempotencyRecord, utcnow


def request_hash(body: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest()


async def run_idempotent(
    session: AsyncSession,
    tenant_id,  # type: ignore[no-untyped-def]
    scope: str,
    key: str,
    body: dict[str, Any],
    handler: Callable[[], Awaitable[tuple[int, dict[str, Any]]]],
) -> tuple[int, dict[str, Any], bool]:
    """Return (status, response, replayed). The handler must not commit before returning."""
    digest = request_hash(body)
    record = await session.get(IdempotencyRecord, (tenant_id, scope, key))
    if record is not None:
        if record.request_hash != digest:
            raise ProblemError(409, "idempotency_key_reused", "Idempotency-Key reused with a different body")
        return record.status_code, record.response, True
    status, response = await handler()
    session.add(
        IdempotencyRecord(
            tenant_id=tenant_id,
            scope=scope,
            key=key,
            request_hash=digest,
            status_code=status,
            response=response,
            created_at=utcnow(),
        )
    )
    await session.commit()
    return status, response, False
