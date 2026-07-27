from abc import ABC, abstractmethod
from typing import AsyncIterator


class LLMProvider(ABC):
    """
    Every LLM provider (Groq, Gemini, and later OpenAI/Anthropic/Ollama)
    implements this same interface. The rest of the app -- chat routes,
    usage tracking, future features -- only ever talks to this interface,
    never to a specific provider's SDK directly. This is what makes
    swapping or adding providers a one-file change instead of a rewrite.
    """

    @abstractmethod
    async def stream_chat(
        self, messages: list[dict]
    ) -> AsyncIterator[str]:
        """Yields response text chunks as they arrive."""
        ...
