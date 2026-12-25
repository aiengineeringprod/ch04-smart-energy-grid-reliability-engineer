"""Evaluation on a versioned golden fixture: forecast accuracy against a seasonal-naive baseline,
with a deterministic anchor so results are reproducible (PRD section 14)."""

import datetime as dt
import json
from pathlib import Path

import pytest

from app.domain.forecasting import PERIOD, backtest
from app.seed import TENANTS, build_fixture

GOLDEN = json.loads(Path(__file__).with_name("golden_forecast.json").read_text())
pytestmark = pytest.mark.eval


def _feeder_series(feeder_code: str) -> list[float]:
    """Same pipeline as the service: hourly (sum, reporting count) pairs, then build_hourly_series."""
    from app.services.forecasting import HISTORY_DAYS, build_hourly_series

    anchor = dt.datetime.fromisoformat(GOLDEN["anchor"])
    fs = build_fixture(anchor)["north-utility"]
    assets = {a["code"] for a in TENANTS["north-utility"]["assets"] if a["feeder"] == feeder_code}
    sums: dict[dt.datetime, float] = {}
    counts: dict[dt.datetime, set[str]] = {}
    for s in fs.telemetry:
        if s["metric"] == "load_kw" and s["asset_code"] in assets:
            hour = s["event_time"].replace(minute=0, second=0, microsecond=0)
            sums[hour] = sums.get(hour, 0.0) + s["value"]
            counts.setdefault(hour, set()).add(s["asset_code"])
    raw = {h: (sums[h], len(counts[h])) for h in sums}
    end = anchor
    start = end - dt.timedelta(days=HISTORY_DAYS)
    _, values, _ = build_hourly_series(raw, len(assets), start, end)
    return values


@pytest.mark.parametrize("feeder", GOLDEN["feeders"])
def test_profile_model_beats_seasonal_naive_on_golden_holdout(feeder):
    series = _feeder_series(feeder)
    result = backtest(series, holdout=PERIOD)
    print(f"\nEVAL {feeder} model={result['model']} baseline={result['baseline']}")
    # Non-inferiority against the seasonal-naive baseline (the margin is recorded in the golden file).
    assert result["model"]["mae"] <= result["baseline"]["mae"] * GOLDEN["non_inferiority_margin"]
    assert result["model"]["mape"] <= GOLDEN["max_mape_percent"]


def test_golden_dataset_is_versioned():
    assert GOLDEN["version"] == "1.0.0"
    assert GOLDEN["seed"] == "fixture-anchor"
