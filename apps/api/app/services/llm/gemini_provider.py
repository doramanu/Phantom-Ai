from collections.abc import AsyncIterator

from google import genai

from app.core.config import settings
from app.services.llm.base import LLMProvider


class GeminiProvider(LLMProvider):
    def __init__(self, model: str = "gemini-2.0-flash"):
        self.client = genai.Client(api_key=settings.GEMINI_API_KEY)
        self.model = model

    async def stream_chat(self, messages: list[dict]) -> AsyncIterator[str]:
        # Gemini expects a single prompt string rather than a messages list,
        # so we flatten the conversation into one text block. Good enough
        # for now -- we will refine multi-turn formatting in a later phase.
        prompt = "\n".join(f"{m['role']}: {m['content']}" for m in messages)

        response = self.client.models.generate_content_stream(
            model=self.model,
            contents=prompt,
        )
        for chunk in response:
            if chunk.text:
                yield chunk.text
