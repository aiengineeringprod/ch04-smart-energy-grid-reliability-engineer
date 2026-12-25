"""Load Forecast Agent: deterministic hour-of-day model with seasonal-naive baseline comparison."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base import provenance
from app.core.security import Principal
from app.services.forecasting import BASELINE_NAME, MODEL_NAME, forecast_feeder


class LoadForecastAgent:
    name = "load_forecast_agent"

    async def run(
        self,
        session: AsyncSession,
        principal: Principal,
        feeder_code: str,
        horizon_hours: int,
        as_of: dt.datetime,
        run_id: uuid.UUID | None = None,
    ) -> dict[str, Any] | None:
        row = await forecast_feeder(session, principal, feeder_code, horizon_hours, as_of, run_id=run_id)
        if row is None:
            return None
        return {
            "forecast_id": str(row.id),
            "feeder_code": feeder_code,
            "model": MODEL_NAME,
            "baseline": BASELINE_NAME,
            "points": row.points,
            "metrics": row.metrics,
            "peak_p90_ratio": row.metrics["provenance"]["peak_p90_ratio"],
            "provenance": provenance(self.name, as_of, forecast_id=str(row.id)),
        }
