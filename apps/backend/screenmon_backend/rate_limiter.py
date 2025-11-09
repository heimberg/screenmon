"""Simple in-memory rate limiter used for demo purposes."""

from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Deque, Dict


@dataclass(slots=True)
class RateLimitError(Exception):
    retry_after_seconds: int


class RateLimiter:
    """Token bucket style limiter with 1-minute windows."""

    def __init__(self) -> None:
        self._hits: Dict[str, Deque[datetime]] = defaultdict(deque)

    def check(self, key: str, limit: int, window: timedelta) -> None:
        now = datetime.now(timezone.utc)
        bucket = self._hits[key]
        boundary = now - window
        while bucket and bucket[0] < boundary:
            bucket.popleft()
        if len(bucket) >= limit:
            retry_after = int((bucket[0] + window - now).total_seconds()) + 1
            raise RateLimitError(retry_after_seconds=max(retry_after, 1))
        bucket.append(now)
