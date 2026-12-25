"""Load forecasts with baseline comparison and uncertainty bands."""

from __future__ import annotations

import datetime as dt

from fastapi import APIRouter

from app.api.deps import COMMON_ERRORS, PrincipalDep, SessionDep, correlation_id
from app.core.errors import ProblemError
from app.core.guard import authorize
from app.domain.schemas import ForecastIn, ForecastOut
from app.services.forecasting import forecast_feeder

router = APIRouter(prefix="/v1/forecasts", tags=["Forecasts"])


@router.post(
    "",
    response_model=ForecastOut,
    status_code=201,
    summary="Forecast feeder load with P10/P50/P90 bands and backtest metrics",
    description="Hour-of-day profile model over 14 days of telemetry. Metrics compare the model with a "
                "seasonal-naive baseline on the last 24 hours (MAE and MAPE).",
    responses={**COMMON_ERRORS, 422: {"description": "Insufficient history or invalid horizon"}},
)
async def create_forecast(body: ForecastIn, session: SessionDep, principal: PrincipalDep) -> ForecastOut:
    await authorize(session, principal, "forecast:run", correlation_id=correlation_id(),
                    resource_type="forecast", resource_id=body.feeder_code)
    as_of = body.as_of or dt.datetime.now(dt.UTC)
    try:
        row = await forecast_feeder(session, principal, body.feeder_code, body.horizon_hours, as_of)
    except ValueError as exc:
        raise ProblemError(422, "insufficient_history", "Not enough telemetry history for a forecast", str(exc)) from exc
    if row is None:
        raise ProblemError(404, "not_found", "Feeder not found")
    await session.commit()
    return ForecastOut(
        id=row.id, feeder_code=body.feeder_code, as_of=row.as_of, horizon_hours=row.horizon_hours,
        model=row.model_name, baseline=row.baseline_name, points=row.points, metrics=row.metrics,
        provenance={"history_days": 14, "data": "synthetic-fixture", "calibration": "residual normal approx"},
    )
