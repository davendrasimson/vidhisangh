"""Async Redis client (cache, rate limiting, ephemeral tokens).

A single lazily-created connection pool is shared across the app. Used by the
rate limiter and for short-lived artifacts such as OTP/MFA challenge state.
"""

from __future__ import annotations

import redis.asyncio as aioredis

from app.core.config import settings

_client: aioredis.Redis | None = None

POOL_CONNECTIONS = 50  # per API worker; far under Redis's own limit of 10,000 clients
POOL_WAIT_SECONDS = 5


def get_redis() -> aioredis.Redis:
    """Return the shared Redis client, creating the pool on first use."""
    global _client
    if _client is None:
        # A pool that waits for a free connection. The default pool raises "Too many
        # connections" once 100 are out at the same moment; in the load test of 1 Jan 2027 a
        # burst of sign-ins did that, and the sign-in limiter, which fails closed, answered
        # "Sign-in is temporarily unavailable" (the other limiters stopped counting). A command
        # takes under a millisecond, so waiting is the right answer; a Redis that is really
        # down still fails, after POOL_WAIT_SECONDS.
        pool = aioredis.BlockingConnectionPool.from_url(
            settings.REDIS_URL,
            max_connections=POOL_CONNECTIONS,
            timeout=POOL_WAIT_SECONDS,
            encoding="utf-8",
            decode_responses=True,
            health_check_interval=30,
        )
        _client = aioredis.Redis.from_pool(pool)
    return _client


async def ping_redis() -> bool:
    return bool(await get_redis().ping())


async def close_redis() -> None:
    global _client
    if _client is not None:
        await _client.aclose()
        _client = None
