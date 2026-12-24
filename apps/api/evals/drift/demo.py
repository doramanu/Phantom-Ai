"""Records the example of the demo page (apps/web/src/app/demo/example.json):

    uv run python -m evals.drift.demo --run   # ask the model and GitHub for what is missing
    uv run python -m evals.drift.demo         # build it again from the saved answers

A real guide goes through the same steps as in the app, with the app's own code: the
quickstart of HTTPX as it was in 0.19.0, and only the release note of 0.20.0. Its answers
are shown as they came. REVIEW was written afterwards, by comparing them with the guide
that HTTPX itself published with 0.20.0."""

import argparse
import asyncio
import hashlib
import json
from pathlib import Path

import httpx

from app.core.config import settings
from app.services.guides import judge as checker
from app.services.guides.compare import flat, split_passages, word_changes
from app.services.guides.fix import (
    DOUBTED,
    FixError,
    can_run,
    may_overrule,
    new_claim,
    test_example,
    write_fix,
)
from app.services.guides.new_releases import releases_since
from app.services.guides.old_names import search
from app.services.guides.place import find_place
from app.services.guides.release_test import write_test
from app.services.guides.releases import _outcome
from app.services.guides.statements import (
    MIN_PASSAGE_CHARS,
    PROMPT,
    make_batches,
    parse_statements,
    read_batch,
)
from app.services.rag.extract import Page
from evals.drift.study import load_replies, one_model_router, question_key

SAVED = Path(__file__).with_name("demo.json")
EXAMPLE = Path(__file__).parents[3] / "web/src/app/demo/example.json"
PACKAGE, OLD, NEW, LAST = "httpx", "0.19.0", "0.20.0", "0.24.0"
GUIDE = "docs/quickstart.md"
SOURCE = f"https://github.com/encode/httpx/blob/{OLD}/{GUIDE}"
AT_ONCE = 3
# The words Phantom questioned: what HTTPX wrote there in 0.20.0, and how Phantom did.
REVIEW = {
    "By default, HTTPX will follow redirects for all HTTP methods.": (
        "By default, HTTPX will **not** follow redirects for all HTTP methods, although "
        "this can be explicitly enabled.",
        "Phantom was right, and its correction says the same.",
    ),
    "You can modify the default redirection handling with the allow_redirects "
    "parameter:": (
        "You can modify the default redirection handling with the `follow_redirects` "
        "parameter:",
        "Phantom was right, and its correction says the same.",
    ),
    ">>> r = httpx.get('http://httpbin.org/cookies/set?chocolate=chip', "
    "allow_redirects=False) >>> r.cookies['chocolate'] 'chip'": (
        ">>> r = httpx.get('https://httpbin.org/cookies/set?chocolate=chip') "
        ">>> r.cookies['chocolate'] 'chip'",
        "Phantom was right: the example stopped working. Its own second look wanted to "
        "refuse the correction, but a test showed that it works.",
    ),
    ">>> r = httpx.get('http://github.com/', allow_redirects=False) >>> r.status_code "
    "301 >>> r.history []": (
        ">>> r = httpx.get('http://github.com/', follow_redirects=True) >>> r.url "
        "URL('https://github.com/') >>> r.status_code 200",
        "Phantom was right. The model had passed this example, but the search for the old "
        "name found it. Its correction is right too, although HTTPX chose to show "
        "something else here. Again only a test saved it from the second look.",
    ),
    ">>> r = httpx.get('http://github.com/') >>> r.url URL('https://github.com/') "
    ">>> r.status_code 200 >>> r.history [<Response [301 Moved Permanently]>]": (
        ">>> r = httpx.get('http://github.com/') >>> r.status_code 301 >>> r.history []",
        "Phantom was right, and its correction shows the same new results. Only its test "
        "gave no clear answer.",
    ),
    ">>> r.raise_for_status()": (
        ">>> r.raise_for_status()",
        "A false alarm, and the test did not stop it. The command does treat redirects "
        "differently now, but this example is not about them. HTTPX kept it.",
    ),
    ">>> r = httpx.get('https://api.github.com/events') >>> r.json() [{u'repository': "
    "{u'open_issues': 0, u'url': 'https://github.com/...' ... }}]": (
        ">>> r = httpx.get('https://api.github.com/events') >>> r.json()",
        "A needless doubt. HTTPX kept this example, and it was still right.",
    ),
}


class NotSaved(Exception):
    """There is no saved answer for this yet."""


