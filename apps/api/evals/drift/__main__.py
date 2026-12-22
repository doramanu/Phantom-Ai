"""Run the small test:  uv run python -m evals.drift [--method cited|search|rescan]

Add --label to answer the facts that have no human label yet, and
--case NAME to do one case at a time.

"cited" needs no keys. The other two ask a real model, so they need
GROQ_API_KEY / GEMINI_API_KEY."""

import argparse
import asyncio
import json

from evals.drift.cases import DATA_DIR, Case, load_cases, parse_case
from evals.drift.methods import (
    METHODS,
    cited_text_changed,
    judge_prompt,
    parse_judgement,
)
from evals.drift.metrics import score


def label(directory=DATA_DIR, ask=input, only: str | None = None) -> int:
    """Asks a person about each unlabelled fact and saves every answer at once.
    `only` limits it to one case. Returns how many were answered."""
    answered = 0
    for path in sorted(directory.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        case = parse_case(data)
        if only and case.id != only:
            continue
        # New text (release notes) is long, so it is shown once per case.
        notes = "".join(
            f"\n--- the change, in {c.path}\n{c.after}\n"
            for c in case.changes
            if not c.before
        )
        shown = False
        for fact, parsed in zip(data["facts"], case.facts, strict=True):
            if fact["stale"] is not None:
                continue
            if not shown:
                print(f"\n\n########## {case.id}\n{case.source}\n{notes}")
                shown = True
            print(f"\n=== {case.id} / {parsed.id}")
            print(f"--- the old passage, in {parsed.path}\n{parsed.cited}")
            # An edit to this fact's own passage matters; other edits are noise.
            for change in case.changes:
                if change.before and cited_text_changed(parsed, [change]):
                    print(
                        f"--- that passage now reads\n{change.after or '(removed)'}"
                    )
            print(f"\nSTATEMENT: {parsed.text}")
            reply = ""
            while reply not in ("y", "n", "s", "q"):
                reply = ask(
                    "Still true after the change? "
                    "y=yes, n=no, s=skip, r=show the change again, q=quit: "
                )
                reply = reply.strip().lower()
                if reply == "r":
                    print(notes)
            if reply == "q":
                return answered
            if reply == "s":
                continue
            fact["stale"] = reply == "n"
            text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
            path.write_text(text, encoding="utf-8", newline="\n")
            answered += 1
    return answered


def model_judge():
    # Imported here so the keyless method needs no configuration.
    from app.services.agent.loop import _complete
    from app.services.llm.factory import build_router

    class NullRecorder:
        async def record(self, log) -> None:
            return None

    router = build_router(NullRecorder())
    router.record_in_background = False

    async def judge(fact, changes) -> str:
        message = {"role": "user", "content": judge_prompt(fact, changes)}
        return parse_judgement(await _complete(router, [message]))

    return judge


async def run(cases: list[Case], method: str, judge) -> dict:
    verdicts, calls = {}, 0
    for case in cases:
        verdicts[case.id], used = await METHODS[method](case, judge)
        calls += used
    return {"method": method, "model_calls": calls, **score(cases, verdicts)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--method", choices=METHODS, default="cited")
    parser.add_argument("--label", action="store_true")
    names = [c.id for c in load_cases()]
    parser.add_argument("--case", choices=names, help="with --label: only this one")
    args = parser.parse_args()
    if args.label:
        print(f"\nSaved {label(only=args.case)} answers.")
        return

    cases = load_cases()
    unlabelled = sum(f.stale is None for c in cases for f in c.facts)
    if not cases:
        raise SystemExit("No cases yet. See evals/datasets/drift/README.md.")
    if unlabelled:
        print(f"Note: {unlabelled} facts have no label yet and are not scored.")

    judge = None if args.method == "cited" else model_judge()
    print(json.dumps(asyncio.run(run(cases, args.method, judge)), indent=2))


if __name__ == "__main__":
    main()
