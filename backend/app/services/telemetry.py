"""Telemetry ingestion: validate units, clock skew and ranges, then insert idempotently."""

from __future__ import annotations

import datetime as dt
import uuid

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import append_audit
from app.core.config import get_settings
from app.core.security import Principal
from app.db.models import TelemetrySample, utcnow
from app.db.repositories import get_asset
from app.domain.schemas import RejectedSample, TelemetryBatchIn, TelemetryBatchOut
from app.domain.units import validate_sample


async def ingest_batch(
    session: AsyncSession, principal: Principal, batch: TelemetryBatchIn, correlation_id: str
) -> TelemetryBatchOut:
    settings = get_settings()
    now = utcnow()
    max_skew = dt.timedelta(minutes=settings.max_clock_skew_minutes)
    accepted = duplicates = 0
    rejected: list[RejectedSample] = []
    asset_cache: dict[str, uuid.UUID | None] = {}
    for index, sample in enumerate(batch.samples):
        if sample.asset_code not in asset_cache:
            asset = await get_asset(session, principal.tenant_id, sample.asset_code)
            asset_cache[sample.asset_code] = asset.id if asset else None
        asset_id = asset_cache[sample.asset_code]
        if asset_id is None:
            rejected.append(RejectedSample(index=index, asset_code=sample.asset_code, reason="unknown_asset"))
            continue
        verdict = validate_sample(sample.metric, sample.unit, sample.value, sample.event_time, now, max_skew)
        if not verdict.accepted:
            rejected.append(RejectedSample(index=index, asset_code=sample.asset_code, reason=verdict.reason or "invalid"))
            continue
        result = await session.execute(
            pg_insert(TelemetrySample)
            .values(
                id=uuid.uuid4(),
                tenant_id=principal.tenant_id,
                asset_id=asset_id,
                metric=sample.metric,
                value=sample.value,
                unit=sample.unit,
                sampling_interval_s=sample.sampling_interval_s,
                source=sample.source,
                quality_flags=[],
                event_time=sample.event_time.astimezone(dt.UTC),
                ingested_at=now,
                batch_key=batch.batch_id,
            )
            .on_conflict_do_nothing(constraint="uq_telemetry_natural")
        )
        if result.rowcount:
            accepted += 1
        else:
            duplicates += 1
    await append_audit(
        session,
        tenant_id=principal.tenant_id,
        actor=principal.subject,
        action="telemetry.ingest",
        resource_type="telemetry_batch",
        resource_id=batch.batch_id,
        policy_decision="allow:telemetry:ingest",
        outcome="accepted" if accepted or duplicates else "rejected",
        correlation_id=correlation_id,
        details={"accepted": accepted, "duplicates": duplicates, "rejected": len(rejected)},
    )
    return TelemetryBatchOut(batch_id=batch.batch_id, accepted=accepted, duplicates=duplicates,
                             rejected=rejected, replayed=False)
