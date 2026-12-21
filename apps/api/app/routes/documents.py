import asyncio
from pathlib import PurePath

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, UploadFile

from app.core.config import settings
from app.core.security import get_current_user
from app.services.rag import store
from app.services.rag.embeddings import Embedder, get_embedder
from app.services.rag.extract import ALLOWED_EXTENSIONS, file_extension
from app.services.rag.ingest import ingest_document

router = APIRouter(prefix="/api/documents", tags=["documents"])


@router.get("")
def list_my_documents(user: dict = Depends(get_current_user)):
    return store.list_documents(user["sub"])


@router.post("", status_code=202)
async def upload_document(
    file: UploadFile,
    background_tasks: BackgroundTasks,
    user: dict = Depends(get_current_user),
    embedder: Embedder = Depends(get_embedder),
):
    """Accepts a file and processes it in the background; poll GET /api/documents."""
    user_id = user["sub"]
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
        ingest_document, document["id"], user_id, filename, data, embedder
    )
    return document


@router.delete("/{document_id}", status_code=204)
def delete_my_document(document_id: str, user: dict = Depends(get_current_user)):
    # Filtering on user_id inside the query means others' documents give 404.
    if not store.delete_document(document_id, user["sub"]):
        raise HTTPException(status_code=404, detail="Document not found")
