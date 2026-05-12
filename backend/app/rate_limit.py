from __future__ import annotations

import time
from collections import defaultdict

from fastapi import HTTPException, Request, status
from redis import Redis
from redis.exceptions import RedisError

from app.config import get_settings


_memory_buckets: dict[str, list[float]] = defaultdict(list)


def _redis() -> Redis | None:
    try:
        return Redis.from_url(get_settings().redis_url, decode_responses=True)
    except RedisError:
        return None


def check_rate_limit(request: Request, *, scope: str, limit: int, window_seconds: int = 60) -> None:
    ip = request.client.host if request.client else "unknown"
    key = f"rate:{scope}:{ip}:{int(time.time() // window_seconds)}"
    client = _redis()
    if client:
        try:
            count = client.incr(key)
            if count == 1:
                client.expire(key, window_seconds + 5)
            if count > limit:
                raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Rate limit exceeded")
            return
        except RedisError:
            pass

    now = time.time()
    bucket_key = f"{scope}:{ip}"
    _memory_buckets[bucket_key] = [item for item in _memory_buckets[bucket_key] if item > now - window_seconds]
    if len(_memory_buckets[bucket_key]) >= limit:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Rate limit exceeded")
    _memory_buckets[bucket_key].append(now)
