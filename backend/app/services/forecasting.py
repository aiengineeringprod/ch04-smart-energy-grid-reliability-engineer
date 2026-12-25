"""Feeder load forecasting service: builds an hourly series, runs the model, persists the result."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import Principal
from app.db.models import Forecast
from app.db.repositories import feeder_assets, get_feeder, load_series
from app.domain.forecasting import PERIOD, backtest, prediction_interval, profile_model

HISTORY_DAYS = 14
MIN_HISTORY_HOURS = 72
MODEL_NAME = "hour-of-day-profile-v1"
BASELINE_NAME = "seasonal-naive-24h"


def build_hourly_series(
    raw: dict[dt.datetime, tuple[float, int]], n_assets: int, start: dt.datetime, end: dt.datetime
) -> tuple[list[dt.datetime], list[float], dict[str, int]]:
    """Pure: turn hourly (sum, reporting_count) pairs into a contiguous hourly series.

    Partially reported hours are scaled up to the full asset count. Fully missing hours are carried
    forward and counted as imputed. The result is returned with provenance counts."""
    n = max(n_assets, 1)
    times: list[dt.datetime] = []
    values: list[float] = []
    imputed = partial = 0
    t = start
    last = 0.0
    while t < end:
        if t in raw:
            total, count = raw[t]
            if count < n:
                partial += 1
            last = total * n / max(count, 1)
        else:
            imputed += 1
        times.append(t)
        values.append(last)
        t += dt.timedelta(hours=1)
    return times, values, {"hours": len(values), "imputed_hours": imputed, "partial_hours": partial}


async def hourly_feeder_series(
    session: AsyncSession, tenant_id: uuid.UUID, feeder_id: uuid.UUID, as_of: dt.datetime
) -> tuple[list[dt.datetime], list[float], dict[str, int]]:
    assets = await feeder_assets(session, tenant_id, feeder_id)
    end = as_of.replace(minute=0, second=0, microsecond=0)
    start = end - dt.timedelta(days=HISTORY_DAYS)
    raw = await load_series(session, tenant_id, [a.id for a in assets], start, end)
    return build_hourly_series(raw, len(assets), start, end)


async def forecast_feeder(
    session: AsyncSession,
    principal: Principal,
    feeder_code: str,
    horizon_hours: int,
    as_of: dt.datetime,
    run_id: uuid.UUID | None = None,
) -> Forecast | None:
    feeder = await get_feeder(session, principal.tenant_id, feeder_code)
    if feeder is None:
        return None
    times, values, prov = await hourly_feeder_series(session, principal.tenant_id, feeder.id, as_of)
    if len(values) < MIN_HISTORY_HOURS:
        raise ValueError("insufficient history for forecast")
    fc, sigma = profile_model(values, horizon_hours)
    start = times[-1] + dt.timedelta(hours=1)
    points: list[dict[str, Any]] = []
    for h, point in enumerate(fc):
        p10, p50, p90 = prediction_interval(point, sigma)
        points.append({"at": (start + dt.timedelta(hours=h)).isoformat(), "p10": p10, "p50": p50, "p90": p90})
    metrics = backtest(values, holdout=PERIOD)
    metrics["provenance"] = {**prov, "history_days": HISTORY_DAYS, "holdout_hours": PERIOD,
                             "rated_capacity_kw": feeder.rated_capacity_kw,
                             "peak_p90_kw": max(p["p90"] for p in points),
                             "peak_p90_ratio": round(max(p["p90"] for p in points) / feeder.rated_capacity_kw, 4)}
    row = Forecast(
        id=uuid.uuid4(),
        tenant_id=principal.tenant_id,
        feeder_id=feeder.id,
        as_of=as_of,
        horizon_hours=horizon_hours,
        model_name=MODEL_NAME,
        baseline_name=BASELINE_NAME,
        points=points,
        metrics=metrics,
        run_id=run_id,
    )
    session.add(row)
    await session.flush()
    return row