class Saved:
    """Every answer from outside, word for word under its exact question."""

    def __init__(self, live: bool, path: Path | None = None):
        self.path, self.live = path or SAVED, live
        self.answers = load_replies(self.path)
        self.gate = asyncio.Semaphore(AT_ONCE)

    async def get(self, key: str, fetch):
        if key not in self.answers:
            if not self.live:
                raise NotSaved(key)
            async with self.gate:
                self.answers[key] = await fetch()
            text = json.dumps(
                self.answers, indent=1, ensure_ascii=False, sort_keys=True
            )
            self.path.write_text(text + "\n", encoding="utf-8", newline="\n")
        return self.answers[key]

    async def ask(self, messages: list[dict]) -> str:
        from app.services.guides.model import ask

        class Silent:
            async def record(self, log) -> None:
                pass

        router = one_model_router(Silent())
        return await self.get(
            question_key(messages), lambda: ask(router, messages, "eval", "demo")
        )

    async def test(self, codes: dict[str, str], old: str, new: str) -> dict[str, dict]:
        """Runs the tests on GitHub, as the app does."""
        from app.services.guides.github_runner import run_on_github

        async def alive() -> None:
            pass

        job = {"package": PACKAGE, "old": old, "new": new, "tests": codes}
        text = json.dumps(job, sort_keys=True).encode()
        key = "run-" + hashlib.sha256(text).hexdigest()[:16]
        answer = await self.get(key, lambda: run_on_github(job, alive))
        if answer.get("error"):
            raise SystemExit(f"The run failed: {answer['error']}")
        return {i: _outcome((answer.get("tests") or {}).get(i)) for i in codes}


async def guide_text(release: str) -> str:
    url = f"https://raw.githubusercontent.com/encode/httpx/{release}/{GUIDE}"
    async with httpx.AsyncClient(timeout=30) as web:
        page = await web.get(url)
    return page.raise_for_status().text


async def release_note() -> str:
    found = await releases_since(PACKAGE, OLD)
    return next(r.note for r in found if r.name == NEW)


async def read(saved: Saved, passages: list) -> list[dict]:
    """The guide's statements, in its own order."""
    todo = [p for p in passages if len(p.text) >= MIN_PASSAGE_CHARS]

    async def ask(batch: list) -> list[dict]:
        numbered = "\n\n".join(f"[{n}] {p.text}" for n, p in enumerate(batch, 1))
        reply = await saved.ask(
            [
                {"role": "system", "content": PROMPT},
                {"role": "user", "content": numbered},
            ]
        )
        return parse_statements(reply, batch) or []

    found, known = [], set()
    for rows in await asyncio.gather(*(read_batch(ask, b) for b in make_batches(todo))):
        for row in rows:
            if row["content"].lower() not in known and row["cited"] not in known:
                known |= {row["content"].lower(), row["cited"]}
                found.append({"id": str(len(found) + 1), **row})
    return found


async def check(saved: Saved, statements: list[dict], note: str) -> None:
    size, parts = checker.STATEMENTS_PER_CALL, checker.split_change(note)

    async def one(some: list[dict]) -> None:
        texts = [s["content"] for s in some]
        _, final = await checker.judge_and_doubt(saved.ask, texts, parts)
        for s, v in zip(some, final, strict=True):
            s.update(verdict=v.verdict, quote=v.quote, reason=v.reason)

    await asyncio.gather(
        *(one(statements[n : n + size]) for n in range(0, len(statements), size))
    )


async def test(saved: Saved, alarms: list[dict], note: str) -> None:
    async def write(s: dict, problem: tuple | None = None) -> str | None:
        change = checker.around(note, s["quote"])
        return await write_test(
            saved.ask, PACKAGE, s["content"], s["cited"], change, problem
        )

    codes = await asyncio.gather(*(write(s) for s in alarms))
    for s, code in zip(alarms, codes, strict=True):
        s["test"] = {"code": code, "outcome": None if code else "untestable"}
    waiting = [s for s in alarms if s["test"]["code"]]
    for again in (False, True):
        if again:  # one second try, knowing what went wrong
            waiting = [s for s in waiting if s["test"]["outcome"] == "inconclusive"]
            for s in waiting:
                old = s["test"]
                s["again"] = await write(s, (old["code"], old["why"] or "no answer"))
            waiting = [s for s in waiting if s["again"]]
        if not waiting:
            return
        jobs = {s["id"]: s.pop("again", None) or s["test"]["code"] for s in waiting}
        results = await saved.test(jobs, OLD, LAST)
        for s in waiting:
            if not again or results[s["id"]]["outcome"] != "inconclusive":
                s["test"] = {"code": jobs[s["id"]], **results[s["id"]]}


