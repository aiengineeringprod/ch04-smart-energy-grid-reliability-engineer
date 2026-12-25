"""Telemetry batch ingestion (idempotent by batch_id)."""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.api.deps import COMMON_ERRORS, PrincipalDep, SessionDep, correlation_id
from app.core.guard import authorize
from app.core.idempotency import run_idempotent
from app.domain.schemas import TelemetryBatchIn, TelemetryBatchOut
from app.services.telemetry import ingest_batch

router = APIRouter(prefix="/v1/telemetry", tags=["Telemetry"])


@router.post(
    "/batches",
    response_model=TelemetryBatchOut,
    status_code=201,
    summary="Ingest a telemetry batch (SCADA/AMI, synthetic in demo)",
    description="Validates units (kW, degC, ppm), clock skew (max 5 min in the future), ranges and asset "
                "identity. Rejected samples are reported per index. Re-sending the same batch_id replays the "
                "stored result without inserting again.",
    responses=COMMON_ERRORS,
)
async def ingest(body: TelemetryBatchIn, session: SessionDep, principal: PrincipalDep) -> JSONResponse:
    await authorize(session, principal, "telemetry:ingest", correlation_id=correlation_id(),
                    resource_type="telemetry_batch", resource_id=body.batch_id)

    async def handler():  # type: ignore[no-untyped-def]
        result = await ingest_batch(session, principal, body, correlation_id())
        return 201, result.model_dump(mode="json")

    status, payload, replayed = await run_idempotent(
        session, principal.tenant_id, "telemetry.batch", body.batch_id,
        body.model_dump(mode="json"), handler,
    )
    payload["replayed"] = replayed
    return JSONResponse(status_code=status, content=payload)
