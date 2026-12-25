"""Units, ranges and ingestion-time validation of telemetry (bad units, clock skew, out of range)."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

METRIC_UNITS: dict[str, str] = {"load_kw": "kW", "temperature_c": "degC", "oil_gas_ppm": "ppm"}
METRIC_RANGES: dict[str, tuple[float, float]] = {
    "load_kw": (0.0, 50_000.0),
    "temperature_c": (-40.0, 150.0),
    "oil_gas_ppm": (0.0, 100_000.0),
}
SAMPLING_INTERVALS_S: frozenset[int] = frozenset({60, 300, 900, 3600})


@dataclass(frozen=True)
class SampleVerdict:
    accepted: bool
    reason: str | None = None


def validate_sample(
    metric: str,
    unit: str,
    value: float,
    event_time: dt.datetime,
    now: dt.datetime,
    max_skew: dt.timedelta,
) -> SampleVerdict:
    """Reject samples that would silently corrupt conclusions. Stale data is flagged later."""
    if metric not in METRIC_UNITS:
        return SampleVerdict(False, "unknown_metric")
    if unit != METRIC_UNITS[metric]:
        return SampleVerdict(False, "unit_mismatch")
    if event_time.tzinfo is None:
        return SampleVerdict(False, "naive_timestamp")
    if event_time - now > max_skew:
        return SampleVerdict(False, "clock_skew")
    low, high = METRIC_RANGES[metric]
    if not (low <= value <= high):
        return SampleVerdict(False, "out_of_range")
    return SampleVerdict(True, None)


def quality_score(gap_count: int, expected: int, stale: bool, rejected_ratio: float) -> float:
    """0..1 data-quality score used to cap confidence. Stale data is never high confidence."""
    if expected <= 0:
        return 0.0
    completeness = max(0.0, 1.0 - gap_count / expected)
    score = completeness * (1.0 - min(rejected_ratio, 1.0))
    if stale:
        score = min(score, 0.4)
    return round(score, 3)


def confidence_label(score: float, stale: bool) -> str:
    if stale or score < 0.5:
        return "low"
    if score < 0.8:
        return "medium"
    return "high"
