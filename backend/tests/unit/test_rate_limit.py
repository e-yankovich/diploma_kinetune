"""The sliding-window rate limiter (per coach account, per login e-mail)."""

import pytest

from app.core.rate_limit import (
    COACH_REQUESTS_PER_MINUTE,
    LOGIN_FAILURES,
    LOGIN_WINDOW_SEC,
    RateLimiter,
    RateLimits,
)


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_allows_the_limit_then_says_how_long_to_wait():
    clock = Clock()
    limiter = RateLimiter(3, 60, clock=clock)
    assert [limiter.hit("a") for _ in range(3)] == [None, None, None]
    clock.now += 10
    assert limiter.hit("a") == 50  # the first event leaves the window in 50 s
    assert limiter.hit("b") is None  # other keys are independent


def test_the_window_slides():
    clock = Clock()
    limiter = RateLimiter(2, 60, clock=clock)
    limiter.hit("a")
    clock.now += 30
    limiter.hit("a")
    clock.now += 30  # the first event is now exactly 60 s old
    assert limiter.hit("a") is None
    assert limiter.hit("a") == 30


def test_a_refused_attempt_is_not_counted_and_reset_clears():
    clock = Clock()
    limiter = RateLimiter(1, 60, clock=clock)
    limiter.hit("a")
    for _ in range(5):
        limiter.hit("a")
    clock.now += 60
    assert limiter.retry_after("a") is None
    limiter.hit("a")
    limiter.reset("a")
    assert limiter.hit("a") is None


def test_memory_is_bounded():
    clock = Clock()
    limiter = RateLimiter(1, 60, clock=clock, max_keys=3)
    for key in "abc":
        limiter.hit(key)
    clock.now += 61  # a, b, c are idle now
    limiter.hit("d")
    assert set(limiter._events) == {"d"}
    for key in "efg":
        limiter.hit(key)  # all recent: the oldest key is dropped
    assert len(limiter._events) <= 3


def test_the_coach_limit_can_be_raised_for_test_stacks(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_COACH_PER_MINUTE", "2000")
    assert RateLimits().coach.limit == 2000
    monkeypatch.setenv("RATE_LIMIT_COACH_PER_MINUTE", "0")
    with pytest.raises(ValueError, match="positive whole number"):
        RateLimits()


def test_the_decided_limits(monkeypatch):
    monkeypatch.delenv("RATE_LIMIT_COACH_PER_MINUTE", raising=False)
    limits = RateLimits()
    assert (limits.coach.limit, limits.coach.window) == (COACH_REQUESTS_PER_MINUTE, 60) == (120, 60)
    assert (limits.login.limit, limits.login.window) == (LOGIN_FAILURES, LOGIN_WINDOW_SEC) == (5, 900)
