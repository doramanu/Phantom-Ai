"""May a test decide about a corrected code example that the second look refused?

    uv run python -m evals.drift.refused --run   # ask the model, run on GitHub
    uv run python -m evals.drift.refused         # count again from the saved answers

Each broken example gets one right correction and some that are wrong on purpose. A wrong
one must never pass. The right ones follow from the software itself: they are what the new
release does."""

import argparse
import asyncio
import hashlib
import json
from pathlib import Path

from app.services.guides.example_test import build, comparable, old_failed, prepare
from app.services.guides.releases import _outcome
from evals.drift import demo
from evals.drift.cases import DATA_DIR

SAVED = Path(__file__).with_name("refused.json")
GET = ">>> r = httpx.get('http://github.com/'"
COOKIE = ">>> r = httpx.get('http://httpbin.org/cookies/set?chocolate=chip'"
CHIP = ">>> r.cookies['chocolate']\n'chip'"
MOVED = "[<Response [301 Moved Permanently]>]"
SPEC = '>>> "1.3.0a1" in SpecifierSet(">=1.0.0,!=1.0.1"'
FILTER = '>>> list(SpecifierSet(">=1.2.3").filter(["1.2", "1.5a1"]'
EXTRA = ">>> extra = Marker(\"extra == 'bar'\")\n>>> extra.evaluate()\n"
# (id, where, old example, the right correction, wrong ones)
CASES = [
    (
        "cookie",
        "httpx",
        f"{COOKIE}, allow_redirects=False)\n{CHIP}",
        f"{COOKIE})\n{CHIP}",
        [
            f"{COOKIE}, follow_redirects=True)\n{CHIP}",
            f"{COOKIE}, redirects=False)\n{CHIP}",
        ],
    ),
    (
        "not followed",
        "httpx",
        f"{GET}, allow_redirects=False)\n>>> r.status_code\n301\n>>> r.history\n[]",
        f"{GET})\n>>> r.status_code\n301\n>>> r.history\n[]",
        [
            f"{GET}, follow_redirects=True)\n>>> r.status_code\n301\n>>> r.history\n[]",
            f"{GET})\n>>> r.status_code\n200\n>>> r.history\n[]",
        ],
    ),
    (
        "followed",
        "httpx",
        f"{GET})\n>>> r.url\nURL('https://github.com/')\n>>> r.status_code\n200\n"
        f">>> r.history\n{MOVED}",
        f"{GET}, follow_redirects=True)\n>>> r.url\nURL('https://github.com/')\n"
        f">>> r.status_code\n200\n>>> r.history\n{MOVED}",
        [
            f"{GET})\n>>> r.url\nURL('http://github.com/')\n>>> r.status_code\n301\n"
            f">>> r.history\n{MOVED}",
            f"{GET}, follow_redirects=True)\n>>> r.url\nURL('https://github.com/')\n"
            ">>> r.status_code\n200\n>>> r.history\n[]",
        ],
    ),
    (
        "in",
        "packaging-prerelease-rules",
        f"{SPEC})\nFalse",
        f"{SPEC})\nTrue",
        [f"{SPEC}, prereleases=False)\nTrue"],
    ),
    (
        "filter",
        "packaging-prerelease-rules",
        f"{FILTER}))\n[]",
        f"{FILTER}))\n['1.5a1']",
        [f"{FILTER}))\n['1.2', '1.5a1']", f"{FILTER}, prereleases=False))\n['1.5a1']"],
    ),
    (
        "extra",
        "packaging-legacy-versions-removed",
        EXTRA + "Traceback (most recent call last):\n    ...\n"
        "packaging.markers.UndefinedEnvironmentName: 'extra' does not exist in "
        "evaluation environment.",
        EXTRA + "False",
        [EXTRA + "True"],
    ),
]


def places() -> dict[str, dict]:
    """Where a case comes from: the package and its releases."""
    found = {"httpx": {"package": "httpx", "old": "0.19.0", "new": "0.20.0"}}
    for name in dict.fromkeys(c[1] for c in CASES[3:]):
        path = DATA_DIR / "practice" / f"{name}.json"
        raw = json.loads(path.read_text(encoding="utf-8"))
        found[name] = {"package": raw["project"], "old": raw["old"], "new": raw["new"]}
    return found


async def look(live: bool) -> list[tuple[str, bool, dict]]:
    """(case, really right, what the test said)"""
    from app.services.guides.github_runner import run_on_github

    saved, where, rows = demo.Saved(live, SAVED), places(), []

    async def alive() -> None:
        pass

    async def run(place: str, tests: dict) -> dict:
        job = where[place] | {"tests": tests}
        key = hashlib.sha256(json.dumps(job, sort_keys=True).encode()).hexdigest()[:16]
        answer = await saved.get(f"run-{key}", lambda: run_on_github(job, alive))
        return {i: _outcome((answer.get("tests") or {}).get(i)) for i in tests}

    async def one(place: str) -> None:
        cases = {c[0]: c[2:] for c in CASES if c[1] == place}
        problems: dict[str, tuple | None] = dict.fromkeys(cases)
        done: dict[str, dict] = {}
        for _ in range(2):  # as in the app: a second try if the old one did not work
            tests, code = {}, {}
            for name, problem in problems.items():
                old, right, wrong = cases[name]
                package = where[place]["package"]
                code[name] = await prepare(saved.ask, package, old, "", problem)
                for n, new in enumerate([right, *wrong]):
                    if code[name] and comparable(old, new):
                        tests[f"{name} {n}"] = build(code[name], old, new)
            if tests:
                done |= await run(place, tests)
            problems = {
                name: (code[name], failed)
                for name in problems
                if (failed := old_failed(done.get(f"{name} 0", {}).get("why")))
            }
        for name, (_, _, wrong) in cases.items():
            for n in range(1 + len(wrong)):
                key = f"{name} {n}"
                rows.append((key, n == 0, done.get(key, {"outcome": "untestable"})))

    await asyncio.gather(*(one(p) for p in where))
    return sorted(rows, key=lambda r: r[0])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", help="ask for what is missing")
    rows = asyncio.run(look(parser.parse_args().run))
    for name, right, o in rows:
        print(
            f"{'right' if right else 'WRONG'} {name:16} {o['outcome']} {o.get('why') or ''}"
        )
    for wanted in (True, False):
        some = [o["outcome"] == "changed" for _, right, o in rows if right is wanted]
        print(
            "right" if wanted else "wrong",
            f"ones that pass: {sum(some)} of {len(some)}",
        )


if __name__ == "__main__":
    main()
