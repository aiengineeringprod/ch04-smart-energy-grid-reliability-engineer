"""Work Order Agent: turns an approved-for-review mitigation into a DRAFT work order.

The agent never executes. Drafting goes through the allowlisted tool, which checks policy and
creates an approval request bound to the draft's exact parameters.
"""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import Principal
from app.tools.registry import ToolContext, call_tool


class WorkOrderAgent:
    name = "work_order_agent"

    async def draft(
        self,
        session: AsyncSession,
        principal: Principal,
        mitigation_id: uuid.UUID,
        priority: str,
        idempotency_key: str,
        correlation_id: str,
    ) -> dict:  # type: ignore[type-arg]
        ctx = ToolContext(session=session, principal=principal, correlation_id=correlation_id)
        result = await call_tool(
            "create_work_order_draft",
            ctx,
            {"mitigation_id": str(mitigation_id), "priority": priority, "idempotency_key": idempotency_key},
        )
        return result.model_dump(mode="json")  # type: ignore[union-attr]
