"""Check a document's statements against a change, and read the results."""

from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field

from app.core.config import settings
from app.core.security import get_current_user
from app.routes.documents import own_document
from app.services.guides import check_store, store
from app.services.guides.check import describe_changes, run_check, statements_to_check
from app.services.guides.compare import compare
from app.services.llm.factory import get_router
from app.services.llm.router import LLMRouter

router = APIRouter(prefix="/api/documents/{document_id}/checks", tags=["checks"])

MAX_CHANGE_CHARS = 20_000
RUNNING = "A check of this document is still running"


class NewCheck(BaseModel):
    title: str = Field("", max_length=60)
    # The release note. Left out: use what changed in the document's own last version.
    text: str | None = Field(None, max_length=MAX_CHANGE_CHARS)


def _own_change(document_id: str, user_id: str, current: int) -> str:
    """What the newest version of the document changed, as text."""
    ready = store.load_passages(document_id, user_id, 1, current)
    earlier = [v for v in ready if v < current]
    if current not in ready or not earlier:
        raise HTTPException(status_code=409, detail="There is no older version saved")
    text = describe_changes(compare(ready[max(earlier)], ready[current]))
    if not text:
        raise HTTPException(status_code=409, detail="Nothing changed in this version")
    if len(text) > MAX_CHANGE_CHARS:
        raise HTTPException(
            status_code=409, detail="Too much changed in this version to check at once"
        )
    return text


@router.post("", status_code=202)
def start_check(
    document_id: UUID,
    body: NewCheck,
    background_tasks: BackgroundTasks,
    user: dict = Depends(get_current_user),
    llm: LLMRouter = Depends(get_router),
):
    """Judges every statement of the document against the change, in the background."""
    user_id, doc_id = user["sub"], str(document_id)
    document = own_document(document_id, user_id)
    current = document["current_version"]
    if document["statements_status"] == "working":
        raise HTTPException(status_code=409, detail="Still reading this document")
    if document["statements_followed"] != current:
        raise HTTPException(status_code=409, detail="Find or update statements first")
    checks = check_store.list_checks(doc_id, user_id)
    if any(c["status"] == "working" for c in checks):
        raise HTTPException(status_code=409, detail=RUNNING)
    if len(checks) >= settings.MAX_CHECKS_PER_DOCUMENT:
        raise HTTPException(
            status_code=409,
            detail=f"Check limit reached ({settings.MAX_CHECKS_PER_DOCUMENT}). "
            "Delete one first.",
        )

    if body.text is None:
        source, text = "version", _own_change(doc_id, user_id, current)
    else:
        source, text = "text", body.text.strip()
        if not text:
            raise HTTPException(status_code=400, detail="The release note is empty")
    probe = {"version": current, "source": source}
    if not statements_to_check(probe, store.list_statements(doc_id, user_id)):
        raise HTTPException(status_code=409, detail="There are no statements to check")

    title = body.title.strip() or (
        "Release note" if source == "text" else f"Changes in version {current}"
    )
    try:
        check = check_store.create_check(doc_id, user_id, current, title, source, text)
    except check_store.CheckRunning:
        raise HTTPException(status_code=409, detail=RUNNING) from None
    background_tasks.add_task(run_check, check["id"], doc_id, user_id, llm)
    return {"id": check["id"], "status": "working"}


def _own_check(document_id: UUID, check_id: UUID, user_id: str) -> dict:
    check = check_store.get_check(str(check_id), str(document_id), user_id)
    if not check:
        raise HTTPException(status_code=404, detail="Check not found")
    return check


@router.get("/{check_id}")
def get_check(
    document_id: UUID, check_id: UUID, user: dict = Depends(get_current_user)
):
    check = _own_check(document_id, check_id, user["sub"])
    results = check_store.list_results(str(check_id), user["sub"])
    return {"check": check, "results": results}


@router.post("/{check_id}/continue", status_code=202)
def continue_check(
    document_id: UUID,
    check_id: UUID,
    background_tasks: BackgroundTasks,
    user: dict = Depends(get_current_user),
    llm: LLMRouter = Depends(get_router),
):
    """Finishes a check that stopped early, for example at a free-tier limit."""
    _own_check(document_id, check_id, user["sub"])
    if not check_store.claim_check(str(check_id), user["sub"]):
        raise HTTPException(status_code=409, detail=RUNNING)
    background_tasks.add_task(
        run_check, str(check_id), str(document_id), user["sub"], llm
    )
    return {"status": "working"}


@router.delete("/{check_id}", status_code=204)
def delete_check(
    document_id: UUID, check_id: UUID, user: dict = Depends(get_current_user)
):
    if not check_store.delete_check(str(check_id), str(document_id), user["sub"]):
        raise HTTPException(status_code=404, detail="Check not found")
