"""Works through the saved list by itself: new release -> check -> tests -> fixes.

Every step is saved, and every step can be started again, so a crash, a restart or a
free-tier limit only means "continue later". Nothing is ever published here."""

import asyncio
import contextlib
import logging
from datetime import UTC, datetime, timedelta

from app.core.config import settings
from app.services.guides import (
    check_store,
    fix_store,
    github_runner,
    night_store,
    project_store,
    release_store,
    store,
)
from app.services.guides.check import run_check, statements_to_check
from app.services.guides.fix import run_fix
from app.services.guides.new_releases import (
    LookError,
    Release,
    parse,
    releases_since,
)
from app.services.guides.packages import plain
from app.services.guides.projects import sync_due
from app.services.guides.releases import alarms, run_release_tests
from app.services.guides.statements import all_read, update_statements
from app.services.llm.router import LLMRouter
from app.services.rag.embeddings import get_embedder

logger = logging.getLogger(__name__)

MAX_CHANGE_CHARS = 20_000  # what one check accepts
RENEW_S = 60
BUSY_MIN = 5
# Longer waits each time. The free limits are per day, so it must survive one.
WAITS_MIN = (15, 60, 180, 360, 720, 720)
MAX_TEST_TRIES = 3  # tests are a bonus: the report comes without them, too


class NotNow(Exception):
    """Continue later. `busy` means it is not this job's fault."""

    def __init__(self, reason: str, busy: bool = False):
        super().__init__(reason)
        self.busy = busy


class GiveUp(Exception):
    """Only the user can solve this. The message is shown."""


# ---------- looking for new releases ----------


def combine(releases: list[Release]) -> tuple[str, str, int, int]:
    """(newest release, all notes together, how many releases that covers, how many of
    them have no note). What does not fit is left for the next job. So are the newest
    ones without a note: it often comes hours after the package."""
    noted = [n for n, release in enumerate(releases, 1) if release.note]
    releases = releases[: noted[-1]] if noted else releases
    text, newest, covered = "", releases[0].name, 0
    for release in releases:
        block = f"## {release.name}\n\n{release.note}\n\n" if release.note else ""
        if text and len(text) + len(block) > MAX_CHANGE_CHARS:
            break
        text += block
        newest, covered = release.name, covered + 1
    without = sum(not r.note for r in releases[:covered])
    return newest, text.strip()[:MAX_CHANGE_CHARS], covered, without


async def look(watch: dict) -> None:
    """Adds one job if there are new releases. Never raises."""
    document_id, now = watch["document_id"], datetime.now(UTC)
    fields = {"looked_at": now.isoformat(), "note": None}
    hours = settings.NIGHT_LOOK_EVERY_H
    try:
        found = await releases_since(watch["package"], watch["last_release"])
        if found:
            newest, text, covered, without = combine(found)
            # First the job, then the watch: a crash in between adds it again, which
            # changes nothing. The other way round, a release could be lost.
            await asyncio.to_thread(
                night_store.add_job, watch, newest, text, covered, without
            )
            fields["last_release"] = newest
            hours = 0 if covered < len(found) else hours
    except LookError as exc:
        fields["note"], hours = f"{exc}. Phantom will try again.", 1
    except Exception:
        logger.warning("Looking at %s stopped", document_id, exc_info=True)
        fields["note"], hours = "Looking for releases stopped early.", 1
    fields["next_look_at"] = (now + timedelta(hours=hours)).isoformat()
    try:
        await asyncio.to_thread(night_store.update_watch, document_id, **fields)
    except Exception:
        logger.exception("Could not save the watch of %s", document_id)


# ---------- the three steps of a job ----------


async def _find_note(job: dict) -> None:
    """The note was not there when the release was found. Looks again."""
    try:
        found = await releases_since(job["package"], job["old_release"])
    except LookError as exc:
        raise NotNow(str(exc)) from None
    last = parse(job["new_release"])
    found = [r for r in found if last and parse(r.name) <= last]
    _, text, _, _ = combine(found) if found else ("", "", 0, 0)
    if text:
        without = sum(not r.note for r in found)
        await asyncio.to_thread(
            night_store.update_job, job, change_text=text, without_note=without
        )
    elif job["attempts"] >= len(WAITS_MIN):
        raise GiveUp(
            "No release note was found on GitHub. Paste it on the document's page"
        )
    else:
        raise NotNow("There is no release note on GitHub yet")


