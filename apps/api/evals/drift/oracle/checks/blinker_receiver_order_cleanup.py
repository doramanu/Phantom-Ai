import asyncio
import gc

from blinker import Signal, signal
from harness import check


@check("order-undefined")
def order_undefined():
    # Nothing keeps the order of connecting: with many receivers it gets mixed up.
    ready, called = Signal(), []
    receivers = [lambda sender, n=n: called.append(n) for n in range(200)]
    for receiver in receivers:
        ready.connect(receiver)
    ready.send()
    order = list(range(200))
    return sorted(called) == order and called not in (order, order[::-1])


def connected_after_scope(connect):
    """Connects a function that nobody else keeps. Gives the number of answers to a
    signal while the function is in scope and after it."""
    ready = Signal()

    def scope():
        def receiver(sender):
            return "here"

        connect(ready, receiver)
        return len(ready.send(5))

    inside = scope()
    gc.collect()
    return inside, len(ready.send(5)), bool(ready.receivers)


@check("weak-by-default")
def weak_by_default():
    default = connected_after_scope(lambda s, receiver: s.connect(receiver))
    strong = connected_after_scope(lambda s, receiver: s.connect(receiver, weak=False))
    return default == (1, 0, False) and strong == (1, 1, True)


@check("connect-via-strong")
def connect_via_strong():
    via = connected_after_scope(lambda s, receiver: s.connect_via(5)(receiver))
    weak = connected_after_scope(
        lambda s, receiver: s.connect_via(5, weak=True)(receiver)
    )
    plain = connected_after_scope(lambda s, receiver: s.connect(receiver, sender=5))
    return via == (1, 1, True) and weak[:2] == plain[:2] == (1, 0)


@check("disconnected-only-explicit")
def disconnected_only_explicit():
    ready, heard = Signal(), []

    def note(source, /, **data):
        heard.append((source, data["receiver"]))

    def first(sender):
        pass

    def second(sender):
        pass

    ready.receiver_disconnected.connect(note)
    ready.connect(first)
    ready.connect(second)
    del second
    gc.collect()
    silent = heard == [] and len(ready.receivers) == 1
    ready.disconnect(first)
    return silent and heard == [(ready, first)]


@check("async-receivers")
def async_receivers():
    ready, steps = Signal(), []

    async def receiver(sender, **data):
        steps.append("called")
        await asyncio.sleep(0)
        steps.append("awaited")
        return sender, data

    ready.connect(receiver)
    result = asyncio.run(ready.send_async("me", number=1))
    return steps == ["called", "awaited"] and result == [
        (receiver, ("me", {"number": 1}))
    ]


@check("same-named-signal")
def same_named_signal():
    one = signal("study-one")
    return one is signal("study-one") and one is not signal("study-two")


@check("send-returns-pairs")
def send_returns_pairs():
    ready = Signal()

    def one(sender):
        return 1

    def two(sender):
        return 2

    ready.connect(one)
    ready.connect(two)
    result = ready.send()
    return (
        isinstance(result, list)
        and len(result) == 2
        and dict(result)
        == {
            one: 1,
            two: 2,
        }
    )
