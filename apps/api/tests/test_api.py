import asyncio
from unittest.mock import MagicMock

import pytest

from app import main
from app.services.llm.factory import get_router
from app.services.llm.router import AllProvidersFailed, StreamInterrupted

CONV = "22222222-2222-2222-2222-222222222222"
USER = "11111111-1111-1111-1111-111111111111"


class FakeRouter:
    """Stands in for LLMRouter: yields `chunks`, optionally failing."""

    def __init__(self, chunks=("Hel", "lo"), fail_at_start=False, fail_mid=False):
        self.chunks = chunks
        self.fail_at_start = fail_at_start
        self.fail_mid = fail_mid
        self.calls = []

    async def stream_chat(self, messages, **kwargs):
        self.calls.append((messages, kwargs))
        if self.fail_at_start:
            raise AllProvidersFailed("all down")
        for i, chunk in enumerate(self.chunks):
            if self.fail_mid and i == 1:
                raise StreamInterrupted("groq/x")
            yield chunk


@pytest.fixture
def owns(monkeypatch):
    """Control whether the user 'owns' the conversation."""

    def set_owner(value: bool):
        monkeypatch.setattr(main, "user_owns_conversation", lambda c, u: value)

    return set_owner


@pytest.fixture
def use_router():
    def install(router):
        main.app.dependency_overrides[get_router] = lambda: router
        return router

    yield install
    main.app.dependency_overrides.pop(get_router, None)


def _post_chat(client, content="hi", messages=None):
    return client.post(
        "/api/chat",
        json={
            "conversation_id": CONV,
            "messages": messages or [{"role": "user", "content": content}],
        },
    )


def test_health(anon_client):
    res = anon_client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/api/me"),
        ("get", "/api/conversations"),
        ("post", "/api/conversations"),
        ("get", f"/api/conversations/{CONV}/messages"),
        ("get", "/api/usage"),
        ("post", "/api/chat"),
    ],
)
def test_protected_routes_reject_missing_token(anon_client, method, path):
    res = getattr(anon_client, method)(path)
    assert res.status_code in (401, 403)


def test_messages_forbidden_for_non_owner(client, owns, monkeypatch):
    owns(False)
    get_messages = MagicMock()
    monkeypatch.setattr(main, "get_messages", get_messages)

    res = client.get(f"/api/conversations/{CONV}/messages")

    assert res.status_code == 404
    get_messages.assert_not_called()


def test_messages_returned_for_owner(client, owns, monkeypatch):
    owns(True)
    monkeypatch.setattr(
        main, "get_messages", lambda cid: [{"role": "user", "content": "hi"}]
    )

    res = client.get(f"/api/conversations/{CONV}/messages")

    assert res.status_code == 200
    assert res.json() == [{"role": "user", "content": "hi"}]


def test_chat_forbidden_for_non_owner_saves_nothing(
    client, owns, use_router, monkeypatch
):
    owns(False)
    router = use_router(FakeRouter())
    save = MagicMock()
    monkeypatch.setattr(main, "save_message", save)

    res = _post_chat(client)

    assert res.status_code == 404
    save.assert_not_called()
    assert router.calls == []  # no tokens spent on someone else's conversation


@pytest.mark.parametrize(
    "messages",
    [
        [],
        [{"role": "user", "content": ""}],
        [{"role": "hacker", "content": "hi"}],
        [{"role": "assistant", "content": "I am last"}],
    ],
)
def test_chat_rejects_invalid_payload(client, owns, use_router, monkeypatch, messages):
    owns(True)
    use_router(FakeRouter())
    monkeypatch.setattr(main, "save_message", MagicMock())

    res = client.post("/api/chat", json={"conversation_id": CONV, "messages": messages})

    assert res.status_code == 422


def test_chat_streams_saves_and_titles_first_message(
    client, owns, use_router, monkeypatch
):
    owns(True)
    router = use_router(FakeRouter())
    save = MagicMock()
    title = MagicMock()

    async def fake_title(conversation_id, text, user_id):
        title(conversation_id, text, user_id)

    monkeypatch.setattr(main, "save_message", save)
    monkeypatch.setattr(main, "generate_and_save_title", fake_title)

    res = _post_chat(client)

    assert res.status_code == 200
    assert res.text == "Hello"
    assert [c.args for c in save.call_args_list] == [
        (CONV, "user", "hi"),
        (CONV, "assistant", "Hello"),
    ]
    title.assert_called_once_with(CONV, "hi", USER)
    assert router.calls[0][1] == {"user_id": USER, "conversation_id": CONV}


