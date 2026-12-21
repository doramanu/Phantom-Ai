import json
from unittest.mock import AsyncMock, MagicMock

import pytest
from agent_helpers import FINAL, ScriptedRouter, plan
from test_router import FakeProvider, ListRecorder

from app import main
from app.services.llm.factory import get_router
from app.services.llm.router import LLMRouter
from app.services.rag.embeddings import get_embedder

CONV = "22222222-2222-2222-2222-222222222222"


@pytest.fixture
def setup(monkeypatch):
    monkeypatch.setattr(main, "user_owns_conversation", lambda c, u: True)
    monkeypatch.setattr(main, "save_message", MagicMock())
    monkeypatch.setattr(main, "generate_and_save_title", AsyncMock())
    main.app.dependency_overrides[get_embedder] = lambda: "embedder"

    def install(router):
        main.app.dependency_overrides[get_router] = lambda: router
        return router

    yield install
    main.app.dependency_overrides.pop(get_router, None)
    main.app.dependency_overrides.pop(get_embedder, None)


def chat(client, **extra):
    return client.post(
        "/api/chat",
        json={
            "conversation_id": CONV,
            "messages": [{"role": "user", "content": "hello there"}],
            **extra,
        },
    )


def real_router(*providers):
    return LLMRouter(
        tiers={"fast": list(providers), "smart": list(providers)},
        recorder=ListRecorder(),
        record_in_background=False,
    )


def test_plain_chat_saves_a_trace_with_the_model_span(client, setup, saved_traces):
    setup(real_router(lambda: FakeProvider("groq", "g1", chunks=("Hi", "!"))))

    res = chat(client)

    assert res.status_code == 200 and res.text == "Hi!"
    (row,) = saved_traces
    assert (row["kind"], row["status"], row["user_id"]) == (
        "chat",
        "ok",
        "11111111-1111-1111-1111-111111111111",
    )
    assert row["conversation_id"] == CONV and row["input_preview"] == "hello there"
    names = [s["name"] for s in row["spans"]]
    assert "llm.chat" in names and row["llm_calls"] == 1
    assert row["duration_ms"] >= 0


def test_fallback_is_visible_in_the_trace(client, setup, saved_traces):
    setup(
        real_router(
            lambda: FakeProvider("groq", "g1", fail="start"),
            lambda: FakeProvider("gemini", "g2", chunks=("ok",)),
        )
    )

    assert chat(client).text == "ok"

    (row,) = saved_traces
    llm = [s for s in row["spans"] if s["kind"] == "llm"]
    assert [s["status"] for s in llm] == ["error", "ok"]
    assert llm[1]["attrs"]["fell_back_from"] == "groq/g1"
    assert row["status"] == "ok"  # the request itself succeeded


def test_total_outage_saves_an_error_trace(client, setup, saved_traces):
    setup(real_router(lambda: FakeProvider("groq", "g1", fail="start")))

    assert chat(client).status_code == 503

    (row,) = saved_traces
    assert row["status"] == "error" and "providers" in row["error"]
    assert row["llm_calls"] == 1


def test_mid_stream_failure_marks_the_trace_errored(client, setup, saved_traces):
    setup(real_router(lambda: FakeProvider("groq", "g1", fail="mid")))

    res = chat(client)

    assert "interrupted" in res.text
    (row,) = saved_traces
    assert row["status"] == "error" and row["error"] == "stream interrupted"


def test_document_chat_trace_kind_is_rag(client, setup, saved_traces, monkeypatch):
    setup(real_router(lambda: FakeProvider("groq", "g1", chunks=("ok",))))
    monkeypatch.setattr(main, "retrieve", AsyncMock(return_value=[]))

    chat(client, use_documents=True)

    assert saved_traces[0]["kind"] == "rag"


def test_agent_chat_trace_contains_the_tool_span(client, setup, saved_traces):
    setup(ScriptedRouter([plan("calculator", expression="6*7"), FINAL, "42"]))

    res = chat(client, agent=True)

    events = [json.loads(line) for line in res.text.splitlines()]
    assert events[-1]["type"] == "done"
    (row,) = saved_traces
    assert row["kind"] == "agent" and row["status"] == "ok"
    assert [s["name"] for s in row["spans"]] == ["tool.calculator"]


def test_agent_total_outage_saves_an_error_trace(client, setup, saved_traces):
    from app.services.llm.router import AllProvidersFailed

    setup(ScriptedRouter([AllProvidersFailed("down")]))

    assert chat(client, agent=True).status_code == 503

    (row,) = saved_traces
    assert row["kind"] == "agent" and row["status"] == "error"


def test_only_one_trace_is_saved_per_request(client, setup, saved_traces):
    setup(real_router(lambda: FakeProvider("groq", "g1", chunks=("ok",))))
    chat(client)
    assert len(saved_traces) == 1


def test_memory_recall_runs_alongside_document_retrieval(
    client, setup, saved_traces, monkeypatch
):
    """Sequential code would deadlock here: retrieval waits for recall to start."""
    import asyncio

    setup(real_router(lambda: FakeProvider("groq", "g1", chunks=("ok",))))
    recall_started = asyncio.Event()

    async def slow_retrieve(*args, **kwargs):
        await asyncio.wait_for(recall_started.wait(), 2)
        return []

    async def fake_recall(user_id, query, embedder):
        recall_started.set()
        return []

    monkeypatch.setattr(main, "retrieve", slow_retrieve)
    monkeypatch.setattr(main, "recall", fake_recall)

    res = chat(client, use_documents=True)

    assert res.status_code == 200 and res.text == "ok"
