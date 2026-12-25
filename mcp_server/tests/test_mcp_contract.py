"""MCP contract and security tests. None of these reach the database: refusals happen before any
repository call (token check, allowlist, schema validation), which is what they assert."""

import uuid

import pytest

from app.core.security import create_dev_token
from mcp_server.gateway import invoke
from mcp_server.server import build_server
from app.tools.registry import ALLOWLIST

EXPECTED_TOOLS = {
    "get_telemetry_quality", "get_asset_health", "list_feeder_assets", "get_maintenance_history",
    "search_knowledge", "create_work_order_draft", "execute_work_order",
}
MUTATIONS = {"create_work_order_draft", "execute_work_order"}


async def _tools():
    server = build_server()
    return {t.name: t for t in await server.list_tools()}


async def test_mcp_exposes_exactly_the_allowlisted_tools():
    tools = await _tools()
    assert set(tools) == EXPECTED_TOOLS
    assert set(tools) == set(ALLOWLIST)


async def test_every_tool_requires_a_bearer_token_argument():
    for name, tool in (await _tools()).items():
        schema = tool.inputSchema
        assert "access_token" in schema["properties"], name
        assert "access_token" in schema.get("required", []), name


async def test_mutation_tools_are_marked_and_execute_requires_approval_token():
    tools = await _tools()
    for name in MUTATIONS:
        assert tools[name].description.startswith("MUTATION"), name
    execute = tools["execute_work_order"].inputSchema
    assert "approval_token" in execute["required"]
    assert execute["properties"]["approval_token"]["type"] == "string"


async def test_read_tools_are_not_marked_as_mutations():
    for name, tool in (await _tools()).items():
        if name not in MUTATIONS:
            assert "MUTATION" not in tool.description, name


async def test_invalid_token_is_refused_without_touching_the_database():
    result = await invoke("get_asset_health", "not-a-jwt", {"asset_code": "TX-N1-01"})
    assert result["ok"] is False
    assert result["error"]["code"] == "invalid_token"
    assert result["error"]["status"] == 401


async def test_forged_token_is_refused():
    import jwt

    forged = jwt.encode({"iss": "urn:smart-energy-grid:dev-issuer", "aud": "smart-energy-grid-api", "sub": "x.admin@demo.local",
                         "tid": str(uuid.uuid4()), "roles": ["admin"], "exp": 4102444800},
                        "attacker-secret-0123456789abcdef", algorithm="HS256")
    result = await invoke("execute_work_order", forged, {"work_order_id": str(uuid.uuid4()), "approval_token": "x" * 32})
    assert result["ok"] is False and result["error"]["code"] == "invalid_token"


async def test_non_allowlisted_tool_is_refused():
    token = create_dev_token("ana.operator@demo.local", uuid.uuid4(), ["admin"])
    result = await invoke("drop_database", token, {})
    assert result["ok"] is False
    assert result["error"]["code"] == "tool_not_allowlisted"


async def test_malformed_input_is_rejected_before_any_query():
    token = create_dev_token("ana.operator@demo.local", uuid.uuid4(), ["operator"])
    result = await invoke("get_asset_health", token, {"asset_code": "", "unexpected": True})
    assert result["ok"] is False
    assert result["error"]["code"] == "tool_input_invalid"


async def test_execute_rejects_short_approval_token_before_any_query():
    token = create_dev_token("sam.supervisor@demo.local", uuid.uuid4(), ["supervisor"])
    result = await invoke("execute_work_order", token, {"work_order_id": str(uuid.uuid4()), "approval_token": "short"})
    assert result["ok"] is False
    assert result["error"]["code"] == "tool_input_invalid"


async def test_operator_cannot_execute_even_with_a_token():
    token = create_dev_token("ana.operator@demo.local", uuid.uuid4(), ["operator"])
    result = await invoke("execute_work_order", token, {"work_order_id": str(uuid.uuid4()), "approval_token": "x" * 32})
    assert result["ok"] is False
    assert result["error"]["code"] == "role_permission"
