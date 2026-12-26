"""Reads a pull request back from GitHub after it was opened, and compares it with what
the user approved. Only reads. The outcome is saved as the note of the opened fix."""

import asyncio
import re
from urllib.parse import quote

from app.services.guides.github_pr import (
    PullError,
    _call,
    _client,
    allowed_repos,
    read_file,
    replace_once,
)

ARRIVED = "Read back from GitHub: only the text you approved is changed"
MERGED = "This pull request was merged"
CLOSED = "This pull request was closed without merging"
UNREAD = "It was not read back from GitHub yet"
_STATES = {ARRIVED: "right", MERGED: "merged", CLOSED: "closed", UNREAD: "unread"}
AGAIN_AFTER_S = 2  # right after opening, GitHub sometimes answers with an older state


def state(note: str | None) -> str:
    """right, merged, closed, unread or wrong."""
    return _STATES.get(note or UNREAD, "wrong")


def trouble(note: str | None) -> str | None:
    """What is wrong with an opened pull request, if anything is."""
    return note if state(note) == "wrong" else None


def in_review(fix: dict | None) -> bool:
    """If a pull request with this correction is still open, as far as Phantom saw."""
    opened = bool(fix) and fix["status"] == "opened"
    return opened and state(fix["note"]) not in ("merged", "closed")


def needs_user(fix: dict | None) -> bool:
    """False if a pull request takes care of the sentence. One that was closed without
    merging does not: the sentence is still wrong."""
    opened = bool(fix) and fix["status"] == "opened"
    return not opened or state(fix["note"]) == "closed"


async def _look(client, repo: str, number: str, path: str, old: str, new: str) -> str:
    base = f"/repos/{repo}"
    pull = (await _call(client, "GET", f"{base}/pulls/{number}")).json()
    if pull["state"] == "closed":
        return MERGED if pull.get("merged_at") else CLOSED
    head, target = pull["head"]["sha"], quote(pull["base"]["ref"])
    change = (await _call(client, "GET", f"{base}/compare/{target}...{head}")).json()
    files = [f["filename"] for f in change["files"]]
    if files != [path]:
        if not files:
            return "It changes nothing"
        return f"It changes other files than {path}: {', '.join(files[:5])}"
    # From where the branch started: later work on the main branch does not count.
    start = change["merge_base_commit"]["sha"]
    before, _ = await read_file(client, repo, path, start)
    after, _ = await read_file(client, repo, path, head)
    if after == replace_once(before, old, new):
        return ARRIVED
    if " ".join(new.split()) in " ".join(after.split()):
        return "The approved text is there, but something else in the file changed too"
    return "The text in it is not the text you approved"


async def read_back(repo: str, path: str, url: str, old: str, new: str) -> str:
    """One of the notes above, or what is wrong. PullError if GitHub does not answer."""
    if repo not in allowed_repos():
        raise PullError("This repository is not in GITHUB_PR_REPOS")
    number = re.search(r"/pull/(\d+)$", url)
    if not number:
        raise PullError("This is not the address of a pull request")
    async with _client() as client:
        try:
            note = await _look(client, repo, number[1], path, old, new)
            if trouble(note):
                await asyncio.sleep(AGAIN_AFTER_S)
                note = await _look(client, repo, number[1], path, old, new)
        except (KeyError, TypeError, ValueError) as exc:
            raise PullError("GitHub's answer could not be read") from exc
    return note
