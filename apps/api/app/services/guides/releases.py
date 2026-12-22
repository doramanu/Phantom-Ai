"""Confirms alarms by running code, and finds the release that made a claim wrong."""

import asyncio
import logging

from app.core.config import settings
from app.services.guides import check_store, release_store
from app.services.guides.github_runner import RunnerError, run_on_github
from app.services.guides.model import ask
from app.services.guides.release_test import write_test
from app.services.llm.router import LLMRouter

logger = logging.getLogger(__name__)

OUTCOMES = {"changed", "still_true", "inconclusive"}
MAX_CHANGE_CHARS = 6000  # what the model reads when it writes a test


def alarms(results: list[dict]) -> list[dict]:
    """What is worth testing, the most alarming first."""
    order = [r for v in ("wrong", "unsure") for r in results if r["verdict"] == v]
    return order[: settings.MAX_RELEASE_TESTS_PER_RUN]


def _outcome(result: dict | None) -> dict:
    """The columns to save. The runner's answer is checked, not trusted."""
    result = result if isinstance(result, dict) else {}
    outcome = result.get("outcome")
    releases = [result.get("last_true"), result.get("first_wrong")]
    if outcome == "changed" and all(isinstance(r, str) for r in releases):
        between = result.get("unclear_between")
        return {
            "outcome": outcome,
            "last_true": releases[0][:40],
            "first_wrong": releases[1][:40],
            "unclear_between": between if type(between) is int else None,
        }
    if outcome not in OUTCOMES or outcome == "changed":
        outcome = "inconclusive"
    return {"outcome": outcome, "why": str(result.get("why") or "")[:700] or None}


async def run_release_tests(
    check_id: str, document_id: str, user_id: str, router: LLMRouter
) -> None:
    """Background job; can be started again and continues where it stopped. Never
    raises: the outcome is shown on the run."""
    run = await asyncio.to_thread(release_store.get_run, check_id, user_id)
    if not run:
        return
    try:
        await _run(run, check_id, document_id, user_id, router)
        fields = {"status": "ready", "note": None}
    except RunnerError as exc:
        fields = {"status": "failed", "note": f"{exc}. Continue to try again."}
    except Exception:
        logger.warning("Release run %s stopped", run["id"], exc_info=True)
        note = "Stopped early. The tests written so far are saved; continue to finish."
        fields = {"status": "failed", "note": note}
    try:
        await asyncio.to_thread(release_store.update_run, run["id"], **fields)
    except Exception:
        logger.exception("Could not save the outcome of release run %s", run["id"])


async def _run(
    run: dict, check_id: str, document_id: str, user_id: str, router: LLMRouter
) -> None:
    check = await asyncio.to_thread(
        check_store.get_check, check_id, document_id, user_id
    )
    results = await asyncio.to_thread(check_store.list_results, check_id, user_id)
    saved = await asyncio.to_thread(release_store.list_tests, run["id"], user_id)
    tests = {t["statement_id"]: t for t in saved}

    for result in alarms(results):
        statement_id = result["statement_id"]
        if statement_id in tests:
            continue
        claim = result["statements"]
        code = await write_test(
            lambda messages: ask(router, messages, user_id, "release_test"),
            run["package"],
            claim["content"],
            claim["cited"],
            check["change_text"][:MAX_CHANGE_CHARS],
        )
        test = {"code": code, "outcome": None if code else "untestable"}
        await asyncio.to_thread(
            release_store.save_test, run["id"], user_id, statement_id, **test
        )
        await asyncio.to_thread(release_store.still_working, run["id"])
        tests[statement_id] = test

    waiting = {i: t["code"] for i, t in tests.items() if t["outcome"] is None}
    if not waiting:
        return
    job = {
        "package": run["package"],
        "old": run["old_release"],
        "new": run["new_release"],
        "tests": waiting,
    }
    answer = await run_on_github(
        job, lambda: asyncio.to_thread(release_store.still_working, run["id"])
    )
    if answer.get("error"):
        raise RunnerError(str(answer["error"])[:200])
    found = answer.get("tests")
    for statement_id, code in waiting.items():
        result = found.get(statement_id) if isinstance(found, dict) else None
        await asyncio.to_thread(
            release_store.save_test,
            run["id"],
            user_id,
            statement_id,
            code=code,
            **_outcome(result),
        )
