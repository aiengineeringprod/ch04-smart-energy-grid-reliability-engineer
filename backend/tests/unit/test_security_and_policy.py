import uuid

import jwt
import pytest

from app.core.config import DEMO_JWT_SECRET, DEV_ISSUER, Settings, get_settings
from app.core.errors import ProblemError
from app.core.policy import MUTATING_PERMISSIONS, BuiltinPolicyEngine
from app.core.redaction import REDACTED, redact_mapping, redact_value
from app.core.security import Principal, create_dev_token, verify_token

TENANT = uuid.UUID("11111111-2222-3333-4444-555555555555")


def P(*roles):
    return Principal(subject="x.user@demo.local", tenant_id=TENANT, roles=frozenset(roles))


def test_token_round_trip_keeps_tenant_and_roles():
    token = create_dev_token("ana.operator@demo.local", TENANT, ["operator", "bogus"])
    principal = verify_token(token)
    assert principal.tenant_id == TENANT
    assert principal.roles == frozenset({"operator"})


def test_token_signed_with_other_secret_is_rejected():
    forged = jwt.encode({"iss": DEV_ISSUER, "aud": "smart-energy-grid-api", "sub": "a", "tid": str(TENANT),
                         "roles": ["admin"], "exp": 4102444800}, "attacker-secret-0123456789abcdef", algorithm="HS256")
    with pytest.raises(ProblemError) as err:
        verify_token(forged)
    assert err.value.status == 401


def test_expired_token_is_rejected():
    token = jwt.encode({"iss": DEV_ISSUER, "aud": "smart-energy-grid-api", "sub": "a", "tid": str(TENANT),
                        "roles": ["admin"], "exp": 1000}, DEMO_JWT_SECRET, algorithm="HS256")
    with pytest.raises(ProblemError):
        verify_token(token)


def test_token_for_other_audience_is_rejected():
    token = jwt.encode({"iss": DEV_ISSUER, "aud": "someone-else", "sub": "a", "tid": str(TENANT),
                        "roles": ["admin"], "exp": 4102444800}, DEMO_JWT_SECRET, algorithm="HS256")
    with pytest.raises(ProblemError):
        verify_token(token)


def test_production_refuses_dev_token_issuance(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "app_env", "production")
    with pytest.raises(ProblemError) as err:
        create_dev_token("a.user@demo.local", TENANT, ["viewer"])
    assert err.value.status == 403


def test_production_config_requires_oidc_and_no_demo_secret():
    with pytest.raises(RuntimeError):
        Settings(app_env="production", seed_demo_data=False).validate_for_environment()
    with pytest.raises(RuntimeError):
        Settings(app_env="production", seed_demo_data=False, oidc_issuer="https://idp", oidc_jwks_url="https://idp/jwks").validate_for_environment()
    with pytest.raises(RuntimeError):
        Settings(app_env="production", seed_demo_data=True, oidc_issuer="https://idp", oidc_jwks_url="https://idp/jwks",
                 jwt_secret="a-real-secret-value-0123456789abcdef").validate_for_environment()


def test_invalid_fault_mode_is_refused():
    with pytest.raises(ValueError):
        Settings(adapter_fault_mode="explode").validate_for_environment()


@pytest.mark.parametrize("perm", ["telemetry:ingest", "forecast:run", "incident:diagnose", "workorder:draft"])
def test_viewer_cannot_mutate(perm):
    decision = BuiltinPolicyEngine().decide(P("viewer"), perm, read_only=False)
    assert not decision.allowed
    assert decision.rule == "role.permission"


def test_operator_cannot_approve_or_execute():
    engine = BuiltinPolicyEngine()
    assert not engine.decide(P("operator"), "approval:decide", False).allowed
    assert not engine.decide(P("operator"), "workorder:execute", False).allowed


def test_supervisor_can_approve_and_execute():
    engine = BuiltinPolicyEngine()
    assert engine.decide(P("supervisor"), "approval:decide", False).allowed
    assert engine.decide(P("supervisor"), "workorder:execute", False).allowed


def test_read_only_blocks_every_mutation_but_not_emergency_stop():
    engine = BuiltinPolicyEngine()
    for perm in MUTATING_PERMISSIONS:
        decision = engine.decide(P("admin"), perm, read_only=True)
        assert not decision.allowed, perm
        assert decision.rule == "safety.read_only"
    assert engine.decide(P("admin"), "ops:emergency_stop", read_only=True).allowed


def test_redaction_masks_sensitive_keys_and_values():
    out = redact_mapping({"patient_name": "X", "api_key": "abc", "note": "mail a@b.io Bearer abc.def",
                          "nested": {"password": "p", "ok": 1}, "list": [{"token": "t"}]})
    assert out["patient_name"] == REDACTED
    assert out["api_key"] == REDACTED
    assert "a@b.io" not in out["note"] and "abc.def" not in out["note"]
    assert out["nested"] == {"password": REDACTED, "ok": 1}
    assert out["list"][0]["token"] == REDACTED
    assert redact_value(3) == 3
