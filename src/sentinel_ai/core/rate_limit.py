import time
from collections import OrderedDict
from typing import Any

from fastapi import HTTPException, status
from redis.asyncio import Redis
from redis.exceptions import RedisError


class RedisRateLimiter:
    """Fixed-window Redis rate limiter.

    Fail-open policy: if Redis is unavailable, requests are allowed rather than
    causing a full API outage, while logging/tracking the degradation.
    """

    def __init__(
        self, redis_client: Redis | None, limit: int, window_seconds: int = 60
    ):
        self.redis = redis_client
        self.limit = limit
        self.window_seconds = window_seconds

    async def check(self, key: str) -> None:
        if self.redis is None:
            return
        try:
            count = await self.redis.incr(key)
            if count == 1:
                await self.redis.expire(key, self.window_seconds)
            if count > self.limit:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Rate limit exceeded. Please retry later.",
                )
        except RedisError:
            # Fail-open when Redis is unreachable
            return


class BoundedTTLCache:
    """Bounded in-memory TTL cache for read-only diagnostic queries."""

    def __init__(self, max_size: int = 256, ttl_seconds: float = 30.0):
        self.max_size = max_size
        self.ttl_seconds = ttl_seconds
        self._store: OrderedDict[tuple[str, ...], tuple[float, Any]] = OrderedDict()

    def get(self, key: tuple[str, ...]) -> Any | None:
        entry = self._store.get(key)
        if entry is None:
            return None
        expires_at, value = entry
        if time.monotonic() > expires_at:
            self._store.pop(key, None)
            return None
        self._store.move_to_end(key)
        return value

    def set(self, key: tuple[str, ...], value: Any) -> None:
        if key in self._store:
            self._store.move_to_end(key)
        self._store[key] = (time.monotonic() + self.ttl_seconds, value)
        while len(self._store) > self.max_size:
            self._store.popitem(last=False)
