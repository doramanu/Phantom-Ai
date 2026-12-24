"""How well are code examples judged, now that they are read as statements?

    uv run python -m evals.drift.code_examples --run   # ask what is missing
    uv run python -m evals.drift.code_examples         # count again, no keys needed

Two sets with known answers:
- practice: the examples (">>>") among the settled statements of the practice releases.
- guide: every example of the HTTPX 0.19.0 quickstart against the note of 0.20.0. BROKEN
  are the ones that HTTPX itself had to change because redirects are no longer followed.
"""

import argparse
import asyncio
import json
from pathlib import Path

from app.services.guides.compare import Passage, split_passages
from app.services.guides.examples import examples
from app.services.guides.judge import (
    STATEMENTS_PER_CALL,
    judge_and_doubt,
    split_change,
)
from app.services.rag.extract import Page
from evals.drift import demo, study
from evals.drift.cases import DATA_DIR, load_cases
from evals.drift.evidence import change_text

SAVED = Path(__file__).with_name("code_examples.json")
BROKEN = (
    "cookies/set?chocolate=chip', allow_redirects=False)",
    ">>> r = httpx.get('http://github.com/') >>> r.url",
    "httpx.get('http://github.com/', allow_redirects=False)",
)


def sets() -> list[tuple[str, str, list[tuple[str, bool]]]]:
    """(set, change, [(statement, really wrong)])"""
    found = []
    for case in load_cases(DATA_DIR / "practice"):
        rows = [
            (e["content"], f.stale)
            for f in case.facts
            if f.stale is not None and f.cited.startswith(">>> ")
            for e in examples(Passage(f.cited))
        ]
        if rows:
            found.append(("practice", change_text(case), rows))
    answers = study.load_replies(demo.SAVED)
    guide = split_passages("guide.md", [Page(None, answers["guide"])])
    rows = [
        (e["content"], any(b in e["cited"] for b in BROKEN))
        for p in guide
        for e in examples(p)
    ]
    return [*found, ("guide", answers["note"], rows)]


async def look(live: bool) -> dict[str, list[tuple[str, bool, str]]]:
    saved = demo.Saved(live, SAVED)
    seen: dict[str, list] = {}

    async def one(name: str, change: str, rows: list) -> None:
        texts = [text for text, _ in rows]
        _, final = await judge_and_doubt(saved.ask, texts, split_change(change))
        seen.setdefault(name, []).extend(
            (text, wrong, v.verdict)
            for (text, wrong), v in zip(rows, final, strict=True)
        )

    size = STATEMENTS_PER_CALL
    await asyncio.gather(
        *(
            one(name, change, rows[n : n + size])
            for name, change, rows in sets()
            for n in range(0, len(rows), size)
        )
    )
    return seen


def counts(rows: list[tuple[str, bool, str]]) -> dict[str, int]:
    alarms = [wrong for _, wrong, verdict in rows if verdict == "wrong"]
    return {
        "examples": len(rows),
        "broken": sum(wrong for _, wrong, _ in rows),
        "found": sum(alarms),
        "alarms": len(alarms),
        "unsure": sum(verdict == "unsure" for *_, verdict in rows),
        "unsure and broken": sum(w for _, w, v in rows if v == "unsure"),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", help="ask for what is missing")
    for name, rows in sorted(asyncio.run(look(parser.parse_args().run)).items()):
        print(name, json.dumps(counts(rows)))
        for text, wrong, verdict in rows:
            if verdict != "true" or wrong:
                print(
                    f"  {'broken' if wrong else 'fine':6} -> {verdict:6} {text[34:130]}"
                )


if __name__ == "__main__":
    main()
