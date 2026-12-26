"""Answers spoken questions about the report ("What changed?", "Why?").

No model is asked: every answer is put together from saved rows, so Phantom can not say
anything that is not in the report, and it answers when the free limits are used up. It
only reads. Approving stays a click on the guide's page, because a misheard word must
never publish anything."""

import re
from collections.abc import Iterator

from app.services.guides import check_store, fix_store, night_store, release_store
from app.services.guides.examples import CLAIM, PART
from app.services.guides.packages import plain
from app.services.guides.problems import open_problems
from app.services.guides.read_back import CLOSED, MERGED, needs_user, trouble
from app.services.guides.rst import is_block, word_changes
from app.services.guides.second_look import needs_rewrite

MAX_SPOKEN = 300  # longer texts are shown, not read out
MAX_JOBS = 3  # in one summary

HELP = (
    "You can ask: what changed? Read the first problem. Why? Since which release? "
    "What is the fix? Or say: next."
)
ONLY_READING = (
    "I only read things out. Nothing is approved, changed or published by voice. "
    "Please read the text on the guide's page and press the button there."
)
NOTHING = "Nothing needs you right now."

# The first match counts.
INTENTS = [
    ("action", r"approve|accept|reject|dismiss|ignore|publish|delete|merge|apply"
               r"|send (it|this|that)"
               r"|(open|create|make) (a|the|this|that) .*pull request"),
    ("help", r"help|what can (i|you)|how does this work"),
    ("summary", r"how many|summary"),
    ("working", r"working|busy|in progress|are you doing"),
    ("since", r"since (when|which|what)|(which|what) (release|version)|when did"),
    ("why", r"why|proof|prove|evidence|source|how do you know|are you sure|says who"),
    ("fix", r"fix|fixes|correction|corrected|suggest\w*|solution|instead"
            r"|new (text|sentence)"),
    ("next", r"next|continue|go on|another|anything else"),
    ("problem", r"details?|one by one|read (it|them|that)|tell me more"),
    ("summary", r"chang\w*|new|news|wrong|outdated|out of date|stale|broken|report"
                r"|status|needs?|problems?|alarms?|updates?|happened|hello|hi"),
]  # fmt: skip
ORDER = ("first", "second", "third", "fourth", "fifth")
NUMBER = ("one", "two", "three", "four", "five")


def understand(question: str) -> tuple[str, int | None]:
    """(what is asked, which problem). "Why is the second one wrong?" -> ("why", 1)"""
    text = " ".join(re.findall(r"[a-z0-9.]+", re.sub(r"['’]", "", question.lower())))
    which = None
    if found := re.search(rf"\b({'|'.join(ORDER)})\b", text):
        which = ORDER.index(found[1])
    elif found := re.search(
        rf"\b(?:number|problem|alarm) ([1-5]|{'|'.join(NUMBER)})\b", text
    ):
        word = found[1]
        which = int(word) - 1 if word.isdigit() else NUMBER.index(word)
    for intent, pattern in INTENTS:
        if re.search(rf"\b(?:{pattern})\b", text):
            # "What is wrong with the first one?" is about that one, not a summary.
            if intent == "summary" and which is not None:
                return "problem", which
            return intent, which
    return ("problem" if which is not None else "help"), which


# ---------- how it sounds ----------


def speakable(text: str | None) -> str | None:
    """The text without markup. None if it is code or too long to listen to."""
    if is_block(text or ""):
        return None
    text = (text or "").strip()
    if not text or "```" in text or ">>>" in text or text.startswith((CLAIM, PART)):
        return None
    if sum(bool(line.strip()) for line in text.splitlines()) > 4:
        return None
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", text)  # [text](link)
    text = re.sub(r":[\w:]+:(?=`)", "", text)  # :meth:`name`
    text = re.sub(r"https?://\S+", "a link", text)
    text = re.sub(r"[`*]+|^#+\s*", "", text, flags=re.MULTILINE)
    text = " ".join(text.split())
    return text if 0 < len(text) <= MAX_SPOKEN else None


def _said(before: str, text: str | None, name: str) -> str:
    spoken = speakable(text)
    if not spoken:
        return f"{name} is on the screen."
    end = "" if spoken[-1] in ".!?" else "."
    return f"{before}: {spoken}{end}"


def _many(count: int, one: str, more: str) -> str:
    return f"{count} {one if count == 1 else more}"


def _guide(job: dict) -> str:
    return (job.get("documents") or {}).get("filename") or "a guide"


