"""Scores the tests a model writes to confirm an alarm (roadmap step 4):

    uv run python -m evals.drift.release_tests --write     # model writes the tests
    uv run python -m evals.drift.release_tests             # score recorded results

The tests for every alarm of the claim checker (evidence.json) are saved in
release_jobs.json. GitHub runs them (.github/workflows/release-tests.yml) and its
results are saved in release_results.json. The true answers come from the checks written
by hand (oracle/), which the model never sees."""

import argparse
import asyncio
import json
from pathlib import Path

from app.services.guides.release_test import write_test
from evals.drift.cases import Case, load_cases
from evals.drift.evidence import change_text, load_recorded
from evals.drift.oracle.__main__ import ONLY_ON, VERSIONS

JOBS = Path(__file__).with_name("release_jobs.json")
RESULTS = Path(__file__).with_name("release_results.json")
AT_ONCE = 3
MAX_CHANGE_CHARS = 6000


def alarms(case: Case, recorded: dict) -> list:
    """What the user would ask about: "now wrong" and "needs a look"."""
    facts = recorded[case.id]["facts"]
    return [
        f
        for f in case.facts
        if f.stale is not None and facts[f.id]["final"] in ("wrong", "unsure")
    ]


async def write_missing(path: Path = JOBS) -> list[str]:
    from app.services.guides.model import ask
    from app.services.llm.factory import build_router

    class Recorder:
        async def record(self, log) -> None:
            pass

    jobs = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    known = {job["id"]: job for job in jobs}
    recorded, failed = load_recorded(), []
    router = build_router(Recorder())
    router.record_in_background = False
    gate = asyncio.Semaphore(AT_ONCE)

    async def one(case: Case, fact) -> None:
        job = known[case.id]
        if fact.id in job["tests"] or fact.id in job["untestable"]:
            return
        async with gate:
            try:
                code = await write_test(
                    lambda messages: ask(router, messages, "eval", "release_test"),
                    job["package"],
                    fact.text,
                    fact.cited,
                    change_text(case)[:MAX_CHANGE_CHARS],
                )
            except Exception as exc:
                failed.append(f"{case.id}/{fact.id}: {type(exc).__name__}")
                return
        if code:
            job["tests"][fact.id] = code
        else:
            job["untestable"].append(fact.id)
        path.write_text(
            json.dumps(list(known.values()), indent=2) + "\n",
            encoding="utf-8",
            newline="\n",
        )

    todo = []
    for case in load_cases():
        if case.id in ONLY_ON:
            continue
        old, new = (packages[0].split("==") for packages in VERSIONS[case.id])
        known.setdefault(
            case.id,
            {
                "id": case.id,
                "package": old[0],
                "old": old[1],
                "new": new[1],
                "tests": {},
                "untestable": [],
            },
        )
        todo += [one(case, fact) for fact in alarms(case, recorded)]
    await asyncio.gather(*todo)
    return failed


def report() -> dict:
    """How often a test settles an alarm, and how often it is then right."""
    recorded = load_recorded()
    results = {r["id"]: r for r in json.loads(RESULTS.read_text(encoding="utf-8"))}
    rows = [
        (fact, results[case.id].get("tests", {}).get(fact.id, {}).get("outcome"))
        for case in load_cases()
        if case.id in results
        for fact in alarms(case, recorded)
    ]
    changed = [f for f, outcome in rows if outcome == "changed"]
    still = [f for f, outcome in rows if outcome == "still_true"]
    return {
        "alarms": len(rows),
        "really wrong": sum(f.stale for f, _ in rows),
        "confirmed": len(changed),
        "confirmed and right": sum(f.stale for f in changed),
        "cleared": len(still),
        "cleared and right": sum(not f.stale for f in still),
        "no clear answer": len(rows) - len(changed) - len(still),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    if parser.parse_args().write:
        if failed := asyncio.run(write_missing()):
            print("Run again for:", "; ".join(failed))
    else:
        print(json.dumps(report(), indent=2))


if __name__ == "__main__":
    main()
