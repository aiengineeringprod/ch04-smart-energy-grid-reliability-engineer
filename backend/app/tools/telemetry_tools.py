"""Telemetry read tools (MCP group: telemetry)."""

from __future__ import annotations

import datetime as dt

from pydantic import BaseModel, Field

from app.agents.signal_quality_agent import SignalQualityAgent
from app.core.errors import ProblemError
from app.db.repositories import feeder_assets, get_feeder
from app.tools.registry import ToolContext, ToolSpec, register


class QualityIn(BaseModel):
    feeder_code: str = Field(min_length=1, max_length=40)
    window_hours: int = Field(default=24, ge=1, le=168)
    as_of: dt.datetime | None = None


class QualityOut(BaseModel):
    feeder_code: str
    as_of: dt.datetime
    score: float
    confidence: str
    stale_assets: list[str]
    gap_assets: list[dict]
    assets_checked: int


async def _get_telemetry_quality(ctx: ToolContext, inp: QualityIn) -> QualityOut:
    feeder = await get_feeder(ctx.session, ctx.principal.tenant_id, inp.feeder_code)
    if feeder is None:
        raise ProblemError(404, "not_found", "Feeder not found")
    as_of = inp.as_of or dt.datetime.now(dt.UTC)
    assets = await feeder_assets(ctx.session, ctx.principal.tenant_id, feeder.id)
    report = await SignalQualityAgent().run(ctx.session, ctx.principal.tenant_id, assets, as_of, inp.window_hours)
    return QualityOut(feeder_code=inp.feeder_code, as_of=as_of, score=report["score"], confidence=report["confidence"],
                      stale_assets=report["stale_assets"], gap_assets=report["gap_assets"],
                      assets_checked=report["assets_checked"])


get_telemetry_quality = register(ToolSpec(
    name="get_telemetry_quality",
    description="Data-quality score, stale assets and telemetry gaps for a feeder. Read-only.",
    permission="asset:read",
    side_effect="read",
    idempotent=True,
    timeout_s=10.0,
    input_model=QualityIn,
    output_model=QualityOut,
    handler=_get_telemetry_quality,
))
