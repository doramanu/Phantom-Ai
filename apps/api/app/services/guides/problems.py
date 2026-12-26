"""What is known to be outdated in the guides, for the home page and other programs.

Only saved rows are read and no model is asked. A sentence that was changed since the
check is left out, because the check says nothing about the new one."""

from app.core.config import settings
from app.services.guides.check_store import is_alarm
from app.services.guides.read_back import in_review, needs_user, trouble
from app.services.guides.rst import word_changes
from app.services.guides.store import _table
from app.services.rag import store as documents

PAGE = 1000  # the most rows the database gives at once
MAX_PAGES = 20
MAX_CARDS = 20  # on the home page


def _own(
    table: str, fields: str, user_id: str, unlike: tuple[str, str] | None = None
) -> list[dict]:
    """All rows of this user, the newest first. `unlike` leaves some out."""
    # Rows saved together have the same time. A second order keeps the pages apart.
    second = "statement_id" if "statement_id" in fields else "document_id"
    rows: list[dict] = []
    for page in range(MAX_PAGES):
        query = _table(table).select(fields).eq("user_id", user_id)
        if unlike:
            query = query.neq(*unlike)
        query = query.order("created_at", desc=True).order(second)
        found = query.range(page * PAGE, (page + 1) * PAGE - 1).execute().data
        rows += found
        if len(found) < PAGE:
            break
    return rows


def link(document_id: str) -> str:
    return f"{settings.CORS_ORIGINS[0].rstrip('/')}/documents/{document_id}"


def _still_there(result: dict) -> bool:
    document = result["guide_checks"]["documents"]
    version = document["current_version"]
    # A new version may not have been compared yet.
    compared = min(version, document["statements_followed"] or version)
    return result["statements"]["last_version"] >= compared


def _sure(problem: dict) -> int:
    """0 is the surest."""
    outcome = (problem["test"] or {}).get("outcome")
    if outcome == "changed":
        return 0
    if outcome == "still_true":
        return 3
    return 1 if problem["verdict"] == "wrong" else 2


def open_problems(user_id: str) -> list[dict]:
    """One row per outdated sentence, the surest first."""
    results = [
        r
        for r in _own(
            "guide_check_results",
            "check_id, statement_id, verdict, quote, reason, dismissed_at, "
            "statements(content, cited, page, last_version), "
            "guide_checks(document_id, title, "
            "documents(filename, current_version, statements_followed))",
            user_id,
            ("verdict", "true"),
        )
        if _still_there(r) and is_alarm(r)
    ]
    if not results:
        return []
    tests = {
        (t["guide_release_runs"]["check_id"], t["statement_id"]): t
        for t in _own(
            "guide_release_tests",
            "statement_id, outcome, last_true, first_wrong, "
            "guide_release_runs(check_id)",
            user_id,
        )
    }
    fixes = {
        (f["check_id"], f["statement_id"]): f
        for f in _own(
            "guide_fixes",
            "check_id, statement_id, status, old_text, new_text, note, test_outcome, "
            "pr_url",
            user_id,
        )
    }
    best: dict[str, dict] = {}
    for r in results:  # the newest first, so it wins when two are equally sure
        key = (r["check_id"], r["statement_id"])
        problem = r | {"test": tests.get(key), "fix": fixes.get(key)}
        known = best.get(r["statement_id"])
        if not known or _sure(problem) < _sure(known):
            best[r["statement_id"]] = problem
    return sorted(best.values(), key=_sure)


def track_record(user_id: str) -> dict:
    """How often alarms were right, as far as the user decided. Right: its correction
    was approved. False: marked as a false alarm. All others are not counted."""
    fields = "check_id, statement_id, "
    alarms = _own(
        "guide_check_results", fields + "dismissed_at", user_id, ("verdict", "true")
    )
    fixes = _own("guide_fixes", fields + "status, note", user_id)
    key = lambda row: (row["check_id"], row["statement_id"])  # noqa: E731
    false = {key(a) for a in alarms if a.get("dismissed_at")}
    right = {key(f) for f in fixes if not needs_user(f)} - false
    return {"right": len(right), "false": len(false)}


def _tested(test: dict | None) -> str:
    outcome = (test or {}).get("outcome")
    if outcome == "changed":
        return (
            f"A test confirmed it: right in {test['last_true']}, "
            f"wrong since {test['first_wrong']}."
        )
    if outcome == "still_true":
        return "Maybe a false alarm: in a test the newer release behaved the old way."
    return "No test confirmed it."


def _fix(fix: dict | None) -> dict | None:
    if not fix or not fix["new_text"] or fix["status"] not in ("ready", "opened"):
        return None
    opened = fix["status"] == "opened"
    return {
        "text": fix["new_text"],
        "state": "approved by the user" if opened else "a suggestion, not approved yet",
        "warning": trouble(fix["note"]) if opened else fix["note"],
        "pull_request": fix["pr_url"],
    }