async def _check(job: dict, router: LLMRouter) -> None:
    document_id, user_id, check_id = job["document_id"], job["user_id"], job["check_id"]
    if not job["change_text"]:
        await _find_note(job)
    find = (check_store.get_check, check_id, document_id, user_id)
    check = await asyncio.to_thread(*find)
    if check and check["status"] == "ready":
        return
    if check:
        if not await asyncio.to_thread(check_store.claim_check, check_id, user_id):
            raise NotNow("A check of this guide is still running", busy=True)
    else:
        await _create_check(job, router)
    await run_check(check_id, document_id, user_id, router)
    check = await asyncio.to_thread(*find)
    if not check:
        raise GiveUp("The check was deleted")
    if check["note"] == check_store.STOPPED_BY_USER:
        raise GiveUp("You stopped this check")
    if check["status"] != "ready":
        raise NotNow((check["note"] or "The check stopped").split(". ")[0])


async def _guide(job: dict) -> tuple[dict, list[dict]]:
    args = (job["document_id"], job["user_id"])
    document = await asyncio.to_thread(store.get_document, *args)
    if not document:
        raise GiveUp("The document was deleted")
    return document, await asyncio.to_thread(store.list_statements, *args)


async def _read_guide(job: dict, router: LLMRouter) -> tuple[dict, list[dict]]:
    """The guide with all its statements. A check of a half-read one would miss some
    for good, because this release is not looked at again."""
    args = (job["document_id"], job["user_id"])
    document, rows = await _guide(job)
    if document["statements_status"] == "working":
        raise NotNow("Still reading this guide", busy=True)
    if all_read(document, rows):
        return document, rows
    asked = document["statements_status"]
    if not asked and not await asyncio.to_thread(project_store.source_of, *args):
        raise GiveUp("Find the statements of this guide first")
    if not await asyncio.to_thread(store.claim_statements, *args):
        raise NotNow("Still reading this guide", busy=True)
    await update_statements(*args, router)
    before, (document, rows) = document, await _guide(job)
    if all_read(document, rows):
        return document, rows
    version = document["current_version"]
    if document["statements_status"] == "ready" and (
        document["statements_followed"] != version
    ):  # its text was never saved
        raise GiveUp((document["statements_note"] or "Upload this guide again")[:-1])
    # As long as it gets further, it is not a failed try.
    moved = any(
        before[k] != document[k] for k in ("statements_version", "statements_read")
    )
    raise NotNow("Still reading this guide", busy=moved)


async def _create_check(job: dict, router: LLMRouter) -> None:
    document_id, user_id = job["document_id"], job["user_id"]
    document, rows = await _read_guide(job, router)
    version = document["current_version"]
    if not statements_to_check({"version": version, "source": "text"}, rows):
        raise GiveUp("This guide has no statements to check")
    checks = await asyncio.to_thread(check_store.list_checks, document_id, user_id)
    if len(checks) >= settings.MAX_CHECKS_PER_DOCUMENT:
        raise GiveUp("This guide has too many checks. Delete an old one first")
    try:
        await asyncio.to_thread(
            check_store.create_check,
            document_id,
            user_id,
            version,
            f"{plain(job['package'])} {job['new_release']}"[:60],
            "text",
            job["change_text"],
            job["check_id"],
        )
    except check_store.CheckRunning:
        raise NotNow("Another check of this guide is running", busy=True) from None


async def _results(job: dict) -> list[dict]:
    args = (job["check_id"], job["document_id"], job["user_id"])
    if not await asyncio.to_thread(check_store.get_check, *args):
        raise GiveUp("The check was deleted")
    return await asyncio.to_thread(
        check_store.list_results, job["check_id"], job["user_id"]
    )


