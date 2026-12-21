"""An in-memory stand-in for the document store, so RAG and agent evals use the
real retrieval code, real Gemini embeddings and real models without touching the
database. Keyword search is a simple IDF-weighted term overlap (the production
database uses Postgres full-text search, so absolute numbers differ slightly)."""

import math
import re
from contextlib import contextmanager
from dataclasses import dataclass

from app.services.rag import retrieval
from app.services.rag.chunking import chunk_pages
from app.services.rag.embeddings import Embedder
from app.services.rag.extract import Page

_WORD = re.compile(r"[a-z0-9]+")
_STOP = frozenset(
    "the and for are was were with that this from have has what when where which "
    "who how does did you your can any about into than then them they their there "
    "will would should could its his her our out not but all one per".split()
)


def terms(text: str) -> list[str]:
    return [w for w in _WORD.findall(text.lower()) if len(w) > 2 and w not in _STOP]


@dataclass
class Row:
    id: str
    document_id: str
    filename: str
    chunk_index: int
    page: int | None
    content: str
    embedding: list[float]


class InMemoryStore:
    def __init__(self) -> None:
        self.rows: list[Row] = []

    async def add_document(self, filename: str, text: str, embedder: Embedder) -> int:
        chunks = chunk_pages([Page(number=None, text=text)])
        vectors = await embedder.embed([c.content for c in chunks])
        for chunk, vector in zip(chunks, vectors, strict=True):
            self.rows.append(
                Row(
                    id=f"{filename}#{chunk.index}",
                    document_id=filename,
                    filename=filename,
                    chunk_index=chunk.index,
                    page=chunk.page,
                    content=chunk.content,
                    embedding=vector,
                )
            )
        return len(chunks)

    @staticmethod
    def _public(row: Row, score: float) -> dict:
        return {
            "id": row.id,
            "document_id": row.document_id,
            "filename": row.filename,
            "chunk_index": row.chunk_index,
            "page": row.page,
            "content": row.content,
            "score": score,
        }

    def _eligible(self, document_ids: list[str] | None) -> list[Row]:
        return [
            r for r in self.rows if not document_ids or r.document_id in document_ids
        ]

    # The two functions retrieval.retrieve() calls (same signatures as store.py).
    def search_vector(self, user_id, embedding, limit, document_ids=None) -> list[dict]:
        scored = [
            (sum(a * b for a, b in zip(embedding, r.embedding, strict=True)), r)
            for r in self._eligible(document_ids)
        ]
        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [self._public(r, s) for s, r in scored[:limit]]

    def search_keyword(self, user_id, text, limit, document_ids=None) -> list[dict]:
        rows = self._eligible(document_ids)
        docs = [set(terms(r.content)) for r in rows]
        idf = {
            t: math.log(1 + len(rows) / (1 + sum(t in d for d in docs)))
            for t in set(terms(text))
        }
        scored = [
            (sum(w for t, w in idf.items() if t in d), r)
            for d, r in zip(docs, rows, strict=True)
        ]
        scored = [(s, r) for s, r in scored if s > 0]
        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [self._public(r, s) for s, r in scored[:limit]]


@contextmanager
def installed(store: InMemoryStore):
    """Points the real retrieval code at `store` for the duration of the block."""
    original = retrieval.store
    retrieval.store = store
    try:
        yield store
    finally:
        retrieval.store = original
