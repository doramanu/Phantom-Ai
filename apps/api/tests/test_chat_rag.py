import base64
import json
from unittest.mock import AsyncMock, MagicMock

import pytest

from app import main
from app.services.llm.factory import get_router
from app.services.rag.embeddings import EmbeddingError, get_embedder
from app.services.rag.retrieval import Hit

CONV = "22222222-2222-2222-2222-222222222222"
USER = "11111111-1111-1111-1111-111111111111"
DOC = "33333333-3333-3333-3333-333333333333"

HITS = [Hit("c1", DOC, "policy.pdf", 0, 4, "Staff get 20 days of annual leave.")]


class FakeRouter:
    def __init__(self):
        self.calls = []

    async def stream_chat(self, messages, **kwargs):
        self.calls.append((messages, kwargs))
        yield "20 days [1]"


@pytest.fixture
def setup(monkeypatch):
    router = FakeRouter()
    save = MagicMock()
    main.app.dependency_overrides[get_router] = lambda: router
    main.app.dependency_overrides[get_embedder] = lambda: "embedder"
    monkeypatch.setattr(main, "user_owns_conversation", lambda c, u: True)
    monkeypatch.setattr(main, "save_message", save)
    monkeypatch.setattr(main, "generate_and_save_title", AsyncMock())
    yield router, save
    main.app.dependency_overrides.pop(get_router, None)
    main.app.dependency_overrides.pop(get_embedder, None)


def chat(client, **extra):
    return client.post(
        "/api/chat",
        json={
            "conversation_id": CONV,
            "messages": [{"role": "user", "content": "How much leave do I get?"}],
            **extra,
        },
    )


def test_rag_chat_injects_context_returns_sources_and_saves_them(
    client, setup, monkeypatch
):
    router, save = setup
    retrieve = AsyncMock(return_value=HITS)
    monkeypatch.setattr(main, "retrieve", retrieve)

    res = chat(client, use_documents=True)

    assert res.status_code == 200 and res.text == "20 days [1]"
    # the model saw the retrieved passage, as a system message before the question
    sent, options = router.calls[0]
    assert (
        sent[0]["role"] == "system" and "[1] (policy.pdf, page 4)" in sent[0]["content"]
    )
    assert sent[-1]["content"] == "How much leave do I get?"
    assert options["tier"] == "smart"
    # retrieval was scoped to this user
    assert retrieve.call_args.args[0] == USER
    # citations reach the browser through a header...
    sources = json.loads(base64.b64decode(res.headers["X-Sources"]))
    assert sources[0]["filename"] == "policy.pdf" and sources[0]["n"] == 1
    # ...and are stored with the assistant message
    assistant_call = save.call_args_list[-1]
    assert assistant_call.args[1] == "assistant"
    assert assistant_call.kwargs["sources"] == sources


def test_rag_chat_passes_document_filter_as_strings(client, setup, monkeypatch):
    retrieve = AsyncMock(return_value=HITS)
    monkeypatch.setattr(main, "retrieve", retrieve)

    chat(client, use_documents=True, document_ids=[DOC])

    assert retrieve.call_args.args[4] == [DOC]


def test_chat_without_documents_does_not_retrieve(client, setup, monkeypatch):
    router, save = setup
    retrieve = AsyncMock()
    monkeypatch.setattr(main, "retrieve", retrieve)

    res = chat(client)

    retrieve.assert_not_called()
    assert "X-Sources" not in res.headers
    assert "sources" not in save.call_args_list[-1].kwargs
    assert "tier" not in router.calls[0][1]


def test_rag_chat_with_no_hits_still_answers_but_says_not_found(
    client, setup, monkeypatch
):
    router, _ = setup
    monkeypatch.setattr(main, "retrieve", AsyncMock(return_value=[]))

    res = chat(client, use_documents=True)

    assert res.status_code == 200 and "X-Sources" not in res.headers
    assert "no relevant passages" in router.calls[0][0][0]["content"]


def test_rag_chat_503_when_embeddings_fail_and_nothing_saved(
    client, setup, monkeypatch
):
    router, save = setup
    monkeypatch.setattr(main, "retrieve", AsyncMock(side_effect=EmbeddingError("429")))

    res = chat(client, use_documents=True)

    assert res.status_code == 503
    save.assert_not_called()
    assert router.calls == []


def test_chat_rejects_malformed_document_ids(client, setup):
    assert chat(client, use_documents=True, document_ids=["nope"]).status_code == 422
