from app.core.supabase_client import supabase_admin
from app.services.llm.groq_provider import GroqProvider


async def generate_and_save_title(conversation_id: str, first_message: str):
    """
    Generates a short title (3-6 words) summarizing the conversation's
    first message, and saves it to the conversations table. Runs as a
    fire-and-forget background task -- never blocks the chat response.
    """
    provider = GroqProvider()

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
    async for chunk in provider.stream_chat(prompt):
        title += chunk

    title = title.strip().strip('"').strip("'")[:60]

    if title:
        supabase_admin.table("conversations").update({"title": title}).eq(
            "id", conversation_id
        ).execute()
