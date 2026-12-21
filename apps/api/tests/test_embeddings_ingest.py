import math
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.services.rag import ingest as ingest_module
from app.services.rag.embeddings import EMBED_DIM, EmbeddingError, GeminiEmbedder
from app.services.rag.ingest import ingest_document


def _response(n, dim=EMBED_DIM):
    return SimpleNamespace(
        embeddings=[SimpleNamespace(values=[2.0] * dim) for _ in range(n)]
    )


def make_embedder(side_effects):
    calls = []

    async def embed_content(**kwargs):
        calls.append(kwargs)
        effect = side_effects.pop(0)
        if isinstance(effect, Exception):
            raise effect
        return effect(len(kwargs["contents"]))

    client = SimpleNamespace(
        aio=SimpleNamespace(models=SimpleNamespace(embed_content=embed_content))
    )
    sleeps = []

    async def fake_sleep(seconds):
        sleeps.append(seconds)

    return GeminiEmbedder(client=client, sleep=fake_sleep), calls, sleeps


async def test_embeds_in_batches_normalizes_and_sets_task_type():
    embedder, calls, _ = make_embedder([_response, _response])

    vectors = await embedder.embed(["t"] * 60)  # 50 + 10

    assert [len(c["contents"]) for c in calls] == [50, 10]
    assert calls[0]["config"].task_type == "RETRIEVAL_DOCUMENT"
    assert calls[0]["config"].output_dimensionality == EMBED_DIM
    assert len(vectors) == 60
    assert math.isclose(math.sqrt(sum(x * x for x in vectors[0])), 1.0)


async def test_query_uses_query_task_type():
    embedder, calls, _ = make_embedder([_response])

    await embedder.embed(["hello"], query=True)

    assert calls[0]["config"].task_type == "RETRIEVAL_QUERY"


async def test_retries_with_backoff_then_succeeds():
    embedder, calls, sleeps = make_embedder(
        [RuntimeError("429"), RuntimeError("429"), _response]
    )

    assert len(await embedder.embed(["x"])) == 1
    assert len(calls) == 3 and sleeps == [1, 2]


async def test_gives_up_after_max_attempts():
    embedder, calls, _ = make_embedder([RuntimeError("down")] * 4)

    with pytest.raises(EmbeddingError):
        await embedder.embed(["x"])
    assert len(calls) == 4


async def test_wrong_dimension_is_an_error_not_silently_stored():
    embedder, _, _ = make_embedder([lambda n: _response(n, dim=10)])

    with pytest.raises(EmbeddingError, match="unexpected"):
        await embedder.embed(["x"])


class StubEmbedder:
    def __init__(self, fail=False):
        self.fail = fail

    async def embed(self, texts, *, query=False):
        if self.fail:
            raise EmbeddingError("429")
        return [[0.0] * EMBED_DIM for _ in texts]


@pytest.fixture
def store(monkeypatch):
    fake = MagicMock()
    monkeypatch.setattr(ingest_module, "store", fake)
    return fake


async def test_ingest_success_marks_ready_with_chunk_count(store):
    await ingest_document("d1", "u1", "a.txt", b"Hello world.", StubEmbedder())

    store.insert_chunks.assert_called_once()
    store.update_document.assert_called_once_with(
        "d1", status="ready", chunk_count=1, error=None
    )


async def test_ingest_bad_file_marks_failed_with_user_safe_message(store):
    await ingest_document("d1", "u1", "a.txt", b"   ", StubEmbedder())

    args, kwargs = store.update_document.call_args
    assert kwargs["status"] == "failed" and "No text found" in kwargs["error"]
    store.insert_chunks.assert_not_called()


async def test_ingest_embedding_failure_cleans_up_and_marks_failed(store):
    await ingest_document("d1", "u1", "a.txt", b"Hello.", StubEmbedder(fail=True))

    store.delete_chunks.assert_called_once_with("d1")
    _, kwargs = store.update_document.call_args
    assert kwargs["status"] == "failed" and "embeddings" in kwargs["error"]


async def test_ingest_too_many_chunks_is_rejected(store, monkeypatch):
    monkeypatch.setattr(ingest_module.settings, "MAX_CHUNKS_PER_DOCUMENT", 2)
    big = "\n\n".join(f"Paragraph {i}. " + "word " * 150 for i in range(10))

    await ingest_document("d1", "u1", "big.txt", big.encode(), StubEmbedder())

    _, kwargs = store.update_document.call_args
    assert kwargs["status"] == "failed" and "too large" in kwargs["error"]


async def test_ingest_unexpected_error_hides_internals(store):
    store.insert_chunks.side_effect = RuntimeError("secret db detail")

    await ingest_document("d1", "u1", "a.txt", b"Hello.", StubEmbedder())

    _, kwargs = store.update_document.call_args
    assert kwargs["status"] == "failed"
    assert "secret" not in kwargs["error"]
