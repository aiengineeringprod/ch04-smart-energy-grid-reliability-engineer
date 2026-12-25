"""Shared agent context and the provenance envelope attached to every agent output."""

from __future__ import annotations

import dataclasses
import datetime as dt
from typing import Any

from app.core.config import get_settings
from app.llm.prompting import untrusted_block  # noqa: F401  (re-exported for agents)

AGENT_CONTRACT_VERSION = "1.0.0"


@dataclasses.dataclass
class AgentContext:
    session: Any
    tenant_id: Any
    as_of: dt.datetime
    correlation_id: str
    feeder_code: str
    window_hours: int = 24


def provenance(agent_name: str, as_of: dt.datetime, **extra: Any) -> dict[str, Any]:
    return {
        "agent": agent_name,
        "contract_version": AGENT_CONTRACT_VERSION,
        "as_of": as_of.isoformat(),
        "stale_after_minutes": get_settings().stale_telemetry_minutes,
        **extra,
    }
