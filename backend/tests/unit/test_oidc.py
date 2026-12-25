"""OIDC/JWKS validation (FEATURE_OIDC_JWKS) with locally generated RSA keys and a mocked JWKS response."""

from __future__ import annotations

import datetime as dt
import json
import uuid

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from app.core import security
from app.core.config import Settings
from app.core.errors import ProblemError
from app.core.features import load_features

pytestmark = pytest.mark.security

ISSUER = "https://idp.test.internal/"
AUDIENCE = "smart-energy-grid-api"
JWKS_URL = "https://idp.test.internal/jwks"
TENANT = uuid.UUID("11111111-1111-4111-8111-111111111111")


@pytest.fixture(scope="module")
def keys():
    signing = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(signing.public_key()))
    jwk.update({"kid": "kid-1", "use": "sig", "alg": "RS256"})
    return {"signing": signing, "other": other, "jwks": {"keys": [jwk]}}


@pytest.fixture
def oidc(monkeypatch, keys):  # type: ignore[no-untyped-def]
    settings = Settings(auth_mode="oidc", oidc_issuer=ISSUER, oidc_jwks_url=JWKS_URL, jwt_audience=AUDIENCE)
    features = load_features({"FEATURE_OIDC_JWKS": "true"})
    monkeypatch.setattr(security, "get_settings", lambda: settings)
    monkeypatch.setattr(security, "get_features", lambda: features)
    fetches: list[str] = []

    def fake_fetch(self, *args, **kwargs):  # type: ignore[no-untyped-def]
        fetches.append(self.uri)
        return keys["jwks"]

    monkeypatch.setattr(jwt.PyJWKClient, "fetch_data", fake_fetch)
    security._jwks_client.cache_clear()
    yield fetches
    security._jwks_client.cache_clear()


def _token(private, *, kid="kid-1", alg="RS256", **claims):  # type: ignore[no-untyped-def]
    now = dt.datetime.now(dt.UTC)
    payload = {"iss": ISSUER, "aud": AUDIENCE, "sub": "ana@idp.test", "tid": str(TENANT), "roles": ["operator"],
               "iat": now, "exp": now + dt.timedelta(minutes=5)}
    payload.update(claims)
    headers = {"kid": kid} if kid else {}
    return jwt.encode(payload, private, algorithm=alg, headers=headers)


def test_valid_rs256_token_yields_principal_with_tenant_and_roles(oidc, keys):
    principal = security.verify_token(_token(keys["signing"]))
    assert principal.subject == "ana@idp.test"
    assert principal.tenant_id == TENANT
    assert principal.roles == frozenset({"operator"})
    assert oidc == [JWKS_URL]


def test_wrong_issuer_is_rejected(oidc, keys):
    with pytest.raises(ProblemError) as err:
        security.verify_token(_token(keys["signing"], iss="https://evil.example/"))
    assert err.value.status == 401


def test_wrong_audience_is_rejected(oidc, keys):
    with pytest.raises(ProblemError):
        security.verify_token(_token(keys["signing"], aud="another-api"))


def test_expired_token_is_rejected(oidc, keys):
    past = dt.datetime.now(dt.UTC) - dt.timedelta(minutes=10)
    with pytest.raises(ProblemError):
        security.verify_token(_token(keys["signing"], iat=past, exp=past + dt.timedelta(minutes=1)))


def test_token_without_kid_is_rejected(oidc, keys):
    with pytest.raises(ProblemError):
        security.verify_token(_token(keys["signing"], kid=None))


def test_unknown_kid_is_rejected(oidc, keys):
    with pytest.raises(ProblemError):
        security.verify_token(_token(keys["signing"], kid="kid-unknown"))


def test_signature_from_another_key_is_rejected(oidc, keys):
    with pytest.raises(ProblemError):
        security.verify_token(_token(keys["other"]))


def test_hs256_dev_token_is_rejected_when_flag_is_on(oidc, keys):
    token = jwt.encode({"iss": ISSUER, "aud": AUDIENCE, "sub": "x", "tid": str(TENANT),
                        "iat": dt.datetime.now(dt.UTC), "exp": dt.datetime.now(dt.UTC) + dt.timedelta(minutes=5)},
                       "demo-only-hs256-secret-change-me-0123456789", algorithm="HS256", headers={"kid": "kid-1"})
    with pytest.raises(ProblemError):
        security.verify_token(token)


def test_missing_tenant_claim_is_rejected(oidc, keys):
    now = dt.datetime.now(dt.UTC)
    token = jwt.encode({"iss": ISSUER, "aud": AUDIENCE, "sub": "x", "iat": now, "exp": now + dt.timedelta(minutes=5)},
                       keys["signing"], algorithm="RS256", headers={"kid": "kid-1"})
    with pytest.raises(ProblemError):
        security.verify_token(token)


def test_flag_off_keeps_the_demo_dev_issuer(monkeypatch):
    settings = Settings(auth_mode="dev")
    monkeypatch.setattr(security, "get_settings", lambda: settings)
    monkeypatch.setattr(security, "get_features", lambda: load_features({}))
    token = security.create_dev_token("ana", TENANT, ["viewer"])
    assert security.verify_token(token).roles == frozenset({"viewer"})