async def _tests(job: dict, router: LLMRouter) -> None:
    user_id, check_id = job["user_id"], job["check_id"]
    if not github_runner.available() or not alarms(await _results(job)):
        return
    run = await asyncio.to_thread(release_store.get_run, check_id, user_id)
    if run and run["status"] == "ready":
        return
    if run:
        started = await asyncio.to_thread(release_store.claim_run, run["id"], user_id)
    else:
        releases = (job["package"], job["old_release"], job["new_release"])
        started = await asyncio.to_thread(
            release_store.replace_run, check_id, user_id, *releases
        )
    if not started:
        raise NotNow("The tests are still running", busy=True)
    await run_release_tests(check_id, job["document_id"], user_id, router)
    run = await asyncio.to_thread(release_store.get_run, check_id, user_id)
    if not run or run["status"] != "ready":
        reason = (run and run["note"]) or "The tests stopped"
        raise NotNow(reason.split(". ")[0])


async def _outcomes(job: dict) -> dict[str, str]:
    """{statement: what its release test showed}"""
    run = await asyncio.to_thread(
        release_store.get_run, job["check_id"], job["user_id"]
    )
    if not run:
        return {}
    tests = await asyncio.to_thread(release_store.list_tests, run["id"], job["user_id"])
    return {t["statement_id"]: t["outcome"] for t in tests}


def worth_fixing(results: list[dict], outcomes: dict[str, str]) -> list[dict]:
    """Confirmed alarms first, then the ones a test did not speak against."""
    results = [r for r in results if check_store.is_alarm(r)]
    confirmed = [r for r in results if outcomes.get(r["statement_id"]) == "changed"]
    wrong = [
        r
        for r in results
        if r["verdict"] == "wrong"
        and outcomes.get(r["statement_id"]) not in ("changed", "still_true")
    ]
    return (confirmed + wrong)[: settings.NIGHT_MAX_FIXES]


async def _fixes(job: dict, router: LLMRouter) -> None:
    user_id, check_id = job["user_id"], job["check_id"]
    chosen = worth_fixing(await _results(job), await _outcomes(job))

    async def saved() -> dict[str, dict]:
        rows = await asyncio.to_thread(fix_store.list_for_check, check_id, user_id)
        return {f["statement_id"]: f for f in rows}

    def unfinished(fix: dict | None) -> bool:
        stopped = fix and fix["status"] == "failed" and fix["note"] == fix_store.STOPPED
        return fix is None or stopped or fix["status"] == "writing"

    # A finished one is never written again: the user may already have read it.
    before = await saved()
    for result in chosen:
        if not unfinished(before.get(result["statement_id"])):
            continue
        fix = await asyncio.to_thread(
            fix_store.replace,
            check_id,
            result["statement_id"],
            user_id,
            result["statements"]["cited"],
        )
        if not fix:
            raise NotNow("A fix is still being written", busy=True)
        await run_fix(fix["id"], job["document_id"], user_id, router)
        after = (await saved()).get(result["statement_id"])
        if unfinished(after):
            raise NotNow("Writing the fixes stopped")


async def _summary(job: dict) -> dict:
    results, outcomes = await _results(job), await _outcomes(job)
    run = await asyncio.to_thread(
        release_store.get_run, job["check_id"], job["user_id"]
    )
    fixes = await asyncio.to_thread(
        fix_store.list_for_check, job["check_id"], job["user_id"]
    )
    alarmed = {r["statement_id"] for r in results if check_store.is_alarm(r)}
    verdicts = [r["verdict"] for r in results if r["statement_id"] in alarmed]
    changed = [i for i, outcome in outcomes.items() if outcome == "changed"]
    return {
        "checked": len(results),
        "wrong": verdicts.count("wrong"),
        "unsure": verdicts.count("unsure"),
        "confirmed": len(alarmed.intersection(changed)),
        "fixes": sum(
            f["status"] == "ready" and f["statement_id"] in alarmed for f in fixes
        ),
        # Why the alarms were not tested, although it was tried.
        "untested": run["note"] if run and run["status"] != "ready" else None,
        # A longer note is cut to this length, so its end was not read.
        "cut": len(job["change_text"]) >= MAX_CHANGE_CHARS,
    }


async def count_again(check_id: str, user_id: str) -> None:
    """The report keeps its numbers, so they must follow what the user dismissed."""
    job = await asyncio.to_thread(night_store.finished_job, check_id, user_id)
    if job:
        summary = await _summary(job)
        await asyncio.to_thread(night_store.save_summary, job["id"], user_id, summary)


STEPS = {"check": (_check, "tests"), "tests": (_tests, "fixes"), "fixes": (_fixes, "")}


# ---------- working on the list ----------