async def correct(saved: Saved, alarms: list[dict], note: str, passages: list) -> None:
    async def one(s: dict) -> None:
        place, change = (
            find_place(s["cited"], passages),
            checker.around(note, s["quote"]),
        )
        fix = s["fix"] = {"old": place.text}
        confirmed, refused = s["test"]["outcome"] == "changed", None
        try:
            new, warning = await write_fix(
                saved.ask, place, s["cited"], s["content"], s, change
            )
        except FixError as exc:
            refused, new, warning = str(exc), getattr(exc, "new", ""), DOUBTED

        async def execute(code: str) -> dict:
            return (await saved.test({"fix": code}, OLD, NEW))["fix"]

        run = confirmed and can_run(PACKAGE, place.text, new)
        if run:
            answer = await test_example(saved.ask, execute, PACKAGE, place, new)
            fix["confirmed"] = answer == "passed"
        if refused and not (fix.get("confirmed") and may_overrule(place.text, new)):
            fix.pop("confirmed", None)
            fix["refused"] = refused
            return
        fix |= {"new": new, "warning": warning}
        fix["words"] = word_changes(fix["old"], fix["new"])
        if confirmed and not run:
            fix["code"] = await write_test(
                saved.ask,
                PACKAGE,
                s["content"],
                s["cited"],
                new_claim(fix["new"], change),
            )

    await asyncio.gather(*(one(s) for s in alarms))
    codes = {s["id"]: s["fix"]["code"] for s in alarms if s["fix"].get("code")}
    results = await saved.test(codes, OLD, NEW) if codes else {}
    for s in alarms:
        s["fix"].pop("code", None)
        if s["id"] in results:
            s["fix"]["confirmed"] = results[s["id"]]["outcome"] == "changed"


async def build(live: bool) -> dict:
    saved = Saved(live)
    guide, note = await asyncio.gather(
        saved.get("guide", lambda: guide_text(OLD)), saved.get("note", release_note)
    )
    passages = split_passages("quickstart.md", [Page(None, guide)])
    statements = await read(saved, passages)
    await check(saved, statements, note)
    alarms = [s for v in ("wrong", "unsure") for s in statements if s["verdict"] == v]
    await test(saved, alarms, note)
    confirmed = [
        (s, s["test"]["code"], s["test"]["first_wrong"])
        for s in alarms
        if s["test"]["outcome"] == "changed"
    ]
    others = [s for s in statements if s["verdict"] == "true"]
    old_names = search(confirmed, others, note)
    for s, quote, reason in old_names:
        s.update(verdict="unsure", quote=quote, reason=reason)
    await test(saved, [s for s, *_ in old_names], note)
    alarms += [s for s, *_ in old_names]
    await correct(saved, alarms, note, passages)
    # Only after Phantom was finished: the answer it never saw.
    theirs = flat(await saved.get("guide after", lambda: guide_text(NEW)))
    if missing := [s for s in alarms if s["cited"] not in REVIEW]:
        raise SystemExit("REVIEW has nothing on:\n" + json.dumps(missing, indent=1))
    for s in alarms:
        sentence, comment = REVIEW[s["cited"]]
        if sentence not in theirs:
            raise ValueError(f"Not in the guide of {NEW}: {sentence}")
        s["review"] = {"theirs": sentence, "comment": comment}
    for s in statements:
        s.pop("page")
        if s["verdict"] == "true":  # only its place in the guide is shown
            del s["quote"], s["reason"]
    return {
        "guide": GUIDE,
        "source": SOURCE,
        "package": PACKAGE,
        "old": OLD,
        "new": NEW,
        "last": LAST,
        "model": settings.GEMINI_FALLBACK_MODEL,
        "statements": statements,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", help="ask for what is missing")
    example = asyncio.run(build(parser.parse_args().run))
    EXAMPLE.parent.mkdir(exist_ok=True)
    text = json.dumps(example, indent=1, ensure_ascii=False) + "\n"
    EXAMPLE.write_text(text, encoding="utf-8", newline="\n")
    found = [s["verdict"] for s in example["statements"]]
    print({v: found.count(v) for v in ("wrong", "unsure", "true")})


if __name__ == "__main__":
    main()
