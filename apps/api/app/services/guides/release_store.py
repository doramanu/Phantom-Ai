"""Database access for release runs (service-role client, so every function that reads
for a user filters on user_id)."""

from datetime import UTC, datetime

from app.services.guides.check_store import CheckRunning, _write
from app.services.guides.store import _stuck_before, _table, stopped_if_dead

RUN_FIELDS = (
    "id, package, old_release, new_release, status, note, created_at, started_at"
)
STOPPED = "Stopped early. Continue to finish."
TEST_FIELDS = (
    "statement_id, code, outcome, last_true, first_wrong, unclear_between, why"
)


def get_run(check_id: str, user_id: str) -> dict | None:
    rows = (
        _table("guide_release_runs")
        .select(RUN_FIELDS)
        .eq("check_id", check_id)
        .eq("user_id", user_id)
        .execute()
        .data
    )
    return stopped_if_dead(rows[0], STOPPED) if rows else None


def replace_run(
    check_id: str, user_id: str, package: str, old: str, new: str
) -> dict | None:
    """Starts a new run in place of a finished one. None if one is still running."""
    (
        _table("guide_release_runs")
        .delete()
        .eq("check_id", check_id)
        .eq("user_id", user_id)
        .or_(f'status.neq.working,started_at.lt."{_stuck_before()}"')
        .execute()
    )
    row = {
        "check_id": check_id,
        "user_id": user_id,
        "package": package,
        "old_release": old,
        "new_release": new,
    }
    try:
        return _write(_table("guide_release_runs").insert(row))[0]
    except CheckRunning:
        return None


def claim_run(run_id: str, user_id: str) -> bool:
    """Starts a stopped run again. False if it is still running."""
    now = datetime.now(UTC).isoformat()
    claimed = (
        _table("guide_release_runs")
        .update({"status": "working", "note": None, "started_at": now})
        .eq("id", run_id)
        .eq("user_id", user_id)
        .or_(f'status.neq.working,started_at.lt."{_stuck_before()}"')
        .execute()
        .data
    )
    return bool(claimed)


def update_run(run_id: str, **fields) -> None:
    _table("guide_release_runs").update(fields).eq("id", run_id).execute()


def still_working(run_id: str) -> None:
    update_run(run_id, started_at=datetime.now(UTC).isoformat())


def list_tests(run_id: str, user_id: str) -> list[dict]:
    return (
        _table("guide_release_tests")
        .select(TEST_FIELDS)
        .eq("run_id", run_id)
        .eq("user_id", user_id)
        .order("created_at")
        .execute()
        .data
    )


def save_test(run_id: str, user_id: str, statement_id: str, **fields) -> None:
    row = {
        "run_id": run_id,
        "user_id": user_id,
        "statement_id": statement_id,
        **fields,
    }
    _table("guide_release_tests").upsert(
        row, on_conflict="run_id,statement_id"
    ).execute()
