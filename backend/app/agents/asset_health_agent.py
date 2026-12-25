"""Asset Health Agent: explainable risk per asset, persisted as RiskAssessment rows."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base import provenance
from app.db.models import GridAsset, RiskAssessment
from app.domain.health import MODEL_VERSION
from app.services.assets import asset_health


class AssetHealthAgent:
    name = "asset_health_agent"

    async def run(
        self,
        session: AsyncSession,
        tenant_id: uuid.UUID,
        assets: list[GridAsset],
        as_of: dt.datetime,
        run_id: uuid.UUID | None = None,
    ) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        for asset in assets:
            health = await asset_health(session, tenant_id, asset, as_of)
            session.add(RiskAssessment(
                id=uuid.uuid4(), tenant_id=tenant_id, asset_id=asset.id, health_score=health["health_score"],
                risk_band=health["risk_band"], factors=health["factors"], confidence=health["confidence"],
                model_version=MODEL_VERSION, as_of=as_of, run_id=run_id,
            ))
            health["provenance"] = provenance(self.name, as_of)
            results.append(health)
        await session.flush()
        return results
