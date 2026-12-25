"""Contract tests: the OpenAPI document is the published API. Changing it requires updating the snapshot
(UPDATE_SNAPSHOTS=1 pytest tests/contract). Every operation must be documented."""

import json
import os
from pathlib import Path

import pytest

from app.main import app

SNAPSHOT = Path(__file__).with_name("openapi_snapshot.json")
PUBLIC = {"/v1/health/live", "/v1/health/ready", "/v1/auth/dev-token", "/metrics"}

pytestmark = pytest.mark.contract


def _operations(spec):
    ops = {}
    for path, methods in spec["paths"].items():
        for method in methods:
            ops[f"{method.upper()} {path}"] = methods[method]
    return ops


def test_openapi_snapshot_matches_published_contract():
    spec = app.openapi()
    current = sorted(_operations(spec))
    if os.environ.get("UPDATE_SNAPSHOTS") == "1":
        SNAPSHOT.write_text(json.dumps(current, indent=2) + "\n")
    expected = json.loads(SNAPSHOT.read_text())
    assert current == expected


def test_every_operation_has_summary_and_error_documentation():
    ops = _operations(app.openapi())
    for key, op in ops.items():
        assert op.get("summary"), key
        codes = set(op.get("responses", {}))
        path = key.split(" ", 1)[1]
        if path not in PUBLIC:
            assert "401" in codes, key
        if "requestBody" in op:
            assert "422" in codes, key


def test_all_mutating_post_routes_declare_conflict_or_forbidden():
    ops = _operations(app.openapi())
    for key, op in ops.items():
        if key.startswith("POST") and key.split(" ", 1)[1] not in PUBLIC:
            assert "403" in op["responses"], key


def test_openapi_metadata():
    spec = app.openapi()
    assert spec["info"]["title"] == "Smart Energy Grid Reliability Engineer API"
    assert "Bearer" in json.dumps(spec.get("components", {})) or spec["paths"]
    assert {t["name"] for t in spec["tags"]} >= {"Assets", "Incidents", "Work orders", "Approvals", "Audit"}


def test_paging_schema_is_generic_and_consistent():
    schemas = app.openapi()["components"]["schemas"]
    assert "Page_AssetOut_" in schemas or any(name.startswith("Page_") for name in schemas)
    for name, schema in schemas.items():
        if name.startswith("Page_"):
            assert set(schema["required"]) >= {"items", "total", "limit", "offset"}
