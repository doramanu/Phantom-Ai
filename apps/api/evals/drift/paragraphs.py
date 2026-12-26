"""Measures how well the app corrects a paragraph (app/services/guides/fix.py):

    uv run python -m evals.drift.paragraphs                 # count, no keys needed
    uv run python -m evals.drift.paragraphs --write         # practice: ask the model
    uv run python -m evals.drift.paragraphs --group exam --write   # after the exam ran
    ... --way both           # small edits in the section where the paragraph gave nothing

It corrects every alarm of the study's checker, in the guide as it was in the old
release. Whether a text is good is read by hand and written down as "good": right after
the change, and it fits its place. A new text loses the mark of the old one."""

import argparse
import asyncio
import json
import re
from pathlib import Path

import httpx

from app.services.guides.fix import FixError, correct, write_fix
from app.services.guides.judge import around
from app.services.guides.place import find_place
from app.services.guides.rst import split_guide
from app.services.guides.section import find_section
from app.services.rag.extract import Page
from evals.drift import study
from evals.drift.cases import Case
from evals.drift.evidence import change_text

RECORDED = Path(__file__).with_name("paragraphs.json")
AT_ONCE = 3
# The pilot cases name a pull request, not the two releases.
PILOT = {
    "click-deprecated-classes": "pallets/click/8.1.8",
    "flask-env-deprecated": "pallets/flask/2.1.3",
    "flask-old-settings-removed": "pallets/flask/2.2.5",
    "flask-server-name": "pallets/flask/3.0.3",
    "httpx-default-encoding": "encode/httpx/0.22.0",
    "httpx-netrc-and-logging": "encode/httpx/0.23.3",
    "httpx-redirects": "encode/httpx/0.19.0",
    "pydantic-partial-json": "pydantic/pydantic/v2.12.5",
    "pytest-collection-order": "pytest-dev/pytest/7.4.4",
    "uv-macos-directories": "astral-sh/uv/0.4.30",
}
_COMPARE = re.compile(r"https://github\.com/([^/]+/[^/]+)/compare/(.+)\.\.\.")


def load() -> dict:
    return json.loads(RECORDED.read_text(encoding="utf-8"))


def guide_url(case: Case, path: str) -> str:
    found = _COMPARE.match(case.source)
    version = "/".join(found.groups()) if found else PILOT[case.id]
    return f"https://raw.githubusercontent.com/{version}/{path}"


async def write(group: str, way: str) -> list[str]:
    """Returns the alarms that are still missing. Replies are saved one by one."""
    from app.services.guides.model import ask

    class Silent:
        async def record(self, log) -> None:
            pass

    cases = study.open_group(group)
    folder = study.SAVED / group
    looks, _, failed = await study.phantom(cases, folder / "phantom.json")
    if failed:
        raise SystemExit("The checker has not answered this group yet.")
    path = folder / ("fix.json" if way == "paragraph" else f"fix_{way}.json")
    saved, rows, missing = study.load_replies(path), {}, []
    # The same question gets the same answer in both ways, so luck does not decide.
    known = study.load_replies(folder / "fix.json")
    router = study.one_model_router(Silent())
    gate = asyncio.Semaphore(AT_ONCE)

    async def model(messages: list[dict]) -> str:
        key = study.question_key(messages)
        if key in known and key not in saved:
            return known[key]
        if key not in saved:
            saved[key] = await ask(router, messages, "eval", "fix")
            text = json.dumps(dict(sorted(saved.items())), indent=1, ensure_ascii=False)
            path.write_text(text + "\n", encoding="utf-8", newline="\n")
        return saved[key]

    async with httpx.AsyncClient(timeout=30) as web:

        async def one(case, fact, alarm) -> None:
            key = f"{case.id}/{fact.id}"
            async with gate:
                try:
                    page = await web.get(guide_url(case, fact.path))
                    page.raise_for_status()
                    # The practice texts were written before .rst was read as code.
                    name = "guide.md" if group == "practice" else fact.path
                    guide = split_guide(name, [Page(None, page.text)])
                    place = find_place(fact.cited, guide)
                    row = {"stale": fact.stale, "old": place.text}
                    found = {
                        "verdict": alarm.verdict,
                        "quote": alarm.quote,
                        "reason": alarm.reason,
                    }
                    change = around(change_text(case), alarm.quote)
                    section = find_section(fact.cited, guide)
                    asked = (fact.cited, fact.text, found, change)
                    if way == "both":
                        place, row["new"], warning = await correct(
                            model, section, place, *asked
                        )
                        row["old"] = place.text
                    else:
                        row["new"], warning = await write_fix(model, place, *asked)
                    row["sure"], row["warning"] = warning is None, warning
                except FixError as exc:
                    row["refused"] = str(exc)
                except Exception as exc:
                    missing.append(f"{key}: {type(exc).__name__}")
                    return
            rows[key] = row

        await asyncio.gather(
            *(
                one(case, fact, looks[case.id][fact.id][1])
                for case in cases
                for fact in case.facts
                if fact.stale is not None
                and looks[case.id][fact.id][1].verdict == "wrong"
            )
        )

    recorded = load() if RECORDED.exists() else {}
    name = group if way == "paragraph" else f"{group}, {way}"
    before = recorded.get(name, {})
    for key, row in rows.items():
        old = before.get(key, {})
        if "good" in old and old.get("new") == row.get("new"):
            row["good"] = old["good"]
    recorded[name] = dict(sorted({**before, **rows}.items()))
    text = json.dumps(recorded, indent=2, ensure_ascii=False) + "\n"
    RECORDED.write_text(text, encoding="utf-8", newline="\n")
    return missing


def report(rows: dict[str, dict]) -> dict:
    wrong = [r for r in rows.values() if r["stale"]]
    written = [r for r in wrong if "new" in r]
    return {
        "wrong statements": len(wrong),
        "written": len(written),
        "good": sum(r.get("good") is True for r in written),
        "not read yet": sum("good" not in r for r in written),
        "false alarms": len(rows) - len(wrong),
        "written for false alarms": sum(
            "new" in r for r in rows.values() if not r["stale"]
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--group", choices=("practice", "exam", "pilot"), default="practice"
    )
    parser.add_argument("--way", choices=("paragraph", "both"), default="paragraph")
    parser.add_argument("--write", action="store_true", help="ask the model")
    args = parser.parse_args()
    if args.write and (missing := asyncio.run(write(args.group, args.way))):
        print("Not finished, run again later:", "; ".join(missing))
    for name, rows in load().items():
        print(name, json.dumps(report(rows)))


if __name__ == "__main__":
    main()
