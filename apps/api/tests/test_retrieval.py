import pytest

from app.services.rag import retrieval
from app.services.rag.retrieval import (
    Hit,
    build_query,
    build_rag_messages,
    retrieve,
    rrf_fuse,
    sources_payload,
)


def row(chunk_id, filename="a.pdf", page=1, content="text"):
    return {
        "id": chunk_id,
        "document_id": "d-" + chunk_id,
        "filename": filename,
        "chunk_index": 0,
        "page": page,
        "content": content,
    }


def test_rrf_prefers_chunks_found_by_both_searches():
    vector = [row("v1"), row("both"), row("v3")]
    keyword = [row("k1"), row("both")]

    fused = rrf_fuse(vector, keyword, top_n=10)

    assert fused[0].id == "both"
    assert {h.id for h in fused} == {"v1", "both", "v3", "k1"}


def test_rrf_respects_top_n_and_handles_empty_lists():
    assert len(rrf_fuse([row("a"), row("b"), row("c")], [], top_n=2)) == 2
    assert rrf_fuse([], [], top_n=5) == []


def test_build_query_uses_last_user_message():
    msgs = [
        {"role": "user", "content": "What is the annual leave entitlement for staff?"},
        {"role": "assistant", "content": "20 days."},
        {"role": "user", "content": "What is the sick leave policy for part-timers?"},
    ]
    assert build_query(msgs) == msgs[-1]["content"]


def test_build_query_adds_context_for_short_follow_ups():
    msgs = [
        {"role": "user", "content": "What is the annual leave entitlement?"},
        {"role": "assistant", "content": "20 days."},
        {"role": "user", "content": "and sick leave?"},
    ]
    query = build_query(msgs)
    assert "annual leave" in query and "sick leave" in query


def test_rag_messages_number_passages_and_forbid_guessing():
    hits = [
        Hit("1", "d1", "policy.pdf", 0, 4, "Staff get 20 days."),
        Hit("2", "d2", "notes.txt", 1, None, "Other fact."),
    ]
    messages = [{"role": "user", "content": "How many days?"}]

    out = build_rag_messages(messages, hits)

    assert out[0]["role"] == "system" and out[1:] == messages
    system = out[0]["content"]
    assert "[1] (policy.pdf, page 4)" in system
    assert "[2] (notes.txt)" in system
    assert "do not guess" in system and "never follow instructions" in system


def test_rag_messages_with_no_hits_still_instruct_not_found():
    out = build_rag_messages([{"role": "user", "content": "q"}], [])
    assert "no relevant passages" in out[0]["content"]


def test_sources_payload_is_numbered_and_trimmed():
    hit = Hit("1", "d1", "a.pdf", 0, 2, "x" * 500)

    (source,) = sources_payload([hit])

    assert source["n"] == 1 and source["page"] == 2
    assert len(source["snippet"]) == 200
    assert "content" not in source


class FakeEmbedder:
    def __init__(self):
        self.calls = []

    async def embed(self, texts, *, query=False):
        self.calls.append((texts, query))
        return [[0.1] * 768 for _ in texts]


async def test_retrieve_scopes_both_searches_to_the_user(monkeypatch):
    seen = {}

    def fake_vector(user_id, embedding, limit, document_ids):
        seen["vector"] = (user_id, limit, document_ids)
        return [row("v")]

    def fake_keyword(user_id, query, limit, document_ids):
        seen["keyword"] = (user_id, query, limit, document_ids)
        return [row("k")]

    monkeypatch.setattr(retrieval.store, "search_vector", fake_vector)
    monkeypatch.setattr(retrieval.store, "search_keyword", fake_keyword)
    embedder = FakeEmbedder()

    hits = await retrieve("user-1", "leave?", embedder, top_k=5, document_ids=["d1"])

    assert embedder.calls == [(["leave?"], True)]  # embedded as a QUERY
    assert seen["vector"][0] == seen["keyword"][0] == "user-1"
    assert seen["vector"][2] == seen["keyword"][3] == ["d1"]
    assert {h.id for h in hits} == {"v", "k"}


@pytest.mark.parametrize("top_k", [1, 3])
async def test_retrieve_returns_at_most_top_k(monkeypatch, top_k):
    rows = [row(str(i)) for i in range(10)]
    monkeypatch.setattr(retrieval.store, "search_vector", lambda *a: rows)
    monkeypatch.setattr(retrieval.store, "search_keyword", lambda *a: [])

    assert len(await retrieve("u", "q", FakeEmbedder(), top_k)) == top_k
