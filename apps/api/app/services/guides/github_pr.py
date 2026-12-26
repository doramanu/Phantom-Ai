"""Opens one draft pull request that changes one sentence in one file.

Needs GITHUB_PR_TOKEN (contents and pull requests, read and write) and only works in
repositories listed in GITHUB_PR_REPOS. It never merges and never pushes to the main
branch."""

import base64
import re
from difflib import SequenceMatcher
from urllib.parse import quote

import httpx

from app.core.config import settings
from app.services.guides import github_api

API = "https://api.github.com"


class PullError(Exception):
    """The message is shown to the user."""


def allowed_repos() -> list[str]:
    return [r.strip() for r in settings.GITHUB_PR_REPOS.split(",") if r.strip()]


def available() -> bool:
    return bool(settings.GITHUB_PR_TOKEN and allowed_repos())


def _keep_spaces(there: str, old: str, new: str) -> str:
    """The new text, with the spaces and line breaks that are in the file wherever the
    correction did not change them. So the pull request shows only real changes."""
    spaces, before, after = (re.findall(r"\s+", t.strip()) for t in (there, old, new))
    words = new.split()
    same = SequenceMatcher(None, old.split(), words, autojunk=False)
    for a, b, size in same.get_matching_blocks():
        for n in range(size - 1):
            if after[b + n] == before[a + n]:
                after[b + n] = spaces[a + n]
    return "".join(w + s for w, s in zip(words, [*after, ""], strict=True))


def replace_once(text: str, old: str, new: str) -> str:
    """The guide with the sentence replaced. Line wraps may differ, nothing else."""
    words = old.split()
    if not words:
        raise PullError("There is no sentence to replace")
    # Never a part of a longer word or number: "10" is not in "100" or "10.5".
    start = r"(?<!\w)(?<!\d[.,])" if re.match(r"\w", words[0]) else ""
    end = r"(?!\w|[.,]\d)" if re.search(r"\w$", words[-1]) else ""
    pattern = re.compile(start + r"\s+".join(map(re.escape, words)) + end)
    matches = [m[0] for m in pattern.finditer(text)]
    if len(matches) != 1:
        found = "not found" if not matches else "found more than once"
        raise PullError(f"The old sentence was {found} in that file")
    # The spaces before an indented block are in the guide already.
    new = _keep_spaces(matches[0].replace("\r\n", "\n"), old, new)
    if "\r\n" in text:  # written on Windows: the new lines must end like the others
        new = new.replace("\r\n", "\n").replace("\n", "\r\n")
    return pattern.sub(lambda _: new, text)


def _client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        base_url=API,
        headers={
            "Authorization": f"Bearer {settings.GITHUB_PR_TOKEN}",
            "Accept": "application/vnd.github+json",
        },
        timeout=30,
    )


async def _call(client, method: str, path: str, ok=(), **kwargs):
    try:
        reply = await github_api.request(client, method, path, **kwargs)
    except httpx.HTTPError as exc:
        raise PullError("GitHub could not be reached") from exc
    if reply.status_code in ok:
        return reply
    if reply.status_code in (401, 403):
        raise PullError("GitHub refused: check the pull request token")
    if reply.status_code == 404:
        raise PullError("The repository or file was not found")
    if not reply.is_success:
        raise PullError(f"GitHub answered with an error ({reply.status_code})")
    return reply


async def read_file(client, repo: str, path: str, ref: str) -> tuple[str, str]:
    """The text of a file in one version of the repository, and its git name."""
    url = f"/repos/{repo}/contents/{quote(path)}"
    file = (await _call(client, "GET", url, params={"ref": ref})).json()
    if not isinstance(file, dict) or file.get("encoding") != "base64":
        raise PullError("That path is not a normal text file")
    try:
        return base64.b64decode(file["content"]).decode("utf-8"), file["sha"]
    except UnicodeDecodeError:
        raise PullError("That file is not UTF-8 text") from None


async def open_draft(
    repo: str, path: str, fix_id: str, old: str, new: str, title: str, body: str
) -> str:
    """Returns the pull request's address. Safe to repeat for the same fix."""
    if repo not in allowed_repos():
        raise PullError("This repository is not in GITHUB_PR_REPOS")
    branch = f"phantom/fix-{fix_id}"
    base = f"/repos/{repo}"
    file_url = f"{base}/contents/{quote(path)}"
    async with _client() as client:
        owner = repo.split("/")[0]
        query = {"head": f"{owner}:{branch}", "state": "all"}
        found = (await _call(client, "GET", f"{base}/pulls", params=query)).json()
        if found:
            return found[0]["html_url"]
        main = (await _call(client, "GET", base)).json()["default_branch"]
        text, sha = await read_file(client, repo, path, main)
        changed = replace_once(text, old, new)

        ref = (await _call(client, "GET", f"{base}/git/ref/heads/{main}")).json()
        await _call(
            client,
            "POST",
            f"{base}/git/refs",
            ok=(201, 422),  # 422: the branch is left over from an interrupted try
            json={"ref": f"refs/heads/{branch}", "sha": ref["object"]["sha"]},
        )
        # Without this, GitHub would write the account's real email into the commit.
        me = (await _call(client, "GET", "/user")).json()
        person = {
            "name": me["login"],
            "email": f"{me['id']}+{me['login']}@users.noreply.github.com",
        }
        _, on_branch = await read_file(client, repo, path, branch)
        if on_branch == sha:
            await _call(
                client,
                "PUT",
                file_url,
                json={
                    "message": title,
                    "content": base64.b64encode(changed.encode()).decode(),
                    "sha": sha,
                    "branch": branch,
                    "author": person,
                    "committer": person,
                },
            )
        pull = await _call(
            client,
            "POST",
            f"{base}/pulls",
            json={
                "title": title,
                "head": branch,
                "base": main,
                "body": body,
                "draft": True,
            },
        )
        return pull.json()["html_url"]
