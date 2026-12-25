"""MCP tool group: work orders (MUTATIONS, policy-enforced).

create_work_order_draft creates a draft and an approval request; it never executes.
execute_work_order requires the single-use approval token bound to the exact work order.
"""

from __future__ import annotations

from typing import Any

from mcp_server.gateway import invoke


def register(mcp) -> None:  # type: ignore[no-untyped-def]
    @mcp.tool(name="create_work_order_draft", description="MUTATION: create a DRAFT work order and request approval. Requires an idempotency_key of at least 8 characters.")
    async def create_work_order_draft(mitigation_id: str, idempotency_key: str, access_token: str, priority: str = "routine") -> dict[str, Any]:
        return await invoke("create_work_order_draft", access_token,
                            {"mitigation_id": mitigation_id, "priority": priority, "idempotency_key": idempotency_key})

    @mcp.tool(name="execute_work_order", description="MUTATION: submit an APPROVED work order to the maintenance system. Requires the approval token.")
    async def execute_work_order(work_order_id: str, approval_token: str, access_token: str) -> dict[str, Any]:
        return await invoke("execute_work_order", access_token,
                            {"work_order_id": work_order_id, "approval_token": approval_token})
