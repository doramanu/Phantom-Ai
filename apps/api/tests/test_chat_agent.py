import json
from unittest.mock import AsyncMock, MagicMock

import pytest
from agent_helpers import DOWN, FINAL, ScriptedRouter, plan

from app import main
from app.services.llm.factory import get_router
from app.services.rag.embeddings import get_embedder

CONV = "22222222-2222-2222-2222-222222222222"
USER = "11111111-1111-1111-1111-111111111111"


@pytest.fixture
def setup(monkeypatch):
    holder = {}
    save = MagicMock()

    def install(script):
        router = ScriptedRouter(script)
        main.app.dependency_overrides[get_router] = lambda: router
        holder["router"] = router
        return router

    main.app.dependency_overrides[get_embedder] = lambda: "embedder"
    monkeypatch.setattr(main, "user_owns_conversation", lambda c, u: True)
    monkeypatch.setattr(main, "save_message", save)
    monkeypatch.setattr(main, "generate_and_save_title", AsyncMock())
    yield install, save
    main.app.dependency_overrides.pop(get_router, None)
    main.app.dependency_overrides.pop(get_embedder, None)


def chat(client, content="What is 6*7?", **extra):
    return client.post(
        "/api/chat",
        json={
            "conversation_id": CONV,
            "messages": [{"role": "user", "content": content}],
            "agent": True,
            **extra,
        },
    )


def events_of(res):
    return [json.loads(line) for line in res.text.splitlines() if line]


def test_agent_chat_streams_events_and_saves_trace(client, setup):
    install, save = setup
    install([plan("calculator", expression="6*7"), FINAL, "It is 42."])

    res = chat(client)

    assert res.status_code == 200
    assert res.headers["content-type"].startswith("application/x-ndjson")
    events = events_of(res)
    kinds = [e["type"] for e in events]
    assert kinds[:3] == ["thought", "tool_call", "observation"]
    assert kinds[-1] == "done"
    assert "".join(e["text"] for e in events if e["type"] == "token") == "It is 42."
    obs = next(e for e in events if e["type"] == "observation")
    assert obs["ok"] and "6*7 = 42" in obs["text"]

    user_call, assistant_call = save.call_args_list
    assert user_call.args == (CONV, "user", "What is 6*7?")
    assert assistant_call.args == (CONV, "assistant", "It is 42.")
    trace = assistant_call.kwargs["trace"]
    assert trace[0]["tool"] == "calculator" and trace[0]["ok"] is True


def test_agent_chat_without_tools_saves_no_trace(client, setup):
    install, save = setup
    install([FINAL, "Hi there"])

    res = chat(client, content="hello")

    assert res.status_code == 200
    assistant_call = save.call_args_list[-1]
    assert "trace" not in assistant_call.kwargs
    assert "sources" not in assistant_call.kwargs


def test_agent_chat_503_when_providers_down_and_nothing_saved(client, setup):
    install, save = setup
    install([DOWN])

    res = chat(client)

    assert res.status_code == 503
    save.assert_not_called()


def test_agent_chat_runs_tools_as_the_logged_in_user(client, setup, monkeypatch):
    install, _ = setup
    install([plan("search_documents", query="leave", user_id="evil"), FINAL, "ok"])
    retrieve = AsyncMock(return_value=[])
    monkeypatch.setattr("app.services.agent.tools.retrieval.retrieve", retrieve)

    chat(client)

    assert retrieve.call_args.args[0] == USER


def test_agent_mode_takes_precedence_over_use_documents(client, setup, monkeypatch):
    install, _ = setup
    install([FINAL, "ok"])
    rag = AsyncMock()
    monkeypatch.setattr(main, "retrieve", rag)

    res = chat(client, use_documents=True)

    assert res.status_code == 200
    rag.assert_not_called()  # the agent decides whether to search


def test_agent_chat_still_checks_conversation_ownership(client, setup, monkeypatch):
    install, save = setup
    router = install([FINAL, "ok"])
    monkeypatch.setattr(main, "user_owns_conversation", lambda c, u: False)

    res = chat(client)

    assert res.status_code == 404
    assert router.calls == []
    save.assert_not_called()


def test_research_mode_streams_team_events_and_saves_trace(client, setup):
    install, save = setup
    install(
        [
            '{"questions": ["What is 6*7?"]}',  # planner
            FINAL,  # the researcher decides it needs no tools
            "6*7 is 42 (unverified).",  # researcher notes
            "It is 42.",  # writer
            '{"verdict": "approve", "issues": []}',  # critic
        ]
    )

    res = chat(client, agent=False, research=True)

    assert res.status_code == 200
    events = events_of(res)
    kinds = [e["type"] for e in events]
    assert kinds[0] == "plan"
    assert "researcher_done" in kinds
    assert "critique" in kinds
    assert "".join(e["text"] for e in events if e["type"] == "token") == "It is 42."
    assert kinds[-1] == "done"
    assistant_save = save.call_args_list[-1]
    assert assistant_save.kwargs["trace"]["mode"] == "research"
    assert assistant_save.kwargs["trace"]["plan"] == ["What is 6*7?"]


def test_research_mode_provider_outage_is_503(client, setup):
    install, save = setup
    install([DOWN])

    res = chat(client, agent=False, research=True)

    assert res.status_code == 503