def _release(job: dict) -> str:
    """What the guide was checked against."""
    if job.get("by_hand"):
        return job["new_release"]
    return f"{plain(job['package'])} {job['new_release']}"


# ---------- the report ----------


def _by_hand(jobs: list[dict], user_id: str) -> list[dict]:
    """The checks that the user started, in the form of a job. Without them, Phantom
    said that nothing needs the user while the home page showed wrong sentences."""
    known = {j["check_id"] for j in jobs}
    checks: dict[str, list[dict]] = {}
    for problem in open_problems(user_id):
        if problem["check_id"] not in known:
            checks.setdefault(problem["check_id"], []).append(problem)
    found = []
    for check_id, rows in checks.items():
        check = rows[0]["guide_checks"]
        # As on the home page: what waits in a pull request does not need the user here.
        left = [r for r in rows if needs_user(r["fix"])]
        verdicts = [r["verdict"] for r in left]
        found.append(
            {
                "id": check_id,
                "by_hand": True,
                # "First problem" means one that the user can do something about.
                "rows": sorted(rows, key=lambda r: not needs_user(r["fix"])),
                "document_id": check["document_id"],
                "check_id": check_id,
                "new_release": check["title"],
                "status": "done",
                "note": None,
                "read_at": None,
                "documents": check["documents"],
                "summary": {
                    "wrong": verdicts.count("wrong"),
                    "unsure": verdicts.count("unsure"),
                    "confirmed": sum(
                        (r["test"] or {}).get("outcome") == "changed" for r in left
                    ),
                    "fixes": sum(
                        (r["fix"] or {}).get("status") == "ready" for r in left
                    ),
                },
            }
        )
    return found


def _alarms(job: dict) -> int:
    summary = job["summary"] or {}
    return summary.get("wrong", 0) + summary.get("unsure", 0)


def _open(jobs: list[dict]) -> list[dict]:
    return [j for j in jobs if j["status"] in ("waiting", "working")]


def _needs_you(jobs: list[dict]) -> list[dict]:
    """The same rule as on the report page."""
    return [
        j
        for j in jobs
        if not j["read_at"]
        and (j["status"] == "failed" or (j["status"] == "done" and _alarms(j)))
    ]


def _named(jobs: list[dict], question: str) -> list[dict]:
    """The jobs whose package or file is named in the question."""
    text = question.lower()

    def said(name: str) -> bool:
        return bool(re.search(rf"(?<![\w-]){re.escape(name.lower())}(?![\w-])", text))

    return [
        j
        for j in jobs
        if said(_guide(j)) or (not j.get("by_hand") and said(plain(j["package"])))
    ]


def _job_line(job: dict) -> str:
    until = "checked against" if job.get("by_hand") else "up to"
    where = f"In {_guide(job)}, {until} {_release(job)}"
    if job["status"] == "failed":
        note = speakable(job["note"]) or "It stopped early."
        return f"{where}, the work stopped. {note}"
    if job["status"] != "done":
        return f"{where}, the work is not finished yet."
    s = job["summary"] or {}
    checked = _many(s.get("checked", 0), "statement", "statements")
    if _alarms(job):
        parts = []
        if s.get("wrong"):
            parts.append(_many(s["wrong"], "statement is", "statements are") + " wrong")
        if s.get("unsure"):
            parts.append(
                _many(s["unsure"], "statement needs", "statements need") + " a look"
            )
        of = f", of {s['checked']} checked" if s.get("checked") else ""
        line = f"{where}: {' and '.join(parts)}{of}."
        line += f" {s.get('confirmed', 0)} confirmed by a test."
        if s.get("fixes"):
            line += f" {_many(s['fixes'], 'fix is', 'fixes are')} ready to read."
    elif job.get("by_hand"):
        line = f"{where}: every correction is in a pull request."
    else:
        line = f"{where}: {checked} checked, no problem found."
    if job.get("without_note"):
        line += (
            f" {job['without_note']} of {_many(job['releases'], 'release', 'releases')}"
            " had no note, so what they changed was not checked."
        )
    return line


def _progress(jobs: list[dict]) -> str:
    working = _open(jobs)
    if not working:
        return "I am not working on anything right now."
    return f"I am still working on {_many(len(working), 'guide', 'guides')}."


