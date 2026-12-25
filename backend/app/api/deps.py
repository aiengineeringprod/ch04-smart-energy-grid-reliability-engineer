"""Shared FastAPI dependencies: database session, authenticated principal, paging and errors."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Header, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.context import correlation_id_var, trace_id_var
from app.core.security import Principal, get_principal, principal_from_request
from app.db.session import tenant_session

COMMON_ERRORS = {
    401: {"description": "Missing or invalid bearer token (problem+json)"},
    403: {"description": "Forbidden by policy, role, separation of duties or read-only mode"},
    404: {"description": "Not found in the caller's tenant (cross-tenant access is also 404)"},
    409: {"description": "Conflict: illegal state transition, expired approval, idempotency reuse"},
    422: {"description": "Validation failed (schema, units, ranges)"},
    429: {"description": "Rate limit exceeded; see Retry-After"},
    500: {"description": "Unexpected error; details are in logs under correlation_id"},
}


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    # The tenant is taken from the bearer token when one is present. With FEATURE_RLS it scopes every
    # transaction of this request; without a valid token the session has no tenant and sees no tenant rows.
    principal = principal_from_request(request)
    async with tenant_session(request.app.state.session_factory, principal.tenant_id if principal else None) as session:
        yield session


SessionDep = Annotated[AsyncSession, Depends(get_session)]
PrincipalDep = Annotated[Principal, Depends(get_principal)]


def correlation_id() -> str:
    return correlation_id_var.get() or "unknown"


def trace_id() -> str:
    return trace_id_var.get() or "unknown"


class Paging:
    def __init__(self, limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0)) -> None:
        self.limit = limit
        self.offset = offset


PagingDep = Annotated[Paging, Depends()]


def _idempotency_key_header(
    idempotency_key: Annotated[
        str,
        Header(alias="Idempotency-Key", min_length=8, max_length=120,
               description="Client-generated key. Replaying the same key and body returns the stored response."),
    ],
) -> str:
    return idempotency_key


IdempotencyKeyDep = Annotated[str, Depends(_idempotency_key_header)]
