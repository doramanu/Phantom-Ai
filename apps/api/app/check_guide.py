"""Checks one guide in the terminal, without a database or an account for Phantom:

    uv run python -m app.check_guide guide.md --package httpx --since 0.19.0

It lists what the guide claims, reads the notes of every release after 0.19.0, and shows
the sentences that a release made wrong, with the words that prove it. For a JavaScript
package write npm:name. With --note FILE it reads that text instead of release notes.

It needs one free key, GROQ_API_KEY or GEMINI_API_KEY, from the settings in .env or from
the environment. Without one it asks. The text of the guide goes to that AI provider.
Nothing is saved, and nothing is tested by running it: the app can do that.

It ends with 0 if nothing is wrong, with 1 if a sentence is, and with 2 if it could not
finish."""

import argparse
import asyncio
import getpass
import logging
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path

from dotenv import dotenv_values

AI_KEYS = ("GROQ_API_KEY", "GEMINI_API_KEY")
DATABASE = {
    "SUPABASE_URL": "http://localhost",
    "SUPABASE_SERVICE_ROLE_KEY": "not-needed",
}
MISSING = "not-needed"
MAX_QUESTIONS = 80  # the free limits are per day
_CONTROL = re.compile(
    r"[^\S\n]+|[\x00-\x08\x0b-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]"
)


class Stop(Exception):
    """The message is shown to the user."""


@dataclass(frozen=True)
class Finding:
    statement: dict  # content, cited, page
    verdict: str  # wrong or unsure
    quote: str | None
    reason: str | None
    since: str  # the release, or the name of the file with the note


def prepare(ask_for_key=None) -> list[str]:
    """Fills in what this command does not need, before the settings are read. Returns
    the names of the AI keys that are there."""
    saved = dotenv_values(".env")

    def value(name: str) -> str | None:
        return os.environ[name] if name in os.environ else saved.get(name)

    keys = [name for name in AI_KEYS if value(name)]
    if not keys and ask_for_key:
        name, key = ask_for_key()
        if key:
            os.environ[name] = key
            keys = [name]
    if not keys:
        raise Stop(
            "One free AI key is needed: set GROQ_API_KEY (console.groq.com/keys) or "
            "GEMINI_API_KEY (aistudio.google.com/apikey)."
        )
    for name, made_up in (DATABASE | dict.fromkeys(AI_KEYS, MISSING)).items():
        if not value(name):
            os.environ[name] = made_up
    return keys


def _ask_for_key() -> tuple[str, str]:
    print("A free AI key is needed. Get one at console.groq.com/keys")
    return AI_KEYS[0], getpass.getpass("Paste it here (it stays hidden): ").strip()


def _somebody_there() -> bool:
    # Both, because Windows calls an empty input a terminal, and it would wait forever.
    return sys.stdin.isatty() and sys.stdout.isatty()


def clean(text: str) -> str:
    """Release notes come from strangers, so they must not control the terminal."""
    return _CONTROL.sub(" ", text).strip()


def line_of(cited: str, text: str) -> int | None:
    words = r"\s+".join(map(re.escape, cited.split()))
    found = re.search(words, text) if words else None
    return text.count("\n", 0, found.start()) + 1 if found else None


def _router(keys: list[str]):
    from app.core.config import settings
    from app.services.llm.gemini_provider import GeminiProvider
    from app.services.llm.groq_provider import GroqProvider
    from app.services.llm.router import LLMRouter

    class NoRecord:
        async def record(self, log) -> None:
            pass

    providers = []
    if "GROQ_API_KEY" in keys:
        providers.append(lambda: GroqProvider(settings.GROQ_SMART_MODEL))
    if "GEMINI_API_KEY" in keys:
        providers.append(lambda: GeminiProvider())
        providers.append(lambda: GeminiProvider(settings.GEMINI_FALLBACK_MODEL))
    return LLMRouter(
        tiers={"smart": providers, "fast": providers},
        recorder=NoRecord(),
        first_token_timeout_s=settings.LLM_FIRST_TOKEN_TIMEOUT_S,
        record_in_background=False,
    )


