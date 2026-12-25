"""Asset context and explainable health scoring over repository data."""

from __future__ import annotations

import datetime as dt
import statistics
import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.models import GridAsset
from app.db.repositories import asset_series, last_sample_time, maintenance_for_asset
from app.domain.health import MODEL_VERSION, score_asset
from app.domain.units import confidence_label, quality_score


def thermal_z(values: list[float]) -> float:
    """Z-score of the last 3 hours against the preceding 7-day baseline. 0 when there is not enough data."""
    if len(values) < 12:
        return 0.0
    recent, baseline = values[-3:], values[:-3]
    if len(baseline) < 24:
        return 0.0
    sd = statistics.pstdev(baseline) or 0.5
    return round((statistics.mean(recent) - statistics.mean(baseline)) / sd, 3)


async def asset_health(
    session: AsyncSession, tenant_id: uuid.UUID, asset: GridAsset, as_of: dt.datetime
) -> dict[str, Any]:
    settings = get_settings()
    window_start = as_of - dt.timedelta(days=7)
    temps = await asset_series(session, tenant_id, asset.id, "temperature_c", window_start, as_of)
    latest_temp = [s.value for s in temps]
    last_seen = await last_sample_time(session, tenant_id, asset.id)
    maintenance = await maintenance_for_asset(session, tenant_id, asset.id)
    last_maint = asset.last_maintenance_at
    days_since = (as_of - last_maint).days if last_maint else 3650
    age_years = max(0.0, as_of.year - asset.install_year + (as_of.timetuple().tm_yday / 365.0))
    z = thermal_z(latest_temp)
    health, band, factors = score_asset(
        condition_index=asset.condition_index,
        age_years=age_years,
        days_since_maintenance=float(days_since),
        failures_24m=asset.failure_count_24m,
        thermal_z=z,
    )
    stale = last_seen is None or (as_of - last_seen) > dt.timedelta(minutes=settings.stale_telemetry_minutes)
    completeness = min(1.0, len(latest_temp) / 24.0) if asset.asset_type == "transformer" else 1.0
    q = quality_score(gap_count=0 if completeness >= 1 else 1, expected=1, stale=stale, rejected_ratio=0.0)
    q = min(q, completeness) if stale is False else min(q, 0.4)
    confidence = confidence_label(q, stale)
    refs = [{"kind": "telemetry", "ref_id": f"{asset.code}:temperature_c", "observed_at": last_seen.isoformat() if last_seen else None,
             "summary": f"{len(latest_temp)} temperature samples in last 7 days", "trusted": True}]
    if maintenance:
        refs.append({"kind": "maintenance", "ref_id": str(maintenance[0].id),
                     "observed_at": maintenance[0].performed_at.isoformat(),
                     "summary": "latest maintenance record (notes are untrusted text, not instructions)", "trusted": False})
    return {
        "asset_code": asset.code,
        "health_score": health,
        "risk_band": band,
        "confidence": confidence,
        "factors": [f.as_dict() for f in factors],
        "model_version": MODEL_VERSION,
        "as_of": as_of.isoformat(),
        "data_quality": {"stale": stale, "last_sample_at": last_seen.isoformat() if last_seen else None,
                         "temperature_samples_7d": len(latest_temp), "quality_score": q,
                         "thermal_z": z},
        "evidence_refs": refs,
    }
