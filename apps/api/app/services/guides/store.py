"""Database access for guide versions and statements (service-role client, so every
function that reads for a user filters on user_id)."""

from datetime import UTC, datetime, timedelta

from postgrest.exceptions import APIError

from app.core.supabase_client import supabase_admin
from app.services.guides.compare import Passage

INSERT_BATCH = 100
# A job this old died with its server; it must not block the document forever.
STUCK_AFTER = timedelta(minutes=15)

UNIQUE_VIOLATION = "23505"

DOCUMENT_FIELDS = (
    "id, filename, status, current_version, chunk_count, created_at, "
    "statements_status, statements_note, statements_version, statements_read, "
    "statements_followed, statements_started_at"
)
VERSION_FIELDS = "id, version, label, filename, size_bytes, status, error, created_at"


class VersionTaken(Exception):
    """Another upload already has this version number."""


def _table(name: str):
    return supabase_admin.table(name)


def _stuck_before() -> str:
    return (datetime.now(UTC) - STUCK_AFTER).isoformat()


def stopped_if_dead(row: dict, note: str, prefix: str = "") -> dict:
    """Work whose server died is shown as failed, so that it can be started again."""
    started = row.pop(f"{prefix}started_at", None)
    if row[f"{prefix}status"] == "working" and started:
        if datetime.fromisoformat(started) < datetime.now(UTC) - STUCK_AFTER:
            row |= {f"{prefix}status": "failed", f"{prefix}note": note}
    return row


def get_document(document_id: str, user_id: str) -> dict | None:
    rows = (
        _table("documents")
        .select(DOCUMENT_FIELDS)
        .eq("id", document_id)
        .eq("user_id", user_id)
        .execute()
        .data
    )
    note = "Reading stopped early. What was found so far is saved; try again."
    return stopped_if_dead(rows[0], note, "statements_") if rows else None


def list_versions(document_id: str, user_id: str) -> list[dict]:
    """Newest first, without their text."""
    return (
        _table("document_versions")
        .select(VERSION_FIELDS + ", sha256")
        .eq("document_id", document_id)
        .eq("user_id", user_id)
        .order("version", desc=True)
        .execute()
        .data
    )


def create_version(
    document_id: str,
    user_id: str,
    version: int,
    filename: str,
    size_bytes: int,
    sha256: str,
    label: str | None = None,
) -> dict:
    row = {
        "document_id": document_id,
        "user_id": user_id,
        "version": version,
        "label": label,
        "filename": filename,
        "size_bytes": size_bytes,
        "sha256": sha256,
    }
    try:
        return _table("document_versions").insert(row).execute().data[0]
    except APIError as exc:
        if exc.code == UNIQUE_VIOLATION:
            raise VersionTaken from None
        raise


def update_version(document_id: str, version: int, **fields) -> None:
    (
        _table("document_versions")
        .update(fields)
        .eq("document_id", document_id)
        .eq("version", version)
        .execute()
    )


def save_passages(document_id: str, version: int, passages: list[Passage]) -> None:
    rows = [{"page": p.page, "text": p.text} for p in passages]
    update_version(document_id, version, passages=rows, status="ready", error=None)


def clear_unfinished_versions(document_id: str) -> None:
    """Removes failed uploads and ones whose server died, to reuse their number."""
    base = _table("document_versions").delete().eq("document_id", document_id)
    base.eq("status", "failed").execute()
    base = _table("document_versions").delete().eq("document_id", document_id)
    base.eq("status", "processing").lt("created_at", _stuck_before()).execute()


def delete_versions(document_id: str, version: int | None = None) -> None:
    """One version, or all of them."""
    query = _table("document_versions").delete().eq("document_id", document_id)
    if version is not None:
        query = query.eq("version", version)
    query.execute()


def load_passages(
    document_id: str, user_id: str, first: int, last: int
) -> dict[int, list[Passage]]:
    """{version: passages} for the ready versions from first to last."""
    rows = (
        _table("document_versions")
        .select("version, passages")
        .eq("document_id", document_id)
        .eq("user_id", user_id)
        .eq("status", "ready")
        .gte("version", first)
        .lte("version", last)
        .order("version")
        .execute()
        .data
    )
    return {
        r["version"]: [Passage(p["text"], p["page"]) for p in r["passages"]]
        for r in rows
    }


def list_statements(document_id: str, user_id: str) -> list[dict]:
    return (
        _table("statements")
        .select("id, content, cited, page, first_version, last_version")
        .eq("document_id", document_id)
        .eq("user_id", user_id)
        .order("created_at")
        .execute()
        .data
    )


def insert_statements(document_id: str, user_id: str, rows: list[dict]) -> None:
    owned = [{"document_id": document_id, "user_id": user_id, **r} for r in rows]
    for start in range(0, len(owned), INSERT_BATCH):
        _table("statements").insert(owned[start : start + INSERT_BATCH]).execute()


def set_last_version(statement_ids: list[str], version: int) -> None:
    for start in range(0, len(statement_ids), INSERT_BATCH):
        (
            _table("statements")
            .update({"last_version": version})
            .in_("id", statement_ids[start : start + INSERT_BATCH])
            .execute()
        )


def claim_statements(document_id: str, user_id: str) -> bool:
    """Marks the document as being worked on. False if another job already is."""
    now = datetime.now(UTC).isoformat()
    claimed = (
        _table("documents")
        .update(
            {
                "statements_status": "working",
                "statements_note": None,
                "statements_started_at": now,
            }
        )
        .eq("id", document_id)
        .eq("user_id", user_id)
        .or_(
            "statements_status.is.null,statements_status.neq.working,"
            f'statements_started_at.lt."{_stuck_before()}"'
        )
        .execute()
        .data
    )
    return bool(claimed)


def save_followed(document_id: str, version: int) -> None:
    fields = {"statements_followed": version}
    _table("documents").update(fields).eq("id", document_id).execute()


def save_progress(document_id: str, version: int, read: int | None) -> None:
    fields = {
        "statements_version": version,
        "statements_read": read,
        "statements_started_at": datetime.now(UTC).isoformat(),  # still alive
    }
    _table("documents").update(fields).eq("id", document_id).execute()


def finish_statements(document_id: str, status: str, note: str | None) -> None:
    fields = {"statements_status": status, "statements_note": note}
    _table("documents").update(fields).eq("id", document_id).execute()