def questions(statements: int, changes: list[tuple[str, str]]) -> int:
    """How often a model is asked at least. Each alarm adds one more question."""
    from app.services.guides.judge import STATEMENTS_PER_CALL, split_change

    portions = -(-statements // STATEMENTS_PER_CALL)
    return portions * sum(len(split_change(text)) for _, text in changes)


def too_many(needed: int, allowed: int) -> None:
    if needed > allowed:
        raise Stop(
            f"This takes at least {needed} questions to a model, more than {allowed}. "
            "Choose a shorter guide or fewer releases (--until), or allow more "
            "(--questions)."
        )


async def read_guide(router, batches: list, say) -> list[dict]:
    """What the guide claims, in its order."""
    from app.core.config import settings
    from app.services.guides.statements import _ask, read_batch

    statements = []
    for number, batch in enumerate(batches, 1):
        say(f"Reading the guide, part {number} of {len(batches)}")
        statements += await read_batch(lambda p: _ask(router, "local", p), batch)
        if len(statements) >= settings.MAX_STATEMENTS_PER_DOCUMENT:
            say(f"Only the first {settings.MAX_STATEMENTS_PER_DOCUMENT} are checked.")
            return statements[: settings.MAX_STATEMENTS_PER_DOCUMENT]
    return statements


async def compare(router, statements: list[dict], changes, say, found: list) -> None:
    """Adds to `found` as it goes, so that nothing is lost when a limit stops it. A
    sentence that one release made wrong is not compared with later ones."""
    from app.services.guides.judge import (
        STATEMENTS_PER_CALL,
        judge_and_doubt,
        split_change,
    )
    from app.services.guides.model import ask
    from app.services.guides.renames import doubt_about, find_renames, still_uses

    # Without a model first, so it is there even when a limit stops the rest.
    for name, text in changes:
        renames = find_renames(text)
        for s in statements:
            if old := still_uses(s, renames):
                found.append(Finding(s, **doubt_about(old), since=name))

    open_ones = list(statements)
    for name, text in changes:
        wrong = []
        for start in range(0, len(open_ones), STATEMENTS_PER_CALL):
            batch = open_ones[start : start + STATEMENTS_PER_CALL]
            last = start + len(batch)
            say(f"{name}: statements {start + 1} to {last} of {len(open_ones)}")
            _, verdicts = await judge_and_doubt(
                lambda messages: ask(router, messages, "local", "check"),
                [s["content"] for s in batch],
                split_change(text),
            )
            for s, v in zip(batch, verdicts, strict=True):
                if v.verdict != "true":
                    found.append(Finding(s, v.verdict, v.quote, v.reason, name))
                if v.verdict == "wrong":
                    wrong.append(s)
        open_ones = [s for s in open_ones if s not in wrong]


async def changes_of(package: str, since: str, until: str | None, say) -> list:
    """[(release, its note)], the oldest first."""
    from app.services.guides.new_releases import LookError, parse, releases_since

    last = parse(until) if until else None
    if not parse(since) or (until and not last):
        raise Stop("Write releases like 0.19.0")
    try:
        releases = await releases_since(package, since)
    except LookError as exc:
        raise Stop(f"{exc}.") from None
    releases = [r for r in releases if not last or parse(r.name) <= last]
    if not releases:
        raise Stop(f"There is no release of {package} after {since} in this range.")
    silent = [r.name for r in releases if not r.note]
    if len(silent) == len(releases):
        raise Stop("These releases have no note on GitHub. Use --note with a file.")
    if silent:
        say(f"No note on GitHub, so not checked: {', '.join(silent)}")
    return [(r.name, r.note) for r in releases if r.note]


def report(found: list[Finding], text: str, name: str, package: str | None) -> str:
    wrong = [f for f in found if f.verdict == "wrong"]
    known = [f.statement for f in wrong]
    unsure = []
    for f in found:
        if f.verdict != "wrong" and f.statement not in known:
            unsure.append(f)
            known.append(f.statement)  # once is enough
    lines = []
    for title, group in (("WRONG", wrong), ("NEEDS A LOOK", unsure)):
        for f in group:
            line = line_of(f.statement["cited"], text)
            page = f.statement["page"]
            place = f", line {line}" if line else f", page {page}" if page else ""
            source = clean(f"{package} {f.since}" if package else f.since)
            lines += [f"{title}  {name}{place}  (since {source})"]
            lines += [f"  Guide: {clean(f.statement['cited'])}"]
            if f.quote:
                lines += [f"  Note:  {clean(f.quote)}"]
            if f.reason:
                lines += [f"  Why:   {clean(f.reason)}"]
            lines += [""]
    lines += [f"{len(wrong)} wrong, {len(unsure)} to look at."]
    lines += [
        "A model compared the texts and nothing was run, so check before you edit."
    ]
    return "\n".join(lines)


async def run(args, keys: list[str], say) -> int:
    from app.services.guides.rst import split_guide
    from app.services.guides.statements import make_batches
    from app.services.llm.router import AllProvidersFailed, StreamInterrupted
    from app.services.rag.extract import ExtractionError, extract_pages

    try:
        pages = extract_pages(args.guide.name, args.guide.read_bytes())
        note = args.note and args.note.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise Stop(f"A file could not be read: {exc}") from None
    except ExtractionError as exc:
        raise Stop(str(exc)) from None
    if args.note:
        changes = [(args.note.name, note)]
    else:
        changes = await changes_of(args.package, args.since, args.until, say)

    router, found = _router(keys), []
    text = "\n".join(page.text for page in pages)

    def show() -> None:
        print("\n" + report(found, text, args.guide.name, args.package))

    batches = make_batches(split_guide(args.guide.name, pages))
    # At least one more for each release.
    too_many(len(batches) + questions(1, changes), args.questions)
    if len(batches) > 5:
        say("This takes some minutes: free limits per minute make it wait.")
    try:
        statements = await read_guide(router, batches, say)
        if not statements:
            raise Stop("No claim about the software was found in this guide.")
        needed = questions(len(statements), changes)
        say(f"{len(statements)} statements, at least {needed} more questions")
        too_many(len(batches) + needed, args.questions)
        await compare(router, statements, changes, say, found)
        done = True
    except (AllProvidersFailed, StreamInterrupted, ValueError):
        done = False
    except asyncio.CancelledError:  # Ctrl+C
        show()
        say("Stopped. The list above is not complete.")
        raise
    show()
    if not done:
        raise Stop(
            "It stopped early, because no model answered. The free limit may be used "
            "up: try again later. The list above is not complete."
        )
    return 1 if any(f.verdict == "wrong" for f in found) else 0


def arguments(argv: list[str] | None = None) -> argparse.Namespace:
    from app.services.guides.packages import MAX_CHARS, PATTERN

    parser = argparse.ArgumentParser(
        prog="python -m app.check_guide",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("guide", type=Path, help=".md, .mdx, .rst, .txt, .pdf or .docx")
    parser.add_argument("--package", help="httpx, or npm:react")
    parser.add_argument("--since", help="the release the guide is right for")
    parser.add_argument("--until", help="the last release to look at")
    parser.add_argument("--note", type=Path, help="a text file that says what changed")
    parser.add_argument(
        "--questions", type=int, default=MAX_QUESTIONS, help="stop if more are needed"
    )
    args = parser.parse_args(argv)
    if bool(args.note) == bool(args.package):
        parser.error("give either --package with --since, or --note")
    if args.package and not args.since:
        parser.error("--package needs --since")
    if args.package and not (
        len(args.package) <= MAX_CHARS and re.fullmatch(PATTERN, args.package)
    ):
        parser.error("this is not a package name")
    return args


def main(argv: list[str] | None = None) -> int:
    args = arguments(argv)
    try:
        keys = prepare(_ask_for_key if _somebody_there() else None)
        logging.disable(logging.WARNING)  # a busy model is no news here
        return asyncio.run(run(args, keys, lambda t: print(clean(t), file=sys.stderr)))
    except Stop as exc:
        print(clean(str(exc)), file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 2


if __name__ == "__main__":
    sys.exit(main())
