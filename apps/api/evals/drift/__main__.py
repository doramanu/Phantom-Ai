"""Run the small test:  uv run python -m evals.drift [--method cited|search|rescan]

Add --label to answer the facts that have no human label yet.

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


def label(directory=DATA_DIR, ask=input) -> int:
    """Asks a person about each unlabelled fact and saves every answer at once.
    Returns how many were answered."""
    answered = 0
    for path in sorted(directory.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        case = parse_case(data)
        for fact, parsed in zip(data["facts"], case.facts, strict=True):
            if fact["stale"] is not None:
                continue
            print(f"\n=== {data['id']} / {fact['id']}\n{data['source']}")
            # Show the new text (release notes) and, if this fact's own passage
            # was edited, that edit. Other guides' edits are only noise here.
            for change in case.changes:
                if not change.before:
                    print(f"\n--- the change, in {change.path}\n{change.after}")
            print(f"\n--- the old passage, in {parsed.path}\n{parsed.cited}")
            for change in case.changes:
                if change.before and cited_text_changed(parsed, [change]):
                    print(
                        f"\n--- that passage now reads\n{change.after or '(removed)'}"
                    )
            print(f"\nSTATEMENT: {fact['text']}")
            reply = ""
            while reply not in ("y", "n", "s", "q"):
                reply = ask("Still true after the change? y/n, s=skip, q=quit: ")
                reply = reply.strip().lower()
            if reply == "q":
                return answered
            if reply == "s":
                continue
            fact["stale"] = reply == "n"
            text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
            path.write_text(text, encoding="utf-8")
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
    args = parser.parse_args()
    if args.label:
        print(f"\nSaved {label()} answers.")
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
