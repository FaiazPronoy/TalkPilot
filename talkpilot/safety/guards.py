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
        if len(self._hits) > 10_000:  # drop addresses with no hit inside the window
            self._hits = {k: q for k, q in self._hits.items() if q and now - q[-1] <= self.window}
        q = self._hits.setdefault(key, deque())
        while q and now - q[0] > self.window:
            q.popleft()
        if len(q) >= self.limit:
            return False
        q.append(now)
        return True


@dataclass(slots=True)
class SpendMeter:
    """Tracks provider spend. Live providers are skipped once a cap is reached.

    A live call reserves its whole per call cap when it starts and settles the real cost
    when it ends, so calls running at the same time cannot together pass the daily cap.
    """

    per_call_cap: float
    per_day_cap: float
    day_total: float = 0.0
    reserved: float = 0.0
    day: str = field(default_factory=lambda: time.strftime("%Y-%m-%d"))

    def _roll(self) -> None:
        today = time.strftime("%Y-%m-%d")
        if today != self.day:
            # Reservations of calls still running carry over; their cost lands on the new day.
            self.day, self.day_total = today, 0.0

    def can_spend(self, call_total: float) -> bool:
        self._roll()
        return call_total < self.per_call_cap and self.day_total + self.reserved < self.per_day_cap

    def reserve(self) -> float:
        """Hold budget for one live call. Returns the call's cap, 0 when none is left."""
        self._roll()
        left = self.per_day_cap - self.day_total - self.reserved
        amount = max(0.0, min(self.per_call_cap, left))
        self.reserved += amount
        return amount

    def settle(self, reserved: float, spent: float) -> None:
        """End a call: release its reservation and record what it really spent."""
        self._roll()
        self.reserved = max(0.0, self.reserved - reserved)
        self.day_total += spent

    def add(self, usd: float) -> None:
        self._roll()
        self.day_total += usd
