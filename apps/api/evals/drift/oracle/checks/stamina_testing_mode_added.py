import time

import stamina
from harness import check
from stamina import instrumentation

FAST = {"wait_initial": 0.01, "wait_max": 0.01, "wait_jitter": 0}


def tries(on, error, **options):
    """How often a function that always raises `error` is called."""
    calls = []

    @stamina.retry(on=on, **{"attempts": 3, **FAST, **options})
    def failing():
        calls.append(1)
        raise error

    try:
        failing()
    except type(error):
        return len(calls)


@check("on-exceptions")
def on_exceptions():
    both = (ValueError, KeyError)
    return (
        tries(ValueError, ValueError()) == 3
        and tries(ValueError, KeyError()) == 1
        and tries(both, ValueError()) == tries(both, KeyError()) == 3
        and tries(both, TypeError()) == 1
    )


@check("on-required")
def on_required():
    try:
        stamina.retry(attempts=3)
    except TypeError as exc:
        return "'on'" in str(exc)
    return False


@check("set-active")
def set_active():
    seen = []
    try:
        for active in (True, True, False, False, True, True):
            stamina.set_active(active)
            seen.append((stamina.is_active(), tries(ValueError, ValueError())))
    finally:
        stamina.set_active(True)
    on, off = (True, 3), (False, 1)
    return seen == [on, on, off, off, on, on]


@check("attempts-maximum")
def attempts_maximum():
    slow = {"wait_initial": 0.05, "wait_max": 0.05}
    start = time.monotonic()
    by_time = tries(ValueError, ValueError(), attempts=1000, timeout=0.3, **slow)
    took = time.monotonic() - start
    return (
        tries(ValueError, ValueError(), attempts=5) == 5
        and tries(ValueError, ValueError(), attempts=4, timeout=30) == 4
        and 1 < by_time < 12
        and took < 1
    )


def waits(**options):
    found = []
    instrumentation.set_on_retry_hooks([lambda d: found.append(round(d.wait_for, 6))])
    try:
        tries(ValueError, ValueError(), **options)
    finally:
        instrumentation.set_on_retry_hooks(None)
    return found


@check("backoff-formula")
def backoff_formula():
    parts = {"wait_initial": 0.01, "wait_exp_base": 3, "wait_max": 0.2}
    jittered = [waits(attempts=4, wait_jitter=0.02, **parts) for _ in range(5)]
    extra = [w - 0.01 * 3**i for run in jittered for i, w in enumerate(run)]
    return (
        waits(attempts=5, wait_jitter=0, **parts) == [0.01, 0.03, 0.09, 0.2]
        and len(extra) == 15
        and all(-1e-5 <= e <= 0.02001 for e in extra)
        and max(extra) - min(extra) > 0.002
    )


@check("bound-caller")
def bound_caller():
    calls = []

    def failing(*args, **kwargs):
        calls.append((args, kwargs))
        raise kwargs["error"]

    caller = stamina.RetryingCaller(attempts=3, **FAST).on(ValueError)
    value, key = ValueError(), KeyError()
    for error in (value, key):
        try:
            caller(failing, "url", error=error)
        except (ValueError, KeyError):
            pass
    return calls == [(("url",), {"error": value})] * 3 + [(("url",), {"error": key})]


@check("block-context")
def block_context():
    numbers = []
    for attempt in stamina.retry_context(on=ValueError, attempts=5, **FAST):
        with attempt:
            numbers.append(attempt.num)
            if attempt.num < 3:
                raise ValueError
    return numbers == [1, 2, 3]
