"""Call limits, rate limits and spend caps."""

from __future__ import annotations

import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field


@dataclass(slots=True)
class Limits:
    max_call_seconds: float = 360.0
    max_turns: int = 40
    max_unclear: int = 3
    max_confirm_reasks: int = 2
    spend_per_call_usd: float = 0.05
    spend_per_day_usd: float = 1.00
    calls_per_window: int = 10
    window_seconds: float = 600.0


class RateLimiter:
    """Sliding window limiter keyed by client address."""

    def __init__(
        self, limit: int, window: float, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self.limit = limit
        self.window = window
        self.clock = clock
        self._hits: dict[str, deque[float]] = {}

    def allow(self, key: str) -> bool:
        now = self.clock()
        q = self._hits.setdefault(key, deque())
        while q and now - q[0] > self.window:
            q.popleft()
        if len(q) >= self.limit:
            return False
        q.append(now)
        return True


@dataclass(slots=True)
class SpendMeter:
    """Tracks provider spend. Live providers are skipped once a cap is reached."""

    per_call_cap: float
    per_day_cap: float
    day_total: float = 0.0
    day: str = field(default_factory=lambda: time.strftime("%Y-%m-%d"))

    def _roll(self) -> None:
        today = time.strftime("%Y-%m-%d")
        if today != self.day:
            self.day, self.day_total = today, 0.0

    def can_spend(self, call_total: float) -> bool:
        self._roll()
        return call_total < self.per_call_cap and self.day_total < self.per_day_cap

    def add(self, usd: float) -> None:
        self._roll()
        self.day_total += usd
