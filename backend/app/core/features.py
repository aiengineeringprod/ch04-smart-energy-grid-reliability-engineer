"""Central feature flags. Every disabled or simulated capability is an explicit ``FEATURE_<NAME>`` flag.

* Flags are read from environment variables, default OFF.
* Accepted true values: ``1 true yes on``. Accepted false values: ``0 false no off`` (case-insensitive).
* An unknown ``FEATURE_*`` name or a malformed value raises ``FeatureFlagError`` at startup.
* ``FLAG_SPECS`` is the single source of truth; ``docs/feature-flags.md`` documents the same table and
  ``tests/unit/test_features.py`` checks that the two stay in step.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache

PREFIX = "FEATURE_"
TRUE_VALUES = frozenset({"1", "true", "yes", "on"})
FALSE_VALUES = frozenset({"0", "false", "no", "off"})


class FeatureFlagError(ValueError):
    """Raised at startup for an unknown flag name or a malformed value."""


@dataclass(frozen=True)
class FlagSpec:
    name: str  # without the FEATURE_ prefix
    default: bool
    summary: str


FLAG_SPECS: tuple[FlagSpec, ...] = (
    FlagSpec("OIDC_JWKS", False, "Validate RS256 JWTs against the OIDC JWKS URL (issuer, audience, expiry, kid)."),
    FlagSpec("AZURE_OPENAI_EMBEDDINGS", False, "Use the Azure OpenAI embedding adapter for ingestion and search."),
    FlagSpec("AZURE_OPENAI_CHAT", False, "Use the Azure OpenAI chat adapter behind the LLM interface."),
    FlagSpec("OTEL_EXPORTER", False, "Export OpenTelemetry spans over OTLP/HTTP to OTEL_EXPORTER_OTLP_ENDPOINT."),
    FlagSpec("RLS", False, "PostgreSQL row-level security on tenant tables; tenant set per transaction."),
    FlagSpec("SHARED_RATE_LIMIT", False, "Rate limit counters in Redis (REDIS_URL) for multi-replica use."),
    FlagSpec("LANGGRAPH_CHECKPOINTS", False, "LangGraph PostgreSQL checkpointer; workflows resume from the checkpoint."),
    FlagSpec("REQUIRE_DB_TLS", False, "Refuse to start unless DATABASE_URL requests TLS (ssl/sslmode)."),
    FlagSpec("EXPOSE_DOCS", False, "In production, serve /docs and /openapi.json. OFF returns 404 there."),
    FlagSpec("EXPOSE_METRICS", False, "In production, serve /metrics. OFF returns 404 there."),
)

FLAG_NAMES: frozenset[str] = frozenset(spec.name for spec in FLAG_SPECS)
_DEFAULTS: dict[str, bool] = {spec.name: spec.default for spec in FLAG_SPECS}


def _parse(name: str, raw: str) -> bool:
    value = raw.strip().lower()
    if value in TRUE_VALUES:
        return True
    if value in FALSE_VALUES:
        return False
    raise FeatureFlagError(f"FEATURE_{name} has malformed value {raw!r}; use one of 1/0, true/false, yes/no, on/off")


@dataclass(frozen=True)
class Features:
    values: Mapping[str, bool]

    def enabled(self, name: str) -> bool:
        if name not in FLAG_NAMES:
            raise FeatureFlagError(f"unknown feature flag {name}")
        return bool(self.values.get(name, False))

    @property
    def oidc_jwks(self) -> bool:
        return self.enabled("OIDC_JWKS")

    @property
    def azure_openai_embeddings(self) -> bool:
        return self.enabled("AZURE_OPENAI_EMBEDDINGS")

    @property
    def azure_openai_chat(self) -> bool:
        return self.enabled("AZURE_OPENAI_CHAT")

    @property
    def otel_exporter(self) -> bool:
        return self.enabled("OTEL_EXPORTER")

    @property
    def rls(self) -> bool:
        return self.enabled("RLS")

    @property
    def shared_rate_limit(self) -> bool:
        return self.enabled("SHARED_RATE_LIMIT")

    @property
    def langgraph_checkpoints(self) -> bool:
        return self.enabled("LANGGRAPH_CHECKPOINTS")

    @property
    def require_db_tls(self) -> bool:
        return self.enabled("REQUIRE_DB_TLS")

    @property
    def expose_docs(self) -> bool:
        return self.enabled("EXPOSE_DOCS")

    @property
    def expose_metrics(self) -> bool:
        return self.enabled("EXPOSE_METRICS")

    def active(self) -> list[str]:
        return sorted(name for name in FLAG_NAMES if self.enabled(name))


def load_features(env: Mapping[str, str] | None = None) -> Features:
    """Parse all FEATURE_* variables. Pure function so tests can pass an explicit mapping."""
    source = os.environ if env is None else env
    values = dict(_DEFAULTS)
    for key, raw in source.items():
        if not key.upper().startswith(PREFIX):
            continue
        name = key[len(PREFIX):].upper()
        if name not in FLAG_NAMES:
            raise FeatureFlagError(f"unknown feature flag {key}")
        values[name] = _parse(name, raw)
    return Features(values=values)


@lru_cache
def get_features() -> Features:
    return load_features()


__all__ = ["FLAG_NAMES", "FLAG_SPECS", "FeatureFlagError", "Features", "FlagSpec", "get_features", "load_features"]
