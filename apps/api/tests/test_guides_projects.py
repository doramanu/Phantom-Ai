import asyncio
import base64
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest

from app.core.config import settings
from app.routes import checks
from app.routes import projects as routes
from app.services.guides import github_files, projects
from app.services.guides.github_files import (
    GuideFile,
    Project,
    ProjectError,
    git_sha,
    is_guide,
    parse_repo,
)
from app.services.llm.factory import get_router
from app.services.rag.embeddings import get_embedder

USER = "11111111-1111-1111-1111-111111111111"
PROJECT = "99999999-9999-9999-9999-999999999999"
URL = "/api/projects"
TEXT = b"# Guide\n\nHTTPX follows redirects.\n"


# ---------- reading GitHub ----------


@pytest.mark.parametrize(
    ("text", "repo"),
    [
        ("encode/httpx", "encode/httpx"),
        (" https://github.com/encode/httpx ", "encode/httpx"),
        ("https://github.com/encode/httpx.git", "encode/httpx"),
        ("https://www.github.com/a/b.c/tree/main/docs?x=1", "a/b.c"),
    ],
)
def test_a_project_is_named_or_linked(text, repo):
    assert parse_repo(text) == repo


@pytest.mark.parametrize(
    "text",
    ["", "httpx", "a/..", "https://evil.com/a/b", "a b/c", "../x", "a/b\nc", "a@b/c"],
)
def test_other_addresses_are_refused(text):
    with pytest.raises(ProjectError):
        parse_repo(text)


def test_only_guides_are_listed():
    for path in ("README.md", "docs/a.rst", "docs/deep/b.mdx", "docs/news-feed.md"):
        assert is_guide(path)
    for path in (
        "setup.py",
        "CHANGELOG.md",
        "docs/changes.rst",
        "LICENSE.md",
        ".github/x.md",
        "tests/a.md",
        "node_modules/x/README.md",
        "docs/" + "a" * 200 + ".md",
    ):
        assert not is_guide(path)


def entry(path: str, data: bytes = TEXT, mode: str = "100644") -> dict:
    return {
        "path": path,
        "type": "blob",
        "mode": mode,
        "sha": git_sha(data),
        "size": len(data),
    }


@pytest.fixture
def github(monkeypatch):
    state = MagicMock(private=False, truncated=False, raw=TEXT, status=200, seen=[])
    state.tree = [
        entry("src/x.md"),
        entry("docs/b.md"),
        entry("README.md"),
        entry("docs/link.md", mode="120000"),
        entry("setup.py"),
        {"path": "docs", "type": "tree", "mode": "040000", "sha": "x"},
    ]

    def reply(request: httpx.Request) -> httpx.Response:
        state.seen.append(request)
        path = request.url.path
        if state.status != 200:
            return httpx.Response(state.status)
        if request.url.host == "raw.githubusercontent.com":
            return httpx.Response(200, content=state.raw)
        if "/git/blobs/" in path:
            content = base64.b64encode(state.raw).decode()
            return httpx.Response(200, json={"content": content})
        if "/git/trees/" in path:
            body = {"tree": state.tree, "truncated": state.truncated}
            return httpx.Response(200, json=body)
        if "/commits/" in path:
            return httpx.Response(200, text="c0ffee1234")
        body = {
            "full_name": "Me/Repo",
            "private": state.private,
            "default_branch": "main",
        }
        return httpx.Response(200, json=body)

    client = httpx.AsyncClient

    def fake(**kwargs):
        return client(transport=httpx.MockTransport(reply), **kwargs)

    monkeypatch.setattr(github_files.httpx, "AsyncClient", fake)
    monkeypatch.setattr(settings, "GITHUB_PR_TOKEN", "secret-token")
    monkeypatch.setattr(settings, "GITHUB_PR_REPOS", "me/repo")
    monkeypatch.setattr(settings, "OWNER_EMAIL", "tester@example.com")
    return state


def test_looking_at_a_public_project(github):
    project = asyncio.run(github_files.look("me/repo", private=False))
    assert project.repo == "Me/Repo" and project.commit == "c0ffee1234"
    assert list(project.files) == ["README.md", "docs/b.md", "src/x.md"]
    assert asyncio.run(github_files.download(project, project.files["docs/b.md"]))
    assert github.seen[-1].url.path == "/Me/Repo/c0ffee1234/docs/b.md"
    assert not any("authorization" in r.headers for r in github.seen)


def test_a_private_project_is_read_with_the_token(github):
    github.private = True
    project = asyncio.run(github_files.look("me/repo", private=True))
    asyncio.run(github_files.download(project, project.files["README.md"]))
    assert all(r.headers["authorization"] == "Bearer secret-token" for r in github.seen)
    assert {r.url.host for r in github.seen} == {"api.github.com"}


