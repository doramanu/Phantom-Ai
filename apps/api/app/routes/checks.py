"""Check a document's statements against a change, and read the results."""

import asyncio
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field

from app.core.config import settings
from app.core.security import get_current_user
from app.routes.documents import own_document
from app.services.guides import (
    check_store,
    fix_store,
    github_files,
    github_pr,
    github_runner,
    new_releases,
    project_store,
    read_back,
    release_store,
    store,
)
from app.services.guides.check import describe_changes, run_check, statements_to_check
from app.services.guides.compare import compare
from app.services.guides.fix import needs_rewrite
from app.services.guides.night import count_again
from app.services.guides.packages import MAX_CHARS, PATTERN, registry
from app.services.guides.releases import alarms, run_release_tests
from app.services.guides.rst import word_changes
from app.services.llm.factory import get_router
from app.services.llm.router import LLMRouter

router = APIRouter(prefix="/api/documents/{document_id}/checks", tags=["checks"])

MAX_CHANGE_CHARS = 20_000
RELEASE = r"^[A-Za-z0-9][A-Za-z0-9.!+_-]{0,39}$"


async def must_exist(package: str, release: str) -> None:
    try:
        known = await new_releases.exists(package, release)
    except new_releases.LookError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from None
    if not known:
        detail = f"{registry(package)} does not know this package and release"
        raise HTTPException(status_code=404, detail=detail)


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


def _pull_repos(user: dict) -> list[str]:
    """Where this user may open pull requests. Others do not even see the names."""
    allowed = github_pr.available() and github_files.is_owner(user.get("email"))
    return github_pr.allowed_repos() if allowed else []


@router.get("/{check_id}")
def get_check(
    document_id: UUID, check_id: UUID, user: dict = Depends(get_current_user)
):
    check = _own_check(document_id, check_id, user["sub"])
    results = check_store.list_results(str(check_id), user["sub"])
    run = release_store.get_run(str(check_id), user["sub"])
    return {
        "check": check,
        "results": results,
        "release_run": run,
        "release_tests": release_store.list_tests(run["id"], user["sub"])
        if run
        else [],
        "can_run_tests": github_runner.available(),
        "alarms_to_test": len(alarms(results)),
        "fixes": [
            f
            | {
                "words": word_changes(f["old_text"], f["new_text"])
                if f["new_text"]
                else None,
                "needs_rewrite": needs_rewrite(f),
                "arrived": read_back.state(f["note"])
                if f["status"] == "opened"
                else None,
            }
            for f in fix_store.list_for_check(str(check_id), user["sub"])
        ],
        "source": project_store.source_of(str(document_id), user["sub"]),
        "pr_repos": _pull_repos(user),
    }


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


@router.post("/{check_id}/stop", status_code=204)
def stop_check(
    document_id: UUID, check_id: UUID, user: dict = Depends(get_current_user)
):
    """Keeps what was already judged, so the check can be continued."""
    _own_check(document_id, check_id, user["sub"])
    if not check_store.stop_check(str(check_id), user["sub"]):
        raise HTTPException(status_code=409, detail="This check is not running")


@router.delete("/{check_id}", status_code=204)
def delete_check(
    document_id: UUID, check_id: UUID, user: dict = Depends(get_current_user)
):
    if not check_store.delete_check(str(check_id), str(document_id), user["sub"]):
        raise HTTPException(status_code=404, detail="Check not found")


class Opinion(BaseModel):
    dismissed: bool


@router.put("/{check_id}/alarms/{statement_id}", status_code=204)
async def judge_alarm(
    document_id: UUID,
    check_id: UUID,
    statement_id: UUID,
    body: Opinion,
    user: dict = Depends(get_current_user),
):
    """The user says that an alarm was false, or takes that back."""
    ids = (str(check_id), user["sub"])
    check = await asyncio.to_thread(_own_check, document_id, check_id, user["sub"])
    if check["status"] != "ready":
        raise HTTPException(status_code=409, detail="Finish this check first")
    results = await asyncio.to_thread(check_store.list_results, *ids)
    alarms_here = {r["statement_id"] for r in results if r["verdict"] != "true"}
    if str(statement_id) not in alarms_here:
        raise HTTPException(status_code=404, detail="No alarm for this statement")
    if body.dismissed:
        fixes = await asyncio.to_thread(fix_store.list_for_check, *ids)
        fix = next((f for f in fixes if f["statement_id"] == str(statement_id)), None)
        if fix and (fix["status"] == "opening" or read_back.in_review(fix)):
            detail = "Close its pull request on GitHub first, then read it back here"
            raise HTTPException(status_code=409, detail=detail)
    await asyncio.to_thread(
        check_store.dismiss, *ids, str(statement_id), body.dismissed
    )
    await count_again(*ids)


class NewReleaseRun(BaseModel):
    package: str = Field(pattern=PATTERN, max_length=MAX_CHARS)
    old_release: str = Field(pattern=RELEASE)
    new_release: str = Field(pattern=RELEASE)


TESTS_RUNNING = "The tests of this check are still running"


@router.post("/{check_id}/release-run", status_code=202)
def start_release_run(
    document_id: UUID,
    check_id: UUID,
    body: NewReleaseRun,
    background_tasks: BackgroundTasks,
    user: dict = Depends(get_current_user),
    llm: LLMRouter = Depends(get_router),
):
    """Writes a small test for every alarm and runs it on the releases in between."""
    user_id = user["sub"]
    check = _own_check(document_id, check_id, user_id)
    if not github_runner.available():
        raise HTTPException(status_code=503, detail="Running tests is not set up")
    if check["status"] != "ready":
        raise HTTPException(status_code=409, detail="Finish this check first")
    if not alarms(check_store.list_results(str(check_id), user_id)):
        raise HTTPException(status_code=409, detail="There are no alarms to test")
    run = release_store.replace_run(
        str(check_id), user_id, body.package, body.old_release, body.new_release
    )
    if not run:
        raise HTTPException(status_code=409, detail=TESTS_RUNNING)
    background_tasks.add_task(
        run_release_tests, str(check_id), str(document_id), user_id, llm
    )
    return {"status": "working"}


@router.post("/{check_id}/release-run/continue", status_code=202)
def continue_release_run(
    document_id: UUID,
    check_id: UUID,
    background_tasks: BackgroundTasks,
    user: dict = Depends(get_current_user),
    llm: LLMRouter = Depends(get_router),
):
    """Finishes a run that stopped early. Tests that were already run are kept."""
    user_id = user["sub"]
    _own_check(document_id, check_id, user_id)
    run = release_store.get_run(str(check_id), user_id)
    if not run:
        raise HTTPException(status_code=404, detail="No tests were started")
    if not github_runner.available():
        raise HTTPException(status_code=503, detail="Running tests is not set up")
    if not release_store.claim_run(run["id"], user_id):
        raise HTTPException(status_code=409, detail=TESTS_RUNNING)
    background_tasks.add_task(
        run_release_tests, str(check_id), str(document_id), user_id, llm
    )
    return {"status": "working"}
