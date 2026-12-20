"""In-memory sliding-window rate limiter per IP and route (Spec Annex I.6)."""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from app.errors import AppError


class RateLimiter:
    """Thread-safe sliding-window rate limiter."""

    def __init__(self, *, max_requests: int = 120, window_seconds: int = 60) -> None:
        self._max_requests = max_requests
        self._window_seconds = window_seconds
        self._hits: dict[tuple[str, str], deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, client_ip: str, route_key: str, *, now: float | None = None) -> None:
        ts = now if now is not None else time.monotonic()
        cutoff = ts - self._window_seconds
        key = (client_ip, route_key)
        with self._lock:
            q = self._hits[key]
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= self._max_requests:
                raise AppError(
                    "RATE_LIMITED",
                    f"Rate limit exceeded for {route_key}",
                    http_status=429,
                )
            q.append(ts)