def test_a_changed_or_damaged_file_is_not_taken(github):
    project = asyncio.run(github_files.look("me/repo", private=False))
    github.raw = b"something else"
    with pytest.raises(ProjectError, match="damaged"):
        asyncio.run(github_files.download(project, project.files["README.md"]))


@pytest.mark.parametrize(
    ("status", "said"),
    [(404, "private"), (403, "hour"), (409, "empty"), (500, "500")],
)
def test_github_problems_are_explained(github, status, said):
    github.status = status
    with pytest.raises(ProjectError, match=said):
        asyncio.run(github_files.look("me/repo", private=False))


def test_a_huge_project_is_refused(github):
    github.truncated = True
    with pytest.raises(ProjectError, match="too many"):
        asyncio.run(github_files.look("me/repo", private=False))


# ---------- keeping guides up to date ----------


@pytest.fixture
def world(monkeypatch):
    """A small stand-in for the database and GitHub."""
    w = MagicMock(notes={}, shas={}, saved=[], finished=[], busy=False, limit=False)
    w.row = {
        "id": PROJECT,
        "user_id": USER,
        "repo": "me/repo",
        "private": False,
        "package": "httpx",
        "release": "0.19.0",
    }
    w.guides = [
        {"document_id": d, "user_id": USER, "path": p, "sha": None, "note": None}
        for d, p in (("d1", "README.md"), ("d2", "docs/b.md"))
    ]
    w.docs = {
        d: {
            "id": d,
            "status": "processing",
            "current_version": 1,
            "statements_status": None,
            "statements_version": None,
            "statements_read": None,
            "statements_followed": None,
        }
        for d in ("d1", "d2")
    }
    w.versions = {"d1": [], "d2": []}
    w.files = {"README.md": TEXT, "docs/b.md": b"Other.", "docs/new.md": b"New."}

    async def look(repo, private):
        if isinstance(w.trouble, Exception):
            raise w.trouble
        files = {
            p: GuideFile(p, git_sha(data), len(data)) for p, data in w.files.items()
        }
        return Project(repo, w.private_now, "c0ffee1234", files)

    async def download(_project, file):
        return w.files[file.path]

    async def first(document_id, _user, _path, data, _embedder):
        w.saved.append((document_id, 1, data))
        if w.limit:
            return
        w.docs[document_id]["status"] = "ready"
        digest = projects.file_hash(data)
        w.versions[document_id] = [{"version": 1, "sha256": digest, "status": "ready"}]

    def create(document_id, _user, number, _path, _size, digest, label):
        assert label == "commit c0ffee1"
        row = {"version": number, "sha256": digest, "status": "ready"}
        w.versions[document_id].insert(0, row)

    async def following(document_id, _user, number, _path, data, _embedder, _router):
        w.saved.append((document_id, number, data))
        if not w.limit:
            w.docs[document_id]["current_version"] = number

    def delete_versions(document_id, version=None):
        w.versions[document_id] = [
            v
            for v in w.versions[document_id]
            if version is not None and v["version"] != version
        ]

    async def statements(document_id, *_):
        w.read.append(document_id)
        status = "failed" if w.limit_statements else "ready"
        version = w.docs[document_id]["current_version"]
        w.docs[document_id] |= {
            "statements_status": status,
            "statements_version": version,
            "statements_followed": version,
        }

    def update_guide(document_id, **fields):
        next(g for g in w.guides if g["document_id"] == document_id).update(fields)

    w.trouble, w.private_now, w.limit_statements, w.read = None, False, False, []
    w.store.get_document = lambda d, _u: dict(w.docs[d]) if d in w.docs else None
    w.store.list_versions = lambda d, _u: list(w.versions[d])
    w.store.list_statements.return_value = []
    w.store.create_version = create
    w.store.delete_versions = delete_versions
    w.store.VersionTaken = KeyError
    w.projects.due = lambda *_: [dict(w.row)]
    w.projects.claim = lambda _id: not w.busy
    w.projects.list_guides = lambda _id: [dict(g) for g in w.guides]
    w.projects.update_guide = update_guide
    w.projects.finish = lambda _id, hours, **f: w.finished.append((hours, f))
    monkeypatch.setattr(projects.github_files, "look", look)
    monkeypatch.setattr(projects.github_files, "download", download)
    monkeypatch.setattr(projects, "store", w.store)
    monkeypatch.setattr(projects, "project_store", w.projects)
    monkeypatch.setattr(projects, "night_store", w.night)
    monkeypatch.setattr(projects, "documents", w.documents)
    monkeypatch.setattr(projects, "ingest_document", first)
    monkeypatch.setattr(projects, "ingest_new_version", following)
    monkeypatch.setattr(projects, "update_statements", statements)
    return w


def sync(w):
    w.saved.clear()
    w.read.clear()
    asyncio.run(projects.sync(w.row, "embedder", "router"))


