"""Allowlisted tool registry.

Every tool is declared with an input schema, output schema, required permission, side-effect
class, timeout and idempotency behaviour. Calls not in the allowlist are refused. Authorization
runs here, in code, before the handler, for both agents and the MCP server.
"""

from __future__ import annotations

import asyncio
import dataclasses
import uuid
from collections.abc import Awaitable, Callable
from typing import Any, Literal

from pydantic import BaseModel, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ProblemError
from app.core.guard import authorize
from app.core.security import Principal
from app.core.telemetry import TOOL_FAILURES

SideEffect = Literal["read", "mutation"]


@dataclasses.dataclass
class ToolContext:
    session: AsyncSession
    principal: Principal
    correlation_id: str


@dataclasses.dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    permission: str
    side_effect: SideEffect
    idempotent: bool
    timeout_s: float
    input_model: type[BaseModel]
    output_model: type[BaseModel]
    handler: Callable[[ToolContext, BaseModel], Awaitable[BaseModel]]
    requires_approval_token: bool = False


ALLOWLIST: dict[str, ToolSpec] = {}


def register(spec: ToolSpec) -> ToolSpec:
    if spec.name in ALLOWLIST:
        raise RuntimeError(f"duplicate tool registration: {spec.name}")
    if spec.side_effect == "mutation" and not spec.idempotent:
        raise RuntimeError(f"mutation tool must be idempotent or keyed: {spec.name}")
    ALLOWLIST[spec.name] = spec
    return spec


def tool_names() -> list[str]:
    return sorted(ALLOWLIST)


async def call_tool(name: str, ctx: ToolContext, arguments: dict[str, Any]) -> BaseModel:
    spec = ALLOWLIST.get(name)
    if spec is None:
        TOOL_FAILURES.labels(name, "not_allowlisted").inc()
        raise ProblemError(403, "tool_not_allowlisted", "Tool is not in the allowlist", name)
    try:
        payload = spec.input_model.model_validate(arguments)
    except ValidationError as exc:
        TOOL_FAILURES.labels(name, "invalid_input").inc()
        raise ProblemError(422, "tool_input_invalid", "Tool input failed schema validation",
                           [{"loc": list(e["loc"]), "msg": e["msg"]} for e in exc.errors()]) from exc
    await authorize(
        ctx.session, ctx.principal, spec.permission, correlation_id=ctx.correlation_id,
        resource_type="tool", resource_id=name,
    )
    try:
        result = await asyncio.wait_for(spec.handler(ctx, payload), timeout=spec.timeout_s)
    except TimeoutError as exc:
        TOOL_FAILURES.labels(name, "timeout").inc()
        raise ProblemError(503, "tool_timeout", "Tool timed out", name) from exc
    return spec.output_model.model_validate(result.model_dump() if isinstance(result, BaseModel) else result)


def new_id() -> uuid.UUID:
    return uuid.uuid4()
