"""A tiny in-memory, per-IP sliding-window rate limiter.

Used to protect the unauthenticated public endpoints (`/api/public/checkup`,
`/api/public/lead`) from abuse. In-memory is fine for a single-instance app; a
multi-instance deployment would need a shared store (e.g. Redis). Disabled in
tests via `settings.RATE_LIMIT_ENABLED`.
"""
import time
from collections import defaultdict, deque
from fastapi import Request, HTTPException
from app.core.config import settings

_hits: dict[tuple, deque] = defaultdict(deque)
_WINDOW = 60.0  # seconds


def rate_limit(max_per_minute: int):
    """FastAPI dependency factory: allow at most `max_per_minute` calls per client IP."""
    def dependency(request: Request):
        if not settings.RATE_LIMIT_ENABLED:
            return
        client = request.client.host if request.client else "anon"
        key = (client, max_per_minute)
        now = time.time()
        bucket = _hits[key]
        while bucket and now - bucket[0] > _WINDOW:
            bucket.popleft()
        if len(bucket) >= max_per_minute:
            raise HTTPException(status_code=429, detail="Too many requests. Please slow down and try again shortly.")
        bucket.append(now)
    return dependency
