"""
LLM router: picks a model tier for each request, tries providers in order,
falls back when one fails or hangs before its first token, and logs every
attempt (latency, tokens, errors) through a recorder.
"""

import asyncio
import logging
import time
from collections.abc import AsyncIterator, Callable
from dataclasses import asdict, dataclass
from typing import Literal, Protocol

from app.services import tracing
from app.services.llm.base import LLMProvider

logger = logging.getLogger(__name__)

Tier = Literal["fast", "smart"]

_COMPLEX_HINTS = (
    "explain",
    "analy",
    "compare",
    "step by step",
    "implement",
    "debug",
    "refactor",
    "write code",
    "essay",
    "summari",
)


class AllProvidersFailed(Exception):
    """Every provider failed before producing a single token."""


class StreamInterrupted(Exception):
    """A provider died mid-stream, after some text was already sent."""


@dataclass
class RequestLog:
    provider: str
    model: str
    status: Literal["ok", "error"]
    purpose: str = "chat"
    tier: str | None = None
    user_id: str | None = None
    conversation_id: str | None = None
    error: str | None = None
    fell_back_from: str | None = None
    latency_ms: int | None = None
    first_token_ms: int | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    tokens_estimated: bool = False

    def to_row(self) -> dict:
        return asdict(self)


class Recorder(Protocol):
    async def record(self, log: RequestLog) -> None: ...


def classify(messages: list[dict], purpose: str = "chat") -> Tier:
    """Cheap heuristic: short/simple prompts go to the fast model."""
    if purpose != "chat":
        return "fast"
    last = next((m["content"] for m in reversed(messages) if m["role"] == "user"), "")
    if len(last) > 500 or "```" in last or len(messages) > 12:
        return "smart"
    lowered = last.lower()
    if any(hint in lowered for hint in _COMPLEX_HINTS):
        return "smart"
    return "fast"


def _estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)  # rough rule of thumb: ~4 chars per token


class LLMRouter:
    def __init__(
        self,
        tiers: dict[Tier, list[Callable[[], LLMProvider]]],
        recorder: Recorder,
        first_token_timeout_s: float = 15.0,
        record_in_background: bool = True,
    ):
        self.tiers = tiers
        self.recorder = recorder
        self.first_token_timeout_s = first_token_timeout_s
        self.record_in_background = record_in_background
        self._pending: set[asyncio.Task] = set()

    async def _record(self, log: RequestLog) -> None:
        # Every provider attempt is also a span of the active trace (no-op if none).
        now = time.perf_counter()
        tracing.add_span(
            f"llm.{log.purpose}",
            "llm",
            now - (log.latency_ms or 0) / 1000,
            now,
            status=log.status,
            error=log.error,
            provider=log.provider,
            model=log.model,
            tier=log.tier,
            first_token_ms=log.first_token_ms,
            prompt_tokens=log.prompt_tokens,
            completion_tokens=log.completion_tokens,
            tokens_estimated=log.tokens_estimated or None,
            fell_back_from=log.fell_back_from,
        )
        if not self.record_in_background:
            await self.recorder.record(log)
            return
        task = asyncio.create_task(self.recorder.record(log))
        self._pending.add(task)  # keep a reference so it isn't garbage-collected
        task.add_done_callback(self._pending.discard)

    def _fill_tokens(
        self, log: RequestLog, provider: LLMProvider, messages: list[dict], out: str
    ) -> None:
        usage = provider.usage
        if usage and usage.prompt_tokens is not None and usage.completion_tokens:
            log.prompt_tokens = usage.prompt_tokens
            log.completion_tokens = usage.completion_tokens
        else:
            log.prompt_tokens = _estimate_tokens(
                "".join(m["content"] for m in messages)
            )
            log.completion_tokens = _estimate_tokens(out) if out else 0
            log.tokens_estimated = True

    async def stream_chat(
        self,
        messages: list[dict],
        *,
        purpose: str = "chat",
        tier: Tier | None = None,
        user_id: str | None = None,
        conversation_id: str | None = None,
    ) -> AsyncIterator[str]:
        tier = tier or classify(messages, purpose)
        fell_back_from: str | None = None
        errors: list[str] = []

        for factory in self.tiers[tier]:
            provider = factory()
            label = f"{provider.name}/{provider.model}"
            log = RequestLog(
                provider=provider.name,
                model=provider.model,
                status="ok",
                purpose=purpose,
                tier=tier,
                user_id=user_id,
                conversation_id=conversation_id,
                fell_back_from=fell_back_from,
            )
            started = time.perf_counter()
            stream = provider.stream_chat(messages).__aiter__()

            # Phase 1: wait for the first token. Failures here are safe to
            # fall back from because the caller has received nothing yet.
            try:
                first = await asyncio.wait_for(
                    stream.__anext__(), self.first_token_timeout_s
                )
            except Exception as exc:  # incl. TimeoutError, StopAsyncIteration
                reason = (
                    "empty response"
                    if isinstance(exc, StopAsyncIteration)
                    else f"{type(exc).__name__}: {exc}"
                )
                log.status = "error"
                log.error = reason[:300]
                log.latency_ms = int((time.perf_counter() - started) * 1000)
                log.prompt_tokens = _estimate_tokens(
                    "".join(m["content"] for m in messages)
                )
                log.tokens_estimated = True
                await self._record(log)
                logger.warning("LLM provider %s failed: %s", label, reason)
                errors.append(f"{label}: {reason[:100]}")
                fell_back_from = label
                continue

            log.first_token_ms = int((time.perf_counter() - started) * 1000)
            out = first
            yield first

            # Phase 2: stream the rest. A failure now cannot be hidden.
            try:
                async for chunk in stream:
                    out += chunk
                    yield chunk
            except Exception as exc:
                log.status = "error"
                log.error = f"mid-stream {type(exc).__name__}: {exc}"[:300]
                log.latency_ms = int((time.perf_counter() - started) * 1000)
                self._fill_tokens(log, provider, messages, out)
                await self._record(log)
                raise StreamInterrupted(label) from exc

            log.latency_ms = int((time.perf_counter() - started) * 1000)
            self._fill_tokens(log, provider, messages, out)
            await self._record(log)
            return

        raise AllProvidersFailed("; ".join(errors) or "no providers configured")
