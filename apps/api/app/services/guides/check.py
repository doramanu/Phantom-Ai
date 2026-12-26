"""Checks a guide against a change: a release note, or the guide's own new version."""

import asyncio
import logging

from app.services.guides import check_store, store
from app.services.guides.compare import Comparison
from app.services.guides.judge import (
    STATEMENTS_PER_CALL,
    judge_and_doubt,
    split_change,
)
from app.services.guides.model import ask
from app.services.guides.renames import doubt_about, find_renames, still_uses
from app.services.llm.router import LLMRouter

logger = logging.getLogger(__name__)


def describe_changes(comparison: Comparison) -> str:
    """The changes between two versions, written out for the model to read."""
    blocks = []
    for change in comparison.changes:
        lines = [change.kind.upper()]
        if change.before:
            lines += ["BEFORE:", change.before.text]
        if change.after:
            lines += ["AFTER:", change.after.text]
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def statements_to_check(check: dict, statements: list[dict]) -> list[dict]:
    """The statements that are in the checked version. After an edit of the guide
    itself, those that came with the edit are left out: they are the edit."""
    version = check["version"]
    return [
        s
        for s in statements
        if s["first_version"] <= version <= s["last_version"]
        and not (check["source"] == "version" and s["first_version"] == version)
    ]


async def run_check(
    check_id: str, document_id: str, user_id: str, router: LLMRouter
) -> None:
    """Background job; can be started again and continues where it stopped. Never
    raises: the outcome is shown on the check. Saves nothing more once the user stopped
    it, or another job took over."""
    done = total = 0
    since = None
    try:
        since = await asyncio.to_thread(check_store.running_since, check_id, user_id)
        if not since:
            return
        check = await asyncio.to_thread(
            check_store.get_check, check_id, document_id, user_id
        )
        if not check:
            return
        rows = await asyncio.to_thread(store.list_statements, document_id, user_id)
        statements = statements_to_check(check, rows)
        results = await asyncio.to_thread(check_store.list_results, check_id, user_id)
        known = {r["statement_id"] for r in results}
        todo = [s for s in statements if s["id"] not in known]
        total, done = len(statements), len(statements) - len(todo)
        parts = split_change(check["change_text"])
        renames = find_renames(check["change_text"])

        for start in range(0, len(todo), STATEMENTS_PER_CALL):
            batch = todo[start : start + STATEMENTS_PER_CALL]
            _, verdicts = await judge_and_doubt(
                lambda messages: ask(router, messages, user_id, "check"),
                [s["content"] for s in batch],
                parts,
            )
            saved = []
            for s, v in zip(batch, verdicts, strict=True):
                answer = {"verdict": v.verdict, "quote": v.quote, "reason": v.reason}
                # The model can pass over one line of a long list.
                if v.verdict == "true" and (old := still_uses(s, renames)):
                    answer = doubt_about(old)
                saved.append({"statement_id": s["id"], **answer})
            since = await asyncio.to_thread(check_store.update_run, check_id, since)
            if not since:
                return
            await asyncio.to_thread(check_store.save_results, check_id, user_id, saved)
            done += len(batch)
        fields = {"status": "ready", "note": None}
    except Exception:
        logger.warning("Check %s stopped", check_id, exc_info=True)
        note = f"Stopped after {done} of {total} statements. Continue to finish."
        fields = {"status": "failed", "note": note}
    if not since:
        return
    try:
        await asyncio.to_thread(check_store.update_run, check_id, since, **fields)
    except Exception:
        logger.exception("Could not save the outcome of check %s", check_id)