def explain(problem: dict) -> dict:
    """The problem in words that another program or its model understands."""
    statement, check = problem["statements"], problem["guide_checks"]
    return {
        "guide": check["documents"]["filename"],
        "sentence": statement["cited"],
        "claim": statement["content"],
        "judgement": "wrong" if problem["verdict"] == "wrong" else "not sure",
        "checked_against": check["title"],
        "release_note": problem["quote"],
        "reason": problem["reason"],
        "test": _tested(problem["test"]),
        "corrected_text": _fix(problem["fix"]),
        "link": link(check["document_id"]),
    }


def list_guides(user_id: str, found: list[dict] | None = None) -> list[dict]:
    """Every guide, what it was checked against, and how many problems are open.
    `found`: the open problems, if they were already read."""
    counts: dict[str, int] = {}
    for problem in open_problems(user_id) if found is None else found:
        document_id = problem["guide_checks"]["document_id"]
        counts[document_id] = counts.get(document_id, 0) + 1
    checks: dict[str, dict] = {}
    for check in _own(
        "guide_checks", "document_id, title, status, created_at", user_id
    ):
        if check["status"] == "ready":
            checks.setdefault(check["document_id"], check)
    watches = {
        w["document_id"]: w
        for w in _own("guide_watches", "document_id, package", user_id)
    }
    guides = []
    for document in documents.list_documents(user_id):
        check = checks.get(document["id"])
        guides.append(
            {
                "id": document["id"],
                "name": document["filename"],
                "watched_package": watches.get(document["id"], {}).get("package"),
                "last_check": check
                and {"against": check["title"], "on": check["created_at"][:10]},
                "open_problems": counts.get(document["id"], 0),
                "link": link(document["id"]),
            }
        )
    return guides


def _flat(text: str) -> str:
    return " ".join(text.split())


def warnings_for(document_id: str, text: str, problems: list[dict]) -> dict:
    """Which known problems are inside this text, and how many are elsewhere."""
    own = [p for p in problems if p["guide_checks"]["document_id"] == document_id]
    inside = [p for p in own if _flat(p["statements"]["cited"]) in _flat(text)]
    return {
        "outdated": [explain(p) for p in inside],
        "problems_elsewhere_in_this_guide": len(own) - len(inside),
    }


# ---------- the home page ----------


def _card(problem: dict) -> dict:
    check, fix = problem["guide_checks"], problem["fix"]
    has_text = fix and fix["new_text"] and fix["status"] in ("ready", "opening")
    words = word_changes(fix["old_text"], fix["new_text"]) if has_text else None
    return {
        "id": problem["statement_id"],
        "document_id": check["document_id"],
        "check_id": problem["check_id"],
        "guide": check["documents"]["filename"],
        "sentence": problem["statements"]["cited"],
        "verdict": problem["verdict"],
        "against": check["title"],
        "quote": problem["quote"],
        "reason": problem["reason"],
        "test": problem["test"]
        and {k: problem["test"][k] for k in ("outcome", "last_true", "first_wrong")},
        "words": words,
    }


def overview(user_id: str) -> dict:
    """What needs the user now. Reports that were marked as read are left out, as on the
    report page, and so is what already waits in a pull request."""
    found = open_problems(user_id)
    # All of them, not only the newest: an old mark still counts.
    jobs = _own(
        "night_jobs",
        "id, document_id, check_id, package, new_release, note, status, read_at, "
        "documents(filename)",
        user_id,
    )
    read = {j["check_id"] for j in jobs if j["read_at"]}
    unread = [p for p in found if p["check_id"] not in read]
    needs_you = [p for p in unread if needs_user(p["fix"])]
    looks = _own("guide_watches", "looked_at", user_id)
    return {
        "problems": [_card(p) for p in needs_you[:MAX_CARDS]],
        "count": len(needs_you),
        "wrong": sum(p["verdict"] == "wrong" for p in needs_you),
        "in_review": [
            {
                "guide": p["guide_checks"]["documents"]["filename"],
                "url": url,
                "trouble": trouble(p["fix"]["note"]),
            }
            for p in unread
            if in_review(p["fix"]) and (url := p["fix"]["pr_url"])
        ],
        "guides": list_guides(user_id, found),
        "working": sum(j["status"] in ("waiting", "working") for j in jobs),
        "stopped": [
            {"id": j["id"], "guide": (j["documents"] or {}).get("filename")}
            | {k: j[k] for k in ("document_id", "package", "new_release", "note")}
            for j in jobs
            if j["status"] == "failed" and not j["read_at"]
        ],
        "looked_at": max(
            (w["looked_at"] for w in looks if w["looked_at"]), default=None
        ),
        "by_itself": settings.NIGHT_WORK,
    }