def _summary(jobs: list[dict], question: str) -> str:
    if not jobs:
        return (
            "I have nothing to report yet. Open a guide and choose a package to watch, "
            "then I can tell you what changed."
        )
    if named := _named(jobs, question):
        return " ".join(_job_line(j) for j in named[:MAX_JOBS])
    waiting = _needs_you(jobs)
    if waiting:
        lines = [_many(len(waiting), "report needs", "reports need") + " you."]
        lines += [_job_line(j) for j in waiting[:MAX_JOBS]]
        if len(waiting) > MAX_JOBS:
            lines.append(f"{len(waiting) - MAX_JOBS} more are on the home page.")
        if any(j["status"] == "done" for j in waiting):
            lines.append("Say: first problem, to hear them one by one.")
    else:
        lines = [NOTHING]
        done = [j for j in jobs if j["status"] == "done" and not _alarms(j)]
        if done:
            lines.append(_job_line(done[0]))
    if _open(jobs):
        lines.append(_progress(jobs))
    return " ".join(lines)


# ---------- one problem ----------


def _rank(problem: dict) -> int:
    outcome = (problem["test"] or {}).get("outcome")
    if outcome == "changed":
        return 0
    if outcome == "still_true":
        return 3
    return 1 if problem["verdict"] == "wrong" else 2


def _problems(job: dict, user_id: str) -> list[dict]:
    """The alarms of one job, the surest first."""
    if job.get("by_hand"):
        return [r | {"job": job} for r in job["rows"]]
    check_id = job["check_id"]
    if job["status"] != "done" or not check_id or not _alarms(job):
        return []
    found = [
        r
        for r in check_store.list_results(check_id, user_id)
        if check_store.is_alarm(r)
    ]
    if not found:
        return []
    run = release_store.get_run(check_id, user_id)
    tests = release_store.list_tests(run["id"], user_id) if run else []
    fixes = fix_store.list_for_check(check_id, user_id)
    by_test = {t["statement_id"]: t for t in tests}
    by_fix = {f["statement_id"]: f for f in fixes}
    rows = [
        r
        | {
            "job": job,
            "test": by_test.get(r["statement_id"]),
            "fix": by_fix.get(r["statement_id"]),
        }
        for r in found
    ]
    return sorted(rows, key=lambda r: (not needs_user(r["fix"]), _rank(r)))


def _walk(jobs: list[dict], user_id: str) -> Iterator[dict]:
    """Loads one job at a time, because someone is waiting for the answer."""
    for job in jobs:
        yield from _problems(job, user_id)


def _find(jobs: list[dict], item: dict | None, user_id: str) -> dict | None:
    """The problem that was talked about. Only the user's own jobs are searched."""
    if not item:
        return None
    own = [j for j in jobs if j["id"] == item["job_id"]]
    return next(
        (p for p in _walk(own, user_id) if p["statement_id"] == item["statement_id"]),
        None,
    )


def _next(jobs: list[dict], current: dict | None, user_id: str) -> dict | None:
    waiting = _needs_you(jobs)
    if not current:
        return next(_walk(waiting, user_id), None)
    ids = [j["id"] for j in jobs]
    start = ids.index(current["job"]["id"])
    later = [j for j in waiting if ids.index(j["id"]) > start]
    seen = False
    for problem in _walk([current["job"], *later], user_id):
        if seen:
            return problem
        seen = problem["statement_id"] == current["statement_id"]
    return None


def _tested(problem: dict) -> str:
    test = problem["test"] or {}
    if test.get("outcome") == "changed":
        text = (
            f"A test agrees: it was right in {test['last_true']} and is wrong since "
            f"{test['first_wrong']}."
        )
        if test.get("unclear_between"):
            count = _many(test["unclear_between"], "release", "releases")
            text += f" {count} in between gave no clear answer."
        return text
    if test.get("outcome") == "still_true":
        return (
            "This may be a false alarm: in a test, the newer release still behaved "
            "the old way."
        )
    return "No test confirmed this."


def _say_problem(problem: dict) -> str:
    doubt = (
        "I think it is wrong now."
        if problem["verdict"] == "wrong"
        else "I am not sure that it is still right."
    )
    fix = problem["fix"] or {}
    more = {
        "ready": " A corrected text is ready. Ask: what is the fix?",
        "opened": " A draft pull request is already open.",
    }.get(fix.get("status"), "")
    if more and fix["note"] in (MERGED, CLOSED):
        more = f" {fix['note']}."
    guide = _guide(problem["job"])
    text = (problem["statements"] or {}).get("content")
    said = _said(f"{guide} says", text, f"The sentence from {guide}")
    return f"{said} {doubt} {_tested(problem)}{more}"


