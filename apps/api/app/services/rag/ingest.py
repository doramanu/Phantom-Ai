import asyncio
import logging

from app.core.config import settings
from app.services.rag import store
from app.services.rag.chunking import chunk_pages
from app.services.rag.embeddings import Embedder, EmbeddingError
from app.services.rag.extract import ExtractionError, extract_pages

logger = logging.getLogger(__name__)


async def ingest_document(
    document_id: str,
    user_id: str,
    filename: str,
    data: bytes,
    embedder: Embedder,
) -> None:
    """Background job: extract -> chunk -> embed -> store, then mark ready/failed.

    Never raises: the outcome is recorded on the document row for the UI.
    """
    try:
        pages = await asyncio.to_thread(extract_pages, filename, data)
        chunks = chunk_pages(pages)
        if len(chunks) > settings.MAX_CHUNKS_PER_DOCUMENT:
            raise ExtractionError(
                f"This document is too large ({len(chunks)} sections; the limit is "
                f"{settings.MAX_CHUNKS_PER_DOCUMENT}). Try splitting it."
            )

        embeddings = await embedder.embed([c.content for c in chunks])
        await asyncio.to_thread(
            store.insert_chunks, document_id, user_id, chunks, embeddings
        )
        await asyncio.to_thread(
            store.update_document,
            document_id,
            status="ready",
            chunk_count=len(chunks),
            error=None,
        )
    except Exception as exc:
        if isinstance(exc, ExtractionError):
            message = str(exc)
        elif isinstance(exc, EmbeddingError):
            message = "Could not create embeddings right now (rate limit?). Try again."
        else:
            logger.exception("Unexpected failure ingesting document %s", document_id)
            message = "Unexpected error while processing this file."

        try:  # remove any partially inserted chunks, then record the failure
            await asyncio.to_thread(store.delete_chunks, document_id)
            await asyncio.to_thread(
                store.update_document, document_id, status="failed", error=message
            )
        except Exception:
            logger.exception("Could not mark document %s as failed", document_id)
