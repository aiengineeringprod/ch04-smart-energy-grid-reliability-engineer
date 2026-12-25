"""Tenant-scoped repositories. Every query takes ``tenant_id``; a cross-tenant lookup returns None,
which the API maps to 404 so that resource existence is not disclosed (PRD section 5)."""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    Alarm,
    Feeder,
    GridAsset,
    MaintenanceRecord,
    RiskAssessment,
    Substation,
    TelemetrySample,
    TopologySnapshot,
    WeatherObservation,
)


async def get_feeder(session: AsyncSession, tenant_id: uuid.UUID, code: str) -> Feeder | None:
    return await session.scalar(select(Feeder).where(Feeder.tenant_id == tenant_id, Feeder.code == code))


async def get_asset(session: AsyncSession, tenant_id: uuid.UUID, code: str) -> GridAsset | None:
    return await session.scalar(select(GridAsset).where(GridAsset.tenant_id == tenant_id, GridAsset.code == code))


async def list_assets(
    session: AsyncSession, tenant_id: uuid.UUID, limit: int, offset: int, feeder_code: str | None = None
) -> tuple[list[tuple[GridAsset, Feeder]], int]:
    base = (
        select(GridAsset, Feeder)
        .join(Feeder, Feeder.id == GridAsset.feeder_id)
        .where(GridAsset.tenant_id == tenant_id)
    )
    if feeder_code:
        base = base.where(Feeder.code == feeder_code)
    total = await session.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = (await session.execute(base.order_by(GridAsset.code).limit(limit).offset(offset))).all()
    return [(r[0], r[1]) for r in rows], int(total)


async def feeder_assets(session: AsyncSession, tenant_id: uuid.UUID, feeder_id: uuid.UUID) -> list[GridAsset]:
    rows = await session.scalars(
        select(GridAsset).where(GridAsset.tenant_id == tenant_id, GridAsset.feeder_id == feeder_id).order_by(GridAsset.code)
    )
    return list(rows)


async def load_series(
    session: AsyncSession, tenant_id: uuid.UUID, asset_ids: list[uuid.UUID], start: dt.datetime, end: dt.datetime
) -> dict[dt.datetime, tuple[float, int]]:
    """Hourly sum of load_kw across assets, with the number of assets that reported in that hour."""
    hour = func.date_trunc("hour", TelemetrySample.event_time).label("hour")
    stmt = (
        select(hour, func.sum(TelemetrySample.value), func.count(func.distinct(TelemetrySample.asset_id)))
        .where(
            TelemetrySample.tenant_id == tenant_id,
            TelemetrySample.asset_id.in_(asset_ids),
            TelemetrySample.metric == "load_kw",
            TelemetrySample.event_time >= start,
            TelemetrySample.event_time < end,
        )
        .group_by(hour)
        .order_by(hour)
    )
    rows = (await session.execute(stmt)).all()
    return {r[0]: (float(r[1]), int(r[2])) for r in rows}


async def asset_series(
    session: AsyncSession, tenant_id: uuid.UUID, asset_id: uuid.UUID, metric: str, start: dt.datetime, end: dt.datetime
) -> list[TelemetrySample]:
    stmt = (
        select(TelemetrySample)
        .where(
            TelemetrySample.tenant_id == tenant_id,
            TelemetrySample.asset_id == asset_id,
            TelemetrySample.metric == metric,
            TelemetrySample.event_time >= start,
            TelemetrySample.event_time < end,
        )
        .order_by(TelemetrySample.event_time)
    )
    return list((await session.scalars(stmt)).all())


async def last_sample_time(session: AsyncSession, tenant_id: uuid.UUID, asset_id: uuid.UUID) -> dt.datetime | None:
    return await session.scalar(
        select(func.max(TelemetrySample.event_time)).where(
            TelemetrySample.tenant_id == tenant_id, TelemetrySample.asset_id == asset_id
        )
    )


async def alarms_in_window(
    session: AsyncSession, tenant_id: uuid.UUID, asset_ids: list[uuid.UUID], start: dt.datetime, end: dt.datetime
) -> list[Alarm]:
    stmt = (
        select(Alarm)
        .where(
            Alarm.tenant_id == tenant_id,
            Alarm.asset_id.in_(asset_ids),
            Alarm.event_time >= start,
            Alarm.event_time <= end,
        )
        .order_by(Alarm.event_time)
    )
    return list((await session.scalars(stmt)).all())


async def weather_in_window(
    session: AsyncSession, tenant_id: uuid.UUID, region: str, start: dt.datetime, end: dt.datetime
) -> list[WeatherObservation]:
    stmt = (
        select(WeatherObservation)
        .where(
            WeatherObservation.tenant_id == tenant_id,
            WeatherObservation.region == region,
            WeatherObservation.observed_at >= start,
            WeatherObservation.observed_at <= end,
        )
        .order_by(WeatherObservation.observed_at)
    )
    return list((await session.scalars(stmt)).all())


async def maintenance_for_asset(session: AsyncSession, tenant_id: uuid.UUID, asset_id: uuid.UUID) -> list[MaintenanceRecord]:
    stmt = (
        select(MaintenanceRecord)
        .where(MaintenanceRecord.tenant_id == tenant_id, MaintenanceRecord.asset_id == asset_id)
        .order_by(MaintenanceRecord.performed_at.desc())
    )
    return list((await session.scalars(stmt)).all())


async def latest_topology(session: AsyncSession, tenant_id: uuid.UUID) -> TopologySnapshot | None:
    return await session.scalar(
        select(TopologySnapshot).where(TopologySnapshot.tenant_id == tenant_id).order_by(TopologySnapshot.version.desc()).limit(1)
    )


async def latest_risk(session: AsyncSession, tenant_id: uuid.UUID, asset_id: uuid.UUID) -> RiskAssessment | None:
    return await session.scalar(
        select(RiskAssessment)
        .where(RiskAssessment.tenant_id == tenant_id, RiskAssessment.asset_id == asset_id)
        .order_by(RiskAssessment.created_at.desc())
        .limit(1)
    )


async def substation_for_feeder(session: AsyncSession, tenant_id: uuid.UUID, feeder: Feeder) -> Substation | None:
    return await session.scalar(
        select(Substation).where(Substation.tenant_id == tenant_id, Substation.id == feeder.substation_id)
    )


@dataclass(frozen=True)
class Window:
    start: dt.datetime
    end: dt.datetime
