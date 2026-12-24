"""Runs release tests on GitHub's computers (.github/workflows/release-tests.yml).

Needs GITHUB_RUNNER_TOKEN: a fine-grained token for this one repository with only
"Actions: read and write". Without it the feature is off."""

import asyncio
import io
import json
import zipfile
from collections.abc import Awaitable, Callable
from uuid import uuid4

import httpx

from app.core.config import settings

API = "https://api.github.com"
WORKFLOW = "release-tests.yml"
POLL_S = 8
MAX_WAIT_S = 25 * 60  # the workflow itself stops after 20 minutes
TRIES = 3
MAX_JOB_CHARS = 60_000  # GitHub's limit for inputs is 65,535
MAX_RESULT_BYTES = 2_000_000


class RunnerError(Exception):
    """The message is shown to the user."""


def available() -> bool:
    return bool(settings.GITHUB_RUNNER_TOKEN and settings.GITHUB_RUNNER_REPO)


def _client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        base_url=f"{API}/repos/{settings.GITHUB_RUNNER_REPO}/actions",
        headers={
            "Authorization": f"Bearer {settings.GITHUB_RUNNER_TOKEN}",
            "Accept": "application/vnd.github+json",
        },
        timeout=30,
        follow_redirects=True,  # httpx drops the token when the host changes
    )


async def _call(client: httpx.AsyncClient, method: str, path: str, **kwargs):
    # Reading can be repeated after a lost connection. Starting a run cannot: it may
    # have worked, and then two would run.
    for left in reversed(range(TRIES if method == "GET" else 1)):
        try:
            reply = await client.request(method, path, **kwargs)
            break
        except httpx.HTTPError as exc:
            if not left:
                raise RunnerError("GitHub could not be reached") from exc
            await asyncio.sleep(POLL_S)
    if reply.status_code in (401, 403, 404):
        raise RunnerError("GitHub refused: check the runner token and repository")
    if reply.is_error:
        raise RunnerError(f"GitHub answered with an error ({reply.status_code})")
    return reply


def read_results(archive: bytes) -> dict:
    """The first job's result from the downloaded zip file."""
    try:
        with zipfile.ZipFile(io.BytesIO(archive)) as files:
            if files.getinfo("results.json").file_size > MAX_RESULT_BYTES:
                raise RunnerError("The result from GitHub is too large")
            return json.loads(files.read("results.json"))[0]
    except (zipfile.BadZipFile, KeyError, ValueError, IndexError) as exc:
        raise RunnerError("The result from GitHub could not be read") from exc


async def run_on_github(job: dict, alive: Callable[[], Awaitable[None]]) -> dict:
    """Starts the workflow, waits for it and returns its result. `alive` is called
    while waiting."""
    run_name = str(uuid4())
    jobs = json.dumps([{"id": run_name, **job}])
    if len(jobs) > MAX_JOB_CHARS:
        raise RunnerError("Too many tests for one run")
    workflow = f"/workflows/{WORKFLOW}"
    async with _client() as client:
        inputs = {"id": run_name, "jobs": jobs}
        body = {"ref": settings.GITHUB_RUNNER_BRANCH, "inputs": inputs}
        await _call(client, "POST", f"{workflow}/dispatches", json=body)

        run = None
        for _ in range(MAX_WAIT_S // POLL_S):
            await asyncio.sleep(POLL_S)
            await alive()
            if run is None:
                query = {"event": "workflow_dispatch", "per_page": 50}
                reply = await _call(client, "GET", f"{workflow}/runs", params=query)
                titles = {r["display_title"]: r for r in reply.json()["workflow_runs"]}
                run = titles.get(f"Release tests {run_name}")
            else:
                run = (await _call(client, "GET", f"/runs/{run['id']}")).json()
            if run and run["status"] == "completed":
                break
        else:
            raise RunnerError("GitHub took too long")
        if run["conclusion"] != "success":
            raise RunnerError(f"The run on GitHub ended with: {run['conclusion']}")

        reply = await _call(client, "GET", f"/runs/{run['id']}/artifacts")
        files = [a for a in reply.json()["artifacts"] if a["name"] == "results"]
        if not files:
            raise RunnerError("GitHub returned no result")
        reply = await _call(client, "GET", f"/artifacts/{files[0]['id']}/zip")
        return read_results(reply.content)
