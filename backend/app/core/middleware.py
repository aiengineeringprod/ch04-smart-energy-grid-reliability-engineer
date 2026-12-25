"""HTTP middleware: correlation IDs, trace context, metrics, and per-principal rate limiting (429)."""

from __future__ import annotations

import hashlib
import logging
import time
import uuid
from collections import defaultdict, deque

from fastapi import FastAPI, Request
from fastapi.responses import Response

from app.core.config import get_settings
from app.core.context import correlation_id_var, trace_id_var
from app.core.errors import problem_response
from app.core.features import get_features
from app.core.ratelimit import shared_limiter
from app.core.telemetry import HTTP_LATENCY, HTTP_REQUESTS, tracer

log = logging.getLogger("middleware")
_WINDOW_SECONDS = 60.0
_hits: dict[str, deque[float]] = defaultdict(deque)
_EXEMPT_PREFIXES = ("/metrics", "/docs", "/openapi.json", "/redoc", "/v1/health")


def _limit_key(request: Request) -> str:
    auth = request.headers.get("authorization", "")
    if auth:
        return "tok:" + hashlib.sha256(auth.encode()).hexdigest()[:16]
    return "ip:" + (request.client.host if request.client else "unknown")


def check_rate_limit(key: str, limit: int, now: float | None = None) -> float | None:
    """Return None when allowed, otherwise seconds to wait (sliding window)."""
    now = time.monotonic() if now is None else now
    window = _hits[key]
    while window and now - window[0] > _WINDOW_SECONDS:
        window.popleft()
    if len(window) >= limit:
        return max(0.0, _WINDOW_SECONDS - (now - window[0]))
    window.append(now)
    return None


async def _limit(key: str, settings) -> float | None:  # type: ignore[no-untyped-def]
    """In-process window by default; Redis-backed when FEATURE_SHARED_RATE_LIMIT is on (falls back on error)."""
    features = get_features()
    if features.shared_rate_limit and settings.redis_url:
        try:
            return await shared_limiter(settings.redis_url).check(key, settings.rate_limit_per_minute)
        except Exception:  # noqa: BLE001 - degraded mode is logged and documented
            log.warning("shared rate limit unavailable; using in-process window", extra={"event": "ratelimit_fallback"})
    return check_rate_limit(key, settings.rate_limit_per_minute)


def reset_rate_limits() -> None:
    _hits.clear()


def install_middleware(app: FastAPI) -> None:
    @app.middleware("http")
    async def request_context(request: Request, call_next):  # type: ignore[no-untyped-def]
        correlation_id = request.headers.get("x-correlation-id") or str(uuid.uuid4())
        correlation_id_var.set(correlation_id)
        path = request.url.path
        with tracer().start_as_current_span("http.request") as span:
            span.set_attribute("http.request.method", request.method)
            span.set_attribute("url.path", path)
            span.set_attribute("correlation.id", correlation_id)
            ctx = span.get_span_context()
            trace_id_var.set(format(ctx.trace_id, "032x") if ctx.is_valid else uuid.uuid4().hex)
            return await _handle(request, call_next, correlation_id, path)

    async def _handle(request, call_next, correlation_id, path):  # type: ignore[no-untyped-def]

        if not path.startswith(_EXEMPT_PREFIXES):
            wait = await _limit(_limit_key(request), get_settings())
            if wait is not None:
                response = problem_response(
                    request, 429, "rate_limited", "Too many requests", f"retry after {int(wait) + 1}s",
                    headers={"Retry-After": str(int(wait) + 1)},
                )
                response.headers["X-Correlation-ID"] = correlation_id
                return response

        started = time.perf_counter()
        response: Response = await call_next(request)
        route = request.scope.get("route")
        route_path = getattr(route, "path", "unmatched")
        HTTP_REQUESTS.labels(request.method, route_path, str(response.status_code)).inc()
        HTTP_LATENCY.labels(route_path).observe(time.perf_counter() - started)
        response.headers["X-Correlation-ID"] = correlation_id
        return response
