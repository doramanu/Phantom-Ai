"""Confirms alarms by running code, and finds the release that made a claim wrong."""

import asyncio
import contextlib
import logging

import httpx

from app.core.config import settings
from app.services.guides import check_store, release_store
from app.services.guides.github_runner import RunnerError, run_on_github
from app.services.guides.judge import around
from app.services.guides.model import ask
from app.services.guides.old_names import search
from app.services.guides.release_test import write_test
from app.services.llm.router import LLMRouter

logger = logging.getLogger(__name__)

OUTCOMES = {"changed", "still_true", "inconclusive"}


def alarms(results: list[dict]) -> list[dict]:
    """What is worth testing, the most alarming first."""
    real = [r for r in results if check_store.is_alarm(r)]
    order = [r for v in ("wrong", "unsure") for r in real if r["verdict"] == v]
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
    claims = {r["statement_id"]: r["statements"] for r in alarms(results)}
    room = settings.MAX_RELEASE_TESTS_PER_RUN - len(claims)
    quotes = {r["statement_id"]: r.get("quote") for r in results}

    async def alive() -> None:
        # A lost connection here is no reason to throw a written test away.
        with contextlib.suppress(httpx.TransportError):
            await asyncio.to_thread(release_store.still_working, run["id"])

    async def write(statement_id: str, problem: tuple | None = None) -> str | None:
        claim = claims[statement_id]
        code = await write_test(
            lambda messages: ask(router, messages, user_id, "release_test"),
            run["package"],
            claim["content"],
            claim["cited"],
            around(check["change_text"], quotes.get(statement_id)),
            problem,
        )
        await alive()
        return code

    async def save(statement_id: str, **fields) -> None:
        await asyncio.to_thread(
            release_store.save_test, run["id"], user_id, statement_id, **fields
        )

    async def execute(codes: dict[str, str]) -> dict[str, dict]:
        job = {
            "package": run["package"],
            "old": run["old_release"],
            "new": run["new_release"],
            "tests": codes,
        }
        answer = await run_on_github(job, alive)
        if answer.get("error"):
            raise RunnerError(str(answer["error"])[:200])
        found = answer.get("tests")
        found = found if isinstance(found, dict) else {}
        return {i: _outcome(found.get(i)) for i in codes}

    async def find_old_names() -> list[str]:
        """Statements that nobody questioned, but that use a replaced name. They become
        "unsure", and their own test decides."""
        confirmed = [
            (claims[i], t["code"], t["first_wrong"])
            for i, t in tests.items()
            if t["outcome"] == "changed" and i in claims
        ]
        others = [
            {**r["statements"], "id": r["statement_id"]}
            for r in results
            if r["verdict"] == "true"
        ]
        found = []
        for claim, quote, reason in search(confirmed, others, check["change_text"]):
            fields = {"verdict": "unsure", "quote": quote, "reason": reason}
            await asyncio.to_thread(
                check_store.update_result, check_id, user_id, claim["id"], **fields
            )
            claims[claim["id"]], quotes[claim["id"]] = claim, quote
            found.append(claim["id"])
        return found[: max(room, 0)]

    for statement_id in list(claims):
        if statement_id not in tests:
            code = await write(statement_id)
            test = {"code": code, "outcome": None if code else "untestable"}
            await save(statement_id, **test)
            tests[statement_id] = test

    waiting = {i: t["code"] for i, t in tests.items() if t["outcome"] is None}
    outcomes = await execute(waiting) if waiting else {}
    for statement_id, outcome in outcomes.items():
        tests[statement_id] = {"code": waiting[statement_id], **outcome}
        await save(statement_id, **tests[statement_id])

    # A test without a clear answer gets one second try, knowing what went wrong.
    try:
        second = {}
        for statement_id in (old_names := await find_old_names()):
            if code := await write(statement_id):
                second[statement_id] = code
            else:
                await save(statement_id, code=None, outcome="untestable")
        for statement_id, outcome in outcomes.items():
            if outcome["outcome"] == "inconclusive" and statement_id in claims:
                problem = (waiting[statement_id], outcome["why"] or "no answer")
                if code := await write(statement_id, problem):
                    second[statement_id] = code
        if second:
            for statement_id, outcome in (await execute(second)).items():
                if statement_id in old_names or outcome["outcome"] != "inconclusive":
                    await save(statement_id, code=second[statement_id], **outcome)
    except Exception:
        # The first answers are complete and saved, so this is no reason to fail.
        logger.warning("Second try of run %s stopped", run["id"], exc_info=True)
