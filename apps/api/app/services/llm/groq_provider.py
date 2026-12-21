from collections.abc import AsyncIterator

from groq import AsyncGroq

from app.core.config import settings
from app.services.llm.base import LLMProvider


class GroqProvider(LLMProvider):
    def __init__(self, model: str = "llama-3.3-70b-versatile"):
        self.client = AsyncGroq(api_key=settings.GROQ_API_KEY)
        self.model = model

    async def stream_chat(self, messages: list[dict]) -> AsyncIterator[str]:
        stream = await self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            stream=True,
        )
        async for chunk in stream:
            delta = chunk.choices[0].delta.content
            if delta:
                yield delta
