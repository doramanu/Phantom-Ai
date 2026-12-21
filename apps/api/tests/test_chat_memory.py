import json
from unittest.mock import AsyncMock, MagicMock

import pytest
from agent_helpers import FINAL, ScriptedRouter

from app import main
from app.services.llm.factory import get_router
from app.services.rag.embeddings import get_embedder

CONV = "22222222-2222-2222-2222-222222222222"
USER = "11111111-1111-1111-1111-111111111111"


@pytest.fixture
def setup(monkeypatch):
    recalls, learned = [], []

    async def fake_recall(user_id, query, embedder):
        recalls.append((user_id, query))
        return ["The user is called Sam."]

    async def fake_remember(user_id, conversation_id, text, router, embedder):
        learned.append((user_id, conversation_id, text))

    monkeypatch.setattr(main, "recall", fake_recall)
    monkeypatch.setattr(main, "remember", fake_remember)
    monkeypatch.setattr(main, "user_owns_conversation", lambda c, u: True)
    monkeypatch.setattr(main, "save_message", MagicMock())
    monkeypatch.setattr(main, "generate_and_save_title", AsyncMock())
    main.app.dependency_overrides[get_embedder] = lambda: "embedder"

    def install(script):
        router = ScriptedRouter(script)
        main.app.dependency_overrides[get_router] = lambda: router
        return router

    yield install, recalls, learned
    main.app.dependency_overrides.pop(get_router, None)
    main.app.dependency_overrides.pop(get_embedder, None)


def chat(client, content="what is my name?", **extra):
    return client.post(
        "/api/chat",
        json={
            "conversation_id": CONV,
            "messages": [{"role": "user", "content": content}],
            **extra,
        },
    )


def system_text(messages):
    return "\n".join(m["content"] for m in messages if m["role"] == "system")


def test_plain_chat_gives_the_model_recalled_memories(client, setup):
    install, recalls, learned = setup
    router = install(["Your name is Sam."])

    res = chat(client)

    assert res.status_code == 200 and res.text == "Your name is Sam."
    sent, _ = router.calls[0]
    assert "The user is called Sam." in system_text(sent)
    assert sent[-1] == {"role": "user", "content": "what is my name?"}
    assert recalls == [(USER, "what is my name?")]


def test_plain_chat_schedules_learning_after_the_reply(client, setup):
    install, _, learned = setup
    install(["Nice to meet you."])

    chat(client, content="I am Sam and I study CS")

    assert learned == [(USER, CONV, "I am Sam and I study CS")]


def test_memories_are_added_on_top_of_document_context(client, setup, monkeypatch):
    install, _, _ = setup
    router = install(["It says X [1]."])
    monkeypatch.setattr(main, "retrieve", AsyncMock(return_value=[]))

    res = chat(client, use_documents=True)

    assert res.status_code == 200
    sent, _ = router.calls[0]
    assert (
        sent[0]["role"] == "system" and "The user is called Sam." in sent[0]["content"]
    )


def test_agent_mode_also_uses_and_learns_memory(client, setup):
    install, recalls, learned = setup
    router = install([FINAL, "Your name is Sam."])

    res = chat(client, agent=True)

    assert res.status_code == 200
    assert any(json.loads(line)["type"] == "done" for line in res.text.splitlines())
    first_call, _ = router.calls[0]
    assert "The user is called Sam." in system_text(first_call)
    assert recalls and learned == [(USER, CONV, "what is my name?")]
