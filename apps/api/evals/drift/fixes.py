"""Tries the fix writer (roadmap step 5) on every alarm of the pilot, with the quoted
words only. Correcting whole paragraphs is measured in evals.drift.paragraphs.

    uv run python -m evals.drift.fixes --write   # a model writes sentences and tests
    uv run python -m evals.drift.fixes --run     # GitHub runs the tests
    uv run python -m evals.drift.fixes           # count recorded results

Counting shows how often there is a sentence and how often a test confirms it. If a
sentence is good was read by hand and is written in docs/PILOT_RESULTS.md."""

import argparse
import asyncio
import json
from pathlib import Path

from app.services.guides.fix import FixError, new_claim, write_fix
from app.services.guides.judge import around
from app.services.guides.place import Place
from app.services.guides.release_test import write_test
from evals.drift.cases import load_cases
from evals.drift.evidence import change_text, load_recorded
from evals.drift.oracle.__main__ import ONLY_ON, VERSIONS
from evals.drift.release_tests import alarms

FIXES = Path(__file__).with_name("fixes.json")
AT_ONCE = 4


def load() -> dict:
    return json.loads(FIXES.read_text(encoding="utf-8")) if FIXES.exists() else {}


def save(fixes: dict) -> None:
    text = json.dumps(dict(sorted(fixes.items())), indent=2, ensure_ascii=False)
    FIXES.write_text(text + "\n", encoding="utf-8", newline="\n")


async def write() -> None:
    from app.services.guides.model import ask
    from app.services.llm.factory import build_router

    class Recorder:
        async def record(self, log) -> None:
            pass

    fixes, recorded = load(), load_recorded()
    router = build_router(Recorder())
    router.record_in_background = False
    gate = asyncio.Semaphore(AT_ONCE)

    async def one(case, fact) -> None:
        def model(purpose):
            return lambda messages: ask(router, messages, "eval", purpose)

        found = recorded[case.id]["facts"][fact.id]
        change = around(change_text(case), found["quote"])
        row = {"stale": fact.stale, "old": fact.cited}
        async with gate:
            try:
                row["new"], warning = await write_fix(
                    model("fix"),
                    Place(fact.cited),
                    fact.cited,
                    fact.text,
                    {**found, "verdict": found["final"]},
                    change,
                )
                row["sure"] = warning is None
                if case.id not in ONLY_ON:
                    row["test"] = await write_test(
                        model("release_test"),
                        VERSIONS[case.id][0][0].split("==")[0],
                        fact.text,
                        fact.cited,
                        new_claim(row["new"], change),
                    )
            except FixError as exc:
                row["refused"] = str(exc)
            except Exception as exc:
                print("missing:", case.id, fact.id, type(exc).__name__)
                return
        fixes[f"{case.id}/{fact.id}"] = row
        save(fixes)

    await asyncio.gather(
        *(
            one(case, fact)
            for case in load_cases()
            for fact in alarms(case, recorded)
            if f"{case.id}/{fact.id}" not in fixes
        )
    )


async def run() -> None:
    from app.services.guides.github_runner import run_on_github

    fixes, jobs = load(), {}
    for key, row in fixes.items():
        if row.get("test") and "outcome" not in row:
            jobs.setdefault(key.split("/")[0], {})[key.split("/")[1]] = row["test"]
    gate = asyncio.Semaphore(AT_ONCE)

    async def alive() -> None:
        pass

    async def one(case_id: str, tests: dict) -> None:
        old, new = (packages[0].split("==") for packages in VERSIONS[case_id])
        job = {"package": old[0], "old": old[1], "new": new[1], "tests": tests}
        async with gate:
            try:
                answer = await run_on_github(job, alive)
            except Exception as exc:
                print("missing:", case_id, exc)
                return
        for name, result in answer["tests"].items():
            fixes[f"{case_id}/{name}"] |= {
                "outcome": result["outcome"],
                "why": result.get("why"),
            }
        save(fixes)

    await asyncio.gather(*(one(*item) for item in jobs.items()))


def report() -> dict:
    rows = load().values()
    return {
        name: {
            "alarms": len(group),
            "sentences": sum("new" in r for r in group),
            "refused": sum("refused" in r for r in group),
            "confirmed": sum(r.get("outcome") == "changed" for r in group),
        }
        for name, group in (
            ("really wrong", [r for r in rows if r["stale"]]),
            ("false alarm", [r for r in rows if not r["stale"]]),
        )
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--run", action="store_true")
    args = parser.parse_args()
    if args.write:
        asyncio.run(write())
    if args.run:
        asyncio.run(run())
    print(json.dumps(report(), indent=2))
