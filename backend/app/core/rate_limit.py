"""Rate limits per coach account and per login e-mail (decided 23 Nov 2026, 16 Dec 2026).

No IP address is stored, logged or used as a key (NFR7, LR1). Public
participant endpoints have no limit here: the check-in is protected by its
window and the limit of 30 answers per session.

Sliding window: a key may have at most `limit` events in any `window`
seconds. The counters live in the memory of the backend process: they are
lost on a restart, and several backend instances would each count on their
own (then a shared store such as Redis is needed). One process serves the
prototype, so this is enough.
"""

import os
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field

# every authenticated coach request; the live counter alone takes 12 a minute.
# RATE_LIMIT_COACH_PER_MINUTE changes it only for test stacks: the end-to-end
# tests run 12 flows in parallel as ONE coach account.
COACH_REQUESTS_PER_MINUTE = 120
# failed logins (and wrong current passwords) per e-mail
LOGIN_FAILURES = 5
LOGIN_WINDOW_SEC = 15 * 60
# runs of the recommendation agent: every run costs calls of the language model
AGENT_RUNS_PER_HOUR = 10


class RateLimiter:
    def __init__(
        self,
        limit: int,
        window_sec: float,
        clock: Callable[[], float] = time.monotonic,
        max_keys: int = 10_000,
    ) -> None:
        self.limit = limit
        self.window = window_sec
        self._clock = clock
        self._max_keys = max_keys
        self._events: dict[str, deque[float]] = {}

    def _recent(self, key: str, now: float) -> deque[float] | None:
        events = self._events.get(key)
        if events is not None:
            while events and events[0] <= now - self.window:
                events.popleft()
        return events

    def retry_after(self, key: str) -> float | None:
        """Seconds until the next event is allowed, or None if it is allowed now."""
        now = self._clock()
        events = self._recent(key, now)
        if events is None or len(events) < self.limit:
            return None
        return events[0] + self.window - now

    def hit(self, key: str) -> float | None:
        """Records an event if allowed (None); otherwise records nothing and returns retry_after."""
        wait = self.retry_after(key)
        if wait is not None:
            return wait
        if key not in self._events and len(self._events) >= self._max_keys:
            self._forget_idle()
        self._events.setdefault(key, deque()).append(self._clock())
        return None

    def reset(self, key: str) -> None:
        self._events.pop(key, None)

    def _forget_idle(self) -> None:
        """Bounds the memory: drops keys without recent events, then the oldest keys."""
        now = self._clock()
        for key in [k for k in self._events if not self._recent(k, now)]:
            del self._events[key]
        while len(self._events) >= self._max_keys:
            del self._events[next(iter(self._events))]


def coach_limit_from_env() -> int:
    value = os.environ.get("RATE_LIMIT_COACH_PER_MINUTE", "")
    if not value:
        return COACH_REQUESTS_PER_MINUTE
    if not value.isdigit() or int(value) < 1:
        raise ValueError("RATE_LIMIT_COACH_PER_MINUTE must be a positive whole number")
    return int(value)


@dataclass
class RateLimits:
    """One set per application (app.state.rate_limits)."""

    coach: RateLimiter = field(default_factory=lambda: RateLimiter(coach_limit_from_env(), 60))
    login: RateLimiter = field(default_factory=lambda: RateLimiter(LOGIN_FAILURES, LOGIN_WINDOW_SEC))
    agent: RateLimiter = field(default_factory=lambda: RateLimiter(AGENT_RUNS_PER_HOUR, 60 * 60))
