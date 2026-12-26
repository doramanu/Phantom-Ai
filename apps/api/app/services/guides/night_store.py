"""Database access for watched packages and the saved list of night work
(service-role client, so every function that reads for a user filters on user_id)."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from app.services.guides.store import _table

LEASE = timedelta(minutes=5)
WATCH_FIELDS = "document_id, user_id, package, last_release, looked_at, note"
REPORT_FIELDS = (
    "id, document_id, package, old_release, new_release, check_id, stage, status, "
    "run_after, note, summary, releases, without_note, finished_at, read_at, "
    "created_at, documents(filename)"
)


class LostJob(Exception):
    """Another worker has taken this job over."""


def _now() -> datetime:
    return datetime.now(UTC)


# ---------- watched packages ----------


def get_watch(document_id: str, user_id: str) -> dict | None:
    rows = (
        _table("guide_watches")
        .select(WATCH_FIELDS)
        .eq("document_id", document_id)
        .eq("user_id", user_id)
        .execute()
        .data
    )
    return rows[0] if rows else None


def _drop_waiting(document_id: str, user_id: str) -> None:
    (
        _table("night_jobs")
        .delete()
        .eq("document_id", document_id)
        .eq("user_id", user_id)
        .eq("status", "waiting")
        .execute()
    )


def save_watch(document_id: str, user_id: str, package: str, release: str) -> None:
    """Starts over from this release. Work that has not started may be about another
    package; what is still needed is found again."""
    _drop_waiting(document_id, user_id)
    row = {
        "document_id": document_id,
        "user_id": user_id,
        "package": package,
        "last_release": release,
        "next_look_at": _now().isoformat(),
        "looked_at": None,
        "note": None,
    }
    _table("guide_watches").upsert(row, on_conflict="document_id").execute()


def update_watch(document_id: str, **fields) -> None:
    _table("guide_watches").update(fields).eq("document_id", document_id).execute()


def delete_watch(document_id: str, user_id: str) -> bool:
    """Also drops work that has not started; finished work stays in the report."""
    _drop_waiting(document_id, user_id)
    deleted = (
        _table("guide_watches")
        .delete()
        .eq("document_id", document_id)
        .eq("user_id", user_id)
        .execute()
        .data
    )
    return bool(deleted)


def due_watches(document_id: str | None = None) -> list[dict]:
    query = _table("guide_watches").select(WATCH_FIELDS)
    if document_id:
        query = query.eq("document_id", document_id)
    else:
        query = query.lte("next_look_at", _now().isoformat())
    return query.order("next_look_at").limit(50).execute().data


# ---------- the list of work ----------


def add_job(
    watch: dict, new_release: str, change_text: str, releases: int, without_note: int
) -> None:
    """Adding the same release again changes nothing, unless the user started over or
    it was another package: then the finished work makes room."""
    row = {
        "document_id": watch["document_id"],
        "user_id": watch["user_id"],
        "package": watch["package"],
        "old_release": watch["last_release"],
        "new_release": new_release,
        "change_text": change_text,
        "releases": releases,
        "without_note": without_note,
        # Our clock, not the database's: if that one is a little ahead, claim_job would
        # not find the new job.
        "run_after": _now().isoformat(),
    }
    options = {"on_conflict": "document_id,new_release", "ignore_duplicates": True}
    if _table("night_jobs").upsert(row, **options).execute().data:
        return
    [old] = (
        _table("night_jobs")
        .select("id, package, old_release, status")
        .eq("document_id", watch["document_id"])
        .eq("new_release", new_release)
        .execute()
        .data
    )
    same = all(old[k] == row[k] for k in ("package", "old_release"))
    # A watch that never looked was just saved by the user.
    again = watch["looked_at"] is None and old["status"] in ("done", "failed")
    if same and not again:
        return
    fresh = {
        "check_id": str(uuid4()),
        "stage": "check",
        "status": "waiting",
        "attempts": 0,
        **dict.fromkeys(("note", "summary", "finished_at", "read_at")),
    }
    query = _table("night_jobs").update(row | fresh).eq("id", old["id"])
    if not query.neq("status", "working").execute().data:
        raise RuntimeError("The old work on this release is still running")


def claim_job(document_id: str | None = None) -> dict | None:
    """The oldest job that is due, or whose worker died. The update repeats the
    condition, so the database gives a job to one worker only."""
    now = _now()
    free = (
        f'and(status.eq.waiting,run_after.lte."{now.isoformat()}"),'
        f'and(status.eq.working,lease_until.lt."{now.isoformat()}")'
    )
    query = _table("night_jobs").select("id").or_(free)
    if document_id:
        query = query.eq("document_id", document_id)
    for row in query.order("created_at").limit(10).execute().data:
        fields = {
            "status": "working",
            "worker": str(uuid4()),
            "lease_until": (now + LEASE).isoformat(),
        }
        claimed = (
            _table("night_jobs")
            .update(fields)
            .eq("id", row["id"])
            .or_(free)
            .execute()
            .data
        )
        if claimed:
            return claimed[0]
    return None


def update_job(job: dict, **fields) -> None:
    """Saves only while this worker still holds the job."""
    saved = (
        _table("night_jobs")
        .update(fields)
        .eq("id", job["id"])
        .eq("status", "working")
        .eq("worker", job["worker"])
        .execute()
        .data
    )
    if not saved:
        raise LostJob
    job |= fields


def renew(job: dict) -> None:
    update_job(job, lease_until=(_now() + LEASE).isoformat())


def let_go(job: dict, minutes: float = 0, **fields) -> None:
    """Puts the job back on the list, to be continued after some minutes."""
    run_after = (_now() + timedelta(minutes=minutes)).isoformat()
    update_job(job, status="waiting", run_after=run_after, **fields)


def finish(job: dict, status: str, **fields) -> None:
    update_job(job, status=status, finished_at=_now().isoformat(), **fields)


# ---------- the report ----------


def list_jobs(user_id: str) -> list[dict]:
    return (
        _table("night_jobs")
        .select(REPORT_FIELDS)
        .eq("user_id", user_id)
        .order("created_at", desc=True)
        .limit(50)
        .execute()
        .data
    )


def finished_job(check_id: str, user_id: str) -> dict | None:
    query = _table("night_jobs").select("*").eq("check_id", check_id)
    rows = query.eq("user_id", user_id).eq("status", "done").execute().data
    return rows[0] if rows else None


def save_summary(job_id: str, user_id: str, summary: dict) -> None:
    query = _table("night_jobs").update({"summary": summary})
    query.eq("id", job_id).eq("user_id", user_id).execute()


def retry(job_id: str, user_id: str) -> str | None:
    """Puts failed work back on the list. Returns its document."""
    fields = {
        "status": "waiting",
        "attempts": 0,
        "run_after": _now().isoformat(),
        "note": None,
        "finished_at": None,
        "read_at": None,
    }
    query = _table("night_jobs").update(fields).eq("id", job_id)
    rows = query.eq("user_id", user_id).eq("status", "failed").execute().data
    return rows[0]["document_id"] if rows else None


def mark_read(job_id: str, user_id: str) -> bool:
    query = _table("night_jobs").update({"read_at": _now().isoformat()})
    query = query.eq("id", job_id).eq("user_id", user_id)
    return bool(query.in_("status", ["done", "failed"]).execute().data)
