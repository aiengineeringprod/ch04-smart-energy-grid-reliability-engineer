"""Feeders, assets, topology and asset health."""

from __future__ import annotations

import datetime as dt
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import select

from app.api.deps import (
    COMMON_ERRORS,
    PagingDep,
    PrincipalDep,
    SessionDep,
    correlation_id,
)
from app.core.errors import ProblemError
from app.core.guard import authorize
from app.db.models import Feeder, TopologySnapshot
from app.db.repositories import get_asset, latest_topology, list_assets
from app.domain.schemas import AssetHealthOut, AssetOut, Page
from app.services.assets import asset_health

router = APIRouter(prefix="/v1", tags=["Assets"])


@router.get(
    "/assets",
    response_model=Page[AssetOut],
    summary="List grid assets (paged, tenant-scoped)",
    responses=COMMON_ERRORS,
)
async def list_grid_assets(
    session: SessionDep, principal: PrincipalDep, paging: PagingDep,
    feeder_code: Annotated[str | None, Query(max_length=40)] = None,
) -> Page[AssetOut]:
    await authorize(session, principal, "asset:read", correlation_id=correlation_id(),
                    resource_type="asset", resource_id="*")
    rows, total = await list_assets(session, principal.tenant_id, paging.limit, paging.offset, feeder_code)
    items = [AssetOut(id=a.id, code=a.code, asset_type=a.asset_type, feeder_code=f.code, install_year=a.install_year,
                      rated_kva=a.rated_kva, condition_index=a.condition_index,
                      failure_count_24m=a.failure_count_24m, last_maintenance_at=a.last_maintenance_at)
             for a, f in rows]
    return Page[AssetOut](items=items, total=total, limit=paging.limit, offset=paging.offset)


@router.get(
    "/assets/{asset_code}/health",
    response_model=AssetHealthOut,
    summary="Explainable asset health score with contributing factors",
    description="Combines condition index, age, maintenance recency, failure history and a thermal "
                "anomaly z-score. Confidence is capped to low when telemetry is stale.",
    responses=COMMON_ERRORS,
)
async def get_health(
    asset_code: str, session: SessionDep, principal: PrincipalDep,
    as_of: Annotated[dt.datetime | None, Query(description="Evaluation time (UTC); defaults to now")] = None,
) -> AssetHealthOut:
    await authorize(session, principal, "asset:read", correlation_id=correlation_id(),
                    resource_type="asset", resource_id=asset_code)
    asset = await get_asset(session, principal.tenant_id, asset_code)
    if asset is None:
        raise ProblemError(404, "not_found", "Asset not found")
    when = as_of or dt.datetime.now(dt.UTC)
    return AssetHealthOut(**await asset_health(session, principal.tenant_id, asset, when))


@router.get("/feeders", summary="List feeders with operating constraints", responses=COMMON_ERRORS)
async def list_feeders(session: SessionDep, principal: PrincipalDep) -> dict:  # type: ignore[type-arg]
    await authorize(session, principal, "asset:read", correlation_id=correlation_id(),
                    resource_type="feeder", resource_id="*")
    rows = await session.scalars(select(Feeder).where(Feeder.tenant_id == principal.tenant_id).order_by(Feeder.code))
    return {"items": [{"code": f.code, "name": f.name, "region": f.region, "rated_capacity_kw": f.rated_capacity_kw,
                       "max_transfer_kw": f.max_transfer_kw, "min_voltage_pu": f.min_voltage_pu,
                       "topology_version": f.topology_version} for f in rows]}


@router.get("/topology/latest", summary="Latest signed, versioned topology snapshot", responses=COMMON_ERRORS)
async def topology(session: SessionDep, principal: PrincipalDep) -> dict:  # type: ignore[type-arg]
    await authorize(session, principal, "asset:read", correlation_id=correlation_id(),
                    resource_type="topology", resource_id="latest")
    snap: TopologySnapshot | None = await latest_topology(session, principal.tenant_id)
    if snap is None:
        raise ProblemError(404, "not_found", "No topology snapshot for tenant")
    return {"version": snap.version, "signed_by": snap.signed_by, "content_sha256": snap.content_sha256,
            "payload": snap.payload}
