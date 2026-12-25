"""Gateway between MCP tools and the shared tool registry.

Every MCP call presents a bearer token. The token is verified here, then the call goes through
``call_tool``, which enforces the allowlist, schema validation, policy and read-only mode. Errors are
returned as structured results so that a denied mutation is visible to the MCP client.
"""

from __future__ import annotations

import uuid
from typing import Any

from app.core.errors import ProblemError
from app.core.security import verify_token
from app.db.session import make_engine, make_session_factory, tenant_session
from app.tools.registry import ToolContext, call_tool

_engine = make_engine()
_factory = make_session_factory(_engine)


def _error(exc: ProblemError) -> dict[str, Any]:
    return {"ok": False, "error": {"code": exc.code, "status": exc.status, "title": exc.title, "detail": exc.detail}}


async def invoke(tool: str, access_token: str, arguments: dict[str, Any]) -> dict[str, Any]:
    try:
        principal = verify_token(access_token)
    except ProblemError as exc:
        return _error(exc)
    clean = {k: v for k, v in arguments.items() if v is not None}
    async with tenant_session(_factory, principal.tenant_id) as session:
        ctx = ToolContext(session=session, principal=principal, correlation_id=f"mcp-{uuid.uuid4()}")
        try:
            result = await call_tool(tool, ctx, clean)
        except ProblemError as exc:
            return _error(exc)
        return {"ok": True, "result": result.model_dump(mode="json")}
