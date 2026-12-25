"""Explicit, validated state machines for workflow runs and work orders (PRD sections 7 and 8)."""

from __future__ import annotations

from typing import Final


class InvalidTransition(ValueError):
    """Raised when a state change is not allowed by the transition table."""


# ---- Diagnosis workflow (LangGraph orchestrator) --------------------------------------
NODE_ORDER: Final[tuple[str, ...]] = ("quality", "context", "forecast", "health", "diagnose", "mitigate", "finalize")
NODE_TO_STATUS: Final[dict[str, str]] = {
    "quality": "quality_checked",
    "context": "context_loaded",
    "forecast": "forecast_ready",
    "health": "health_scored",
    "diagnose": "diagnosed",
    "mitigate": "mitigations_proposed",
    "finalize": "awaiting_review",
}
RUN_TERMINAL: Final[frozenset[str]] = frozenset({"completed", "cancelled", "failed", "timed_out"})
_RUN_HAPPY_PATH: Final[dict[str, str]] = {
    "created": "quality_checked",
    "quality_checked": "context_loaded",
    "context_loaded": "forecast_ready",
    "forecast_ready": "health_scored",
    "health_scored": "diagnosed",
    "diagnosed": "mitigations_proposed",
    "mitigations_proposed": "awaiting_review",
    "awaiting_review": "completed",
}
RUN_TRANSITIONS: Final[dict[str, frozenset[str]]] = {
    src: frozenset({dst, "failed", "cancelled", "timed_out"}) for src, dst in _RUN_HAPPY_PATH.items()
}


def assert_run_transition(src: str, dst: str) -> None:
    if src in RUN_TERMINAL:
        raise InvalidTransition(f"workflow run is terminal ({src}); cannot move to {dst}")
    if dst not in RUN_TRANSITIONS.get(src, frozenset()):
        raise InvalidTransition(f"illegal workflow transition {src} -> {dst}")


# ---- Work orders (approval-gated) -----------------------------------------------------
WO_STATUSES: Final[frozenset[str]] = frozenset(
    {"draft", "pending_approval", "rejected", "approved", "executing", "succeeded", "failed", "unknown_outcome"}
)
WO_TRANSITIONS: Final[dict[str, frozenset[str]]] = {
    "draft": frozenset({"pending_approval"}),
    "pending_approval": frozenset({"approved", "rejected"}),
    "approved": frozenset({"executing"}),
    "executing": frozenset({"succeeded", "failed", "unknown_outcome"}),
    # Reconciliation is the only way out of unknown_outcome. Blind retry is not allowed.
    "unknown_outcome": frozenset({"succeeded", "failed"}),
    "succeeded": frozenset(),
    "failed": frozenset(),
    "rejected": frozenset(),
}


def assert_work_order_transition(src: str, dst: str) -> None:
    if dst not in WO_TRANSITIONS.get(src, frozenset()):
        raise InvalidTransition(f"illegal work-order transition {src} -> {dst}")