async def _steps(job: dict, router: LLMRouter) -> None:
    while job["stage"] != "done":
        step, following = STEPS[job["stage"]]
        try:
            await step(job, router)
        except NotNow as exc:
            last_try = job["attempts"] + 1 >= MAX_TEST_TRIES
            if exc.busy or job["stage"] != "tests" or not last_try:
                raise
            logger.warning("Job %s goes on without tests: %s", job["id"], exc)
        if following:
            await asyncio.to_thread(
                night_store.update_job, job, stage=following, attempts=0, note=None
            )
        else:
            summary = await _summary(job)
            await asyncio.to_thread(
                night_store.finish,
                job,
                "done",
                stage="done",
                attempts=0,
                note=None,
                summary=summary,
            )


async def _keep(job: dict) -> None:
    """Shows that the worker is alive. Returns when the job was lost."""
    while True:
        await asyncio.sleep(RENEW_S)
        try:
            await asyncio.to_thread(night_store.renew, job)
        except night_store.LostJob:
            return
        except Exception:
            logger.warning("Could not renew job %s", job["id"], exc_info=True)


async def work_on(job: dict, router: LLMRouter) -> None:
    """Does as much of one job as possible. Raises only when it is cancelled."""
    work = asyncio.create_task(_steps(job, router))
    keep = asyncio.create_task(_keep(job))
    try:
        await asyncio.wait({work, keep}, return_when=asyncio.FIRST_COMPLETED)
        if not work.done():
            logger.warning("Job %s was taken over", job["id"])
            return
        await _save_end(job, work.exception())
    except asyncio.CancelledError:
        # The server stops: give the job back now instead of after the lease.
        with contextlib.suppress(Exception):
            night_store.let_go(job)
        raise
    finally:
        for task in (work, keep):
            task.cancel()
        await asyncio.gather(work, keep, return_exceptions=True)


async def _save_end(job: dict, error: BaseException | None) -> None:
    if error is None or isinstance(error, night_store.LostJob):
        return
    try:
        if isinstance(error, GiveUp):
            await asyncio.to_thread(night_store.finish, job, "failed", note=f"{error}.")
            return
        if isinstance(error, NotNow) and error.busy:
            note = f"{error}."
            await asyncio.to_thread(night_store.let_go, job, BUSY_MIN, note=note)
            return
        if not isinstance(error, NotNow):
            logger.warning("Job %s stopped", job["id"], exc_info=error)
        reason = str(error) if isinstance(error, NotNow) else "It stopped early"
        tries = job["attempts"] + 1
        if tries > len(WAITS_MIN):
            note = f"{reason}. Tried {tries} times."
            await asyncio.to_thread(night_store.finish, job, "failed", note=note)
        else:
            await asyncio.to_thread(
                night_store.let_go,
                job,
                WAITS_MIN[tries - 1],
                attempts=tries,
                note=f"{reason}.",
            )
    except night_store.LostJob:
        pass
    except Exception:
        logger.exception("Could not save the outcome of job %s", job["id"])


async def run_once(
    router: LLMRouter, document_id: str | None = None, look_first: bool = True
) -> int:
    """Updates the guides of followed projects, looks for new releases, then works
    until nothing is due. Returns how many jobs it worked on."""
    if look_first and not document_id:
        try:
            await sync_due(get_embedder(), router)
        except Exception:  # the releases must be looked at anyway
            logger.warning("Could not look at the projects", exc_info=True)
    if look_first:
        for watch in await asyncio.to_thread(night_store.due_watches, document_id):
            await look(watch)
    count = 0
    while job := await asyncio.to_thread(night_store.claim_job, document_id):
        await work_on(job, router)
        count += 1
    return count


def in_hours(hour: int, hours: str) -> bool:
    """`hours` like "1-7" or "22-6" (local time); empty means always."""
    if not hours:
        return True
    start, end = (int(h) for h in hours.split("-"))
    return start <= hour < end if start <= end else hour >= start or hour < end


async def run_forever(router: LLMRouter) -> None:
    while True:
        try:
            if in_hours(datetime.now().hour, settings.NIGHT_HOURS):
                await run_once(router)
        except Exception:
            logger.warning("Night work stopped, will try again", exc_info=True)
        await asyncio.sleep(settings.NIGHT_PAUSE_MIN * 60)
