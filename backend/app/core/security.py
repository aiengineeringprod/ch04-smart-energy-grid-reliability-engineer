"""OIDC/JWT authentication. Demo mode issues tokens from a clearly labelled dev issuer.

With FEATURE_OIDC_JWKS=true, tokens must be RS256, carry a kid that the JWKS publishes, and match the
configured issuer and audience. The HS256 dev issuer is used only when the flag is OFF (demo default);
production refuses to start without the flag.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from functools import lru_cache

import jwt
from fastapi import Request

from app.core.config import DEV_ISSUER, get_settings
from app.core.errors import ProblemError
from app.core.features import get_features

ROLES: tuple[str, ...] = ("viewer", "operator", "supervisor", "admin")


@dataclass(frozen=True)
class Principal:
    subject: str
    tenant_id: uuid.UUID
    roles: frozenset[str]

    def has_role(self, role: str) -> bool:
        return role in self.roles


def create_dev_token(
    subject: str, tenant_id: uuid.UUID, roles: Iterable[str], ttl_minutes: int | None = None
) -> str:
    """DEMO ONLY. Issues a signed token from the labelled dev issuer."""
    settings = get_settings()
    if settings.is_production:
        raise ProblemError(403, "dev_issuer_disabled", "Dev token issuer is disabled in production")
    clean_roles = sorted(r for r in roles if r in ROLES)
    now = dt.datetime.now(dt.UTC)
    ttl = ttl_minutes or settings.token_ttl_minutes
    payload = {
        "iss": DEV_ISSUER,
        "aud": settings.jwt_audience,
        "sub": subject,
        "tid": str(tenant_id),
        "roles": clean_roles,
        "iat": now,
        "exp": now + dt.timedelta(minutes=ttl),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


@lru_cache
def _jwks_client(url: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(url, cache_keys=True, lifespan=300)


def _decode_oidc(token: str, settings) -> dict:  # type: ignore[no-untyped-def]
    """RS256 validation with issuer, audience, expiry, required claims and a key id (kid)."""
    header = jwt.get_unverified_header(token)
    if header.get("alg") != "RS256":
        raise jwt.InvalidAlgorithmError("only RS256 is accepted in OIDC mode")
    if not header.get("kid"):
        raise jwt.InvalidTokenError("token header has no kid")
    signing_key = _jwks_client(settings.oidc_jwks_url).get_signing_key_from_jwt(token).key
    return jwt.decode(
        token,
        signing_key,
        algorithms=["RS256"],
        audience=settings.jwt_audience,
        issuer=settings.oidc_issuer,
        options={"require": ["exp", "iss", "aud", "sub", "iat"]},
    )


def _decode_dev(token: str, settings) -> dict:  # type: ignore[no-untyped-def]
    """DEMO ONLY. HS256 from the labelled dev issuer. Refused by the production guards."""
    return jwt.decode(
        token,
        settings.jwt_secret,
        algorithms=["HS256"],
        audience=settings.jwt_audience,
        issuer=DEV_ISSUER,
        options={"require": ["exp", "iss", "aud", "sub", "iat"]},
    )


def verify_token(token: str) -> Principal:
    settings = get_settings()
    features = get_features()
    try:
        claims = _decode_oidc(token, settings) if features.oidc_jwks else _decode_dev(token, settings)
    except (jwt.PyJWTError, OSError) as exc:
        raise ProblemError(401, "invalid_token", "Invalid or expired token", type(exc).__name__) from exc
    try:
        tenant_id = uuid.UUID(str(claims["tid"]))
    except (KeyError, ValueError) as exc:
        raise ProblemError(401, "invalid_token", "Token has no valid tenant claim") from exc
    roles = frozenset(r for r in claims.get("roles", []) if r in ROLES)
    return Principal(subject=str(claims["sub"]), tenant_id=tenant_id, roles=roles)


def principal_from_request(request: Request) -> Principal | None:
    """Best-effort principal for code that must bind the tenant before it can know it (no error raised)."""
    header = request.headers.get("authorization", "")
    if not header.startswith("Bearer "):
        return None
    try:
        return verify_token(header[len("Bearer "):].strip())
    except ProblemError:
        return None


def get_principal(request: Request) -> Principal:
    header = request.headers.get("authorization", "")
    if not header.startswith("Bearer "):
        raise ProblemError(401, "unauthenticated", "Bearer token required")
    principal = verify_token(header[len("Bearer "):].strip())
    request.state.principal = principal
    return principal
