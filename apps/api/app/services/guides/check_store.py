"""Database access for checks of a guide against a change (service-role client, so
every function that reads for a user filters on user_id)."""

from datetime import UTC, datetime

from postgrest.exceptions import APIError

from app.services.guides.store import (
    UNIQUE_VIOLATION,
    _stuck_before,
    _table,
    stopped_if_dead,
)

CHECK_FIELDS = "id, title, source, version, status, note, created_at, started_at"
STOPPED = "Stopped early. Continue to finish."
STOPPED_BY_USER = "You stopped this. Continue to finish."


class CheckRunning(Exception):
    """The database allows one running check per document."""


def _write(query):
    try:
        return query.execute().data
    except APIError as exc:
        if exc.code == UNIQUE_VIOLATION:
            raise CheckRunning from None
        raise


def list_checks(document_id: str, user_id: str) -> list[dict]:
    rows = (
        _table("guide_checks")
        .select(CHECK_FIELDS)
        .eq("document_id", document_id)
        .eq("user_id", user_id)
        .order("created_at", desc=True)
        .execute()
        .data
    )
    return [stopped_if_dead(r, STOPPED) for r in rows]


def create_check(
    document_id: str,
    user_id: str,
    version: int,
    title: str,
    source: str,
    text: str,
    check_id: str | None = None,
) -> dict:
    row = {
        "document_id": document_id,
        "user_id": user_id,
        "version": version,
        "title": title,
        "source": source,
        "change_text": text,
    }
    if check_id:
        row["id"] = check_id
    # One whose server died still counts as running for the database.
    (
        _table("guide_checks")
        .update({"status": "failed", "note": STOPPED})
        .eq("document_id", document_id)
        .eq("status", "working")
        .lt("started_at", _stuck_before())
        .execute()
    )
    return _write(_table("guide_checks").insert(row))[0]


def get_check(check_id: str, document_id: str, user_id: str) -> dict | None:
    rows = (
        _table("guide_checks")
        .select(CHECK_FIELDS + ", change_text")
        .eq("id", check_id)
        .eq("document_id", document_id)
        .eq("user_id", user_id)
        .execute()
        .data
    )
    return stopped_if_dead(rows[0], STOPPED) if rows else None


def claim_check(check_id: str, user_id: str) -> bool:
    """Starts a stopped check again. False if a check is still running."""
    fields = {
        "status": "working",
        "note": None,
        "started_at": datetime.now(UTC).isoformat(),
    }
    query = (
        _table("guide_checks")
        .update(fields)
        .eq("id", check_id)
        .eq("user_id", user_id)
        .or_(f'status.neq.working,started_at.lt."{_stuck_before()}"')
    )
    try:
        return bool(_write(query))
    except CheckRunning:
        return False


def stop_check(check_id: str, user_id: str) -> bool:
    """What was already judged is kept. False if the check is not running."""
    stopped = (
        _table("guide_checks")
        .update({"status": "failed", "note": STOPPED_BY_USER})
        .eq("id", check_id)
        .eq("user_id", user_id)
        .eq("status", "working")
        .execute()
        .data
    )
    return bool(stopped)


def running_since(check_id: str, user_id: str) -> str | None:
    """The time that marks the current run of a check. None if it is not running."""
    rows = (
        _table("guide_checks")
        .select("started_at")
        .eq("id", check_id)
        .eq("user_id", user_id)
        .eq("status", "working")
        .execute()
        .data
    )
    return rows[0]["started_at"] if rows else None


def update_run(check_id: str, since: str, **fields) -> str | None:
    """Changes a check only if it is still in the run that `since` marks, and returns
    the new mark. None if it was stopped, deleted, or started again by another job."""
    fields["started_at"] = datetime.now(UTC).isoformat()
    rows = (
        _table("guide_checks")
        .update(fields)
        .eq("id", check_id)
        .eq("status", "working")
        .eq("started_at", since)
        .execute()
        .data
    )
    return rows[0]["started_at"] if rows else None


def delete_check(check_id: str, document_id: str, user_id: str) -> bool:
    deleted = (
        _table("guide_checks")
        .delete()
        .eq("id", check_id)
        .eq("document_id", document_id)
        .eq("user_id", user_id)
        .execute()
        .data
    )
    return bool(deleted)


def list_results(check_id: str, user_id: str) -> list[dict]:
    """Each verdict with its statement, so old and new evidence are together."""
    return (
        _table("guide_check_results")
        .select(
            "statement_id, verdict, quote, reason, dismissed_at, "
            "statements(content, cited, page)"
        )
        .eq("check_id", check_id)
        .eq("user_id", user_id)
        .order("created_at")
        .execute()
        .data
    )


def is_alarm(result: dict) -> bool:
    """False if nothing was found, or if the user said that the alarm was false."""
    return result["verdict"] != "true" and not result.get("dismissed_at")


def dismiss(check_id: str, user_id: str, statement_id: str, dismissed: bool) -> None:
    """The alarm itself is kept, so this can be undone."""
    now = datetime.now(UTC).isoformat() if dismissed else None
    update_result(check_id, user_id, statement_id, dismissed_at=now)


def save_results(check_id: str, user_id: str, rows: list[dict]) -> None:
    owned = [{"check_id": check_id, "user_id": user_id, **r} for r in rows]
    _table("guide_check_results").insert(owned).execute()


def update_result(check_id: str, user_id: str, statement_id: str, **fields) -> None:
    (
        _table("guide_check_results")
        .update(fields)
        .eq("check_id", check_id)
        .eq("user_id", user_id)
        .eq("statement_id", statement_id)
        .execute()
    )
