"""Scores all five methods of the full study (docs/STUDY_PLAN.md) on one group:

    uv run python -m evals.drift.study                 # practice, from saved answers
    uv run python -m evals.drift.study --run           # ask the model what is missing

One model answers for every method. Its replies are saved word for word under the exact
question. A new question is asked again, so old and new never mix, and a change in how
Phantom reads replies is scored without asking.

The exam is locked. It runs once, after `--freeze` wrote down the finished version."""

import argparse
import asyncio
import hashlib
import json
import random
import subprocess
from pathlib import Path

from app.core.config import settings
from app.services.guides import judge as checker
from evals.drift import names
from evals.drift.__main__ import (
    fill_judgements,
    load_judgements,
    recorded_judge,
    run,
)
from evals.drift.cases import GROUPS, Case, load_cases
from evals.drift.evidence import change_text
from evals.drift.methods import cited_text_changed

HERE = Path(__file__).parent
SAVED = HERE / "study"
FROZEN = SAVED / "frozen.json"
# Everything that can change what a method answers.
FROZEN_FILES = (
    "app/services/guides/compare.py",
    "app/services/guides/judge.py",
    "app/services/llm/gemini_provider.py",
    "app/services/llm/json_reply.py",
    "evals/drift/__main__.py",
    "evals/drift/cases.py",
    "evals/drift/evidence.py",
    "evals/drift/methods.py",
    "evals/drift/names.py",
    "evals/drift/package_names.py",
    "evals/drift/study.py",
)
DRAWS = 10_000
SEED = 20261223


class Locked(SystemExit):
    pass


def fingerprint(root: Path = HERE.parent.parent) -> dict[str, str]:
    files = [root / name for name in FROZEN_FILES]
    files += sorted((root / "evals/datasets/drift/exam").glob("*.json"))
    return {
        file.relative_to(root).as_posix(): hashlib.sha256(
            file.read_bytes().replace(b"\r\n", b"\n")
        ).hexdigest()
        for file in files
    }


def open_group(group: str, frozen: Path = FROZEN) -> list[Case]:
    if group == "exam":
        if not frozen.exists():
            raise Locked("The exam is locked until the checker is finished (--freeze).")
        if json.loads(frozen.read_text(encoding="utf-8"))["files"] != fingerprint():
            raise Locked("The code changed after it was frozen. The exam stays locked.")
    return load_cases(GROUPS[group])


def freeze(path: Path = FROZEN) -> None:
    if path.exists():
        raise SystemExit("Already frozen. The exam runs on one version only.")

    def git(*words: str) -> str:
        done = subprocess.run(["git", *words], capture_output=True, text=True)
        return done.stdout.strip()

    commit = git("rev-parse", "HEAD")
    if not commit or git("status", "--porcelain", "--", *fingerprint()):
        raise SystemExit("Commit the code first, so the frozen version can be found.")
    data = {"commit": commit, "model": settings.GEMINI_FALLBACK_MODEL}
    text = json.dumps({**data, "files": fingerprint()}, indent=2) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")


def question_key(messages: list[dict]) -> str:
    return hashlib.sha256(json.dumps(messages).encode()).hexdigest()[:16]


class NotAsked(Exception):
    """This question has no saved reply yet."""


async def check_case(case: Case, ask) -> dict[str, tuple]:
    """Phantom's (first look, final verdict) per statement, as the app does it."""
    parts = checker.split_change(change_text(case))
    size, looks = checker.STATEMENTS_PER_CALL, {}
    for start in range(0, len(case.facts), size):
        facts = case.facts[start : start + size]
        first, final = await checker.judge_and_doubt(
            ask, [f.text for f in facts], parts
        )
        for fact, one, both in zip(facts, first, final, strict=True):
            looks[fact.id] = (one, both)
    return looks


def load_replies(path: Path) -> dict[str, str]:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


async def phantom(cases: list[Case], path: Path, live=None, at_once: int = 4):
    """(case -> looks, number of questions, failures), from saved replies. With `live`,
    questions without one are asked and saved at once, so a limit loses nothing."""
    saved, used, failed = load_replies(path), set(), []
    gate = asyncio.Semaphore(at_once)

    async def ask(messages: list[dict]) -> str:
        key = question_key(messages)
        if key not in saved:
            if live is None:
                raise NotAsked(key)
            saved[key] = await live(messages)
            text = json.dumps(dict(sorted(saved.items())), indent=1, ensure_ascii=False)
            path.write_text(text + "\n", encoding="utf-8", newline="\n")
        used.add(key)
        return saved[key]

    async def one(case: Case):
        async with gate:
            try:
                return case.id, await check_case(case, ask)
            except Exception as exc:
                failed.append(f"{case.id}: {type(exc).__name__}")
                return case.id, None

    looks = dict(await asyncio.gather(*(one(c) for c in cases)))
    return {k: v for k, v in looks.items() if v is not None}, len(used), failed


def one_model_router(recorder):
    from app.services.llm.gemini_provider import GeminiProvider
    from app.services.llm.router import LLMRouter

    return LLMRouter(
        tiers={"smart": [lambda: GeminiProvider(settings.GEMINI_FALLBACK_MODEL)]},
        recorder=recorder,
        first_token_timeout_s=settings.LLM_FIRST_TOKEN_TIMEOUT_S,
    )


async def ask_missing(cases: list[Case], folder: Path) -> list[str]:
    from app.services.guides.model import ask

    class Silent:
        async def record(self, log) -> None:
            pass

    async def complete(prompt: str) -> tuple[str, str]:
        messages = [{"role": "user", "content": prompt}]
        reply = await ask(one_model_router(Silent()), messages, "eval", "check")
        return reply, settings.GEMINI_FALLBACK_MODEL

    async def live(messages: list[dict]) -> str:
        return await ask(one_model_router(Silent()), messages, "eval", "check")

    # Phantom first: it is what is being improved, and the free limit is per day.
    _, _, missing = await phantom(cases, folder / "phantom.json", live)
    if not missing and (
        left := await fill_judgements(cases, complete, folder / "single.json")
    ):
        missing = [f"{left} single questions"]
    return missing


