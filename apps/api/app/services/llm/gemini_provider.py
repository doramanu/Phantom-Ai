from collections.abc import AsyncIterator

from google import genai
from google.genai import types

from app.core.config import settings
from app.services.llm.base import LLMProvider, Usage


class GeminiProvider(LLMProvider):
    name = "gemini"

    def __init__(self, model: str | None = None):
        super().__init__(model or settings.GEMINI_MODEL)
        self.client = genai.Client(api_key=settings.GEMINI_API_KEY)

    async def stream_chat(self, messages: list[dict]) -> AsyncIterator[str]:
        # Gemini uses roles "user"/"model" and takes system prompts separately.
        system = "\n".join(m["content"] for m in messages if m["role"] == "system")
        contents = [
            types.Content(
                role="model" if m["role"] == "assistant" else "user",
                parts=[types.Part(text=m["content"])],
            )
            for m in messages
            if m["role"] != "system"
        ]

        # The async client keeps the event loop free while streaming.
        stream = await self.client.aio.models.generate_content_stream(
            model=self.model,
            contents=contents,
            config=types.GenerateContentConfig(system_instruction=system or None),
        )
        async for chunk in stream:
            meta = chunk.usage_metadata
            if meta:
                self.usage = Usage(meta.prompt_token_count, meta.candidates_token_count)
            if chunk.text:
                yield chunk.text
