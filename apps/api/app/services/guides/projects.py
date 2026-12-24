"""Keeps the guides of followed GitHub projects up to date.

A file that changed becomes a new version of its document; everything after that
(statements, checks, fixes) is the same as for an upload. A guide is marked as fetched
only when it was really saved, so whatever stops this, the next look continues."""

import asyncio
import logging

from app.core.config import settings
from app.services.guides import github_files, night_store, project_store, store
from app.services.guides.github_files import GuideFile, Project, ProjectError
from app.services.guides.statements import all_read, update_statements
from app.services.llm.router import LLMRouter
from app.services.rag import store as documents
from app.services.rag.embeddings import Embedder
from app.services.rag.ingest import file_hash, ingest_document, ingest_new_version

logger = logging.getLogger(__name__)

GONE = "This file is no longer in the project."


async def _first_version(guide: dict, data: bytes, embedder: Embedder) -> str | None:
    """Saves a guide that was never saved. Returns what went wrong."""
    document_id, user_id = guide["document_id"], guide["user_id"]
    # Left over from a try that was cut off. Nobody else works on this project now.
    await asyncio.to_thread(store.delete_versions, document_id)
    await asyncio.to_thread(documents.delete_chunks, document_id, 1)
    await asyncio.to_thread(
        documents.update_document, document_id, status="processing", error=None
    )
    await ingest_document(document_id, user_id, guide["path"], data, embedder)
    document = await asyncio.to_thread(store.get_document, document_id, user_id)
    if document and document["status"] == "ready":
        return None
    return "This guide could not be saved. Phantom will try again."


async def _next_version(
    guide: dict,
    document: dict,
    data: bytes,
    label: str,
    embedder: Embedder,
    router: LLMRouter,
) -> str | None:
    document_id, user_id = guide["document_id"], guide["user_id"]
    await asyncio.to_thread(store.clear_unfinished_versions, document_id)
    versions = await asyncio.to_thread(store.list_versions, document_id, user_id)
    current, digest = document["current_version"], file_hash(data)
    if any(v["version"] == current and v["sha256"] == digest for v in versions):
        return None
    if any(v["status"] == "processing" for v in versions):
        return "Another version is being saved. Phantom will try again."
    if len(versions) >= settings.MAX_VERSIONS_PER_DOCUMENT:
        # Nobody is there to delete one, so the oldest that is not needed goes.
        needed = min(current, document["statements_followed"] or current)
        old = min(v["version"] for v in versions)
        if old >= needed:
            return "This guide has too many versions."
        await asyncio.to_thread(store.delete_versions, document_id, old)
    number = max([current] + [v["version"] for v in versions]) + 1
    try:
        await asyncio.to_thread(
            store.create_version,
            document_id,
            user_id,
            number,
            guide["path"],
            len(data),
            digest,
            label,
        )
    except store.VersionTaken:
        return "Another version is being saved. Phantom will try again."
    await ingest_new_version(
        document_id, user_id, number, guide["path"], data, embedder, router
    )
    document = await asyncio.to_thread(store.get_document, document_id, user_id)
    if document and document["current_version"] == number:
        return None
    return "The new version could not be saved. Phantom will try again."


async def _update_guide(
    row: dict,
    guide: dict,
    file: GuideFile | None,
    project: Project,
    embedder: Embedder,
    router: LLMRouter,
) -> str | None:
    """Brings one document up to date. Returns a note for the user, or None."""
    document_id, user_id = guide["document_id"], guide["user_id"]
    if not file:
        return GONE
    if guide["sha"] == file.sha:
        return None
    document = await asyncio.to_thread(store.get_document, document_id, user_id)
    if not document:  # deleted a moment ago
        return None
    data = await github_files.download(project, file)
    if document["status"] == "ready":
        label = f"commit {project.commit[:7]}"
        problem = await _next_version(guide, document, data, label, embedder, router)
    else:
        problem = await _first_version(guide, data, embedder)
    if problem:
        return problem
    if not guide["sha"] and row["package"]:
        await asyncio.to_thread(
            night_store.save_watch, document_id, user_id, row["package"], row["release"]
        )
    await asyncio.to_thread(project_store.update_guide, document_id, sha=file.sha)
    return None