def _say_why(problem: dict) -> str:
    job = problem["job"]
    if not problem["quote"]:
        before = "I have no line of the release notes for this. My reason is"
        return _said(before, problem["reason"], "My reason")
    note = f"The release notes up to {_release(job)} say"
    if job.get("by_hand"):
        note = f"The text about {_release(job)} says"
    said = _said(note, problem["quote"], "The line of the release notes")
    return f"{said} {_tested(problem)}"


def _say_since(problem: dict) -> str:
    if (problem["test"] or {}).get("outcome") in ("changed", "still_true"):
        return _tested(problem)
    job = problem["job"]
    if job.get("by_hand"):
        return f"I can not name the release. {_tested(problem)}"
    return (
        f"I can not name the release. {_tested(problem)} It is about the releases "
        f"after {plain(job['package'])} {job['old_release']}, "
        f"up to {job['new_release']}."
    )


def _say_fix(problem: dict) -> str:
    fix = problem["fix"]
    if not fix:
        return "There is no fix yet. You can ask for one on the guide's page."
    if fix["status"] in ("writing", "opening"):
        return "I am still working on this fix."
    if fix["status"] == "opened":
        if fix["note"] in (MERGED, CLOSED):
            return f"The fix was approved. {fix['note']}."
        said = "The fix was approved, and a draft pull request is open."
        if wrong := trouble(fix["note"]):
            return f"{said} But do not merge it. {speakable(wrong)}."
        return said
    if fix["status"] == "rejected":
        return "You rejected this fix. You can ask for a new one on the guide's page."
    if fix["status"] == "failed":
        note = speakable(fix["note"]) or "It stopped early"
        said = f"I could not write a fix. {note.rstrip('.')}."
        return (
            f"{said} This one needs a rewrite by you." if needs_rewrite(fix) else said
        )
    tested = (
        "A test passed, but it can miss mistakes."
        if fix["test_outcome"] == "passed"
        else "No test confirmed the new text."
    )
    warning = f" {fix['note'].rstrip('.')}." if fix["note"] else ""
    said = _said("The corrected text is", fix["new_text"], "The corrected text")
    if needs_rewrite(fix):
        return f"{said} {tested}{warning} It is only a draft. Please rewrite it."
    return f"{said} {tested}{warning} Please read it before you approve it."


SAY = {
    "problem": _say_problem,
    "next": _say_problem,
    "why": _say_why,
    "since": _say_since,
    "fix": _say_fix,
}


def _shown(problem: dict) -> dict:
    """The saved evidence, to be shown next to what is said."""
    fix, statement = problem["fix"], problem["statements"] or {}
    has_text = fix and fix["new_text"] and fix["status"] in ("ready", "opened")
    return {
        "document_id": problem["job"]["document_id"],
        "check_id": problem["job"]["check_id"],
        "filename": _guide(problem["job"]),
        "statement": statement.get("content"),
        "cited": statement.get("cited"),
        "quote": problem["quote"],
        "reason": problem["reason"],
        "test": problem["test"],
        "words": word_changes(fix["old_text"], fix["new_text"]) if has_text else None,
        "pr_url": fix["pr_url"] if fix else None,
    }


def answer(question: str, item: dict | None, user_id: str) -> dict:
    """{say, item, shown}. `item` is the problem the talk is about, and is sent back
    with the next question, so that "Why?" is understood."""
    intent, which = understand(question)
    same = {"item": item, "shown": None}
    if intent == "action":
        return same | {"say": ONLY_READING}
    if intent == "help":
        return same | {"say": HELP}
    jobs = night_store.list_jobs(user_id)
    jobs = [*jobs, *_by_hand(jobs, user_id)]
    if intent == "summary":
        return {"say": _summary(jobs, question), "item": None, "shown": None}
    if intent == "working":
        return same | {"say": _progress(jobs)}

    current = _find(jobs, item, user_id)
    if which is not None:
        found = list(_walk(_needs_you(jobs), user_id))
        problem = found[which] if which < len(found) else None
        missing = (
            "There is only one problem."
            if len(found) == 1
            else f"There are only {len(found)} problems."
        )
        if not found:
            missing = NOTHING
    elif intent == "next":
        problem = _next(jobs, current, user_id)
        missing = "That was the last one." if current else NOTHING
    else:
        problem = current or _next(jobs, None, user_id)
        missing = NOTHING
    if not problem:
        return same | {"say": missing}
    return {
        "say": SAY[intent](problem),
        "item": {
            "job_id": problem["job"]["id"],
            "statement_id": problem["statement_id"],
        },
        "shown": _shown(problem),
    }
