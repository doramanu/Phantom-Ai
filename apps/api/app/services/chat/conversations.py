from app.core.supabase_client import supabase_admin


def create_conversation(user_id: str, title: str = "New Chat") -> dict:
    result = (
        supabase_admin.table("conversations")
        .insert({"user_id": user_id, "title": title})
        .execute()
    )
    return result.data[0]


def get_conversations(user_id: str) -> list[dict]:
    result = (
        supabase_admin.table("conversations")
        .select("*")
        .eq("user_id", user_id)
        .order("updated_at", desc=True)
        .execute()
    )
    return result.data


def user_owns_conversation(conversation_id: str, user_id: str) -> bool:
    """True only if the conversation exists AND belongs to this user.

    The backend talks to Supabase with the service-role key (RLS is bypassed),
    so every route that takes a conversation_id MUST call this first.
    """
    result = (
        supabase_admin.table("conversations")
        .select("id")
        .eq("id", conversation_id)
        .eq("user_id", user_id)
        .limit(1)
        .execute()
    )
    return bool(result.data)


def get_messages(conversation_id: str) -> list[dict]:
    result = (
        supabase_admin.table("messages")
        .select("*")
        .eq("conversation_id", conversation_id)
        .order("created_at")
        .execute()
    )
    return result.data


def save_message(
    conversation_id: str,
    role: str,
    content: str,
    sources: list[dict] | None = None,
    trace: list[dict] | dict | None = None,
) -> dict:
    row = {"conversation_id": conversation_id, "role": role, "content": content}
    if sources:  # only touches the `sources` column when RAG was used
        row["sources"] = sources
    if trace:  # agent mode only; needs the 20261221020000 migration
        row["trace"] = trace
    result = supabase_admin.table("messages").insert(row).execute()
    # touch the conversation's updated_at so it sorts to the top
    supabase_admin.table("conversations").update({"updated_at": "now()"}).eq(
        "id", conversation_id
    ).execute()
    return result.data[0]
