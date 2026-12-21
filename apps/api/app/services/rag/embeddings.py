import asyncio
import logging
import math
from collections.abc import Awaitable, Callable
from functools import lru_cache
from typing import Protocol

from google import genai
from google.genai import types

from app.core.config import settings

logger = logging.getLogger(__name__)

# Must match vector(768) in the SQL migration.
EMBED_DIM = 768
BATCH_SIZE = 50
MAX_ATTEMPTS = 4


class EmbeddingError(Exception):
    """Embedding failed after retries."""


class Embedder(Protocol):
    async def embed(
        self, texts: list[str], *, query: bool = False
    ) -> list[list[float]]: ...


def _normalize(vector: list[float]) -> list[float]:
    # Gemini only returns unit-length vectors at full size; we truncate to 768.
    norm = math.sqrt(sum(x * x for x in vector)) or 1.0
    return [x / norm for x in vector]


class GeminiEmbedder:
    def __init__(
        self,
        client: genai.Client | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ):
        self.client = client or genai.Client(api_key=settings.GEMINI_API_KEY)
        self._sleep = sleep

    async def embed(
        self, texts: list[str], *, query: bool = False
    ) -> list[list[float]]:
        task = "RETRIEVAL_QUERY" if query else "RETRIEVAL_DOCUMENT"
        vectors: list[list[float]] = []
        for start in range(0, len(texts), BATCH_SIZE):
            vectors.extend(
                await self._embed_batch(texts[start : start + BATCH_SIZE], task)
            )
        return vectors

    async def _embed_batch(self, batch: list[str], task: str) -> list[list[float]]:
        for attempt in range(MAX_ATTEMPTS):
            try:
                response = await self.client.aio.models.embed_content(
                    model=settings.EMBEDDING_MODEL,
                    contents=batch,
                    config=types.EmbedContentConfig(
                        task_type=task, output_dimensionality=EMBED_DIM
                    ),
                )
                vectors = [e.values for e in response.embeddings or []]
                if len(vectors) != len(batch) or any(
                    len(v) != EMBED_DIM for v in vectors
                ):
                    raise EmbeddingError("Embedding service returned unexpected data")
                return [_normalize(v) for v in vectors]
            except EmbeddingError:
                raise
            except Exception as exc:
                if attempt == MAX_ATTEMPTS - 1:
                    raise EmbeddingError(f"{type(exc).__name__}: {exc}"[:300]) from exc
                logger.warning("Embedding attempt %d failed: %s", attempt + 1, exc)
                await self._sleep(2**attempt)  # 1s, 2s, 4s: rides out rate limits
        raise EmbeddingError("unreachable")  # pragma: no cover


@lru_cache
def get_embedder() -> Embedder:
    return GeminiEmbedder()