def test_chat_extra_fields_are_stripped_before_llm(
    client, owns, use_router, monkeypatch
):
    owns(True)
    router = use_router(FakeRouter())
    monkeypatch.setattr(main, "save_message", MagicMock())
    monkeypatch.setattr(main, "generate_and_save_title", lambda *a: None)

    _post_chat(
        client,
        messages=[
            {"role": "user", "content": "a", "id": "x", "created_at": "t"},
            {"role": "assistant", "content": "b"},
            {"role": "user", "content": "c"},
        ],
    )

    sent = router.calls[0][0]
    assert all(set(m) == {"role", "content"} for m in sent)


def test_chat_returns_503_when_all_providers_fail_and_saves_nothing(
    client, owns, use_router, monkeypatch
):
    owns(True)
    use_router(FakeRouter(fail_at_start=True))
    save = MagicMock()
    monkeypatch.setattr(main, "save_message", save)

    res = _post_chat(client)

    assert res.status_code == 503
    save.assert_not_called()


def test_chat_saves_partial_reply_when_stream_is_interrupted(
    client, owns, use_router, monkeypatch
):
    owns(True)
    use_router(FakeRouter(chunks=("Hel", "lo"), fail_mid=True))
    save = MagicMock()
    monkeypatch.setattr(main, "save_message", save)
    monkeypatch.setattr(main, "generate_and_save_title", lambda *a: None)

    res = _post_chat(client)

    assert res.status_code == 200
    assert res.text.startswith("Hel")
    assert "interrupted" in res.text
    assistant_saved = save.call_args_list[-1].args
    assert assistant_saved[1] == "assistant"
    assert assistant_saved[2].startswith("Hel")


def test_usage_endpoint_summarizes_current_users_rows(client, monkeypatch):
    seen = {}

    def fake_rows(user_id, days):
        seen["args"] = (user_id, days)
        return [
            {
                "status": "ok",
                "provider": "groq",
                "model": "m",
                "latency_ms": 100,
                "first_token_ms": 40,
                "prompt_tokens": 10,
                "completion_tokens": 5,
            }
        ]

    monkeypatch.setattr(main, "get_usage_rows", fake_rows)

    res = client.get("/api/usage?days=7")

    assert res.status_code == 200
    body = res.json()
    assert seen["args"] == (USER, 7)
    assert body["days"] == 7
    assert body["successful"] == 1
    assert body["completion_tokens"] == 5


@pytest.mark.parametrize("days", ["0", "91", "abc"])
def test_usage_rejects_bad_days(client, days):
    assert client.get(f"/api/usage?days={days}").status_code == 422


def test_a_giant_request_is_refused_before_it_is_read_to_the_end(anon_client):
    read = []

    def body():
        for _ in range(100):
            read.append(1)
            yield b"x" * 1024 * 1024

    res = anon_client.post("/api/chat", content=body())
    assert res.status_code == 413


@pytest.mark.parametrize("mode", ["chat", "agent"])
async def test_an_answer_is_finished_and_saved_when_the_browser_leaves(
    owns, monkeypatch, mode
):
    from agent_helpers import FINAL, ScriptedRouter

    owns(True)
    save, titles, going_on = MagicMock(), [], asyncio.Event()

    class SlowRouter(FakeRouter):
        async def stream_chat(self, messages, **kwargs):
            yield "Hel"
            await going_on.wait()
            yield "lo"

    async def fake_title(*args):
        titles.append(args)

    monkeypatch.setattr(main, "save_message", save)
    monkeypatch.setattr(main, "generate_and_save_title", fake_title)
    request = main.ChatRequest(
        conversation_id=CONV,
        messages=[{"role": "user", "content": "hi"}],
        agent=mode == "agent",
    )
    router = SlowRouter() if mode == "chat" else ScriptedRouter([FINAL, "Hello"])
    res = await main.chat(request, {"sub": USER}, router, "embedder")

    await anext(res.body_iterator)
    await res.body_iterator.aclose()  # the tab is closed
    going_on.set()
    await asyncio.wait_for(asyncio.gather(*main._answers), 5)

    assert save.call_args_list[-1].args == (CONV, "assistant", "Hello")
    assert titles == [(CONV, "hi", USER)]


async def test_an_error_while_writing_reaches_the_browser(monkeypatch):
    async def pieces():
        yield "Hel"
        raise ValueError("the database is gone")

    async def never():
        raise AssertionError("nothing was saved, so nothing follows")

    res = main._answer(pieces(), never)
    assert await anext(res.body_iterator) == "Hel"
    with pytest.raises(ValueError, match="database"):
        await anext(res.body_iterator)


def test_a_strange_conversation_id_is_refused(client):
    assert client.get("/api/conversations/abc/messages").status_code == 422
