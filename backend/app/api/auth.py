"""Demo token issuer. DEMO ONLY: disabled when APP_ENV=production."""

from __future__ import annotations

import uuid
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.core.security import create_dev_token
from app.seed import TENANTS

router = APIRouter(prefix="/v1/auth", tags=["Auth"])


class DevTokenIn(BaseModel):
    subject: str = Field(min_length=3, max_length=120, examples=["ana.operator@demo.local"])
    tenant: Literal["north-utility", "south-utility"] = "north-utility"
    roles: list[Literal["viewer", "operator", "supervisor", "admin"]] = Field(default_factory=lambda: ["operator"])


class DevTokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in_minutes: int
    issuer: str = Field(description="Labelled dev issuer. Refused in production.")
    tenant_id: uuid.UUID


@router.post(
    "/dev-token",
    response_model=DevTokenOut,
    summary="Issue a DEMO bearer token (dev issuer, refused in production)",
    description="Issues an HS256 token signed with the demo secret for a synthetic tenant. "
                "Production deployments validate OIDC RS256 tokens and return 403 here.",
    responses={403: {"description": "Dev issuer disabled in production"}},
)
async def dev_token(body: DevTokenIn) -> DevTokenOut:
    from app.core.config import DEV_ISSUER, get_settings

    tenant_id = TENANTS[body.tenant]["tenant_id"]
    token = create_dev_token(body.subject, tenant_id, body.roles)
    return DevTokenOut(access_token=token, expires_in_minutes=get_settings().token_ttl_minutes,
                       issuer=DEV_ISSUER, tenant_id=tenant_id)
