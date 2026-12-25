import datetime as dt
import math

import pytest

from app.domain.forecasting import (
    PERIOD,
    backtest,
    mae,
    mape,
    prediction_interval,
    profile_model,
    seasonal_naive,
)
from app.domain.health import score_asset
from app.domain.state_machines import (
    NODE_ORDER,
    NODE_TO_STATUS,
    InvalidTransition,
    assert_run_transition,
    assert_work_order_transition,
)
from app.domain.units import confidence_label, quality_score, validate_sample

NOW = dt.datetime(2026, 6, 1, 12, tzinfo=dt.UTC)


# ---- Health scoring -----------------------------------------------------------------------
def test_healthier_asset_scores_higher_than_worn_asset():
    good, good_band, _ = score_asset(90, 5, 30, 0, 0.0)
    bad, bad_band, _ = score_asset(40, 35, 400, 3, 3.0)
    assert good > bad
    assert good_band == "low"
    assert bad_band == "high"


def test_factor_contributions_explain_the_score():
    health, _, factors = score_asset(46, 33, 400, 2, 0.96)
    risk = sum(f.contribution for f in factors)
    assert math.isclose(health, round(100 - risk, 2), abs_tol=0.02)
    assert factors == sorted(factors, key=lambda f: f.contribution, reverse=True)
    assert {f.name for f in factors} == {"condition", "age", "maintenance_recency", "failure_history", "thermal_anomaly"}


def test_thermal_z_is_clamped_to_its_weight():
    _, _, factors = score_asset(100, 0, 0, 0, 99.0)
    thermal = next(f for f in factors if f.name == "thermal_anomaly")
    assert thermal.contribution == pytest.approx(15.0)


# ---- Units and quality ----------------------------------------------------------------------
@pytest.mark.parametrize(
    "metric,unit,value,skew_min,reason",
    [
        ("load_kw", "MW", 5.0, 0, "unit_mismatch"),
        ("temperature_c", "degF", 80.0, 0, "unit_mismatch"),
        ("load_kw", "kW", -1.0, 0, "out_of_range"),
        ("temperature_c", "degC", 400.0, 0, "out_of_range"),
        ("load_kw", "kW", 10.0, 30, "clock_skew"),
        ("bogus", "kW", 1.0, 0, "unknown_metric"),
    ],
)
def test_bad_samples_are_rejected_with_reason(metric, unit, value, skew_min, reason):
    when = NOW + dt.timedelta(minutes=skew_min)
    verdict = validate_sample(metric, unit, value, when, NOW, dt.timedelta(minutes=5))
    assert not verdict.accepted
    assert verdict.reason == reason


def test_valid_sample_is_accepted():
    assert validate_sample("load_kw", "kW", 1200.0, NOW - dt.timedelta(hours=1), NOW, dt.timedelta(minutes=5)).accepted


def test_naive_timestamp_is_rejected():
    verdict = validate_sample("load_kw", "kW", 10.0, dt.datetime(2026, 6, 1, 11), NOW, dt.timedelta(minutes=5))
    assert verdict.reason == "naive_timestamp"


def test_stale_data_caps_quality_and_confidence():
    assert quality_score(0, 100, stale=True, rejected_ratio=0) <= 0.4
    assert confidence_label(0.95, stale=True) == "low"
    assert confidence_label(0.95, stale=False) == "high"
    assert confidence_label(0.6, stale=False) == "medium"


def test_gaps_reduce_quality_score():
    full = quality_score(0, 100, False, 0)
    gappy = quality_score(20, 100, False, 0)
    assert gappy < full


# ---- Forecasting ----------------------------------------------------------------------------
def _sine_history(days: int = 14, noise: float = 0.0) -> list[float]:
    import random

    rng = random.Random(7)
    out = []
    for h in range(days * 24):
        hod = h % 24
        out.append(1000 + 300 * math.sin(2 * math.pi * (hod - 15) / 24) + rng.gauss(0, noise))
    return out


def test_seasonal_naive_repeats_last_day():
    hist = _sine_history(3)
    fc = seasonal_naive(hist, 30)
    assert fc[:24] == hist[-24:]
    assert fc[24] == hist[-24]


def test_profile_model_recovers_daily_shape_on_clean_signal():
    hist = _sine_history(14, noise=0.0)
    fc, sigma = profile_model(hist, 24)
    actual = _sine_history(15, noise=0.0)[-24:]
    assert mae(actual, fc) < 5.0
    assert sigma < 5.0


def test_backtest_reports_both_models_and_percentage_error():
    hist = _sine_history(14, noise=25.0)
    result = backtest(hist, holdout=PERIOD)
    assert set(result) == {"model", "baseline"}
    assert result["model"]["mape"] >= 0


def test_prediction_interval_is_ordered_and_non_negative():
    p10, p50, p90 = prediction_interval(10.0, 50.0)
    assert 0.0 <= p10 <= p50 <= p90
    assert prediction_interval(1.0, 100.0)[0] == 0.0


def test_forecast_rejects_short_history():
    with pytest.raises(ValueError):
        seasonal_naive([1.0] * 10, 5)
    with pytest.raises(ValueError):
        profile_model([1.0] * 30, 5)


def test_mape_ignores_zero_actuals():
    assert mape([0.0, 100.0], [5.0, 110.0]) == pytest.approx(10.0)


# ---- State machines ---------------------------------------------------------------------------
def test_run_happy_path_is_valid():
    prev = "created"
    for node in NODE_ORDER:
        nxt = NODE_TO_STATUS[node]
        assert_run_transition(prev, nxt)
        prev = nxt
    assert prev == "awaiting_review"


def test_run_cannot_skip_a_node():
    with pytest.raises(InvalidTransition):
        assert_run_transition("created", "diagnosed")


def test_terminal_run_cannot_move():
    with pytest.raises(InvalidTransition):
        assert_run_transition("completed", "awaiting_review")


def test_unknown_outcome_only_reconciles_never_executes():
    assert_work_order_transition("unknown_outcome", "succeeded")
    assert_work_order_transition("unknown_outcome", "failed")
    with pytest.raises(InvalidTransition):
        assert_work_order_transition("unknown_outcome", "executing")


def test_work_order_cannot_execute_without_approval():
    with pytest.raises(InvalidTransition):
        assert_work_order_transition("pending_approval", "executing")
    with pytest.raises(InvalidTransition):
        assert_work_order_transition("draft", "approved")
