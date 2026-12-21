import asyncio

import pytest

from app.services.llm.base import LLMProvider, Usage
from app.services.llm.router import (
    AllProvidersFailed,
    LLMRouter,
    StreamInterrupted,
    classify,
)


class FakeProvider(LLMProvider):
    def __init__(
        self,
        name="fake",
        model="m",
        chunks=("a", "b", "c"),
        fail=None,  # None | "start" | "mid"
        delay=0.0,
        report_usage=None,
    ):
        super().__init__(model)
        self.name = name
        self.chunks = chunks
        self.fail = fail
        self.delay = delay
        self.report_usage = report_usage

    async def stream_chat(self, messages):
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.fail == "start":
            raise RuntimeError("boom")
        for i, chunk in enumerate(self.chunks):
            if self.fail == "mid" and i == 1:
                raise RuntimeError("died")
            yield chunk
        self.usage = self.report_usage


class ListRecorder:
    def __init__(self):
        self.logs = []

    async def record(self, log):
        self.logs.append(log)


def make_router(providers, timeout=1.0):
    recorder = ListRecorder()
    router = LLMRouter(
        tiers={"fast": providers, "smart": providers},
        recorder=recorder,
        first_token_timeout_s=timeout,
        record_in_background=False,
    )
    return router, recorder


async def collect(stream):
    return "".join([chunk async for chunk in stream])


MSG = [{"role": "user", "content": "hello there"}]


async def test_happy_path_streams_and_logs_one_ok_row():
    router, rec = make_router([lambda: FakeProvider(name="groq", model="fast")])

    text = await collect(router.stream_chat(MSG, user_id="u1", conversation_id="c1"))

    assert text == "abc"
    (log,) = rec.logs
    assert (log.provider, log.model, log.status) == ("groq", "fast", "ok")
    assert (log.user_id, log.conversation_id, log.purpose) == ("u1", "c1", "chat")
    assert log.fell_back_from is None
    assert log.latency_ms is not None and log.first_token_ms is not None
    assert log.tokens_estimated is True  # fake reported no usage -> estimated


async def test_uses_provider_reported_usage_when_available():
    usage = Usage(prompt_tokens=12, completion_tokens=34)
    router, rec = make_router([lambda: FakeProvider(report_usage=usage)])

    await collect(router.stream_chat(MSG))

    assert (rec.logs[0].prompt_tokens, rec.logs[0].completion_tokens) == (12, 34)
    assert rec.logs[0].tokens_estimated is False


async def test_falls_back_when_first_provider_fails_at_start():
    router, rec = make_router(
        [
            lambda: FakeProvider(name="groq", fail="start"),
            lambda: FakeProvider(name="gemini", chunks=("ok",)),
        ]
    )

    text = await collect(router.stream_chat(MSG))

    assert text == "ok"
    failed, succeeded = rec.logs
    assert failed.status == "error" and "boom" in failed.error
    assert succeeded.status == "ok"
    assert succeeded.fell_back_from == "groq/m"


async def test_falls_back_when_first_token_times_out():
    router, rec = make_router(
        [
            lambda: FakeProvider(name="slow", delay=1.0),
            lambda: FakeProvider(name="quick", chunks=("hi",)),
        ],
        timeout=0.05,
    )

    assert await collect(router.stream_chat(MSG)) == "hi"
    assert rec.logs[0].provider == "slow" and rec.logs[0].status == "error"
    assert rec.logs[1].fell_back_from == "slow/m"


async def test_empty_response_counts_as_failure():
    router, rec = make_router(
        [
            lambda: FakeProvider(name="empty", chunks=()),
            lambda: FakeProvider(name="good", chunks=("x",)),
        ]
    )

    assert await collect(router.stream_chat(MSG)) == "x"
    assert rec.logs[0].error == "empty response"


async def test_raises_all_providers_failed_and_logs_every_attempt():
    router, rec = make_router(
        [
            lambda: FakeProvider(name="a", fail="start"),
            lambda: FakeProvider(name="b", fail="start"),
        ]
    )

    with pytest.raises(AllProvidersFailed) as info:
        await collect(router.stream_chat(MSG))

    assert [log.provider for log in rec.logs] == ["a", "b"]
    assert all(log.status == "error" for log in rec.logs)
    assert "a/m" in str(info.value) and "b/m" in str(info.value)


async def test_mid_stream_failure_is_not_hidden_by_fallback():
    second = FakeProvider(name="second")
    router, rec = make_router(
        [lambda: FakeProvider(name="first", fail="mid"), lambda: second]
    )
    received = []

    with pytest.raises(StreamInterrupted):
        async for chunk in router.stream_chat(MSG):
            received.append(chunk)

    assert received == ["a"]  # partial text was delivered, nothing re-sent
    assert [log.provider for log in rec.logs] == ["first"]
    assert rec.logs[0].status == "error" and "mid-stream" in rec.logs[0].error


async def test_no_providers_configured():
    router, _ = make_router([])
    with pytest.raises(AllProvidersFailed):
        await collect(router.stream_chat(MSG))


async def test_tier_selects_provider_list():
    recorder = ListRecorder()
    router = LLMRouter(
        tiers={
            "fast": [lambda: FakeProvider(name="fast-one")],
            "smart": [lambda: FakeProvider(name="smart-one")],
        },
        recorder=recorder,
        record_in_background=False,
    )

    await collect(router.stream_chat([{"role": "user", "content": "hi"}]))
    await collect(
        router.stream_chat(
            [{"role": "user", "content": "Explain how TCP works"}],
        )
    )
    await collect(router.stream_chat(MSG, purpose="title"))

    assert [log.provider for log in recorder.logs] == [
        "fast-one",
        "smart-one",
        "fast-one",
    ]
    assert recorder.logs[2].purpose == "title"


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        ("hi", "fast"),
        ("what's the capital of France?", "fast"),
        ("Please explain recursion", "smart"),
        ("Compare Postgres and MySQL", "smart"),
        ("```py\nprint(1)\n```", "smart"),
        ("x" * 501, "smart"),
    ],
)
def test_classify(content, expected):
    assert classify([{"role": "user", "content": content}]) == expected


def test_classify_long_conversation_is_smart():
    history = [{"role": "user", "content": "hi"}] * 13
    assert classify(history) == "smart"


def test_classify_non_chat_purpose_is_always_fast():
    msgs = [{"role": "user", "content": "explain " + "x" * 600}]
    assert classify(msgs, purpose="title") == "fast"


def test_default_chain_ends_with_a_second_gemini_model():
    from app.core.config import settings
    from app.services.llm.factory import get_router

    router = get_router()
    for tier in ("fast", "smart"):
        models = [(p.name, p.model) for p in (make() for make in router.tiers[tier])]
        gemini_models = [m for name, m in models if name == "gemini"]
        assert gemini_models == [settings.GEMINI_MODEL, settings.GEMINI_FALLBACK_MODEL]
