import asyncio
import hashlib
import logging

from app.core.config import settings
from app.services.guides import store as guides
from app.services.guides.compare import split_passages
from app.services.guides.statements import update_statements
from app.services.llm.router import LLMRouter
from app.services.rag import store
from app.services.rag.chunking import CHUNK_SIZE, Chunk, chunk_pages
from app.services.rag.embeddings import Embedder, EmbeddingError
from app.services.rag.extract import ExtractionError, Page, extract_pages

logger = logging.getLogger(__name__)


def file_hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _chunks(pages: list[Page]) -> list[Chunk]:
    limit = settings.MAX_CHUNKS_PER_DOCUMENT
    # Spaces do not count, so this never refuses a text that would have fitted.
    letters = sum(len("".join(p.text.split())) for p in pages)
    # Far too long: refuse it before the work of cutting it.
    count = letters // CHUNK_SIZE
    if count <= limit:
        chunks = chunk_pages(pages)
        count = len(chunks)
    if count > limit:
        raise ExtractionError(
            f"This document is too large ({count} sections; the limit is "
            f"{limit}). Try splitting it."
        )
    return chunks


async def _process(
    document_id: str,
    user_id: str,
    version: int,
    filename: str,
    data: bytes,
    embedder: Embedder,
) -> None:
    """extract -> chunk -> embed -> store, then switch the document to this version.
    Until the switch, search keeps using the previous version."""
    pages = await asyncio.to_thread(extract_pages, filename, data)
    chunks = await asyncio.to_thread(_chunks, pages)
    embeddings = await embedder.embed([c.content for c in chunks])
    # Left over from an upload with this number whose server died while saving.
    await asyncio.to_thread(store.delete_chunks, document_id, version)
    await asyncio.to_thread(
        store.insert_chunks, document_id, user_id, chunks, embeddings, version
    )
    passages = await asyncio.to_thread(split_passages, filename, pages)
    await asyncio.to_thread(guides.save_passages, document_id, version, passages)
    await asyncio.to_thread(
        store.update_document,
        document_id,
        status="ready",
        chunk_count=len(chunks),
        error=None,
        current_version=version,
        filename=filename,
        size_bytes=len(data),
    )


def _user_message(exc: Exception, document_id: str) -> str:
    if isinstance(exc, ExtractionError):
        return str(exc)
    if isinstance(exc, EmbeddingError):
        return "Could not create embeddings right now (rate limit?). Try again."
    logger.error("Unexpected failure ingesting %s", document_id, exc_info=exc)
    return "Unexpected error while processing this file."


async def ingest_document(
    document_id: str,
    user_id: str,
    filename: str,
    data: bytes,
    embedder: Embedder,
    label: str | None = None,
) -> None:
    """Background job for a new document (its version 1).

    Never raises: the outcome is recorded on the document row for the UI.
    """
    try:
        await asyncio.to_thread(
            guides.create_version,
            document_id,
            user_id,
            1,
            filename,
            len(data),
            file_hash(data),
            label,
        )
        await _process(document_id, user_id, 1, filename, data, embedder)
    except Exception as exc:
        message = _user_message(exc, document_id)
        try:  # remove any partially inserted chunks, then record the failure
            await asyncio.to_thread(store.delete_chunks, document_id, 1)
            await asyncio.to_thread(
                store.update_document, document_id, status="failed", error=message
            )
            await asyncio.to_thread(
                guides.update_version, document_id, 1, status="failed", error=message
            )
        except Exception:
            logger.exception("Could not mark document %s as failed", document_id)


async def ingest_new_version(
    document_id: str,
    user_id: str,
    version: int,
    filename: str,
    data: bytes,
    embedder: Embedder,
    router: LLMRouter,
) -> None:
    """Background job for a newer version of an existing document. If it fails, the
    document stays on the version it had. Never raises."""
    try:
        await _process(document_id, user_id, version, filename, data, embedder)
    except Exception as exc:
        message = _user_message(exc, document_id)
        try:
            await asyncio.to_thread(store.delete_chunks, document_id, version)
            await asyncio.to_thread(
                guides.update_version,
                document_id,
                version,
                status="failed",
                error=message,
            )
        except Exception:
            logger.exception("Could not mark a version of %s as failed", document_id)
        return

    try:
        await asyncio.to_thread(store.delete_chunks_before, document_id, version)
    except Exception:  # old sections are already hidden from search
        logger.exception("Could not clean up old sections of %s", document_id)
    try:
        document = await asyncio.to_thread(guides.get_document, document_id, user_id)
        wanted = document and document["statements_status"]  # asked for them before
        # If a job is already running, it notices the new version by itself.
        ready = wanted and await asyncio.to_thread(
            guides.claim_statements, document_id, user_id
        )
    except Exception:
        logger.exception("Could not start statements for %s", document_id)
        return
    if ready:
        await update_statements(document_id, user_id, router)
