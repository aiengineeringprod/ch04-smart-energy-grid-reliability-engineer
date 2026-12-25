"""Explainable asset-health scoring. Every point of risk is attributed to a named factor."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

MODEL_VERSION = "asset-health-linear-v1"
WEIGHTS: dict[str, float] = {
    "condition": 0.35,
    "age": 0.15,
    "maintenance_recency": 0.15,
    "failure_history": 0.20,
    "thermal_anomaly": 0.15,
}


@dataclass(frozen=True)
class Factor:
    name: str
    weight: float
    contribution: float  # risk points attributable to this factor (0..100 * weight)
    detail: str

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _clamp01(x: float) -> float:
    return max(0.0, min(1.0, x))


def score_asset(
    condition_index: float,
    age_years: float,
    days_since_maintenance: float,
    failures_24m: int,
    thermal_z: float,
) -> tuple[float, str, list[Factor]]:
    """Return (health_score 0..100, risk_band, factors). Higher health score is better."""
    parts = {
        "condition": (_clamp01((100.0 - condition_index) / 100.0), f"condition index {condition_index:.1f}/100"),
        "age": (_clamp01(age_years / 40.0), f"{age_years:.0f} years in service"),
        "maintenance_recency": (
            _clamp01(days_since_maintenance / 365.0),
            f"{days_since_maintenance:.0f} days since last maintenance",
        ),
        "failure_history": (_clamp01(failures_24m / 3.0), f"{failures_24m} failures in 24 months"),
        "thermal_anomaly": (_clamp01(max(thermal_z, 0.0) / 3.0), f"thermal z-score {thermal_z:.2f}"),
    }
    factors: list[Factor] = []
    risk = 0.0
    for name, weight in WEIGHTS.items():
        raw, detail = parts[name]
        contribution = round(raw * weight * 100.0, 2)
        risk += contribution
        factors.append(Factor(name=name, weight=weight, contribution=contribution, detail=detail))
    factors.sort(key=lambda f: f.contribution, reverse=True)
    health = round(max(0.0, min(100.0, 100.0 - risk)), 2)
    if health >= 70:
        band = "low"
    elif health >= 45:
        band = "elevated"
    else:
        band = "high"
    return health, band, factors
