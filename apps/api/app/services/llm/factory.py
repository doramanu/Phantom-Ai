from functools import lru_cache

from app.core.config import settings
from app.services.llm.gemini_provider import GeminiProvider
from app.services.llm.groq_provider import GroqProvider
from app.services.llm.recorder import SupabaseRecorder
from app.services.llm.router import LLMRouter, Recorder


def build_router(recorder: Recorder) -> LLMRouter:
    """The provider chain. Order = preference; later entries are fallbacks.
    The recorder decides where per-attempt logs go (the evals pass a no-op)."""

    def groq_fast():
        return GroqProvider(settings.GROQ_FAST_MODEL)

    def groq_smart():
        return GroqProvider(settings.GROQ_SMART_MODEL)

    def gemini():
        return GeminiProvider()

    def gemini_lite():
        return GeminiProvider(settings.GEMINI_FALLBACK_MODEL)

    return LLMRouter(
        tiers={
            "fast": [groq_fast, gemini, gemini_lite, groq_smart],
            "smart": [groq_smart, gemini, gemini_lite, groq_fast],
        },
        recorder=recorder,
        first_token_timeout_s=settings.LLM_FIRST_TOKEN_TIMEOUT_S,
    )


@lru_cache
def get_router() -> LLMRouter:
    """The app-wide router."""
    return build_router(SupabaseRecorder())
