"""The circuit breaker inside justdial/fetch.py's _retrying: trips only on
JustdialBlocked, opens for a cooldown, lets exactly one half-open probe
through, and resets on success."""
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from justdial import fetch


@pytest.fixture(autouse=True)
def fresh_breaker(monkeypatch):
    """Each test gets its own breaker with attempts=1 (no in-call retry
    loop masking the breaker's own open/closed state) and a tiny cooldown."""
    monkeypatch.setattr(fetch, "_breaker", fetch._Breaker(threshold=3, cooldown=0.05))
    monkeypatch.setattr(fetch, "_drop_session", lambda: None)
    yield


def _blocked():
    raise fetch.JustdialBlocked("HTTP 403")


def _timeout():
    raise fetch.JustdialUpstreamError("request failed: timeout")


def _ok():
    return "ok"


def test_breaker_stays_closed_under_threshold():
    for _ in range(2):
        with pytest.raises(fetch.JustdialBlocked):
            fetch._retrying(_blocked, attempts=1)
    assert fetch._breaker.opened_at is None


def test_breaker_opens_after_threshold_blocks_and_fails_fast(monkeypatch):
    calls = []

    def counting_blocked():
        calls.append(1)
        raise fetch.JustdialBlocked("HTTP 403")

    for _ in range(3):
        with pytest.raises(fetch.JustdialBlocked):
            fetch._retrying(counting_blocked, attempts=1)
    assert fetch._breaker.opened_at is not None
    assert len(calls) == 3

    # breaker is open: the next call must not touch the network at all
    with pytest.raises(fetch.JustdialBlocked, match="circuit breaker open"):
        fetch._retrying(counting_blocked, attempts=1)
    assert len(calls) == 3


def test_timeouts_never_trip_the_breaker():
    for _ in range(10):
        with pytest.raises(fetch.JustdialUpstreamError):
            fetch._retrying(_timeout, attempts=1)
    assert fetch._breaker.opened_at is None
    assert fetch._breaker.fail_count == 0


def test_success_resets_the_streak():
    for _ in range(2):
        with pytest.raises(fetch.JustdialBlocked):
            fetch._retrying(_blocked, attempts=1)
    assert fetch._retrying(_ok, attempts=1) == "ok"
    assert fetch._breaker.fail_count == 0
    assert fetch._breaker.opened_at is None


def test_half_open_probe_after_cooldown_recovers_on_success():
    for _ in range(3):
        with pytest.raises(fetch.JustdialBlocked):
            fetch._retrying(_blocked, attempts=1)
    assert fetch._breaker.opened_at is not None
    time.sleep(0.06)                       # let the cooldown elapse
    assert fetch._retrying(_ok, attempts=1) == "ok"
    assert fetch._breaker.opened_at is None
    assert fetch._breaker.fail_count == 0


def test_half_open_probe_reopens_on_another_block():
    for _ in range(3):
        with pytest.raises(fetch.JustdialBlocked):
            fetch._retrying(_blocked, attempts=1)
    time.sleep(0.06)
    with pytest.raises(fetch.JustdialBlocked):
        fetch._retrying(_blocked, attempts=1)
    assert fetch._breaker.opened_at is not None


def test_concurrent_calls_cannot_bypass_the_breaker():
    """While the breaker is open, every concurrent caller must be denied —
    no thread sneaks a network attempt through at once."""
    for _ in range(3):
        with pytest.raises(fetch.JustdialBlocked):
            fetch._retrying(_blocked, attempts=1)
    calls = []

    def counting_blocked():
        calls.append(1)
        raise fetch.JustdialBlocked("HTTP 403")

    def worker():
        try:
            fetch._retrying(counting_blocked, attempts=1)
        except fetch.JustdialBlocked:
            pass

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(lambda _: worker(), range(8)))
    assert calls == []                     # breaker still open: none reached the network


def test_only_one_probe_runs_at_a_time_during_half_open():
    for _ in range(3):
        with pytest.raises(fetch.JustdialBlocked):
            fetch._retrying(_blocked, attempts=1)
    time.sleep(0.06)

    started = []
    release = pytest.importorskip("threading").Event()

    def slow_probe():
        started.append(1)
        release.wait(timeout=1)
        return "ok"

    def fast_denied_attempt():
        # fired slightly after the probe has claimed the slot
        time.sleep(0.01)
        with pytest.raises(fetch.JustdialBlocked, match="circuit breaker open"):
            fetch._retrying(_blocked, attempts=1)

    with ThreadPoolExecutor(max_workers=2) as pool:
        probe_future = pool.submit(fetch._retrying, slow_probe, 1)
        denied_future = pool.submit(fast_denied_attempt)
        denied_future.result(timeout=2)
        release.set()
        assert probe_future.result(timeout=2) == "ok"
    assert len(started) == 1
