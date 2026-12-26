import gc
import random
from collections.abc import MutableSet

from blinker import ANY, NamedSignal, Signal, default_namespace, signal
from harness import check, instead


def connects_for_a_block(name):
    """True when the method with this name connects a receiver for one block only."""
    ready = Signal()

    def receiver(sender):
        return "here"

    before = ready.send(5)
    with getattr(ready, name)(receiver):
        during = ready.send(5)
    with getattr(ready, name)(receiver, sender=6):
        only_six = ready.send(5), ready.send(6)
    called = [(receiver, "here")]
    return (before, during, only_six, ready.send(5)) == ([], called, ([], called), [])


@check("temporarily-connected-to")
def temporarily_connected_to():
    if not hasattr(Signal, "temporarily_connected_to"):
        return False
    return connects_for_a_block("temporarily_connected_to")


@instead("temporarily-connected-to")
def the_alias_is_gone():
    try:
        Signal().temporarily_connected_to(print)
    except AttributeError as exc:
        return exc.name == "temporarily_connected_to" and connects_for_a_block(
            "connected_to"
        )
    return False


@check("connected-to")
def connected_to():
    return connects_for_a_block("connected_to")


@check("receiver-connected")
def receiver_connected():
    ready, heard = Signal(), []

    def note(source, /, **data):
        # At the end of connect(), the new receiver is already there.
        heard.append((source, data, len(ready.receivers)))

    def first(sender):
        pass

    def second(sender):
        pass

    ready.receiver_connected.connect(note)
    ready.connect(first)
    ready.connect(second, sender="me", weak=False)
    return heard == [
        (ready, {"receiver": first, "sender": ANY, "weak": True}, 1),
        (ready, {"receiver": second, "sender": "me", "weak": False}, 2),
    ]


@check("weak-receivers")
def weak_receivers():
    ready = Signal()

    def receiver(sender):
        return "here"

    def lasting(sender):
        return "still here"

    ready.connect(receiver, weak=True)
    ready.connect(lasting, weak=False)
    before = {answer for _, answer in ready.send()}
    del receiver, lasting
    gc.collect()
    return before == {"here", "still here"} and (
        [answer for _, answer in ready.send()] == ["still here"]
        and len(ready.receivers) == 1
    )


@check("default-namespace")
def default_namespace_holds_signals():
    absent = "study-one" not in default_namespace
    made = signal("study-one")
    return (
        absent
        and default_namespace["study-one"] is made
        and isinstance(made, NamedSignal)
        and made.name == "study-one"
    )


class OrderedSet(MutableSet):
    """A set that keeps the order in which things were added."""

    def __init__(self, things=()):
        self.things = dict.fromkeys(things)

    def __contains__(self, thing):
        return thing in self.things

    def __iter__(self):
        return iter(self.things)

    def __len__(self):
        return len(self.things)

    def add(self, thing):
        self.things[thing] = None

    def discard(self, thing):
        self.things.pop(thing, None)

    def copy(self):
        return OrderedSet(self.things)


def call_order(set_class, order):
    class Mine(Signal):
        pass

    if set_class is not None:
        Mine.set_class = set_class
    ready, called = Mine(), []
    receivers = [lambda sender, n=n: called.append(n) for n in range(len(order))]
    for n in order:
        ready.connect(receivers[n])
    ready.send()
    return called


@check("ordered-receivers")
def ordered_receivers():
    order = random.Random(7).sample(range(200), 200)
    usual = call_order(None, order)
    return call_order(OrderedSet, order) == order and (
        usual != order and sorted(usual) == sorted(order)
    )


@check("exceptions-propagate")
def exceptions_propagate():
    ready, problem = Signal(), KeyError("from the receiver")

    def receiver(sender):
        raise problem

    ready.connect(receiver)
    try:
        ready.send()
    except KeyError as exc:
        return exc is problem
    return False


@check("muted")
def muted():
    ready, called = Signal(), []

    def receiver(sender):
        called.append(sender)

    ready.connect(receiver)
    with ready.muted():
        ready.send("inside")
    ready.send("after")
    return called == ["after"]
