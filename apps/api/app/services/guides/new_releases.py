"""Finds new releases of a Python package on PyPI and their notes on GitHub.

Only the package name leaves the app. The notes are text from strangers: they are only
read by the claim checker, which treats them as data."""

import json
import re
from dataclasses import dataclass

import httpx
from packaging.utils import canonicalize_name
from packaging.version import InvalidVersion, Version

MAX_BYTES = 30_000_000
_REPO = re.compile(
    r"^https?://(?:www\.)?github\.com/([\w-]{1,39})/([\w.-]{1,100}?)(?:\.git)?(?:[/#?]|$)"
)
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


async def _json(client: httpx.AsyncClient, url: str, what: str):
    try:
        async with client.stream("GET", url) as reply:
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


async def exists(package: str, release: str) -> bool:
    async with _client() as client:
        data = await _json(client, f"https://pypi.org/pypi/{package}/json", "PyPI")
    wanted = parse(release)
    return bool(data and wanted and wanted in map(parse, data.get("releases") or {}))


async def releases_since(package: str, last: str) -> list[Release]:
    async with _client() as client:
        data = await _json(client, f"https://pypi.org/pypi/{package}/json", "PyPI")
        if data is None:
            raise LookError("This package is no longer on PyPI")
        names = newer(data.get("releases") or {}, last)
        repo, notes = repository(data.get("info") or {}), {}
        if names and repo:
            url = f"https://api.github.com/repos/{repo[0]}/{repo[1]}/releases"
            found = await _json(client, f"{url}?per_page=100", "GitHub")
            notes = notes_by_version(found or [], package)
    return [Release(name, notes.get(Version(name), "")) for name in names]
