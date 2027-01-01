"""What the load test of 1 Jan 2027 changed: password hashing off the event loop, and a cache
connection pool that waits.

Argon2 takes tens of milliseconds by design. Hashed inside a request it stopped every other
request the worker was serving. Request code uses the async forms.
"""

import ast
import asyncio
import time
from pathlib import Path

from app.core import security

APP = Path(__file__).resolve().parents[1] / "app"


async def test_async_forms_hash_and_verify_as_the_plain_ones_do() -> None:
    hashed = await security.hash_password_async("a-long-enough-password")
    assert hashed.startswith("$argon2id$")
    assert await security.verify_password_async("a-long-enough-password", hashed) is True
    assert await security.verify_password_async("another-password", hashed) is False
    assert await security.verify_password_async("anything", "not-a-hash") is False
    assert security.verify_password("a-long-enough-password", hashed) is True


async def test_the_event_loop_keeps_running_while_passwords_are_hashed() -> None:
    started = time.perf_counter()
    security.hash_password("warm-up-and-the-cost-of-one-hash")
    one_hash = time.perf_counter() - started

    gaps: list[float] = []
    done = asyncio.Event()

    async def ticker() -> None:
        last = time.perf_counter()
        while not done.is_set():
            await asyncio.sleep(0.001)
            now = time.perf_counter()
            gaps.append(now - last)
            last = now

    tick = asyncio.create_task(ticker())
    t0 = time.perf_counter()
    work = (security.hash_password_async(f"password-number-{i}") for i in range(6))
    hashes = await asyncio.gather(*work)
    took = time.perf_counter() - t0
    done.set()
    await tick

    assert len(set(hashes)) == 6
    # Six hashes on two threads take at least about three hashes' time; the loop must have turned
    # many times meanwhile, and never stood still for anything like one hash.
    assert took > one_hash
    assert len(gaps) > 20, f"the loop turned only {len(gaps)} times in {took * 1000:.0f} ms"
    stood = max(gaps) * 1000
    assert max(gaps) < max(0.6 * one_hash, 0.03), f"the loop stood still for {stood:.0f} ms"


def test_request_code_never_hashes_a_password_inside_the_event_loop() -> None:
    """Under app/modules no async function may call the blocking forms."""
    offenders = []
    for path in sorted((APP / "modules").rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for fn in ast.walk(tree):
            if not isinstance(fn, ast.AsyncFunctionDef):
                continue
            for node in ast.walk(fn):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                        and node.func.attr in ("hash_password", "verify_password"):
                    offenders.append(f"{path.relative_to(APP)}:{node.lineno} {fn.name}")
    assert offenders == []


async def test_the_cache_pool_waits_for_a_connection_instead_of_failing() -> None:
    """More commands at once than the pool has connections must wait their turn, not fail.

    The default pool raised "Too many connections"; sign-in, whose limiter fails closed, then
    answered 503 (load test of 1 Jan 2027, 300 sign-ins at once; none after the change).
    """
    import redis.asyncio as aioredis

    import app.core.redis as redis_module

    saved = redis_module._client
    redis_module._client = None
    try:
        client = redis_module.get_redis()
        pool = client.connection_pool
        assert isinstance(pool, aioredis.BlockingConnectionPool)
        assert pool.max_connections == redis_module.POOL_CONNECTIONS
        assert pool.timeout == redis_module.POOL_WAIT_SECONDS
        # close_redis() closes the pool with the client
        assert client.auto_close_connection_pool is True
    finally:
        redis_module._client = saved
