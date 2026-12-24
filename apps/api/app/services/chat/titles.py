import asyncio

from app.core.supabase_client import supabase_admin
from app.services.llm.factory import get_router


def _save_title(conversation_id: str, title: str) -> None:
    supabase_admin.table("conversations").update({"title": title}).eq(
        "id", conversation_id
    ).execute()


async def generate_and_save_title(
    conversation_id: str, first_message: str, user_id: str | None = None
):
    """
    Generates a short title (3-6 words) summarizing the conversation's
    first message, and saves it to the conversations table. Runs as a
    fire-and-forget background task -- never blocks the chat response.
    """
    prompt = [
        {
            "role": "system",
            "content": (
                "Generate a short title (3-6 words, no quotes, no "
                "punctuation at the end) summarizing this message. "
                "Reply with ONLY the title, nothing else."
            ),
        },
        {"role": "user", "content": first_message},
    ]

    title = ""
    try:
        async for chunk in get_router().stream_chat(
            prompt,
            purpose="title",
            user_id=user_id,
            conversation_id=conversation_id,
        ):
            title += chunk
    except Exception:
        # A missing title is cosmetic; the router already logged the failure.
        return

    title = title.strip().strip('"').strip("'")[:60]

    if title:
        await asyncio.to_thread(_save_title, conversation_id, title)
