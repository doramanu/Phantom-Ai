"""Watch a package for new releases, and read what Phantom did by itself."""

import asyncio
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field

from app.core.config import settings
from app.core.security import get_current_user
from app.routes.checks import RELEASE, must_exist
from app.routes.documents import own_document
from app.services.guides import night_store, problems
from app.services.guides.night import run_once
from app.services.guides.packages import MAX_CHARS, PATTERN
from app.services.llm.factory import get_router
from app.services.llm.router import LLMRouter

router = APIRouter(tags=["night work"])

WATCH = "/api/documents/{document_id}/watch"


class NewWatch(BaseModel):
    package: str = Field(pattern=PATTERN, max_length=MAX_CHARS)
    release: str = Field(pattern=RELEASE)  # the release the guide is right for


@router.get(WATCH)
def get_watch(document_id: UUID, user: dict = Depends(get_current_user)):
    own_document(document_id, user["sub"])
    return {
        "watch": night_store.get_watch(str(document_id), user["sub"]),
        "by_itself": settings.NIGHT_WORK,
    }


@router.put(WATCH, status_code=204)
async def save_watch(
    document_id: UUID, body: NewWatch, user: dict = Depends(get_current_user)
):
    await asyncio.to_thread(own_document, document_id, user["sub"])
    await must_exist(body.package, body.release)
    await asyncio.to_thread(
        night_store.save_watch,
        str(document_id),
        user["sub"],
        body.package,
        body.release,
    )


@router.delete(WATCH, status_code=204)
def stop_watch(document_id: UUID, user: dict = Depends(get_current_user)):
    if not night_store.delete_watch(str(document_id), user["sub"]):
        raise HTTPException(status_code=404, detail="Nothing is watched here")


@router.post(WATCH + "/look", status_code=202)
def look_now(
    document_id: UUID,
    background_tasks: BackgroundTasks,
    user: dict = Depends(get_current_user),
    llm: LLMRouter = Depends(get_router),
):
    """Does this document's night work now."""
    if not night_store.get_watch(str(document_id), user["sub"]):
        raise HTTPException(status_code=404, detail="Nothing is watched here")
    background_tasks.add_task(run_once, llm, str(document_id))
    return {"status": "working"}


@router.get("/api/home")
def home(user: dict = Depends(get_current_user)):
    return problems.overview(user["sub"])


@router.get("/api/report")
def report(user: dict = Depends(get_current_user)):
    return {
        "jobs": night_store.list_jobs(user["sub"]),
        "decided": problems.track_record(user["sub"]),
        "by_itself": settings.NIGHT_WORK,
    }


@router.post("/api/report/{job_id}/read", status_code=204)
def mark_read(job_id: UUID, user: dict = Depends(get_current_user)):
    if not night_store.mark_read(str(job_id), user["sub"]):
        raise HTTPException(status_code=404, detail="No finished work found")


@router.post("/api/report/{job_id}/retry", status_code=202)
def retry(
    job_id: UUID,
    background_tasks: BackgroundTasks,
    user: dict = Depends(get_current_user),
    llm: LLMRouter = Depends(get_router),
):
    """Continues work that had failed, from the step where it stopped."""
    document_id = night_store.retry(str(job_id), user["sub"])
    if not document_id:
        raise HTTPException(status_code=404, detail="No failed work found")
    background_tasks.add_task(run_once, llm, document_id, look_first=False)
    return {"status": "waiting"}