def test_guides_are_fetched_watched_and_read(world):
    sync(world)
    assert world.saved == [("d1", 1, TEXT), ("d2", 1, b"Other.")]
    assert [g["sha"] for g in world.guides] == [git_sha(TEXT), git_sha(b"Other.")]
    world.night.save_watch.assert_any_call("d1", USER, "httpx", "0.19.0")
    assert world.read == ["d1", "d2"]
    hours, fields = world.finished[-1]
    assert hours == settings.NIGHT_LOOK_EVERY_H
    assert fields["not_followed"] == 1 and fields["note"] is None


def test_only_what_changed_becomes_a_new_version(world):
    sync(world)
    sync(world)
    assert world.saved == [] and world.read == []
    world.files["README.md"] = b"Changed."
    sync(world)
    assert world.saved == [("d1", 2, b"Changed.")]
    assert world.guides[0]["sha"] == git_sha(b"Changed.")
    assert world.night.save_watch.call_count == 2  # a stopped watch stays stopped


def test_without_a_package_nothing_is_read_or_watched(world):
    world.row["package"] = None
    sync(world)
    assert world.read == [] and not world.night.save_watch.called


def test_what_failed_is_tried_again_soon(world):
    world.limit = True
    sync(world)
    assert [g["sha"] for g in world.guides] == [None, None]
    assert "try again" in world.guides[0]["note"] and world.finished[-1][0] == 1
    world.limit = False
    sync(world)
    assert world.guides[0]["note"] is None and world.guides[0]["sha"]


def test_a_new_version_that_failed_is_tried_again(world):
    sync(world)
    world.files["README.md"], world.limit = b"Changed.", True
    sync(world)
    assert world.guides[0]["sha"] == git_sha(TEXT)
    assert "try again" in world.guides[0]["note"]


def test_reading_statements_stops_at_the_limit_and_goes_on_later(world):
    world.limit_statements = True
    sync(world)
    assert world.read == ["d1"]
    world.limit_statements = False
    sync(world)
    assert world.read == ["d1", "d2"] and world.saved == []


def test_a_deleted_file_is_said_and_the_document_stays(world):
    sync(world)
    del world.files["README.md"]
    sync(world)
    assert world.guides[0]["note"] == projects.GONE
    assert world.finished[-1][0] == settings.NIGHT_LOOK_EVERY_H


def test_the_oldest_version_makes_room(world, monkeypatch):
    monkeypatch.setattr(settings, "MAX_VERSIONS_PER_DOCUMENT", 2)
    for text in (b"One.", b"Two.", b"Three."):
        world.files["README.md"] = text
        sync(world)
    assert [v["version"] for v in world.versions["d1"]] == [3, 2]


def test_versions_that_are_still_needed_are_kept(world, monkeypatch):
    sync(world)
    monkeypatch.setattr(settings, "MAX_VERSIONS_PER_DOCUMENT", 1)
    world.files["README.md"] = b"Two."
    sync(world)
    assert [v["version"] for v in world.versions["d1"]] == [1]
    assert "too many versions" in world.guides[0]["note"]


@pytest.mark.parametrize(
    ("trouble", "said"),
    [(ProjectError("Not found"), "Not found."), (ValueError("x"), "stopped early")],
)
def test_trouble_is_shown_and_tried_again(world, trouble, said):
    world.trouble = trouble
    sync(world)
    hours, fields = world.finished[-1]
    assert hours == 1 and said in fields["note"]


def test_a_project_that_became_private_is_not_read(world):
    world.private_now = True
    sync(world)
    assert world.saved == [] and "private now" in world.finished[-1][1]["note"]


def test_two_workers_do_not_work_on_one_project(world):
    world.busy = True
    sync(world)
    assert world.saved == [] and world.finished == []


def test_private_projects_are_left_alone_without_the_token(world, monkeypatch):
    monkeypatch.setattr(settings, "GITHUB_PR_TOKEN", "")
    world.projects.due = lambda *_: [world.row | {"private": True}]
    asyncio.run(projects.sync_due("embedder", "router"))
    assert world.saved == [] and world.finished == []


# ---------- the routes ----------


@pytest.fixture
def api(monkeypatch, github):
    from app.main import app

    state = MagicMock(github=github, synced=[])
    state.store.list_projects.return_value = []
    state.store.save_project.return_value = {"id": PROJECT}
    state.documents.count_documents.return_value = 0
    state.documents.create_document.side_effect = lambda _u, path, *_: {"id": path}
    monkeypatch.setattr(routes, "project_store", state.store)
    monkeypatch.setattr(routes, "documents", state.documents)
    monkeypatch.setattr(checks.new_releases, "exists", AsyncMock(return_value=True))

    async def sync_one(project_id, user_id, *_):
        state.synced.append((project_id, user_id))

    monkeypatch.setattr(routes, "sync_one", sync_one)
    app.dependency_overrides[get_router] = lambda: "router"
    app.dependency_overrides[get_embedder] = lambda: "embedder"
    yield state
    app.dependency_overrides.clear()


