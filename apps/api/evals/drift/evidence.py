"""Scores the product's claim checker (app/services/guides/judge.py) on the pilot:

    uv run python -m evals.drift.evidence          # from the recorded answers
    uv run python -m evals.drift.evidence --run    # ask the model for missing cases

These 12 cases were used while building the checker, so this shows progress. It is
not proof of how well it works on changes it has never seen."""

import argparse
import asyncio
import json
from pathlib import Path

from app.services.guides.judge import (
    STATEMENTS_PER_CALL,
    judge_and_doubt,
    split_change,
)
from evals.drift.cases import Case, load_cases
from evals.drift.metrics import score

RECORDED = Path(__file__).with_name("evidence.json")
AT_ONCE = 4


def load_recorded(path: Path = RECORDED) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def change_text(case: Case) -> str:
    return "\n\n".join(
        f"FILE: {c.path}\nBEFORE:\n{c.before}\nAFTER:\n{c.after or '(removed)'}"
        if c.before
        else f"FILE: {c.path}\n{c.after}"
        for c in case.changes
    )


async def run_missing(
    cases: list[Case], path: Path = RECORDED, router_for=None, version_of=None
) -> list[str]:
    """Checks and saves each case that has no recorded answer. Returns failures.
    With `version_of`, an answer from another version does not count as recorded."""
    from app.services.guides.model import ask
    from app.services.llm.factory import build_router

    saved, failed = load_recorded(path), []

    def done(case: Case) -> bool:
        if case.id not in saved:
            return False
        return not version_of or saved[case.id].get("version") == version_of(case)

    gate = asyncio.Semaphore(AT_ONCE)

    async def one(case: Case) -> None:
        models: dict[str, int] = {}

        class Recorder:
            async def record(self, log) -> None:
                if log.status == "ok":
                    models[log.model] = models.get(log.model, 0) + 1

        router = (router_for or build_router)(Recorder())
        router.record_in_background = False
        async with gate:
            try:
                parts, first, final = split_change(change_text(case)), [], []
                texts = [f.text for f in case.facts]
                for start in range(0, len(texts), STATEMENTS_PER_CALL):
                    one_look, both_looks = await judge_and_doubt(
                        lambda messages: ask(router, messages, "eval", "check"),
                        texts[start : start + STATEMENTS_PER_CALL],
                        parts,
                    )
                    first += one_look
                    final += both_looks
            except Exception as exc:
                failed.append(f"{case.id}: {type(exc).__name__}")
                return
        saved[case.id] = {
            **({"version": version_of(case)} if version_of else {}),
            "models": models,
            "facts": {
                fact.id: {
                    "first": a.verdict,
                    "final": b.verdict,
                    "quote": b.quote,
                    "reason": b.reason,
                }
                for fact, a, b in zip(case.facts, first, final, strict=True)
            },
        }
        text = json.dumps(dict(sorted(saved.items())), indent=2, ensure_ascii=False)
        path.write_text(text + "\n", encoding="utf-8", newline="\n")

    await asyncio.gather(*(one(c) for c in cases if not done(c)))
    return failed


def report(cases: list[Case], recorded: dict) -> dict[str, dict]:
    """Scores per list the user sees. "shown" is both lists together."""
    lists = {"first look": "first", "now wrong": "final", "shown": "final"}
    names = {"wrong": "stale", "true": "valid", "unsure": "unsure"}
    results = {}
    for title, field in lists.items():
        verdicts = {
            case_id: {k: names[f[field]] for k, f in saved["facts"].items()}
            for case_id, saved in recorded.items()
        }
        if title == "shown":
            verdicts = {
                c: {k: "stale" if v == "unsure" else v for k, v in facts.items()}
                for c, facts in verdicts.items()
            }
        results[title] = score([c for c in cases if c.id in recorded], verdicts)
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    args = parser.parse_args()
    cases = load_cases()
    if args.run and (failed := asyncio.run(run_missing(cases))):
        print("Run again for:", "; ".join(failed))
    for title, result in report(cases, load_recorded()).items():
        print(f"{title:10}", json.dumps(result))


if __name__ == "__main__":
    main()
