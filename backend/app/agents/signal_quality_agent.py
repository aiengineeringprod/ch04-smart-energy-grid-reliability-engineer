"""Signal Quality Agent: detects stale, missing and gapped telemetry and scores data confidence."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.models import GridAsset
from app.db.repositories import asset_series, last_sample_time
from app.domain.units import confidence_label, quality_score


class SignalQualityAgent:
    name = "signal_quality_agent"

    async def run(
        self,
        session: AsyncSession,
        tenant_id: uuid.UUID,
        assets: list[GridAsset],
        as_of: dt.datetime,
        window_hours: int,
    ) -> dict[str, Any]:
        settings = get_settings()
        window_start = as_of - dt.timedelta(hours=window_hours)
        expected_per_asset = window_hours
        stale: list[str] = []
        gaps: list[dict[str, Any]] = []
        total_gaps = 0
        for asset in assets:
            last_seen = await last_sample_time(session, tenant_id, asset.id)
            if last_seen is None or (as_of - last_seen) > dt.timedelta(minutes=settings.stale_telemetry_minutes):
                stale.append(asset.code)
            samples = await asset_series(session, tenant_id, asset.id, "load_kw", window_start, as_of)
            hours = {s.event_time.replace(minute=0, second=0, microsecond=0) for s in samples}
            missing = max(0, expected_per_asset - len(hours))
            if missing:
                total_gaps += missing
                gaps.append({"asset_code": asset.code, "missing_hours": missing})
        expected_total = expected_per_asset * max(len(assets), 1)
        score = quality_score(gap_count=total_gaps, expected=expected_total, stale=bool(stale), rejected_ratio=0.0)
        return {
            "score": score,
            "confidence": confidence_label(score, bool(stale)),
            "stale_assets": sorted(stale),
            "gap_assets": gaps,
            "assets_checked": len(assets),
            "window_hours": window_hours,
            "as_of": as_of.isoformat(),
        }
