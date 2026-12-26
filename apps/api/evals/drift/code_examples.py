"""How well are code examples judged, now that they are read as statements?

    uv run python -m evals.drift.code_examples --run   # ask what is missing
    uv run python -m evals.drift.code_examples         # count again, no keys needed

Sets with known answers:
- practice: the examples (">>>") among the settled statements of the practice releases.
- guide: every example of the HTTPX 0.19.0 quickstart against the note of 0.20.0. BROKEN
  are the ones that HTTPX itself had to change because redirects are no longer followed.
- RST: the same with .rst guides, where code is only indented. Broken are the examples
  with something that the note calls removed, and that the project itself took out.
  Flask: (c) 2010 Pallets, BSD-3-Clause. urllib3: (c) 2008-2020 Andrey Petrov and
  contributors, MIT.
"""

import argparse
import asyncio
import json
import re
from pathlib import Path

import httpx

from app.services.guides.compare import Passage, split_passages
from app.services.guides.examples import examples
from app.services.guides.judge import (
    STATEMENTS_PER_CALL,
    judge_and_doubt,
    split_change,
)
from app.services.guides.rst import split_guide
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
# (name, repository, release of the guide, guide, release of the note, what is broken)
RST = (
    ("flask", "pallets/flask", "2.1.3", "docs/quickstart.rst", "2.3.0", "FLASK_ENV"),
    (
        "urllib3",
        "urllib3/urllib3",
        "1.26.18",
        "docs/user-guide.rst",
        "2.1.0",
        "urllib3[secure]",
    ),
)


async def _file(repo: str, release: str, path: str) -> str:
    url = f"https://raw.githubusercontent.com/{repo}/{release}/{path}"
    async with httpx.AsyncClient(
        timeout=30, transport=httpx.AsyncHTTPTransport(retries=3)
    ) as web:
        return (await web.get(url)).raise_for_status().text


async def _newest_note(repo: str, release: str) -> str:
    """The first chapter of CHANGES.rst, without its underlined title."""
    chapters = re.split(
        r"(?m)^.*\d\.\d.*\n(?:-{4,}|={4,})$", await _file(repo, release, "CHANGES.rst")
    )
    return next(c.strip() for c in chapters if c.strip())


async def rst_sets(saved: demo.Saved) -> list[tuple[str, str, list[tuple[str, bool]]]]:
    found = []
    for name, repo, old, path, new, broken in RST:
        guide = await saved.get(f"guide {name}", lambda: _file(repo, old, path))  # noqa: B023
        note = await saved.get(f"note {name}", lambda: _newest_note(repo, new))  # noqa: B023
        rows = [
            (e["content"], broken in e["cited"])
            for p in split_guide(path, [Page(None, guide)])
            for e in examples(p)
        ]
        found.append((name, note, rows))
    return found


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
            for name, change, rows in [*sets(), *await rst_sets(saved)]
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
