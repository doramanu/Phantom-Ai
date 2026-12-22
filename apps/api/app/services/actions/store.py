"""Database access for agent actions and notes (service-role client: every
function takes and filters on user_id)."""

from datetime import UTC, datetime

from app.core.supabase_client import supabase_admin

ACTION_COLUMNS = (
    "id, conversation_id, tool, args, summary, status, result, after_untrusted, "
    "created_at, decided_at"
)


def _now() -> str:
    return datetime.now(UTC).isoformat()


def create_action(row: dict) -> dict:
    return supabase_admin.table("agent_actions").insert(row).execute().data[0]


def count_pending(user_id: str) -> int:
    result = (
        supabase_admin.table("agent_actions")
        .select("id", count="exact")
        .eq("user_id", user_id)
        .eq("status", "pending")
        .execute()
    )
    return result.count or 0


def list_actions(
    user_id: str, conversation_id: str | None = None, limit: int = 50
) -> list[dict]:
    query = (
        supabase_admin.table("agent_actions")
        .select(ACTION_COLUMNS)
        .eq("user_id", user_id)
    )
    if conversation_id:
        query = query.eq("conversation_id", conversation_id)
    return query.order("created_at", desc=True).limit(limit).execute().data


def get_action(user_id: str, action_id: str) -> dict | None:
    rows = (
        supabase_admin.table("agent_actions")
        .select(ACTION_COLUMNS)
        .eq("user_id", user_id)
        .eq("id", action_id)
        .execute()
        .data
    )
    return rows[0] if rows else None


def claim_pending(user_id: str, action_id: str, new_status: str) -> dict | None:
    """Moves a pending action to `new_status` in ONE statement, so two clicks
    (or two tabs) can never both run it. None if it was not pending."""
    rows = (
        supabase_admin.table("agent_actions")
        .update({"status": new_status, "decided_at": _now()})
        .eq("user_id", user_id)
        .eq("id", action_id)
        .eq("status", "pending")
        .execute()
        .data
    )
    return rows[0] if rows else None


def finish_action(user_id: str, action_id: str, status: str, result: dict) -> None:
    supabase_admin.table("agent_actions").update(
        {"status": status, "result": result}
    ).eq("user_id", user_id).eq("id", action_id).execute()


def close_stuck(user_id: str, started_before: datetime, result: dict) -> None:
    """Closes actions left in "executing", e.g. because the server stopped
    half-way. One statement; they are never run again."""
    supabase_admin.table("agent_actions").update(
        {"status": "failed", "result": result}
    ).eq("user_id", user_id).eq("status", "executing").lt(
        "decided_at", started_before.isoformat()
    ).execute()


def count_notes(user_id: str) -> int:
    result = (
        supabase_admin.table("notes")
        .select("id", count="exact")
        .eq("user_id", user_id)
        .execute()
    )
    return result.count or 0


def list_notes(user_id: str, limit: int = 50) -> list[dict]:
    return (
        supabase_admin.table("notes")
        .select("id, title, content, created_at")
        .eq("user_id", user_id)
        .order("created_at", desc=True)
        .limit(limit)
        .execute()
        .data
    )


def insert_note(user_id: str, title: str, content: str) -> dict:
    return (
        supabase_admin.table("notes")
        .insert({"user_id": user_id, "title": title, "content": content})
        .execute()
        .data[0]
    )


def delete_note(user_id: str, note_id: str) -> bool:
    rows = (
        supabase_admin.table("notes")
        .delete()
        .eq("user_id", user_id)
        .eq("id", note_id)
        .execute()
        .data
    )
    return bool(rows)
