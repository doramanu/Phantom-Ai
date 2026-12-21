"""Database access for long-term memory (service-role client: every function
takes and filters on user_id)."""

from app.core.supabase_client import supabase_admin


def is_enabled(user_id: str) -> bool:
    """Memory is on unless the user switched it off (no row means on)."""
    result = (
        supabase_admin.table("memory_settings")
        .select("enabled")
        .eq("user_id", user_id)
        .execute()
    )
    return bool(result.data[0]["enabled"]) if result.data else True


def set_enabled(user_id: str, enabled: bool) -> None:
    supabase_admin.table("memory_settings").upsert(
        {"user_id": user_id, "enabled": enabled, "updated_at": "now()"}
    ).execute()


def count_memories(user_id: str) -> int:
    result = (
        supabase_admin.table("user_memories")
        .select("id", count="exact")
        .eq("user_id", user_id)
        .execute()
    )
    return result.count or 0


def list_memories(user_id: str) -> list[dict]:
    return (
        supabase_admin.table("user_memories")
        .select("id, content, created_at")
        .eq("user_id", user_id)
        .order("created_at", desc=True)
        .execute()
        .data
    )


def insert_memory(
    user_id: str, content: str, embedding: list[float], conversation_id: str | None
) -> None:
    supabase_admin.table("user_memories").insert(
        {
            "user_id": user_id,
            "content": content,
            "embedding": embedding,
            "source_conversation_id": conversation_id,
        }
    ).execute()


def search(user_id: str, embedding: list[float], limit: int) -> list[dict]:
    return (
        supabase_admin.rpc(
            "match_memories",
            {"query_embedding": embedding, "p_user_id": user_id, "match_count": limit},
        )
        .execute()
        .data
    )


def touch(user_id: str, memory_ids: list[str]) -> None:
    supabase_admin.table("user_memories").update({"last_used_at": "now()"}).eq(
        "user_id", user_id
    ).in_("id", memory_ids).execute()


def delete_memory(memory_id: str, user_id: str) -> bool:
    """False if the memory doesn't exist or belongs to someone else."""
    result = (
        supabase_admin.table("user_memories")
        .delete()
        .eq("id", memory_id)
        .eq("user_id", user_id)
        .execute()
    )
    return bool(result.data)


def delete_all(user_id: str) -> None:
    supabase_admin.table("user_memories").delete().eq("user_id", user_id).execute()
