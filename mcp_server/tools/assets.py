"""MCP tool group: assets (read-only)."""

from __future__ import annotations

from typing import Any

from mcp_server.gateway import invoke


def register(mcp) -> None:  # type: ignore[no-untyped-def]
    @mcp.tool(name="get_asset_health", description="Explainable health score, risk band, factors and evidence for one asset. Read-only.")
    async def get_asset_health(asset_code: str, access_token: str) -> dict[str, Any]:
        return await invoke("get_asset_health", access_token, {"asset_code": asset_code})

    @mcp.tool(name="list_feeder_assets", description="List assets on a feeder with condition indicators. Read-only.")
    async def list_feeder_assets(feeder_code: str, access_token: str) -> dict[str, Any]:
        return await invoke("list_feeder_assets", access_token, {"feeder_code": feeder_code})
