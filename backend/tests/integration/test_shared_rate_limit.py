"""FEATURE_SHARED_RATE_LIMIT against a real Redis. Opt-in: runs only when TEST_REDIS_URL is set, for example
`docker compose --profile shared-rate-limit up -d redis` and then
`docker compose run --rm --no-deps -e TEST_REDIS_URL=redis://redis:6379/0 api python -m pytest tests/integration/test_shared_rate_limit.py`."""

from __future__ import annotations

import os
import uuid

import pytest

from app.core.ratelimit import RedisRateLimiter

pytestmark = pytest.mark.integration

REDIS_URL = os.environ.get("TEST_REDIS_URL")


@pytest.fixture
async def limiter():
    if not REDIS_URL:
        pytest.skip("TEST_REDIS_URL not set; start the redis profile to run this test")
    import redis.asyncio as redis

    client = redis.from_url(REDIS_URL, socket_timeout=2.0)
    yield RedisRateLimiter(client, prefix=f"test:{uuid.uuid4().hex}:")
    await client.aclose()


async def test_window_admits_up_to_limit_then_reports_wait(limiter):
    key = "tok:shared-a"
    results = [await limiter.check(key, 3, now=1000.0) for _ in range(4)]
    assert results[:3] == [None, None, None]
    assert results[3] is not None and 0 < results[3] <= 60.0


async def test_window_slides_and_frees_budget(limiter):
    key = "tok:shared-b"
    for t in (1000.0, 1001.0):
        assert await limiter.check(key, 2, now=t) is None
    assert await limiter.check(key, 2, now=1002.0) is not None
    assert await limiter.check(key, 2, now=1061.5) is None  # the first hit has left the 60 s window


async def test_keys_are_independent(limiter):
    assert await limiter.check("tok:x", 1, now=5.0) is None
    assert await limiter.check("tok:x", 1, now=5.1) is not None
    assert await limiter.check("tok:y", 1, now=5.2) is None


async def test_two_replicas_share_one_budget(limiter):
    """Two limiter objects on the same Redis draw from the same window (the point of the flag)."""
    import redis.asyncio as redis

    other = RedisRateLimiter(redis.from_url(REDIS_URL, socket_timeout=2.0), prefix=limiter._prefix)
    try:
        assert await limiter.check("tok:replica", 2, now=10.0) is None
        assert await other.check("tok:replica", 2, now=10.1) is None
        assert await limiter.check("tok:replica", 2, now=10.2) is not None
    finally:
        await other._client.aclose()
