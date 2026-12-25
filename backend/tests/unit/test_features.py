"""Feature flags: default OFF, strict parsing, unknown names fail, and docs stay in step with the code."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from app.core.features import FLAG_NAMES, FLAG_SPECS, FeatureFlagError, load_features

pytestmark = pytest.mark.unit


def test_every_flag_defaults_off_when_unset():
    features = load_features({})
    assert features.active() == []
    assert all(spec.default is False for spec in FLAG_SPECS)


@pytest.mark.parametrize("raw", ["1", "true", "TRUE", "yes", "on", " On "])
def test_truthy_values_enable_a_flag(raw):
    assert load_features({"FEATURE_RLS": raw}).rls is True


@pytest.mark.parametrize("raw", ["0", "false", "No", "OFF"])
def test_falsy_values_keep_a_flag_off(raw):
    assert load_features({"FEATURE_RLS": raw}).rls is False


@pytest.mark.parametrize("raw", ["maybe", "2", "", "enabled"])
def test_malformed_value_fails_startup(raw):
    with pytest.raises(FeatureFlagError, match="malformed"):
        load_features({"FEATURE_RLS": raw})


def test_unknown_flag_name_fails_startup():
    with pytest.raises(FeatureFlagError, match="unknown feature flag FEATURE_TURBO"):
        load_features({"FEATURE_TURBO": "true"})


def test_unrelated_environment_variables_are_ignored():
    assert load_features({"APP_ENV": "development", "FEATURES_ELSEWHERE": "x"}).active() == []


def test_each_flag_is_independent():
    features = load_features({"FEATURE_OTEL_EXPORTER": "1", "FEATURE_RLS": "0"})
    assert features.active() == ["OTEL_EXPORTER"]


def test_flag_names_match_property_accessors():
    features = load_features({})
    accessors = {
        "OIDC_JWKS": "oidc_jwks", "AZURE_OPENAI_EMBEDDINGS": "azure_openai_embeddings",
        "AZURE_OPENAI_CHAT": "azure_openai_chat", "OTEL_EXPORTER": "otel_exporter", "RLS": "rls",
        "SHARED_RATE_LIMIT": "shared_rate_limit", "LANGGRAPH_CHECKPOINTS": "langgraph_checkpoints",
        "REQUIRE_DB_TLS": "require_db_tls", "EXPOSE_DOCS": "expose_docs", "EXPOSE_METRICS": "expose_metrics",
    }
    assert set(accessors) == set(FLAG_NAMES)
    for name, attr in accessors.items():
        assert getattr(features, attr) is False, name


def _documented_flags() -> set[str]:
    for parent in Path(__file__).resolve().parents:
        doc = parent / "docs" / "feature-flags.md"
        if doc.exists():
            return set(re.findall(r"`FEATURE_([A-Z_]+)`", doc.read_text(encoding="utf-8")))
    return set()


@pytest.mark.skipif(not _documented_flags(), reason="docs folder is not in this image; runs in the mounted check")
def test_feature_flags_doc_lists_exactly_the_implemented_flags():
    assert _documented_flags() == FLAG_NAMES
