"""Scores the tests a model writes to confirm an alarm (roadmap step 4):

    uv run python -m evals.drift.release_tests --write     # model writes the tests
    uv run python -m evals.drift.release_tests --second-try  # after a run on GitHub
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
WIDE = "+wide"
# The same tests over many releases, to see if the search finds the right one.
WIDE_RANGES = {
    "httpx-redirects": ("0.17.0", "0.24.0"),
    "httpx-default-encoding": ("0.20.0", "0.26.0"),
    "httpx-netrc-and-logging": ("0.21.0", "0.27.0"),
    "flask-old-settings-removed": ("2.2.0", "3.0.3"),
    "pydantic-partial-json": ("2.5.0", "2.11.0"),
    "pytest-collection-order": ("7.0.0", "8.3.0"),
}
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


def unclear(case_id: str) -> dict[str, str]:
    """{statement: why} for the tests that gave no clear answer when they ran."""
    results = json.loads(RESULTS.read_text(encoding="utf-8"))
    tests = next((r["tests"] for r in results if r["id"] == case_id), {})
    return {i: t["why"] for i, t in tests.items() if t["outcome"] == "inconclusive"}


def save(jobs: dict[str, dict], path: Path = JOBS) -> None:
    wide = [
        {
            **{k: jobs[case_id][k] for k in ("package", "tests")},
            **{"id": case_id + WIDE, "old": old, "new": new},
        }
        for case_id, (old, new) in WIDE_RANGES.items()
        if case_id in jobs
    ]
    text = json.dumps([*jobs.values(), *wide], indent=2) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")


async def write_missing(path: Path = JOBS, second_try: bool = False) -> list[str]:
    from app.services.guides.model import ask
    from app.services.llm.factory import build_router

    class Recorder:
        async def record(self, log) -> None:
            pass

    jobs = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    known = {job["id"]: job for job in jobs if not job["id"].endswith(WIDE)}
    recorded, failed = load_recorded(), []
    router = build_router(Recorder())
    router.record_in_background = False
    gate = asyncio.Semaphore(AT_ONCE)

    async def one(case: Case, fact) -> None:
        job, problem = known[case.id], None
        if second_try:
            why = unclear(case.id).get(fact.id)
            if fact.id in job["tried_twice"] or not (
                why or fact.id in job["untestable"]
            ):
                return
            problem = (job["tests"][fact.id], why) if why else None
        elif fact.id in job["tests"] or fact.id in job["untestable"]:
            return
        async with gate:
            try:
                code = await write_test(
                    lambda messages: ask(router, messages, "eval", "release_test"),
                    job["package"],
                    fact.text,
                    fact.cited,
                    change_text(case)[:MAX_CHANGE_CHARS],
                    problem,
                )
            except Exception as exc:
                failed.append(f"{case.id}/{fact.id}: {type(exc).__name__}")
                return
        if second_try:
            job["tried_twice"].append(fact.id)
        if code:
            job["tests"][fact.id] = code
            job["untestable"] = [i for i in job["untestable"] if i != fact.id]
        elif not problem and fact.id not in job["untestable"]:
            job["untestable"].append(fact.id)
        save(known, path)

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
        ).setdefault("tried_twice", [])
        todo += [one(case, fact) for fact in alarms(case, recorded)]
    await asyncio.gather(*todo)
    save(known, path)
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
    wide = [
        (VERSIONS[case.id][1][0].split("==")[1], test["first_wrong"])
        for case in load_cases()
        for fact in alarms(case, recorded)
        if fact.stale and case.id + WIDE in results
        for test in [results[case.id + WIDE].get("tests", {}).get(fact.id, {})]
        if test.get("outcome") == "changed"
    ]
    return {
        "alarms": len(rows),
        "really wrong": sum(f.stale for f, _ in rows),
        "confirmed": len(changed),
        "confirmed and right": sum(f.stale for f in changed),
        "cleared": len(still),
        "cleared and right": sum(not f.stale for f in still),
        "no clear answer": len(rows) - len(changed) - len(still),
        "searched over many releases": len(wide),
        "right release found": sum(right == found for right, found in wide),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--second-try", action="store_true")
    args = parser.parse_args()
    if args.write or args.second_try:
        if failed := asyncio.run(write_missing(second_try=args.second_try)):
            print("Run again for:", "; ".join(failed))
    else:
        print(json.dumps(report(), indent=2))


if __name__ == "__main__":
    main()
