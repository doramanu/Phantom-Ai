"""Finds new releases of a package on PyPI or npm, and their notes on GitHub.

Only the package name leaves the app. The notes are text from strangers: they are only
read by the claim checker, which treats them as data."""

import json
import re
from dataclasses import dataclass

import httpx
from packaging.utils import canonicalize_name
from packaging.version import InvalidVersion, Version

from app.services.guides.packages import is_npm, plain, registry

MAX_BYTES = 40_000_000  # npm's list of "next" has 26 million
NOTE_PAGES = 5  # of 100 each; some projects publish test releases every day
_REPO = re.compile(
    r"^https?://(?:www\.)?github\.com/([\w-]{1,39})/([\w.-]{1,100}?)(?:\.git)?(?:[/#?]|$)"
)
_NPM_REPO = re.compile(
    r"^(?:github:|(?:git\+)?(?:https?|ssh|git)://(?:git@)?(?:www\.)?github\.com/"
    r"|git@github\.com:)?([\w-]{1,39})/([\w.-]{1,100}?)(?:\.git)?(?:[/#?]|$)"
)
_NPM_RELEASE = re.compile(r"\d+\.\d+\.\d+")  # anything after that is a test release
_TAG = re.compile(r"^(.*?)[-_/=@]*v?(\d[\w.!+-]*)$", re.IGNORECASE)
_SOURCE_NAMES = ("source", "repository", "code", "github", "homepage", "changelog")


class LookError(Exception):
    """The message is shown to the user."""


@dataclass(frozen=True)
class Release:
    name: str
    note: str  # "" when none was found


def parse(name: str) -> Version | None:
    try:
        return Version(name)
    except InvalidVersion:
        return None


async def _json(client: httpx.AsyncClient, url: str, what: str, **options):
    try:
        async with client.stream("GET", url, **options) as reply:
            if reply.status_code == 404:
                return None
            if reply.is_error:
                raise LookError(f"{what} answered with an error ({reply.status_code})")
            data = b""
            async for part in reply.aiter_bytes():
                data += part
                if len(data) > MAX_BYTES:
                    raise LookError(f"The answer from {what} is too large")
        return json.loads(data)
    except httpx.HTTPError as exc:
        raise LookError(f"{what} could not be reached") from exc
    except ValueError as exc:
        raise LookError(f"{what} gave an unreadable answer") from exc


def newer(files: dict, last: str) -> list[str]:
    """Normal releases after `last`, oldest first. Test releases and withdrawn ones
    are left out."""
    found = []
    for name, uploads in files.items():
        version = parse(name)
        if not version or version.is_prerelease or version <= Version(last):
            continue
        if any(not u.get("yanked") for u in uploads):
            found.append((version, name))
    return [name for _, name in sorted(found)]


def repository(info: dict) -> tuple[str, str] | None:
    urls = {k.lower(): v for k, v in (info.get("project_urls") or {}).items() if v}
    order = [urls[k] for n in _SOURCE_NAMES for k in urls if n in k]
    for url in [*order, info.get("home_page") or "", *urls.values()]:
        found = _REPO.match(url)
        if found and found[1].lower() != "sponsors":
            return found[1], found[2]
    return None


def npm_repository(info: dict) -> tuple[str, str] | None:
    where = info.get("repository")
    url = where.get("url") if isinstance(where, dict) else where
    found = _NPM_REPO.match(url) if isinstance(url, str) else None
    return (found[1], found[2]) if found else None


def notes_by_version(releases: list, package: str) -> dict[Version, str]:
    """GitHub's notes. A repository may hold several packages, so a tag that names
    another one is skipped."""
    notes = {}
    allowed = {"", "v", "version", "release", "rel", canonicalize_name(package)}
    for release in releases:
        tag = _TAG.match(str(release.get("tag_name") or ""))
        version = parse(tag[2]) if tag else None
        body = (release.get("body") or "").replace("\r\n", "\n").strip()
        if version and body and not release.get("draft"):
            if canonicalize_name(tag[1] or "").strip("-") in allowed:
                notes.setdefault(version, body)
    return notes


def _client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        timeout=30, follow_redirects=True, headers={"User-Agent": "docs-maintainer"}
    )


async def _files(client: httpx.AsyncClient, package: str) -> tuple[dict, dict] | None:
    """({release: uploads}, what the registry says about the package), as PyPI gives
    them. None if the registry does not know the package."""
    if not is_npm(package):
        data = await _json(client, f"https://pypi.org/pypi/{package}/json", "PyPI")
        return data and (data.get("releases") or {}, data.get("info") or {})
    url = f"https://registry.npmjs.org/{plain(package).replace('/', '%2F')}"
    short = {"Accept": "application/vnd.npm.install-v1+json"}
    data = await _json(client, url, "npm", headers=short)
    names = (data or {}).get("versions") or {}
    return data and ({n: [{}] for n in names if _NPM_RELEASE.fullmatch(n)}, {})


async def _repository(
    client: httpx.AsyncClient, package: str, info: dict
) -> tuple[str, str] | None:
    if not is_npm(package):
        return repository(info)
    url = f"https://registry.npmjs.org/{plain(package).replace('/', '%2F')}/latest"
    return npm_repository(await _json(client, url, "npm") or {})


async def _notes(
    client: httpx.AsyncClient, repo: tuple[str, str], package: str, wanted: set[Version]
) -> dict[Version, str]:
    """Reads GitHub's pages until every wanted release has a note."""
    url, rows = f"https://api.github.com/repos/{repo[0]}/{repo[1]}/releases", []
    notes: dict[Version, str] = {}
    for page in range(1, NOTE_PAGES + 1):
        params = {"per_page": 100, "page": page}
        found = await _json(client, url, "GitHub", params=params) or []
        rows += found
        notes = notes_by_version(rows, plain(package))
        if len(found) < 100 or wanted <= notes.keys():
            break
    return notes


async def exists(package: str, release: str) -> bool:
    async with _client() as client:
        data = await _files(client, package)
    wanted = parse(release)
    return bool(data and wanted and wanted in map(parse, data[0]))


async def releases_since(package: str, last: str) -> list[Release]:
    async with _client() as client:
        data = await _files(client, package)
        if data is None:
            raise LookError(f"This package is no longer on {registry(package)}")
        names, notes = newer(data[0], last), {}
        if names and (repo := await _repository(client, package, data[1])):
            notes = await _notes(client, repo, package, set(map(Version, names)))
    return [Release(name, notes.get(Version(name), "")) for name in names]
