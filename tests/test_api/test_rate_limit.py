"""Token bucket behavior, including simultaneous consumers."""

import threading
from concurrent.futures import ThreadPoolExecutor
from unittest import TestCase

from api.rate_limit import TokenBucketLimiter


class TokenBucketTests(TestCase):
    def test_burst_refill_retry_time_and_separate_clients(self):
        now = [0.0]
        limiter = TokenBucketLimiter(capacity=2, refill_rate=1, clock=lambda: now[0])

        self.assertTrue(limiter.consume("client-a").allowed)
        self.assertTrue(limiter.consume("client-a").allowed)
        denied = limiter.consume("client-a")
        self.assertFalse(denied.allowed)
        self.assertEqual(denied.retry_after, 1)

        now[0] += 0.5
        self.assertFalse(limiter.consume("client-a").allowed)
        now[0] += 0.5
        self.assertTrue(limiter.consume("client-a").allowed)
        self.assertTrue(limiter.consume("client-b").allowed)

    def test_concurrent_requests_cannot_overdraw_bucket(self):
        limiter = TokenBucketLimiter(capacity=5, refill_rate=0.001)
        start = threading.Barrier(20)

        def request_token(_index):
            start.wait()
            return limiter.consume("same-client").allowed

        with ThreadPoolExecutor(max_workers=20) as executor:
            results = list(executor.map(request_token, range(20)))

        self.assertEqual(sum(results), 5)

    def test_idle_buckets_are_removed(self):
        now = [0.0]
        limiter = TokenBucketLimiter(
            capacity=1,
            refill_rate=1,
            idle_ttl=10,
            max_keys=2,
            clock=lambda: now[0],
        )
        limiter.consume("stale")
        now[0] = 11
        limiter.consume("active")
        # 64 operations trigger the regular stale bucket sweep.
        for _ in range(63):
            limiter.consume("active")
        self.assertNotIn("stale", limiter._buckets)
