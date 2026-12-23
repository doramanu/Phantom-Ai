"""Reads the guides of a GitHub project. Never writes.

Public projects are read without a token. A private one is read with GITHUB_PR_TOKEN,
and only for the owner of this app: everybody can register, so without that rule any
user could read the owner's private files."""

import base64
import hashlib
import re
from dataclasses import dataclass
from pathlib import PurePosixPath
from urllib.parse import quote

import httpx

from app.core.config import settings
from app.services.guides import github_pr

API = "https://api.github.com"
RAW = "https://raw.githubusercontent.com"
EXTENSIONS = {".md", ".mdx", ".rst"}
MAX_BYTES = 300_000
MAX_PATH = 200
NORMAL_FILES = {"100644", "100755"}  # no links to other files
_REPO = re.compile(
    r"^(?:https?://(?:www\.)?github\.com/)?([A-Za-z0-9-]{1,39})/([\w.-]{1,100}?)"
    r"(?:\.git)?(?:[/#?].*)?$",
    re.ASCII,
)
# About the project, not about how the software behaves.
_NOT_GUIDES = re.compile(
    r"^(change(s|log)|history|news|release.?notes|licen[cs]e.*|copying|authors|"
    r"contributors|contributing|code.of.conduct|security|pull_request_template|"
    r"agents|claude)$",
    re.IGNORECASE,
)
_SKIPPED_FOLDERS = {"node_modules", "vendor", "third_party", "tests", "test"}


class ProjectError(Exception):
    """The message is shown to the user."""


@dataclass(frozen=True)
class GuideFile:
    path: str
    sha: str
    size: int


@dataclass(frozen=True)
class Project:
    repo: str  # as GitHub writes it
    private: bool
    commit: str
    files: dict[str, GuideFile]


def parse_repo(text: str) -> str:
    """ "owner/name" from that or from a link."""
    found = _REPO.match(text.strip())
    if not found or found[2] in (".", ".."):
        raise ProjectError("Write it like owner/name, or paste the GitHub link")
    return f"{found[1]}/{found[2]}"


def is_owner(email: str | None) -> bool:
    owner = settings.OWNER_EMAIL.strip().lower()
    return bool(owner and email and email.strip().lower() == owner)


def can_read_private(repo: str) -> bool:
    """If the token is there and was made for this repository."""
    names = {r.lower() for r in github_pr.allowed_repos()}
    return github_pr.available() and repo.lower() in names


def is_guide(path: str) -> bool:
    parts = PurePosixPath(path)
    folders = {p.lower() for p in parts.parts[:-1]}
    return (
        parts.suffix.lower() in EXTENSIONS
        and len(path) <= MAX_PATH
        and not _NOT_GUIDES.match(parts.stem)
        and not folders & _SKIPPED_FOLDERS
        and not any(f.startswith(".") for f in folders)
    )


def _order(path: str) -> tuple:
    """The main README first, then the documentation, then the rest."""
    parts = path.lower().split("/")
    top_readme = len(parts) == 1 and parts[0].startswith("readme")
    return (not top_readme, parts[0] not in ("docs", "doc"), len(parts), path.lower())


def _client(private: bool) -> httpx.AsyncClient:
    headers = {"Accept": "application/vnd.github+json"}
    if private:
        headers["Authorization"] = f"Bearer {settings.GITHUB_PR_TOKEN}"
    # A renamed project answers with its new address.
    return httpx.AsyncClient(headers=headers, timeout=30, follow_redirects=True)


async def _get(client: httpx.AsyncClient, url: str, **kwargs) -> httpx.Response:
    try:
        reply = await client.get(url, **kwargs)
    except httpx.HTTPError as exc:
        raise ProjectError("GitHub could not be reached") from exc
    if reply.status_code in (403, 429):
        raise ProjectError("GitHub allows no more requests now. Try again in an hour")
    if reply.status_code in (401, 404):
        raise ProjectError("This project was not found, or it is private")
    if reply.status_code == 409:
        raise ProjectError("This project is empty")
    if reply.is_error:
        raise ProjectError(f"GitHub answered with an error ({reply.status_code})")
    return reply


async def look(repo: str, private: bool) -> Project:
    """The guides in the newest commit. `private`: use the owner's token."""
    async with _client(private) as client:
        base = f"{API}/repos/{repo}"
        info = (await _get(client, base)).json()
        branch = quote(info["default_branch"], safe="")
        commit = (
            await _get(
                client,
                f"{base}/commits/{branch}",
                headers={"Accept": "application/vnd.github.sha"},
            )
        ).text.strip()
        tree = (
            await _get(client, f"{base}/git/trees/{commit}", params={"recursive": 1})
        ).json()
    if tree.get("truncated"):
        raise ProjectError("This project has too many files")
    files = {
        entry["path"]: GuideFile(entry["path"], entry["sha"], entry["size"])
        for entry in tree["tree"]
        if entry["type"] == "blob"
        and entry["mode"] in NORMAL_FILES
        and 0 < entry["size"] <= MAX_BYTES
        and is_guide(entry["path"])
    }
    return Project(
        info["full_name"],
        bool(info["private"]),
        commit,
        {path: files[path] for path in sorted(files, key=_order)},
    )


def git_sha(data: bytes) -> str:
    """The name that git gives to a file with this content."""
    head = b"blob %d\0" % len(data)
    return hashlib.sha1(head + data, usedforsecurity=False).hexdigest()


async def download(project: Project, file: GuideFile) -> bytes:
    """Exactly the file that was listed."""
    async with _client(project.private) as client:
        if project.private:
            url = f"{API}/repos/{project.repo}/git/blobs/{file.sha}"
            data = base64.b64decode((await _get(client, url)).json()["content"])
        else:  # does not count against GitHub's limit of 60 requests per hour
            path = quote(file.path)
            url = f"{RAW}/{project.repo}/{project.commit}/{path}"
            data = (await _get(client, url)).content
    if git_sha(data) != file.sha:
        raise ProjectError("The file arrived damaged. Phantom will try again")
    return data
