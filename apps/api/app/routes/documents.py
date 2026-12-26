import asyncio
from pathlib import PurePath
from uuid import UUID

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    Form,
    HTTPException,
    Query,
    UploadFile,
)

from app.core.config import settings
from app.core.security import get_current_user
from app.services.guides import check_store
from app.services.guides import store as guides
from app.services.guides.compare import Change, compare
from app.services.guides.rst import word_changes
from app.services.guides.statements import update_statements
from app.services.llm.factory import get_router
from app.services.llm.router import LLMRouter
from app.services.rag import store
from app.services.rag.embeddings import Embedder, get_embedder
from app.services.rag.extract import ALLOWED_EXTENSIONS, file_extension
from app.services.rag.ingest import (
    file_hash,
    ingest_document,
    ingest_new_version,
)

router = APIRouter(prefix="/api/documents", tags=["documents"])

MAX_CHANGES_SHOWN = 300


async def _read_upload(file: UploadFile) -> tuple[str, bytes]:
    """The file's safe name and content, or the right HTTP error."""
    filename = PurePath(file.filename or "").name[:200]
    if file_extension(filename) not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=415,
            detail="Unsupported file type. Use: "
            + ", ".join(sorted(ALLOWED_EXTENSIONS)),
        )

    max_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024
    data = await file.read(max_bytes + 1)  # read one extra byte to detect oversize
    if len(data) > max_bytes:
        raise HTTPException(
            status_code=413, detail=f"File is larger than {settings.MAX_UPLOAD_MB} MB"
        )
    if not data:
        raise HTTPException(status_code=400, detail="The file is empty")
    return filename, data


def own_document(document_id: UUID, user_id: str) -> dict:
    document = guides.get_document(str(document_id), user_id)
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    return document


@router.get("")
def list_my_documents(user: dict = Depends(get_current_user)):
    return store.list_documents(user["sub"])


@router.post("", status_code=202)
async def upload_document(
    file: UploadFile,
    background_tasks: BackgroundTasks,
    label: str = Form("", max_length=60),
    user: dict = Depends(get_current_user),
    embedder: Embedder = Depends(get_embedder),
):
    """Accepts a file and processes it in the background; poll GET /api/documents."""
    user_id = user["sub"]
    filename, data = await _read_upload(file)

    if await asyncio.to_thread(store.count_documents, user_id) >= (
        settings.MAX_DOCUMENTS_PER_USER
    ):
        raise HTTPException(
            status_code=409,
            detail=f"Document limit reached ({settings.MAX_DOCUMENTS_PER_USER}). "
            "Delete one first.",
        )

    document = await asyncio.to_thread(
        store.create_document, user_id, filename, file.content_type, len(data)
    )
    background_tasks.add_task(
        ingest_document,
        document["id"],
        user_id,
        filename,
        data,
        embedder,
        label.strip() or None,
    )
    return document


@router.delete("/{document_id}", status_code=204)
def delete_my_document(document_id: str, user: dict = Depends(get_current_user)):
    # Filtering on user_id inside the query means others' documents give 404.
    if not store.delete_document(document_id, user["sub"]):
        raise HTTPException(status_code=404, detail="Document not found")


@router.get("/{document_id}")
def get_my_document(document_id: UUID, user: dict = Depends(get_current_user)):
    """One document with its versions, statements and checks."""
    document = own_document(document_id, user["sub"])
    versions = guides.list_versions(str(document_id), user["sub"])
    statements = guides.list_statements(str(document_id), user["sub"])
    checks = check_store.list_checks(str(document_id), user["sub"])
    return {
        "document": document,
        "versions": versions,
        "statements": statements,
        "checks": checks,
    }


@router.post("/{document_id}/versions", status_code=202)
async def upload_new_version(
    document_id: UUID,
    file: UploadFile,
    background_tasks: BackgroundTasks,
    label: str = Form("", max_length=60),
    user: dict = Depends(get_current_user),
    embedder: Embedder = Depends(get_embedder),
    llm: LLMRouter = Depends(get_router),
):
    """Accepts a newer version of a document. Search switches to it once it is ready."""
    user_id, doc_id = user["sub"], str(document_id)
    document = await asyncio.to_thread(own_document, document_id, user_id)
    if document["status"] != "ready":
        raise HTTPException(status_code=409, detail="This document is not ready yet")
    filename, data = await _read_upload(file)

    await asyncio.to_thread(guides.clear_unfinished_versions, doc_id)
    versions = await asyncio.to_thread(guides.list_versions, doc_id, user_id)
    current = document["current_version"]
    digest = file_hash(data)
    if any(v["status"] == "processing" for v in versions):
        raise HTTPException(
            status_code=409, detail="A version is still being processed"
        )
    if any(v["version"] == current and v["sha256"] == digest for v in versions):
        raise HTTPException(
            status_code=409, detail="This file is identical to the current version"
        )
    if len(versions) >= settings.MAX_VERSIONS_PER_DOCUMENT:
        raise HTTPException(
            status_code=409,
            detail=f"Version limit reached ({settings.MAX_VERSIONS_PER_DOCUMENT})",
        )

    number = max([current] + [v["version"] for v in versions]) + 1
    try:
        version = await asyncio.to_thread(
            guides.create_version,
            doc_id,
            user_id,
            number,
            filename,
            len(data),
            digest,
            label.strip() or None,
        )
    except guides.VersionTaken:  # two uploads at the same moment
        raise HTTPException(
            status_code=409, detail="A version is still being processed"
        ) from None
    background_tasks.add_task(
        ingest_new_version, doc_id, user_id, number, filename, data, embedder, llm
    )
    return {k: version[k] for k in ("id", "version", "label", "status")}


def _change_payload(change: Change) -> dict:
    before, after = change.before, change.after
    payload = {
        "kind": change.kind,
        "before": before and before.text,
        "after": after and after.text,
        "page": (after or before).page,
    }
    if change.kind == "edited":
        payload["words"] = word_changes(before.text, after.text)
    return payload


@router.get("/{document_id}/changes")
def get_changes(
    document_id: UUID,
    version: int = Query(ge=2),
    user: dict = Depends(get_current_user),
):
    """What changed in `version` compared with the saved version before it."""
    own_document(document_id, user["sub"])
    ready = guides.load_passages(str(document_id), user["sub"], 1, version)
    if version not in ready:
        raise HTTPException(status_code=404, detail="Version not found")
    earlier = [v for v in ready if v < version]
    if not earlier:
        raise HTTPException(
            status_code=409, detail="The text of the version before this was not saved"
        )
    result = compare(ready[max(earlier)], ready[version])
    return {
        "from_version": max(earlier),
        "to_version": version,
        "unchanged": result.unchanged,
        "total": len(result.changes),
        "changes": [_change_payload(c) for c in result.changes[:MAX_CHANGES_SHOWN]],
    }


@router.post("/{document_id}/statements", status_code=202)
def find_statements(
    document_id: UUID,
    background_tasks: BackgroundTasks,
    user: dict = Depends(get_current_user),
    llm: LLMRouter = Depends(get_router),
):
    """Lists what the current version claims, in the background. From then on, every
    new version updates the list by itself."""
    document = own_document(document_id, user["sub"])
    if document["status"] != "ready":
        raise HTTPException(status_code=409, detail="This document is not ready yet")
    if not guides.claim_statements(str(document_id), user["sub"]):
        raise HTTPException(status_code=409, detail="Already reading this document")
    background_tasks.add_task(update_statements, str(document_id), user["sub"], llm)
    return {"status": "working"}
