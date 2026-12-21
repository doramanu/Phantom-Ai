"""Lightweight request tracing (Phase 8b).

A Trace is the tree of timed spans for one chat request: memory recall, document
retrieval, each model attempt (incl. fallbacks), each agent tool call. It is
stored as one row in `traces` and shown as a waterfall on the /traces page.

Design rules:
- Tracing is best-effort and optional: with no active trace every helper is a
  no-op, so evals, tests and background jobs need no changes, and a failure to
  store a trace never affects a chat.
- A trace only holds short, truncated attributes (never whole prompts or
  documents): it is a debugging aid, not a second copy of the conversation.
- `span()` sets the "current span" in a ContextVar, so it must not wrap a
  `yield` of an async generator (the context may differ between resumptions).
  Spans around generators are recorded after the fact with `add_span()`.
"""

import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime

MAX_SPANS = 150
MAX_STR = 200
MAX_LIST = 8
MAX_DEPTH = 2
PREVIEW_CHARS = 160

_trace: ContextVar["Trace | None"] = ContextVar("phantom_trace", default=None)
_parent: ContextVar[str | None] = ContextVar("phantom_parent_span", default=None)


def clean(value, depth: int = 0):
    """Makes an attribute small and JSON-safe."""
    if value is None or isinstance(value, bool | int):
        return value
    if isinstance(value, float):
        return round(value, 4)
    if isinstance(value, str):
        return value if len(value) <= MAX_STR else value[: MAX_STR - 1] + "…"
    if depth >= MAX_DEPTH:
        return clean(str(value), depth)
    if isinstance(value, dict):
        return {str(k)[:40]: clean(v, depth + 1) for k, v in list(value.items())[:12]}
    if isinstance(value, list | tuple | set):
        return [clean(v, depth + 1) for v in list(value)[:MAX_LIST]]
    return clean(str(value), depth)


@dataclass
class Span:
    id: str
    parent_id: str | None
    name: str
    kind: str  # memory | retrieval | llm | tool | stage
    start_ms: int
    duration_ms: int | None = None
    status: str = "ok"
    error: str | None = None
    attrs: dict = field(default_factory=dict)


class SpanHandle:
    """What `with span(...) as sp` gives the block, for adding results."""

    def __init__(self, span: Span | None):
        self._span = span

    def set(self, **attrs) -> None:
        if self._span is not None:
            self._span.attrs.update({k: clean(v) for k, v in attrs.items()})

    def fail(self, error: str) -> None:
        if self._span is not None:
            self._span.status = "error"
            self._span.error = clean(error)


class Trace:
    def __init__(
        self,
        user_id: str,
        conversation_id: str | None,
        kind: str,
        input_text: str = "",
    ):
        self.id = str(uuid.uuid4())
        self.user_id = user_id
        self.conversation_id = conversation_id
        self.kind = kind
        self.input_preview = " ".join(input_text.split())[:PREVIEW_CHARS]
        self.started_at = datetime.now(UTC)
        self.t0 = time.perf_counter()
        self.spans: list[Span] = []
        self.closed = False
        self.dropped = 0

    def offset_ms(self, perf: float) -> int:
        return max(0, round((perf - self.t0) * 1000))

    def new_span(self, name: str, kind: str, start_perf: float, parent: str | None):
        if self.closed:
            return None
        if len(self.spans) >= MAX_SPANS:
            self.dropped += 1
            return None
        span = Span(
            id=uuid.uuid4().hex[:12],
            parent_id=parent,
            name=name,
            kind=kind,
            start_ms=self.offset_ms(start_perf),
        )
        self.spans.append(span)
        return span

    def to_row(self, status: str, error: str | None) -> dict:
        spans = sorted(self.spans, key=lambda s: s.start_ms)
        return {
            "id": self.id,
            "user_id": self.user_id,
            "conversation_id": self.conversation_id,
            "kind": self.kind,
            "status": status,
            "error": clean(error) if error else None,
            "input_preview": self.input_preview,
            "duration_ms": self.offset_ms(time.perf_counter()),
            "span_count": len(spans),
            "llm_calls": sum(1 for s in spans if s.kind == "llm"),
            "spans": [asdict(s) for s in spans],
        }


def start_trace(
    user_id: str, conversation_id: str | None, kind: str, input_text: str = ""
) -> Trace:
    """Begins a trace for the current request and makes it the active one."""
    trace = Trace(user_id, conversation_id, kind, input_text)
    _trace.set(trace)
    _parent.set(None)
    return trace


def current_trace() -> Trace | None:
    return _trace.get()


def add_span(
    name: str,
    kind: str,
    started: float,
    ended: float | None = None,
    *,
    status: str = "ok",
    error: str | None = None,
    **attrs,
) -> None:
    """Records a finished span after the fact (`started`/`ended` are
    time.perf_counter() values). Safe to call from async generators."""
    trace = _trace.get()
    if trace is None:
        return
    span = trace.new_span(name, kind, started, _parent.get())
    if span is None:
        return
    elapsed = (ended or time.perf_counter()) - started
    span.duration_ms = max(0, round(elapsed * 1000))
    span.status = status
    span.error = clean(error) if error else None
    span.attrs = {k: clean(v) for k, v in attrs.items() if v is not None}


@contextmanager
def span(name: str, kind: str = "stage", **attrs) -> Iterator[SpanHandle]:
    """Times a block as a child of the current span. Never wrap a `yield`."""
    trace = _trace.get()
    started = time.perf_counter()
    sp = trace.new_span(name, kind, started, _parent.get()) if trace else None
    if sp is None:
        yield SpanHandle(None)
        return
    sp.attrs = {k: clean(v) for k, v in attrs.items() if v is not None}
    token = _parent.set(sp.id)
    try:
        yield SpanHandle(sp)
    except BaseException as exc:
        sp.status = "error"
        sp.error = clean(f"{type(exc).__name__}: {exc}")
        raise
    finally:
        sp.duration_ms = max(0, round((time.perf_counter() - started) * 1000))
        try:
            _parent.reset(token)
        except ValueError:  # reset from a different context; harmless
            pass


def finish(
    trace: Trace | None, status: str = "ok", error: str | None = None
) -> dict | None:
    """Closes the trace and returns the row to store (None if already closed)."""
    if trace is None or trace.closed:
        return None
    row = trace.to_row(status, error)
    trace.closed = True
    return row
