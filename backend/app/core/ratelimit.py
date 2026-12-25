"""Rate limiting. The in-process sliding window is the default. FEATURE_SHARED_RATE_LIMIT=true switches to a
Redis sorted-set window (one atomic Lua script) so that several API replicas share one budget.

If Redis is unreachable the limiter falls back to the in-process window and logs a warning, so a Redis
outage degrades the shared budget rather than failing every request. That fallback is a documented risk.
"""

from __future__ import annotations

import logging
import time
import uuid

log = logging.getLogger("ratelimit")

WINDOW_SECONDS = 60.0
KEY_PREFIX = "segrid:rl:"

SLIDING_WINDOW_LUA = """
local key = KEYS[1]
local now = tonumber(ARGV[1])
local window = tonumber(ARGV[2])
local limit = tonumber(ARGV[3])
local member = ARGV[4]
redis.call('ZREMRANGEBYSCORE', key, 0, now - window)
local count = redis.call('ZCARD', key)
if count >= limit then
  local oldest = redis.call('ZRANGE', key, 0, 0, 'WITHSCORES')
  local wait = window - (now - tonumber(oldest[2]))
  return {0, tostring(wait)}
end
redis.call('ZADD', key, now, member)
redis.call('EXPIRE', key, math.ceil(window) + 1)
return {1, '0'}
"""


class RedisRateLimiter:
    """Shared sliding-window limiter. ``client`` is a redis.asyncio client (or a compatible test double)."""

    def __init__(self, client, prefix: str = KEY_PREFIX) -> None:  # type: ignore[no-untyped-def]
        self._client = client
        self._prefix = prefix
        self._script = client.register_script(SLIDING_WINDOW_LUA)

    async def check(self, key: str, limit: int, now: float | None = None) -> float | None:
        """Return None when allowed, otherwise seconds to wait."""
        now = time.time() if now is None else now
        member = f"{now:.6f}-{uuid.uuid4().hex}"
        result = await self._script(keys=[self._prefix + key], args=[f"{now:.6f}", WINDOW_SECONDS, limit, member])
        allowed = int(result[0]) == 1
        if allowed:
            return None
        wait = result[1]
        return max(0.0, float(wait.decode() if isinstance(wait, bytes) else wait))


_redis_limiter: RedisRateLimiter | None = None


def shared_limiter(redis_url: str) -> RedisRateLimiter:
    global _redis_limiter
    if _redis_limiter is None:
        import redis.asyncio as redis

        _redis_limiter = RedisRateLimiter(redis.from_url(redis_url, socket_timeout=2.0, socket_connect_timeout=2.0))
    return _redis_limiter


def reset_shared_limiter() -> None:
    global _redis_limiter
    _redis_limiter = None
