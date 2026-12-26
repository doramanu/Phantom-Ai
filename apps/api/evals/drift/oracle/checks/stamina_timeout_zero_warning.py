import datetime as dt
import time

import stamina
from harness import check
from stamina import instrumentation


def run(on=ValueError, stop_after=None, **options):
    """Fails again and again. Returns the errors raised in the block, the backoffs
    that were announced, and the error that came out (None if a run succeeded)."""
    waits, raised = [], []
    instrumentation.set_on_retry_hooks(
        [lambda details: waits.append(round(details.wait_for, 6))]
    )
    try:
        for attempt in stamina.retry_context(on=on, **options):
            with attempt:
                if len(raised) == stop_after:
                    return raised, waits, None
                raised.append(ValueError(len(raised)))
                raise raised[-1]
    except ValueError as exc:
        return raised, waits, exc
    finally:
        instrumentation.set_on_retry_hooks(None)


FIXED = {"wait_initial": 0.05, "wait_max": 0.05, "wait_jitter": 0}


@check("timeout-none")
def timeout_none():
    start = time.monotonic()
    limited, _, error = run(attempts=None, timeout=0.3, **FIXED)
    took = time.monotonic() - start
    free, _, no_error = run(attempts=None, timeout=None, stop_after=16, **FIXED)
    return (
        1 < len(limited) < 12
        and error is limited[-1]
        and took < 1
        and len(free) == 16
        and no_error is None
    )


@check("wait-max")
def wait_max():
    _, waits, _ = run(attempts=8, wait_initial=0.01, wait_max=0.05, wait_jitter=0.02)
    return (
        len(waits) == 7
        and all(w <= 0.05 for w in waits)
        and waits[-1] == 0.05
        and waits[0] < 0.05
    )


@check("timedelta-arguments")
def timedelta_arguments():
    def ms(number):
        return dt.timedelta(milliseconds=number)

    _, waits, _ = run(
        attempts=5, wait_initial=ms(10), wait_max=ms(30), wait_jitter=ms(0)
    )
    _, jittered, _ = run(
        attempts=5, wait_initial=ms(10), wait_max=ms(500), wait_jitter=ms(40)
    )
    limited, _, error = run(attempts=None, timeout=ms(300), **FIXED)
    return (
        waits == [0.01, 0.02, 0.03, 0.03]
        and all(0 <= w - 0.01 * 2**i <= 0.0401 for i, w in enumerate(jittered))
        and any(w - 0.01 * 2**i > 0.0001 for i, w in enumerate(jittered))
        and 1 < len(limited) < 12
        and error is limited[-1]
    )


@check("first-backoff")
def first_backoff():
    # Leaves the block after the backoff is announced and before it is waited for.
    class Announced(Exception):
        pass

    seen = []

    def hook(details):
        seen.append(details.wait_for)
        raise Announced

    instrumentation.set_on_retry_hooks([hook])
    try:
        for _ in range(300):
            try:
                for attempt in stamina.retry_context(on=ValueError):
                    with attempt:
                        raise ValueError
            except Announced:
                pass
    finally:
        instrumentation.set_on_retry_hooks(None)
    return (
        len(seen) == 300
        and all(0.1 <= wait <= 1.1 for wait in seen)
        and min(seen) < 0.3
        and max(seen) > 0.9
    )


@check("last-exception")
def last_exception():
    raised = []

    @stamina.retry(on=ValueError, attempts=3, **FIXED)
    def failing():
        raised.append(ValueError(len(raised)))
        raise raised[-1]

    try:
        failing()
    except ValueError as exc:
        return len(raised) == 3 and exc is raised[2]
    return False


@check("custom-backoff")
def custom_backoff():
    default = {"attempts": 3, "wait_initial": 0.01, "wait_jitter": 0}
    return all(
        run(on=lambda exc, back=back: back, **default)[1] == expected
        for back, expected in (
            (True, [0.01, 0.02]),
            (0.07, [0.07, 0.07]),
            (dt.timedelta(milliseconds=70), [0.07, 0.07]),
        )
    )


@check("testing-mode")
def testing_mode():
    def tries():
        start = time.monotonic()
        raised, waits, error = run(attempts=1000, wait_initial=1, wait_jitter=0)
        return (
            len(raised),
            sum(waits),
            error is raised[-1],
            time.monotonic() - start < 1,
        )

    try:
        stamina.set_testing(True)
        one = tries()
        stamina.set_testing(True, attempts=3)
        three = tries()
    finally:
        stamina.set_testing(False)
    return one == (1, 0, True, True) and three == (3, 0.0, True, True)
