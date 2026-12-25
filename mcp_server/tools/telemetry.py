"""MCP tool group: telemetry (read-only)."""

from __future__ import annotations

from typing import Any

from mcp_server.gateway import invoke


def register(mcp) -> None:  # type: ignore[no-untyped-def]
    @mcp.tool(name="get_telemetry_quality", description="Data-quality score, stale assets and telemetry gaps for a feeder. Read-only.")
    async def get_telemetry_quality(feeder_code: str, access_token: str, window_hours: int = 24) -> dict[str, Any]:
        return await invoke("get_telemetry_quality", access_token, {"feeder_code": feeder_code, "window_hours": window_hours})
