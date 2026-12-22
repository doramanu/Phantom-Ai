"""A small local page for labelling:  uv run python -m evals.drift --ui

It is a research tool, not part of the deployed app. It listens on this computer
only and writes the answers into the case files."""

from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from evals.drift.cases import DATA_DIR, load_cases, set_label
from evals.drift.methods import cited_text_changed

PAGE = Path(__file__).with_name("page.html")
PORT = 8765

# Easiest first. (what the change is about, words a new reader may not know).
# Background only: nothing here says whether any statement is still true.
HELP = {
    "httpx-redirects": (
        "HTTPX sends web requests from Python. This note is about redirects.",
        "Redirect: a server answers 'go to this other address instead'.",
    ),
    "httpx-default-encoding": (
        "HTTPX again. This note is about how text is decoded.",
        "Encoding: the rule that turns bytes into letters. UTF-8 is the common one.",
    ),
    "httpx-netrc-and-logging": (
        "HTTPX again. Login files, logging and a few other things.",
        "netrc: a file of saved logins. Log: the program's diary. Environment "
        "variable: a setting given from outside the program.",
    ),
    "pydantic-partial-json": (
        "Pydantic checks that data has the right shape. A new way to check "
        "unfinished JSON.",
        "JSON: a common text format for data. Partial: not finished yet.",
    ),
    "uv-macos-directories": (
        "uv installs Python packages. This is about which folders it uses on a Mac.",
        "XDG: the Linux habit for folder places, such as ~/.cache. Cache: saved "
        "copies, to avoid downloading again.",
    ),
    "flask-env-deprecated": (
        "Flask builds websites in Python. How development mode is switched on.",
        "Debug mode: shows detailed errors while you build. Deprecated: still "
        "works, but will be removed later.",
    ),
    "flask-old-settings-removed": (
        "Flask again. Old features are removed.",
        "Signal: a 'something happened' message inside a program.",
    ),
    "flask-server-name": (
        "Flask again. Several updates, including one server setting.",
        "Host: the address a site answers on. Cookie: a small note the browser keeps.",
    ),
    "click-flag-defaults": (
        "Click builds command-line tools. Default values of options.",
        "Flag: an on/off option such as --verbose. Default: the value used when "
        "you give none.",
    ),
    "click-deprecated-classes": (
        "Click again. Some internal parts are renamed or retired.",
        "Class: a blueprint in code. Subclass: a blueprint built on another.",
    ),
    "pytest-warnings-now-errors": (
        "pytest runs tests. Some warnings now stop the run.",
        "Warning: a complaint, the program continues. Error: it stops. nose: an "
        "older test tool.",
    ),
    "pytest-collection-order": (
        "pytest again. How it finds and lists tests.",
        "Collection: finding the tests before running them.",
    ),
}


class Answer(BaseModel):
    case: str
    fact: str
    stale: bool | None


def items(directory: Path) -> list[dict]:
    order = {name: n for n, name in enumerate(HELP)}
    out = []
    for case in sorted(load_cases(directory), key=lambda c: order.get(c.id, 99)):
        about, words = HELP.get(case.id, ("", ""))
        notes = "\n\n".join(c.after for c in case.changes if not c.before)
        for fact in case.facts:
            edits = [
                c.after or "(removed)"
                for c in case.changes
                if c.before and cited_text_changed(fact, [c])
            ]
            out.append(
                {
                    "case": case.id,
                    "fact": fact.id,
                    "source": case.source,
                    "about": about,
                    "words": words,
                    "notes": notes,
                    "old": fact.cited,
                    "now": "\n\n".join(edits) if edits else None,
                    "text": fact.text,
                    "stale": fact.stale,
                }
            )
    return out


def create_app(directory: Path = DATA_DIR) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    # Stops another website from reaching this server under a different name.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])

    @app.get("/", response_class=HTMLResponse)
    def page() -> str:
        return PAGE.read_text(encoding="utf-8")

    @app.get("/api/items")
    def list_items() -> list[dict]:
        return items(directory)

    @app.post("/api/label")
    def save(answer: Answer, request: Request) -> dict:
        # A form on another website cannot send this content type unasked.
        if request.headers.get("content-type") != "application/json":
            raise HTTPException(415, "Send JSON")
        if not set_label(directory, answer.case, answer.fact, answer.stale):
            raise HTTPException(404, "No such statement")
        return {"saved": True}

    return app
