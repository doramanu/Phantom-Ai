"""Score the three methods:  uv run python -m evals.drift

Uses the recorded model replies, so it needs no keys. --judge asks a real model for
any reply that is missing (needs GROQ_API_KEY / GEMINI_API_KEY).

The answers come from running the software (evals.drift.oracle). --ui and --label
let a person answer by hand instead."""

import argparse
import asyncio
import hashlib
import json
from pathlib import Path

from evals.drift.cases import DATA_DIR, Case, load_cases, set_label
from evals.drift.methods import (
    METHODS,
    cited_text_changed,
    judge_prompt,
    parse_judgement,
)
from evals.drift.metrics import score

JUDGEMENTS = Path(__file__).with_name("judgements.json")


def label(directory=DATA_DIR, ask=input, only: str | None = None) -> int:
    """Asks a person about each unlabelled fact and saves every answer at once.
    `only` limits it to one case. Returns how many were answered."""
    answered = 0
    for case in load_cases(directory):
        if only and case.id != only:
            continue
        # New text (release notes) is long, so it is shown once per case.
        notes = "".join(
            f"\n--- the change, in {c.path}\n{c.after}\n"
            for c in case.changes
            if not c.before
        )
        shown = False
        for parsed in case.facts:
            if parsed.stale is not None:
                continue
            if not shown:
                print(f"\n\n########## {case.id}\n{case.source}\n{notes}")
                shown = True
            print(f"\n=== {case.id} / {parsed.id}")
            print(f"--- the old passage, in {parsed.path}\n{parsed.cited}")
            # An edit to this fact's own passage matters; other edits are noise.
            for change in case.changes:
                if change.before and cited_text_changed(parsed, [change]):
                    print(f"--- that passage now reads\n{change.after or '(removed)'}")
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
            set_label(directory, case.id, parsed.id, reply == "n")
            answered += 1
    return answered


def prompt_key(fact, changes) -> str:
    """Changes when the prompt does, so an old reply is never reused by mistake."""
    return hashlib.sha256(judge_prompt(fact, changes).encode()).hexdigest()[:16]


def load_judgements(path=JUDGEMENTS) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


async def fill_judgements(cases, complete, path=JUDGEMENTS, at_once=3) -> int:
    """Asks the model about every fact it has not judged yet and saves each reply,
    so a rate limit loses nothing. `complete(prompt)` returns (reply, model name).
    Returns how many are still missing."""
    saved = load_judgements(path)
    todo = [(c, f) for c in cases for f in c.facts]
    todo = [(c, f) for c, f in todo if prompt_key(f, c.changes) not in saved]
    gate = asyncio.Semaphore(at_once)
    stopped = False

    async def ask(case, fact):
        nonlocal stopped
        async with gate:
            if stopped:
                return
            try:
                reply, model = await complete(judge_prompt(fact, case.changes))
            except Exception as exc:
                if not stopped:
                    print(f"Stopped: {type(exc).__name__}. Run again to continue.")
                stopped = True
                return
            saved[prompt_key(fact, case.changes)] = {
                "case": case.id,
                "fact": fact.id,
                "model": model,
                "verdict": parse_judgement(reply),
            }
            rows = dict(sorted(saved.items(), key=lambda r: (r[1]["case"], r[0])))
            text = json.dumps(rows, indent=2) + "\n"
            path.write_text(text, encoding="utf-8", newline="\n")

    await asyncio.gather(*(ask(c, f) for c, f in todo))
    return sum(prompt_key(f, c.changes) not in saved for c in cases for f in c.facts)


def live_model():
    # Imported here so scoring recorded replies needs no keys.
    from app.services.agent.loop import _complete
    from app.services.llm.factory import build_router

    async def complete(prompt):
        used = []

        class Recorder:
            async def record(self, log) -> None:
                if log.status == "ok":
                    used.append(log.model)

        router = build_router(Recorder())
        router.record_in_background = False
        reply = await _complete(router, [{"role": "user", "content": prompt}])
        return reply, used[-1] if used else "unknown"

    return complete


def recorded_judge(saved: dict):
    """Every method reads the same replies, so only their choices differ."""

    async def judge(fact, changes) -> str:
        return saved[prompt_key(fact, changes)]["verdict"]

    return judge


async def run(cases: list[Case], method: str, judge) -> dict:
    verdicts, calls = {}, 0
    for case in cases:
        verdicts[case.id], used = await METHODS[method](case, judge)
        calls += used
    result = {"method": method, "model_calls": calls, **score(cases, verdicts)}
    return {**result, "verdicts": verdicts}


def main() -> None:
    names = [c.id for c in load_cases()]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--judge", action="store_true", help="ask the model")
    parser.add_argument("--label", action="store_true", help="answer by hand")
    parser.add_argument("--case", choices=names, help="with --label: only this one")
    parser.add_argument("--ui", action="store_true", help="answer by hand in a page")
    args = parser.parse_args()
    if args.ui:
        import uvicorn

        from evals.drift.web import PORT, create_app

        print(f"Open http://localhost:{PORT} to label. Ctrl+C stops it.")
        uvicorn.run(create_app(), host="127.0.0.1", port=PORT, log_level="warning")
        return
    if args.label:
        print(f"\nSaved {label(only=args.case)} answers.")
        return

    cases = load_cases()
    if args.judge and (missing := asyncio.run(fill_judgements(cases, live_model()))):
        raise SystemExit(f"{missing} replies still missing.")

    judge = recorded_judge(load_judgements())
    for method in METHODS:
        result = asyncio.run(run(cases, method, judge))
        print(json.dumps({k: v for k, v in result.items() if k != "verdicts"}))


if __name__ == "__main__":
    main()
