"""Work-order mutation tools (MCP group: work_orders).

create_work_order_draft: keyed by idempotency_key, creates a draft and an approval request.
execute_work_order: requires an approval token bound to the exact work order and parameters.
Neither tool can change grid equipment; the adapter is a simulated maintenance system.
"""

from __future__ import annotations

import uuid

from pydantic import BaseModel, Field

from app.adapters.cmms_adapter import SimulatedCMMSAdapter
from app.core.errors import ProblemError
from app.services import work_orders as wo_service
from app.tools.registry import ToolContext, ToolSpec, register


class DraftIn(BaseModel):
    mitigation_id: uuid.UUID
    priority: str = Field(default="routine", pattern="^(routine|urgent)$")
    idempotency_key: str = Field(min_length=8, max_length=120)


class WorkOrderRef(BaseModel):
    work_order_id: uuid.UUID
    status: str
    title: str


async def _create_draft(ctx: ToolContext, inp: DraftIn) -> WorkOrderRef:
    wo = await wo_service.create_draft(ctx.session, ctx.principal, inp.mitigation_id, inp.priority,
                                       inp.idempotency_key, ctx.correlation_id)
    if wo is None:
        raise ProblemError(404, "not_found", "Mitigation not found")
    await ctx.session.commit()
    return WorkOrderRef(work_order_id=wo.id, status=wo.status, title=wo.title)


class ExecuteIn(BaseModel):
    work_order_id: uuid.UUID
    approval_token: str = Field(min_length=16, max_length=200)


async def _execute(ctx: ToolContext, inp: ExecuteIn) -> WorkOrderRef:
    wo = await wo_service.execute(ctx.session, ctx.principal, inp.work_order_id, inp.approval_token,
                                  ctx.correlation_id, adapter=SimulatedCMMSAdapter())
    if wo is None:
        raise ProblemError(404, "not_found", "Work order not found")
    await ctx.session.commit()
    return WorkOrderRef(work_order_id=wo.id, status=wo.status, title=wo.title)


create_work_order_draft = register(ToolSpec(
    name="create_work_order_draft",
    description="Create a DRAFT maintenance work order and request approval. Does not execute.",
    permission="workorder:draft", side_effect="mutation", idempotent=True, timeout_s=15.0,
    input_model=DraftIn, output_model=WorkOrderRef, handler=_create_draft,
))
execute_work_order = register(ToolSpec(
    name="execute_work_order",
    description="Submit an APPROVED work order to the maintenance system. Requires the approval token.",
    permission="workorder:execute", side_effect="mutation", idempotent=True, timeout_s=15.0,
    input_model=ExecuteIn, output_model=WorkOrderRef, handler=_execute, requires_approval_token=True,
))
