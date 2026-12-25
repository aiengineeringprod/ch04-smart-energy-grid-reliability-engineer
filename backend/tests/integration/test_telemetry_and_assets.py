import datetime as dt
import uuid

import pytest
from conftest import OPERATOR, headers_for

pytestmark = pytest.mark.integration


def _sample(asset, metric="load_kw", unit="kW", value=1200.0, when=None, source="scada"):
    when = when or (dt.datetime.now(dt.UTC) - dt.timedelta(seconds=uuid.uuid4().int % 3000 + 61))
    return {"asset_code": asset, "metric": metric, "value": value, "unit": unit,
            "event_time": when.isoformat(), "source": source, "sampling_interval_s": 60}


async def test_valid_batch_is_accepted_then_replay_is_recognised(client):
    batch_id = f"batch-{uuid.uuid4().hex}"
    body = {"batch_id": batch_id, "samples": [_sample("TX-N1-02"), _sample("TX-N1-02", "temperature_c", "degC", 55.5)]}
    r1 = await client.post("/v1/telemetry/batches", json=body, headers=headers_for(OPERATOR))
    assert r1.status_code == 201
    assert r1.json()["accepted"] == 2 and r1.json()["replayed"] is False
    r2 = await client.post("/v1/telemetry/batches", json=body, headers=headers_for(OPERATOR))
    assert r2.status_code == 201
    assert r2.json()["replayed"] is True
    assert r2.json()["accepted"] == 2


async def test_duplicate_delivery_under_new_batch_id_is_counted_not_inserted(client):
    sample = _sample("TX-N1-02")
    first = await client.post("/v1/telemetry/batches", json={"batch_id": f"b-{uuid.uuid4().hex}", "samples": [sample]},
                              headers=headers_for(OPERATOR))
    second = await client.post("/v1/telemetry/batches", json={"batch_id": f"b-{uuid.uuid4().hex}", "samples": [sample]},
                               headers=headers_for(OPERATOR))
    assert first.json()["accepted"] == 1
    assert second.json()["accepted"] == 0
    assert second.json()["duplicates"] == 1


async def test_bad_units_future_timestamps_and_unknown_assets_are_rejected_with_reasons(client):
    future = (dt.datetime.now(dt.UTC) + dt.timedelta(minutes=30)).isoformat()
    body = {"batch_id": f"b-{uuid.uuid4().hex}", "samples": [
        _sample("TX-N1-02", unit="MW", value=1.2),
        _sample("TX-N1-02", when=dt.datetime.fromisoformat(future)),
        _sample("NO-SUCH-ASSET"),
        _sample("TX-N1-02", "temperature_c", "degC", 900.0),
    ]}
    r = await client.post("/v1/telemetry/batches", json=body, headers=headers_for(OPERATOR))
    assert r.status_code == 201
    reasons = {item["index"]: item["reason"] for item in r.json()["rejected"]}
    assert reasons == {0: "unit_mismatch", 1: "clock_skew", 2: "unknown_asset", 3: "out_of_range"}
    assert r.json()["accepted"] == 0


async def test_empty_batch_is_a_validation_error(client):
    r = await client.post("/v1/telemetry/batches", json={"batch_id": "b-empty-0001", "samples": []},
                          headers=headers_for(OPERATOR))
    assert r.status_code == 422
    assert r.headers["content-type"].startswith("application/problem+json")


async def test_forecast_returns_bands_and_baseline_metrics(client):
    r = await client.post("/v1/forecasts", json={"feeder_code": "FDR-N1", "horizon_hours": 24},
                          headers=headers_for(OPERATOR))
    assert r.status_code == 201
    body = r.json()
    assert len(body["points"]) == 24
    for p in body["points"]:
        assert 0 <= p["p10"] <= p["p50"] <= p["p90"]
    assert {"model", "baseline", "provenance"} <= set(body["metrics"])
    assert body["baseline"] == "seasonal-naive-24h"


async def test_forecast_unknown_feeder_is_404(client):
    r = await client.post("/v1/forecasts", json={"feeder_code": "FDR-ZZ"}, headers=headers_for(OPERATOR))
    assert r.status_code == 404


async def test_asset_health_explains_factors_and_flags_stale_data(client):
    good = (await client.get("/v1/assets/TX-N1-02/health", headers=headers_for(OPERATOR))).json()
    worn = (await client.get("/v1/assets/TX-N1-01/health", headers=headers_for(OPERATOR))).json()
    assert good["health_score"] > worn["health_score"]
    assert worn["risk_band"] in {"elevated", "high"}
    assert len(worn["factors"]) == 5
    stale = (await client.get("/v1/assets/LS-N2-02/health", headers=headers_for(OPERATOR))).json()
    assert stale["data_quality"]["stale"] is True
    assert stale["confidence"] == "low"


async def test_asset_list_is_paged_and_filterable(client):
    r = await client.get("/v1/assets?limit=3&offset=0&feeder_code=FDR-N1", headers=headers_for(OPERATOR))
    body = r.json()
    assert body["limit"] == 3 and body["total"] == 5
    assert all(i["feeder_code"] == "FDR-N1" for i in body["items"])


async def test_feeders_and_topology_endpoints(client):
    feeders = (await client.get("/v1/feeders", headers=headers_for(OPERATOR))).json()
    assert {f["code"] for f in feeders["items"]} == {"FDR-N1", "FDR-N2"}
    topo = (await client.get("/v1/topology/latest", headers=headers_for(OPERATOR))).json()
    assert topo["version"] == 3 and len(topo["content_sha256"]) == 64
