"""Thread-safe in-memory token bucket for expensive user submissions."""

from __future__ import annotations

import math
import os
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass


@dataclass(slots=True)
class _Bucket:
    tokens: float
    updated_at: float
    last_seen: float


@dataclass(frozen=True, slots=True)
class RateLimitDecision:
    allowed: bool
    retry_after: int
    remaining_tokens: float


class TokenBucketLimiter:
    """Allow short bursts while enforcing a steady request rate per client."""

    def __init__(
        self,
        capacity: int = 5,
        refill_rate: float = 5 / 60,
        *,
        idle_ttl: float = 3600,
        max_keys: int = 10_000,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if capacity < 1:
            raise ValueError("Token bucket capacity must be at least one.")
        if refill_rate <= 0:
            raise ValueError("Token refill rate must be greater than zero.")
        if idle_ttl <= 0 or max_keys < 1:
            raise ValueError("Bucket cleanup limits must be positive.")

        self.capacity = float(capacity)
        self.refill_rate = refill_rate
        self.idle_ttl = idle_ttl
        self.max_keys = max_keys
        self._clock = clock
        self._buckets: dict[str, _Bucket] = {}
        self._lock = threading.Lock()
        self._operations = 0

    @classmethod
    def from_environment(cls) -> TokenBucketLimiter:
        """Read optional deployment settings, defaulting to 5 requests per minute."""
        capacity = int(os.getenv("RATE_LIMIT_CAPACITY", "5"))
        refill_per_minute = float(os.getenv("RATE_LIMIT_REFILL_PER_MINUTE", "5"))
        return cls(capacity=capacity, refill_rate=refill_per_minute / 60)

    def consume(self, key: str, cost: float = 1) -> RateLimitDecision:
        """Consume tokens for one request and report its retry delay if denied."""
        if cost <= 0 or cost > self.capacity:
            raise ValueError("Request cost must be positive and no larger than capacity.")

        now = self._clock()
        with self._lock:
            bucket = self._buckets.get(key)
            if bucket is None:
                self._make_room(now)
                bucket = _Bucket(self.capacity, now, now)
                self._buckets[key] = bucket

            elapsed = max(0.0, now - bucket.updated_at)
            bucket.tokens = min(
                self.capacity,
                bucket.tokens + elapsed * self.refill_rate,
            )
            bucket.updated_at = now
            bucket.last_seen = now

            self._operations += 1
            if self._operations % 64 == 0:
                self._remove_idle(now)

            if bucket.tokens >= cost:
                bucket.tokens -= cost
                return RateLimitDecision(
                    allowed=True,
                    retry_after=0,
                    remaining_tokens=bucket.tokens,
                )

            wait = math.ceil((cost - bucket.tokens) / self.refill_rate)
            return RateLimitDecision(
                allowed=False,
                retry_after=max(1, wait),
                remaining_tokens=bucket.tokens,
            )

    def _make_room(self, now: float) -> None:
        if len(self._buckets) < self.max_keys:
            return
        self._remove_idle(now)
        if len(self._buckets) >= self.max_keys:
            oldest_key = min(
                self._buckets,
                key=lambda bucket_key: self._buckets[bucket_key].last_seen,
            )
            del self._buckets[oldest_key]

    def _remove_idle(self, now: float) -> None:
        stale_keys = [
            key
            for key, bucket in self._buckets.items()
            if now - bucket.last_seen > self.idle_ttl
        ]
        for key in stale_keys:
            del self._buckets[key]
