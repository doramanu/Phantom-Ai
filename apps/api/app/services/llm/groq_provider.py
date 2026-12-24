from collections.abc import AsyncIterator

from groq import AsyncGroq

from app.core.config import settings
from app.services.llm.base import LLMProvider, Usage


class GroqProvider(LLMProvider):
    name = "groq"

    def __init__(self, model: str | None = None):
        super().__init__(model or settings.GROQ_SMART_MODEL)
        # The router goes to the next model at once, which is faster than waiting here.
        self.client = AsyncGroq(api_key=settings.GROQ_API_KEY, max_retries=0)

    async def stream_chat(self, messages: list[dict]) -> AsyncIterator[str]:
        stream = await self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            stream=True,
        )
        async for chunk in stream:
            # Groq reports usage on the final chunk, in one of two places.
            usage = getattr(chunk, "usage", None) or getattr(
                getattr(chunk, "x_groq", None), "usage", None
            )
            if usage:
                self.usage = Usage(usage.prompt_tokens, usage.completion_tokens)

            if chunk.choices and chunk.choices[0].delta.content:
                yield chunk.choices[0].delta.content