async def _unread(guide: dict) -> bool:
    """If its statements are not all found yet."""
    args = (guide["document_id"], guide["user_id"])
    document = await asyncio.to_thread(store.get_document, *args)
    if not document or document["status"] != "ready":
        return False
    rows = await asyncio.to_thread(store.list_statements, *args)
    return document["statements_status"] != "ready" or not all_read(document, rows)


async def _find_statements(guides: list[dict], router: LLMRouter) -> bool:
    """Continues where the free limit stopped it the last time. False if there is
    more to read."""
    finished = True
    for guide in guides:
        args = (guide["document_id"], guide["user_id"])
        if not await _unread(guide):
            continue
        if await asyncio.to_thread(store.claim_statements, *args):
            await update_statements(*args, router)
            after = await asyncio.to_thread(store.get_document, *args)
            if after and after["statements_status"] == "failed":
                return False  # the limit is reached for all of them
        finished = finished and not await _unread(guide)
    return finished


async def _now_saved(row: dict) -> dict:
    """The project as it is saved now: its package can change while this is working."""
    found = await asyncio.to_thread(project_store.due, row["id"], row["user_id"])
    return found[0] if found else row


async def _keep(project_id: str) -> None:
    """Shows that this worker is alive."""
    while True:
        await asyncio.sleep(60)
        try:
            await asyncio.to_thread(project_store.renew, project_id)
        except Exception:
            logger.warning("Could not renew project %s", project_id, exc_info=True)


async def sync(row: dict, embedder: Embedder, router: LLMRouter) -> None:
    """Looks at one project. Never raises: the outcome is saved for the user."""
    if not await asyncio.to_thread(project_store.claim, row["id"]):
        return
    keep = asyncio.create_task(_keep(row["id"]))
    fields: dict = {"note": None}
    hours: float = settings.NIGHT_LOOK_EVERY_H
    try:
        project = await github_files.look(row["repo"], row["private"])
        if project.private and not row["private"]:
            raise ProjectError("This project is private now")
        guides: list[dict] = []

        async def added() -> list[dict]:
            known = {g["document_id"] for g in guides}
            saved = await asyncio.to_thread(project_store.list_guides, row["id"])
            return [g for g in saved if g["document_id"] not in known]

        # Asks again after each guide, because more can be added while this is working,
        # and nobody else would fetch them for a long time.
        all_found = True
        while new := await added():
            guide = new[0]
            guides.append(guide)
            if not guide["sha"]:
                row = await _now_saved(row)
            file = project.files.get(guide["path"])
            note = await _update_guide(row, guide, file, project, embedder, router)
            if note != guide["note"]:
                await asyncio.to_thread(
                    project_store.update_guide, guide["document_id"], note=note
                )
            if note and note != GONE:
                hours = 1
            if len(new) == 1 and row["package"]:
                all_found = await _find_statements(guides, router)
        if not all_found:
            hours = 1
        followed = {g["path"] for g in guides}
        fields["not_followed"] = len(project.files.keys() - followed)
    except ProjectError as exc:
        fields["note"], hours = f"{exc}.", 1
    except Exception:
        logger.warning("Looking at project %s stopped", row["id"], exc_info=True)
        fields["note"], hours = "It stopped early. Phantom will try again.", 1
    finally:
        keep.cancel()
    try:
        fields["looked_at"] = project_store._now().isoformat()
        await asyncio.to_thread(project_store.finish, row["id"], hours, **fields)
    except Exception:
        logger.exception("Could not save the outcome of project %s", row["id"])


async def sync_one(
    project_id: str, user_id: str, embedder: Embedder, router: LLMRouter
) -> None:
    for row in await asyncio.to_thread(project_store.due, project_id, user_id):
        await sync(row, embedder, router)


async def sync_due(embedder: Embedder, router: LLMRouter) -> None:
    for row in await asyncio.to_thread(project_store.due):
        # Where the token is missing (GitHub's machines), leave it to the app.
        if row["private"] and not github_files.can_read_private(row["repo"]):
            continue
        await sync(row, embedder, router)
