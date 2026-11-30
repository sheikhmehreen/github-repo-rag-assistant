"""Small per-process sliding-window limits for expensive API operations."""

from __future__ import annotations

import math
import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable

from fastapi import Request

from app.core.config import get_settings
from app.core.exceptions import RateLimitExceededError

WINDOW_SECONDS = 60


class SlidingWindowLimiter:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(
        self, key: str, limit: int, window_seconds: int = WINDOW_SECONDS
    ) -> int | None:
        now = self._clock()
        with self._lock:
            hits = self._hits[key]
            while hits and now - hits[0] >= window_seconds:
                hits.popleft()
            if len(hits) >= limit:
                return max(1, math.ceil(window_seconds - (now - hits[0])))
            hits.append(now)
            return None

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


ingest_limiter = SlidingWindowLimiter()
query_limiter = SlidingWindowLimiter()


def _enforce(limiter: SlidingWindowLimiter, request: Request, limit: int) -> None:
    key = request.client.host if request.client else "unknown"
    retry_after = limiter.check(key, limit)
    if retry_after is not None:
        raise RateLimitExceededError(headers={"Retry-After": str(retry_after)})


def limit_ingest(request: Request) -> None:
    _enforce(ingest_limiter, request, get_settings().rate_limit_ingest_per_minute)


def limit_query(request: Request) -> None:
    _enforce(query_limiter, request, get_settings().rate_limit_query_per_minute)
