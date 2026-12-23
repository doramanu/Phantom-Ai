"""Follow the guides of a GitHub project."""

import asyncio
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.core.config import settings
from app.core.security import get_current_user
from app.routes.checks import PACKAGE, RELEASE
from app.services.guides import github_files, new_releases, project_store
from app.services.guides.projects import sync_one
from app.services.llm.factory import get_router
from app.services.llm.router import LLMRouter
from app.services.rag import store as documents
from app.services.rag.embeddings import Embedder, get_embedder

router = APIRouter(prefix="/api/projects", tags=["projects"])


class NewProject(BaseModel):
    repo: str = Field(max_length=300)
    paths: list[str] = Field(min_length=1, max_length=50)
    # Together: the package these guides describe, and the release they are right for.
    package: str | None = Field(None, pattern=PACKAGE)
    release: str | None = Field(None, pattern=RELEASE)


async def _look(text: str, user: dict) -> github_files.Project:
    try:
        repo = github_files.parse_repo(text)
        # Only the owner's own token can see a private project, and only for the owner.
        token = github_files.is_owner(user.get("email"))
        token = token and github_files.can_read_private(repo)
        return await github_files.look(repo, token)
    except github_files.ProjectError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None


async def _followed(repo: str, user_id: str) -> set[str]:
    rows = await asyncio.to_thread(project_store.list_projects, user_id)
    return {g["path"] for r in rows if r["repo"] == repo for g in r["project_guides"]}


async def _free(user_id: str) -> int:
    used = await asyncio.to_thread(documents.count_documents, user_id)
    return max(0, settings.MAX_DOCUMENTS_PER_USER - used)


@router.get("")
def list_projects(user: dict = Depends(get_current_user)):
    rows = project_store.list_projects(user["sub"])
    return {
        "projects": [{k: v for k, v in r.items() if k != "user_id"} for r in rows],
        "by_itself": settings.NIGHT_WORK,
    }


@router.get("/files")
async def list_files(
    repo: str = Query(max_length=300), user: dict = Depends(get_current_user)
):
    """The guides in a project, the most likely ones first."""
    project = await _look(repo, user)
    followed = await _followed(project.repo, user["sub"])
    return {
        "repo": project.repo,
        "private": project.private,
        "free": await _free(user["sub"]),
        "files": [
            {"path": f.path, "size": f.size, "followed": f.path in followed}
            for f in project.files.values()
        ],
    }


@router.post("", status_code=202)
async def follow(
    body: NewProject,
    background_tasks: BackgroundTasks,
    user: dict = Depends(get_current_user),
    embedder: Embedder = Depends(get_embedder),
    llm: LLMRouter = Depends(get_router),
):
    """Follows these guides, in the background. For a project that is already there,
    the guides are added."""
    user_id = user["sub"]
    if bool(body.package) != bool(body.release):
        raise HTTPException(
            status_code=400, detail="Give the package and the release, or neither"
        )
    project = await _look(body.repo, user)
    wanted = [p for p in dict.fromkeys(body.paths)]
    if any(p not in project.files for p in wanted):
        raise HTTPException(status_code=400, detail="A chosen guide is not there")
    followed = await _followed(project.repo, user_id)
    new = [p for p in wanted if p not in followed]
    if not new:
        raise HTTPException(status_code=409, detail="You already follow these guides")
    if len(new) > (free := await _free(user_id)):
        raise HTTPException(
            status_code=409,
            detail=f"There is room for {free} more documents "
            f"({settings.MAX_DOCUMENTS_PER_USER} in all)",
        )
    fields = {"private": project.private}
    if body.package:
        try:
            known = await new_releases.exists(body.package, body.release)
        except new_releases.LookError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from None
        if not known:
            raise HTTPException(
                status_code=404, detail="PyPI does not know this package and release"
            )
        fields |= {"package": body.package, "release": body.release}

    row = await asyncio.to_thread(
        project_store.save_project, user_id, project.repo, **fields
    )
    for path in new:
        document = await asyncio.to_thread(
            documents.create_document, user_id, path, None, project.files[path].size
        )
        try:
            await asyncio.to_thread(
                project_store.add_guide, row["id"], user_id, document["id"], path
            )
        except Exception:  # a document that nobody would ever fetch
            await asyncio.to_thread(documents.delete_document, document["id"], user_id)
            raise
    background_tasks.add_task(sync_one, row["id"], user_id, embedder, llm)
    return {"id": row["id"], "added": len(new)}


@router.post("/{project_id}/look", status_code=202)
def look_now(
    project_id: UUID,
    background_tasks: BackgroundTasks,
    user: dict = Depends(get_current_user),
    embedder: Embedder = Depends(get_embedder),
    llm: LLMRouter = Depends(get_router),
):
    if not project_store.due(str(project_id), user["sub"]):
        raise HTTPException(status_code=404, detail="Project not found")
    background_tasks.add_task(sync_one, str(project_id), user["sub"], embedder, llm)
    return {"status": "working"}


@router.delete("/{project_id}", status_code=204)
def stop_following(project_id: UUID, user: dict = Depends(get_current_user)):
    """The documents stay, but no longer change by themselves."""
    if not project_store.delete_project(str(project_id), user["sub"]):
        raise HTTPException(status_code=404, detail="Project not found")