def test_listing_and_following(client, api):
    found = client.get(URL + "/files", params={"repo": "me/repo"}).json()
    assert found["repo"] == "Me/Repo" and found["free"] == 20
    assert [f["path"] for f in found["files"]][0] == "README.md"
    body = {"repo": "me/repo", "paths": ["README.md", "docs/b.md", "README.md"]}
    sent = client.post(URL, json=body | {"package": "httpx", "release": "0.19.0"})
    assert sent.status_code == 202 and sent.json()["added"] == 2
    api.store.save_project.assert_called_once_with(
        USER, "Me/Repo", private=False, package="httpx", release="0.19.0"
    )
    api.store.add_guide.assert_any_call(PROJECT, USER, "docs/b.md", "docs/b.md")
    assert api.synced == [(PROJECT, USER)]


def test_only_the_owner_reads_private_projects(client, api, monkeypatch):
    ask = {"params": {"repo": "me/repo"}}
    assert client.get(URL + "/files", **ask).status_code == 200
    assert "authorization" in api.github.seen[-1].headers
    for owner in ("someone@else.com", ""):
        api.github.seen.clear()
        monkeypatch.setattr(settings, "OWNER_EMAIL", owner)
        client.get(URL + "/files", **ask)
        assert not any("authorization" in r.headers for r in api.github.seen)
    monkeypatch.setattr(settings, "OWNER_EMAIL", "tester@example.com")
    api.github.seen.clear()
    client.get(URL + "/files", params={"repo": "other/repo"})
    assert not any("authorization" in r.headers for r in api.github.seen)


def test_bad_requests_are_refused(client, api):
    good = {"repo": "me/repo", "paths": ["README.md"]}
    assert client.post(URL, json=good | {"paths": ["setup.py"]}).status_code == 400
    assert client.post(URL, json=good | {"package": "httpx"}).status_code == 400
    assert client.post(URL, json=good | {"repo": "nonsense"}).status_code == 400
    assert client.post(URL, json=good | {"paths": []}).status_code == 422
    api.documents.count_documents.return_value = 20
    assert client.post(URL, json=good).status_code == 409
    api.store.list_projects.return_value = [
        {"repo": "Me/Repo", "project_guides": [{"path": "README.md"}]}
    ]
    assert "already" in client.post(URL, json=good).json()["detail"]
    assert not api.store.save_project.called


def test_no_document_is_left_that_nobody_fetches(client, api):
    api.store.add_guide.side_effect = RuntimeError
    with pytest.raises(RuntimeError):
        client.post(URL, json={"repo": "me/repo", "paths": ["README.md"]})
    api.documents.delete_document.assert_called_once_with("README.md", USER)


def test_look_now_and_stop(client, api):
    api.store.due.return_value = [{"id": PROJECT}]
    assert client.post(f"{URL}/{PROJECT}/look").status_code == 202
    assert client.delete(f"{URL}/{PROJECT}").status_code == 204
    api.store.due.return_value = []
    api.store.delete_project.return_value = False
    assert client.post(f"{URL}/{PROJECT}/look").status_code == 404
    assert client.delete(f"{URL}/{PROJECT}").status_code == 404


def test_a_guide_added_while_working_is_not_left_for_tomorrow(world, monkeypatch):
    """It arrives during the last and longest step, with another package."""
    read, first = projects.update_statements, world.guides.pop()

    async def slow(*args):
        if first not in world.guides:
            world.guides.append(first)
            world.row |= {"package": "starlette", "release": "0.1.0"}
        await read(*args)

    monkeypatch.setattr(projects, "update_statements", slow)
    old = dict(world.row)
    world.saved.clear()
    asyncio.run(projects.sync(old, "embedder", "router"))
    assert [s[0] for s in world.saved] == ["d1", "d2"] == world.read
    world.night.save_watch.assert_called_with("d2", USER, "starlette", "0.1.0")


def test_a_guide_that_is_too_long_for_one_try_is_continued_soon(world, monkeypatch):
    read = projects.update_statements

    async def half(document_id, *args):
        await read(document_id, *args)
        world.docs[document_id]["statements_read"] = 10

    monkeypatch.setattr(projects, "update_statements", half)
    sync(world)
    assert world.read == ["d1", "d2"] and world.finished[-1][0] == 1
    monkeypatch.setattr(projects, "update_statements", read)
    for document in world.docs.values():
        document["statements_read"] = None
    sync(world)
    assert world.finished[-1][0] == settings.NIGHT_LOOK_EVERY_H
