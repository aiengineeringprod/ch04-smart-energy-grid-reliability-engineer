"""Asset read tools (MCP group: assets)."""

from __future__ import annotations

import datetime as dt
from typing import Any

from pydantic import BaseModel, Field

from app.core.errors import ProblemError
from app.db.repositories import feeder_assets, get_asset, get_feeder
from app.services.assets import asset_health
from app.tools.registry import ToolContext, ToolSpec, register


class AssetHealthIn(BaseModel):
    asset_code: str = Field(min_length=1, max_length=40)
    as_of: dt.datetime | None = None


class AssetHealthOutput(BaseModel):
    asset_code: str
    health_score: float
    risk_band: str
    confidence: str
    factors: list[dict[str, Any]]
    model_version: str
    as_of: str
    data_quality: dict[str, Any]
    evidence_refs: list[dict[str, Any]]


async def _get_asset_health(ctx: ToolContext, inp: AssetHealthIn) -> AssetHealthOutput:
    asset = await get_asset(ctx.session, ctx.principal.tenant_id, inp.asset_code)
    if asset is None:
        raise ProblemError(404, "not_found", "Asset not found")
    as_of = inp.as_of or dt.datetime.now(dt.UTC)
    return AssetHealthOutput(**await asset_health(ctx.session, ctx.principal.tenant_id, asset, as_of))


class FeederAssetsIn(BaseModel):
    feeder_code: str = Field(min_length=1, max_length=40)


class AssetSummary(BaseModel):
    code: str
    asset_type: str
    condition_index: float
    failure_count_24m: int


class FeederAssetsOut(BaseModel):
    feeder_code: str
    assets: list[AssetSummary]


async def _list_feeder_assets(ctx: ToolContext, inp: FeederAssetsIn) -> FeederAssetsOut:
    feeder = await get_feeder(ctx.session, ctx.principal.tenant_id, inp.feeder_code)
    if feeder is None:
        raise ProblemError(404, "not_found", "Feeder not found")
    assets = await feeder_assets(ctx.session, ctx.principal.tenant_id, feeder.id)
    return FeederAssetsOut(feeder_code=inp.feeder_code, assets=[
        AssetSummary(code=a.code, asset_type=a.asset_type, condition_index=a.condition_index,
                     failure_count_24m=a.failure_count_24m) for a in assets])


get_asset_health = register(ToolSpec(
    name="get_asset_health",
    description="Explainable health score, risk band, factors and evidence for one asset. Read-only.",
    permission="asset:read", side_effect="read", idempotent=True, timeout_s=10.0,
    input_model=AssetHealthIn, output_model=AssetHealthOutput, handler=_get_asset_health,
))
list_feeder_assets = register(ToolSpec(
    name="list_feeder_assets",
    description="List assets on a feeder with condition indicators. Read-only.",
    permission="asset:read", side_effect="read", idempotent=True, timeout_s=10.0,
    input_model=FeederAssetsIn, output_model=FeederAssetsOut, handler=_list_feeder_assets,
))
