from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass


@dataclass(frozen=True)
class Usage:
    """Token counts reported by the provider (None if it did not report them)."""

    prompt_tokens: int | None = None
    completion_tokens: int | None = None


class LLMProvider(ABC):
    """
    Every LLM provider (Groq, Gemini, later Ollama/OpenAI/...) implements this
    same interface. The rest of the app only talks to this interface -- and, in
    practice, only to the LLMRouter that sits on top of it -- never to a
    specific provider's SDK. Adding a provider is a one-file change.

    A provider instance is cheap and used for ONE request: after
    ``stream_chat`` finishes, ``usage`` holds the token counts (if reported).
    """

    name: str = "base"

    def __init__(self, model: str):
        self.model = model
        self.usage: Usage | None = None

    @abstractmethod
    def stream_chat(self, messages: list[dict]) -> AsyncIterator[str]:
        """Yields response text chunks as they arrive."""
        ...
