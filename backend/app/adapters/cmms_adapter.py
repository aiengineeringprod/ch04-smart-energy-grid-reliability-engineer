"""Simulated maintenance-system (CMMS) adapter for approved work orders.

The adapter never touches grid equipment. It writes to a ledger table that stands in for an
external system, and supports fault injection (ADAPTER_FAULT_MODE):

* none    - the ledger entry is written and an acknowledgement is returned.
* timeout - the external side effect happens (ledger written) but the response is lost. The
            caller must record UNKNOWN_OUTCOME and reconcile; blind retry is forbidden.
* error   - the request is rejected before any side effect (permanent failure).
"""

from __future__ import annotations

import hashlib
import uuid

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.models import AdapterLedger, utcnow


class AdapterTimeout(Exception):
    """The request may or may not have reached the external system."""


class AdapterRejected(Exception):
    """The external system refused the request; no side effect occurred."""


def _ack(idempotency_key: str) -> str:
    return "CMMS-" + hashlib.sha256(idempotency_key.encode()).hexdigest()[:12].upper()


class SimulatedCMMSAdapter:
    name = "simulated-cmms"

    def __init__(self, fault_mode: str | None = None) -> None:
        self.fault_mode = fault_mode or get_settings().adapter_fault_mode

    async def submit(
        self, session: AsyncSession, tenant_id: uuid.UUID, work_order_id: uuid.UUID, idempotency_key: str
    ) -> str:
        if self.fault_mode == "error":
            raise AdapterRejected("CMMS rejected the work order (simulated permanent error)")
        ack = _ack(idempotency_key)
        await session.execute(
            pg_insert(AdapterLedger)
            .values(
                id=uuid.uuid4(),
                tenant_id=tenant_id,
                idempotency_key=idempotency_key,
                work_order_id=work_order_id,
                ack_ref=ack,
                recorded_at=utcnow(),
            )
            .on_conflict_do_nothing(constraint="uq_adapter_idem")
        )
        if self.fault_mode == "timeout":
            raise AdapterTimeout("no acknowledgement received before deadline (simulated)")
        return ack

    async def lookup(self, session: AsyncSession, tenant_id: uuid.UUID, idempotency_key: str) -> str | None:
        from sqlalchemy import select

        return await session.scalar(
            select(AdapterLedger.ack_ref).where(
                AdapterLedger.tenant_id == tenant_id, AdapterLedger.idempotency_key == idempotency_key
            )
        )


def get_adapter() -> SimulatedCMMSAdapter:
    return SimulatedCMMSAdapter()
