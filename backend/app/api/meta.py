"""Platform metadata: the tool allowlist (names, permissions, side effects) for transparency."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.deps import COMMON_ERRORS, PrincipalDep
from app.tools import ALLOWLIST

router = APIRouter(prefix="/v1/meta", tags=["Meta"])


@router.get("/tools", summary="Allowlisted tools with permission, side effect and schema names", responses=COMMON_ERRORS)
async def tools(principal: PrincipalDep) -> dict:  # type: ignore[type-arg]
    return {"items": [
        {"name": s.name, "description": s.description, "permission": s.permission, "side_effect": s.side_effect,
         "idempotent": s.idempotent, "timeout_s": s.timeout_s, "requires_approval_token": s.requires_approval_token,
         "input_schema": s.input_model.__name__, "output_schema": s.output_model.__name__}
        for s in sorted(ALLOWLIST.values(), key=lambda t: t.name)
    ]}
