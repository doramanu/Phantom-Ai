"""One way to ask a model for guide work: patient when free models are busy."""

import asyncio

from app.services.llm.router import AllProvidersFailed, LLMRouter, StreamInterrupted

RATE_LIMIT_WAITS_S = (20, 60)  # free tiers have limits per minute


async def ask(
    router: LLMRouter, messages: list[dict], user_id: str, purpose: str
) -> str:
    """The whole reply. Waits and asks again when no model answers, or when one stops
    in the middle: half an answer is never used."""
    for wait in (*RATE_LIMIT_WAITS_S, None):
        try:
            return "".join(
                [
                    chunk
                    async for chunk in router.stream_chat(
                        messages, purpose=purpose, tier="smart", user_id=user_id
                    )
                ]
            )
        except (AllProvidersFailed, StreamInterrupted):
            if wait is None:
                raise
            await asyncio.sleep(wait)
