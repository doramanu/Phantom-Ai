"""Database access for fixes (service-role client, so every function that reads for a
user filters on user_id)."""

from datetime import UTC, datetime

from app.services.guides.check_store import CheckRunning, _write
from app.services.guides.read_back import CLOSED
from app.services.guides.second_look import STOPPED
from app.services.guides.store import _stuck_before, _table

FIELDS = (
    "id, check_id, statement_id, user_id, old_text, new_text, status, note, "
    "test_outcome, repo, path, pr_url"
)


def list_for_check(check_id: str, user_id: str) -> list[dict]:
    """A fix whose job died (a restart) is shown as failed, so it can be tried again."""
    rows = (
        _table("guide_fixes")
        .select(FIELDS + ", started_at")
        .eq("check_id", check_id)
        .eq("user_id", user_id)
        .execute()
        .data
    )
    limit = datetime.fromisoformat(_stuck_before())
    for row in rows:
        started = datetime.fromisoformat(row.pop("started_at"))
        if row["status"] == "writing" and started < limit:
            row |= {"status": "failed", "note": STOPPED}
    return rows


def get(fix_id: str, user_id: str) -> dict | None:
    rows = (
        _table("guide_fixes")
        .select(FIELDS)
        .eq("id", fix_id)
        .eq("user_id", user_id)
        .execute()
        .data
    )
    return rows[0] if rows else None


def replace(check_id: str, statement_id: str, user_id: str, old: str) -> dict | None:
    """A new fix in place of a finished one, or of one whose pull request was closed.
    None if one is busy or in a pull request."""
    (
        _table("guide_fixes")
        .delete()
        .eq("check_id", check_id)
        .eq("statement_id", statement_id)
        .eq("user_id", user_id)
        .or_(
            "status.in.(ready,rejected,failed),"
            f'and(status.eq.opened,note.eq."{CLOSED}"),'
            f'and(status.eq.writing,started_at.lt."{_stuck_before()}")'
        )
        .execute()
    )
    row = {
        "check_id": check_id,
        "statement_id": statement_id,
        "user_id": user_id,
        "old_text": old,
    }
    try:
        return _write(_table("guide_fixes").insert(row))[0]
    except CheckRunning:
        return None


def update(fix_id: str, **fields) -> None:
    """Also used to show that the job is still alive."""
    fields["started_at"] = datetime.now(UTC).isoformat()
    _table("guide_fixes").update(fields).eq("id", fix_id).execute()


def move(fix_id: str, user_id: str, allowed: str, **fields) -> bool:
    """Changes the fix only if its status is `allowed` (or it is a dead "opening" one
    when opening): the database makes this happen at most once."""
    fields["started_at"] = datetime.now(UTC).isoformat()
    query = _table("guide_fixes").update(fields).eq("id", fix_id).eq("user_id", user_id)
    if fields.get("status") == "opening":
        query = query.or_(
            f"status.eq.{allowed},"
            f'and(status.eq.opening,started_at.lt."{_stuck_before()}")'
        )
    else:
        query = query.eq("status", allowed)
    return bool(query.execute().data)