async def verdicts_of(cases: list[Case], folder: Path) -> dict[str, dict]:
    """method: {"verdicts": case -> fact -> verdict, "calls": number}"""
    gone = names.load_recorded()
    single = recorded_judge(load_judgements(folder / "single.json"))
    found = {}
    for title, method in (("A", "rescan"), ("B", "cited"), ("C", "search")):
        try:
            result = await run(cases, method, single)
        except KeyError:
            continue  # not every question has been asked yet
        found[title] = {
            "verdicts": result["verdicts"],
            "calls": result["model_calls"],
        }
    looks, questions, missing = await phantom(cases, folder / "phantom.json")
    if not missing:
        shown = {"wrong": "stale", "true": "valid", "unsure": "unsure"}
        found["Phantom"] = {
            "verdicts": {
                case_id: {k: shown[both.verdict] for k, (_, both) in facts.items()}
                for case_id, facts in looks.items()
            },
            "calls": questions,
        }
    if all(c.id in gone for c in cases):
        found["Names"] = {
            "verdicts": {c.id: names.alarms(c, gone[c.id]) for c in cases},
            "calls": 0,
        }
    return found


def counts(cases: list[Case], verdicts: dict) -> dict[str, tuple]:
    """Per case: wrong, found, alarms, right alarms, hidden, hidden found."""
    rows = {}
    for case in cases:
        facts = [f for f in case.facts if f.stale is not None]
        alarm = {f.id: verdicts[case.id][f.id] == "stale" for f in facts}
        wrong = [f for f in facts if f.stale]
        hidden = [f for f in wrong if not cited_text_changed(f, case.changes)]
        found = sum(alarm[f.id] for f in wrong)
        rows[case.id] = (
            len(wrong),
            found,
            sum(alarm.values()),
            found,
            len(hidden),
            sum(alarm[f.id] for f in hidden),
        )
    return rows


def shares(rows: list[tuple]) -> dict[str, float | None]:
    wrong, found, alarms, right, hidden, hidden_found = (
        sum(column) for column in zip(*rows, strict=True)
    )

    def share(top, bottom):
        return top / bottom if bottom else None

    return {
        "found": share(found, wrong),
        "right": share(right, alarms),
        "hidden": share(hidden_found, hidden),
    }


def ranges(per_case: dict[str, dict], draws: int = DRAWS) -> dict:
    """95% ranges from drawing whole releases again. Differences use the same draw
    for both methods. A draw where a share does not exist is left out."""
    dice, ids = random.Random(SEED), list(next(iter(per_case.values())))
    versus = [
        ("Phantom", "B", "found"),
        ("Phantom", "A", "right"),
    ]
    versus = [v for v in versus if v[0] in per_case and v[1] in per_case]
    seen: dict[tuple, list[float]] = {}
    for _ in range(draws):
        drawn = dice.choices(ids, k=len(ids))
        now = {m: shares([rows[i] for i in drawn]) for m, rows in per_case.items()}
        for method, values in now.items():
            for name, value in values.items():
                if value is not None:
                    seen.setdefault((method, name), []).append(value)
        for one, other, name in versus:
            if None not in (a := now[one][name], b := now[other][name]):
                seen.setdefault((f"{one} minus {other}", name), []).append(a - b)
    result = {}
    for key, values in seen.items():
        values.sort()
        low, high = (values[round(q * (len(values) - 1))] for q in (0.025, 0.975))
        result[key] = (round(low, 3), round(high, 3))
    return result


def report(cases: list[Case], found: dict[str, dict]) -> str:
    per_case = {m: counts(cases, r["verdicts"]) for m, r in found.items()}
    spread = ranges(per_case)

    def cell(method: str, name: str, top: int, bottom: int) -> str:
        low, high = spread.get((method, name), (None, None))
        if not bottom or low is None:
            return f"{top} of {bottom}"
        return f"{top} of {bottom} ({top / bottom:.0%}, {low:.0%} to {high:.0%})"

    lines = [
        "| Method | Found | Hidden found | Alarms that were right | Questions |",
        "|---|---|---|---|---|",
    ]
    for method, rows in per_case.items():
        wrong, hit, alarms, right, hidden, hidden_hit = (
            sum(column) for column in zip(*rows.values(), strict=True)
        )
        cells = [
            cell(method, "found", hit, wrong),
            cell(method, "hidden", hidden_hit, hidden),
            cell(method, "right", right, alarms),
        ]
        calls = found[method]["calls"]
        lines.append(f"| {method} | {' | '.join(cells)} | {calls} |")
    for (method, name), (low, high) in spread.items():
        if " minus " in method:
            lines.append(f"\n{method}, {name}: {low:+.0%} to {high:+.0%}")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--group", choices=GROUPS, default="practice")
    parser.add_argument("--run", action="store_true", help="ask the model")
    parser.add_argument("--freeze", action="store_true", help="finish the checker")
    args = parser.parse_args()
    if args.freeze:
        return freeze()
    cases = open_group(args.group)
    folder = SAVED / args.group
    folder.mkdir(parents=True, exist_ok=True)
    if args.run:
        if any(c.id not in names.load_recorded() for c in cases):
            names.record(cases)
        if missing := asyncio.run(ask_missing(cases, folder)):
            print("Not finished, run again later:", "; ".join(missing))
    print(report(cases, asyncio.run(verdicts_of(cases, folder))))


if __name__ == "__main__":
    main()
