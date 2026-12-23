"""Database access for followed GitHub projects (service-role client, so every function
that reads for a user filters on user_id)."""

from datetime import UTC, datetime, timedelta

from app.services.guides.store import _table

LEASE = timedelta(minutes=15)
FIELDS = (
    "id, user_id, repo, private, package, release, not_followed, next_look_at, "
    "looked_at, busy_until, note"
)


def _now() -> datetime:
    return datetime.now(UTC)


def list_projects(user_id: str) -> list[dict]:
    return (
        _table("guide_projects")
        .select(FIELDS + ", project_guides(document_id, path, sha, note)")
        .eq("user_id", user_id)
        .order("created_at")
        .execute()
        .data
    )


def save_project(user_id: str, repo: str, **fields) -> dict:
    """Creates it, or changes the fields of the one that is there."""
    row = {"user_id": user_id, "repo": repo, "next_look_at": _now().isoformat()}
    query = _table("guide_projects").upsert(row | fields, on_conflict="user_id,repo")
    return query.execute().data[0]


def delete_project(project_id: str, user_id: str) -> bool:
    """Its documents stay."""
    query = _table("guide_projects").delete().eq("id", project_id)
    return bool(query.eq("user_id", user_id).execute().data)


def due(project_id: str | None = None, user_id: str | None = None) -> list[dict]:
    query = _table("guide_projects").select(FIELDS)
    if project_id:
        query = query.eq("id", project_id).eq("user_id", user_id)
    else:
        query = query.lte("next_look_at", _now().isoformat())
    return query.order("next_look_at").limit(50).execute().data


def claim(project_id: str) -> bool:
    """False if another worker has it. The database gives it to one only."""
    now = _now()
    return bool(
        _table("guide_projects")
        .update({"busy_until": (now + LEASE).isoformat()})
        .eq("id", project_id)
        .or_(f'busy_until.is.null,busy_until.lt."{now.isoformat()}"')
        .execute()
        .data
    )


def renew(project_id: str) -> None:
    fields = {"busy_until": (_now() + LEASE).isoformat()}
    _table("guide_projects").update(fields).eq("id", project_id).execute()


def finish(project_id: str, hours: float, **fields) -> None:
    fields |= {
        "busy_until": None,
        "next_look_at": (_now() + timedelta(hours=hours)).isoformat(),
    }
    _table("guide_projects").update(fields).eq("id", project_id).execute()


def list_guides(project_id: str) -> list[dict]:
    return (
        _table("project_guides")
        .select("document_id, user_id, path, sha, note")
        .eq("project_id", project_id)
        .order("created_at")
        .execute()
        .data
    )


def add_guide(project_id: str, user_id: str, document_id: str, path: str) -> None:
    row = {
        "project_id": project_id,
        "user_id": user_id,
        "document_id": document_id,
        "path": path,
    }
    _table("project_guides").insert(row).execute()


def update_guide(document_id: str, **fields) -> None:
    _table("project_guides").update(fields).eq("document_id", document_id).execute()


def source_of(document_id: str, user_id: str) -> dict | None:
    """{repo, path} of a document that comes from a project."""
    rows = (
        _table("project_guides")
        .select("path, guide_projects(repo)")
        .eq("document_id", document_id)
        .eq("user_id", user_id)
        .execute()
        .data
    )
    if not rows:
        return None
    return {"repo": rows[0]["guide_projects"]["repo"], "path": rows[0]["path"]}
