"""Suggest a corrected sentence, and open a draft pull request once it is approved."""

import asyncio
import re
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator

from app.core.security import get_current_user
from app.routes.checks import _own_check
from app.services.guides import (
    check_store,
    fix_store,
    github_files,
    github_pr,
    read_back,
)
from app.services.guides.fix import run_fix
from app.services.guides.second_look import WARNINGS, needs_rewrite
from app.services.llm.factory import get_router
from app.services.llm.router import LLMRouter


def _quoted(text: str) -> str:
    """As a code block, so an @name or a link inside it stays plain text."""
    fence = "`" * max(3, 1 + max(map(len, re.findall("`+", text)), default=0))
    return f"{fence}text\n{text}\n{fence}"


router = APIRouter(
    prefix="/api/documents/{document_id}/checks/{check_id}/fixes", tags=["fixes"]
)

REPO = r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})/[A-Za-z0-9_.-]{1,100}$"
# A plain relative file path: no leading slash, no characters that Windows refuses in
# file names. Spaces, brackets and "C#.md" are normal in guides.
_NAME = r"[^/\\?*:|\"<>\x00-\x1f]+"
PATH = rf"^{_NAME}(/{_NAME})*$"
BUSY = "This fix is already being written or opened"


class NewFix(BaseModel):
    statement_id: UUID


class Approval(BaseModel):
    repo: str = Field(pattern=REPO)
    path: str = Field(pattern=PATH, max_length=200)
    # What the user saw. A fix that changed since then is not published.
    new_text: str = Field(min_length=1, max_length=2000)

    @field_validator("path")
    @classmethod
    def stays_inside(cls, path: str) -> str:
        if any(part in (".", "..") for part in path.split("/")):
            raise ValueError("The path must stay inside the repository")
        return path


@router.post("", status_code=202)
def suggest_fix(
    document_id: UUID,
    check_id: UUID,
    body: NewFix,
    background_tasks: BackgroundTasks,
    user: dict = Depends(get_current_user),
    llm: LLMRouter = Depends(get_router),
):
    user_id = user["sub"]
    if _own_check(document_id, check_id, user_id)["status"] != "ready":
        raise HTTPException(status_code=409, detail="Finish this check first")
    result = next(
        (
            r
            for r in check_store.list_results(str(check_id), user_id)
            if r["statement_id"] == str(body.statement_id) and check_store.is_alarm(r)
        ),
        None,
    )
    if not result:
        raise HTTPException(status_code=404, detail="No alarm for this statement")
    fix = fix_store.replace(
        str(check_id),
        str(body.statement_id),
        user_id,
        result["statements"]["cited"],
    )
    if not fix:
        raise HTTPException(status_code=409, detail=BUSY + ", or has a pull request")
    background_tasks.add_task(run_fix, fix["id"], str(document_id), user_id, llm)
    return {"id": fix["id"], "status": "writing"}


def _own_fix(document_id: UUID, check_id: UUID, fix_id: UUID, user_id: str) -> dict:
    _own_check(document_id, check_id, user_id)
    fix = fix_store.get(str(fix_id), user_id)
    if not fix or fix["check_id"] != str(check_id):
        raise HTTPException(status_code=404, detail="Fix not found")
    return fix


def _may_use_github(user: dict) -> None:
    if not github_pr.available():
        raise HTTPException(status_code=503, detail="Pull requests are not set up")
    # Everybody can register, but the token is the owner's.
    if not github_files.is_owner(user.get("email")):
        raise HTTPException(
            status_code=403,
            detail="Only the owner of this Phantom can open pull requests",
        )


@router.post("/{fix_id}/approve")
async def approve_fix(
    document_id: UUID,
    check_id: UUID,
    fix_id: UUID,
    body: Approval,
    user: dict = Depends(get_current_user),
):
    """The only way anything is published: one draft pull request."""
    user_id = user["sub"]
    fix = await asyncio.to_thread(_own_fix, document_id, check_id, fix_id, user_id)
    _may_use_github(user)
    if body.repo not in github_pr.allowed_repos():
        raise HTTPException(status_code=403, detail="This repository is not allowed")
    if fix["status"] == "opened":
        return {"pr_url": fix["pr_url"]}
    if body.new_text != fix["new_text"]:
        raise HTTPException(status_code=409, detail="The fix changed; read it again")
    if not await asyncio.to_thread(
        fix_store.move,
        str(fix_id),
        user_id,
        "ready",
        status="opening",
        repo=body.repo,
        path=body.path,
    ):
        raise HTTPException(status_code=409, detail=BUSY)
    try:
        url = await github_pr.open_draft(
            body.repo,
            body.path,
            str(fix_id),
            fix["old_text"],
            fix["new_text"],
            "docs: correct a sentence that a change made wrong",
            "Suggested by Phantom Docs Maintainer and approved by a person.\n\n"
            f"Before:\n{_quoted(fix['old_text'])}\n\n"
            f"After:\n{_quoted(fix['new_text'])}\n\n"
            + (
                "**Only a draft:** a check of this text did not end well, so it may "
                "need a rewrite.\n\n"
                if needs_rewrite(fix)
                else ""
            )
            + (
                "A small release test passed. It can miss mistakes in the new "
                "sentence, so please read it."
                if fix["test_outcome"] == "passed"
                else "No release test confirmed the new sentence, so please check it."
            ),
        )
    except github_pr.PullError as exc:
        # The warning about the sentence itself must not disappear.
        kept = [w for w in WARNINGS if w in (fix["note"] or "")]
        note = ". ".join([str(exc), *kept])
        await asyncio.to_thread(
            fix_store.move, str(fix_id), user_id, "opening", status="ready", note=note
        )
        raise HTTPException(status_code=502, detail=str(exc)) from None
    # Saved first: whatever happens while reading back, the address is not lost.
    await asyncio.to_thread(
        fix_store.move,
        str(fix_id),
        user_id,
        "opening",
        status="opened",
        pr_url=url,
        note=read_back.UNREAD,
    )
    try:
        note = await _read_back(
            fix | {"repo": body.repo, "path": body.path, "pr_url": url}
        )
    except github_pr.PullError:
        note = read_back.UNREAD
    return {"pr_url": url, "arrived": read_back.state(note)}


async def _read_back(fix: dict) -> str:
    note = await read_back.read_back(
        fix["repo"], fix["path"], fix["pr_url"], fix["old_text"], fix["new_text"]
    )
    await asyncio.to_thread(
        fix_store.move, fix["id"], fix["user_id"], "opened", note=note
    )
    return note


@router.post("/{fix_id}/read-back")
async def read_back_again(
    document_id: UUID,
    check_id: UUID,
    fix_id: UUID,
    user: dict = Depends(get_current_user),
):
    """Looks at the pull request again. Only reads on GitHub."""
    fix = await asyncio.to_thread(_own_fix, document_id, check_id, fix_id, user["sub"])
    _may_use_github(user)
    if fix["status"] != "opened":
        raise HTTPException(status_code=409, detail="There is no pull request yet")
    try:
        note = await _read_back(fix)
    except github_pr.PullError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from None
    return {"arrived": read_back.state(note), "note": note}


@router.post("/{fix_id}/reject", status_code=204)
def reject_fix(
    document_id: UUID,
    check_id: UUID,
    fix_id: UUID,
    user: dict = Depends(get_current_user),
):
    _own_fix(document_id, check_id, fix_id, user["sub"])
    if not fix_store.move(str(fix_id), user["sub"], "ready", status="rejected"):
        raise HTTPException(status_code=409, detail="This fix cannot be rejected now")
