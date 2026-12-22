import asyncio

import pytest

from app.services.guides import model
from app.services.llm.router import AllProvidersFailed, StreamInterrupted


class Router:
    """Fails with the given errors, one per call, then answers."""

    def __init__(self, *errors):
        self.errors = list(errors)

    async def stream_chat(self, _messages, **_options):
        yield "half "
        if self.errors:
            raise self.errors.pop(0)
        yield "done"


@pytest.fixture
def waits(monkeypatch):
    slept = []

    async def sleep(seconds):
        slept.append(seconds)

    monkeypatch.setattr(model.asyncio, "sleep", sleep)
    return slept


def test_asks_again_and_never_returns_half_an_answer(waits):
    router = Router(AllProvidersFailed("busy"), StreamInterrupted("cut"))
    assert asyncio.run(model.ask(router, [], "u", "check")) == "half done"
    assert waits == list(model.RATE_LIMIT_WAITS_S)


def test_gives_up_after_the_last_wait(waits):
    router = Router(*[StreamInterrupted("cut")] * 3)
    with pytest.raises(StreamInterrupted):
        asyncio.run(model.ask(router, [], "u", "check"))
