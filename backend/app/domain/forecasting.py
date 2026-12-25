"""Deterministic load forecasting: seasonal-naive baseline versus an hour-of-day profile model.

Both models are pure functions over a list of hourly values. Evaluation holds out the last
24 hours, so MAE/MAPE for the model and the baseline are directly comparable (PRD section 14).
"""

from __future__ import annotations

import math
from statistics import mean, pstdev

PERIOD = 24
Z_P90 = 1.2816


def seasonal_naive(history: list[float], horizon: int) -> list[float]:
    if len(history) < PERIOD:
        raise ValueError("seasonal naive needs at least 24 hourly points")
    last_day = history[-PERIOD:]
    return [last_day[h % PERIOD] for h in range(horizon)]


def profile_model(history: list[float], horizon: int, days: int = 7) -> tuple[list[float], float]:
    """Hour-of-day profile over the last `days` days with a deseasonalised level.

    Returns (forecast, residual_sigma) where sigma is the std of in-sample residuals.
    """
    if len(history) < PERIOD * 2:
        raise ValueError("profile model needs at least 48 hourly points")
    window = history[-PERIOD * days :]
    overall = mean(window)
    profile = []
    for hour in range(PERIOD):
        vals = window[hour::PERIOD]
        profile.append(mean(vals))
    index = [p / overall if overall else 1.0 for p in profile]
    recent = history[-PERIOD:]
    n = len(history)
    # Level: average of the last day after removing the seasonal index of each hour.
    level_values = [recent[i] / index[(n - PERIOD + i) % PERIOD] for i in range(PERIOD)]
    level = mean(level_values)
    forecast = [level * index[(n + h) % PERIOD] for h in range(horizon)]
    residuals = [window[i] - profile[(len(history) - len(window) + i) % PERIOD] for i in range(len(window))]
    sigma = pstdev(residuals) if len(residuals) > 1 else 0.0
    return forecast, sigma


def mae(actual: list[float], predicted: list[float]) -> float:
    return round(mean(abs(a - p) for a, p in zip(actual, predicted)), 3)


def mape(actual: list[float], predicted: list[float]) -> float:
    terms = [abs(a - p) / abs(a) for a, p in zip(actual, predicted) if a]
    return round(100.0 * mean(terms), 3) if terms else math.nan


def backtest(history: list[float], holdout: int = PERIOD) -> dict[str, dict[str, float]]:
    """Fit on history[:-holdout], forecast the holdout, and score model vs seasonal-naive baseline."""
    train, actual = history[:-holdout], history[-holdout:]
    model_fc, _ = profile_model(train, holdout)
    base_fc = seasonal_naive(train, holdout)
    return {
        "model": {"mae": mae(actual, model_fc), "mape": mape(actual, model_fc)},
        "baseline": {"mae": mae(actual, base_fc), "mape": mape(actual, base_fc)},
    }


def prediction_interval(point: float, sigma: float) -> tuple[float, float, float]:
    """Return (p10, p50, p90) around a point forecast using a normal residual approximation."""
    p10 = max(0.0, point - Z_P90 * sigma)
    p90 = point + Z_P90 * sigma
    return round(p10, 2), round(point, 2), round(p90, 2)
