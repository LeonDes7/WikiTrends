"""Per-host request pacing with a session-wide slowdown after rate-limit responses.

Phase 0 observed HTTP 429s at ~130 req/min and continued 429s at ~20 req/min for minutes
afterwards (DATA_SOURCES.md §1.2). So one 429 slows the whole session, not just one request:
the rate is halved and recovers linearly to the configured rate over ``recovery_s``.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field

Clock = Callable[[], float]
Sleep = Callable[[float], None]


@dataclass
class HostLimiter:
    requests_per_minute: float
    recovery_s: float = 600.0
    min_factor: float = 1 / 16
    clock: Clock = time.monotonic
    sleep: Sleep = time.sleep
    _next_allowed: float = field(default=0.0, init=False)
    _factor_at_penalty: float = field(default=1.0, init=False)
    _penalty_at: float | None = field(default=None, init=False)

    def factor(self) -> float:
        """Current fraction of the configured rate (1.0 = full speed)."""
        if self._penalty_at is None:
            return 1.0
        elapsed = self.clock() - self._penalty_at
        if elapsed >= self.recovery_s:
            self._penalty_at = None
            return 1.0
        start = self._factor_at_penalty
        return start + (1.0 - start) * (elapsed / self.recovery_s)

    def interval(self) -> float:
        return 60.0 / (self.requests_per_minute * self.factor())

    def acquire(self) -> float:
        """Block until a request may be sent; return the seconds waited."""
        now = self.clock()
        wait = max(0.0, self._next_allowed - now)
        if wait > 0:
            self.sleep(wait)
        self._next_allowed = max(now, self._next_allowed) + self.interval()
        return wait

    def penalize(self, retry_after_s: float | None = None) -> None:
        """Halve the rate (from its current value) and hold all requests for ``retry_after_s``."""
        self._factor_at_penalty = max(self.min_factor, self.factor() / 2)
        self._penalty_at = self.clock()
        if retry_after_s:
            self._next_allowed = max(self._next_allowed, self.clock() + retry_after_s)
