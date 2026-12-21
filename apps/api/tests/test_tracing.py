import asyncio
import time

import pytest
from agent_helpers import FINAL, ScriptedRouter, plan
from test_router import FakeProvider, ListRecorder

from app.services import tracing
from app.services.agent.loop import run_agent
from app.services.agent.tools import (
    CalculatorTool,
    ToolContext,
)
from app.services.llm.router import LLMRouter


def new_trace(kind="chat"):
    return tracing.start_trace("u1", "c1", kind, "  what   is\nthis? ")


def by_name(trace, name):
    return [s for s in trace.spans if s.name == name]


# ---- core


def test_helpers_are_noops_without_a_trace():
    tracing._trace.set(None)
    with tracing.span("x") as sp:
        sp.set(a=1)
        sp.fail("nope")
    tracing.add_span("y", "llm", time.perf_counter())
    assert tracing.finish(None) is None


def test_spans_nest_and_time():
    trace = new_trace()
    with tracing.span("outer", "stage", q="hi") as outer:
        with tracing.span("inner", "tool"):
            time.sleep(0.01)
        outer.set(done=True)
    inner, outer_span = by_name(trace, "inner")[0], by_name(trace, "outer")[0]
    assert inner.parent_id == outer_span.id and outer_span.parent_id is None
    assert inner.duration_ms >= 10
    assert outer_span.attrs == {"q": "hi", "done": True}
    assert outer_span.duration_ms >= inner.duration_ms


def test_exception_marks_span_failed_and_propagates():
    trace = new_trace()
    with pytest.raises(ValueError):
        with tracing.span("bad"):
            raise ValueError("boom")
    span = by_name(trace, "bad")[0]
    assert span.status == "error" and "boom" in span.error
    assert tracing._parent.get() is None  # parent restored


def test_fail_marks_error_without_raising():
    trace = new_trace()
    with tracing.span("tool.x") as sp:
        sp.fail("it broke")
    assert trace.spans[0].status == "error" and trace.spans[0].error == "it broke"


def test_add_span_after_the_fact_uses_current_parent():
    trace = new_trace()
    t0 = time.perf_counter()
    with tracing.span("parent"):
        tracing.add_span("llm.chat", "llm", t0 - 0.05, t0, provider="groq", extra=None)
    child = by_name(trace, "llm.chat")[0]
    assert child.parent_id == by_name(trace, "parent")[0].id
    assert child.duration_ms == 50
    assert child.attrs == {"provider": "groq"}  # None attrs dropped


def test_parallel_tasks_get_their_own_parents():
    trace = new_trace()

    async def worker(n):
        with tracing.span(f"worker-{n}"):
            await asyncio.sleep(0.01)
            with tracing.span("step"):
                await asyncio.sleep(0.01)

    async def main():
        await asyncio.gather(*(asyncio.create_task(worker(n)) for n in range(3)))

    asyncio.run(main())
    workers = {s.id: s.name for s in trace.spans if s.name.startswith("worker")}
    steps = by_name(trace, "step")
    assert len(steps) == 3
    assert sorted(workers[s.parent_id] for s in steps) == [
        "worker-0",
        "worker-1",
        "worker-2",
    ]


def test_attributes_are_truncated_and_json_safe():
    value = tracing.clean(
        {"text": "x" * 1000, "items": list(range(50)), "obj": object(), "n": 1.23456789}
    )
    assert len(value["text"]) == tracing.MAX_STR
    assert len(value["items"]) == tracing.MAX_LIST
    assert isinstance(value["obj"], str) and value["n"] == 1.2346


def test_span_count_is_capped():
    trace = new_trace()
    for _ in range(tracing.MAX_SPANS + 25):
        tracing.add_span("s", "stage", time.perf_counter())
    assert len(trace.spans) == tracing.MAX_SPANS and trace.dropped == 25


def test_finish_builds_row_once_and_closes_the_trace():
    trace = new_trace("agent")
    tracing.add_span("llm.agent", "llm", time.perf_counter())
    tracing.add_span("tool.calculator", "tool", time.perf_counter())
    row = tracing.finish(trace, "error", "boom")
    assert row["kind"] == "agent" and row["status"] == "error"
    assert row["input_preview"] == "what is this?"  # whitespace collapsed
    assert (row["span_count"], row["llm_calls"]) == (2, 1)
    assert row["spans"][0]["name"] in {"llm.agent", "tool.calculator"}
    assert tracing.finish(trace) is None  # second close is ignored
    tracing.add_span("late", "stage", time.perf_counter())  # after close: ignored
    assert len(trace.spans) == 2


def test_input_preview_is_short():
    assert len(tracing.Trace("u", None, "chat", "y" * 999).input_preview) == 160


# ---- the router records one span per provider attempt


def run_router(router, **kw):
    async def go():
        return "".join(
            [
                c
                async for c in router.stream_chat(
                    [{"role": "user", "content": "hi"}], **kw
                )
            ]
        )

    return asyncio.run(go())


def test_router_records_fallback_as_two_spans():
    trace = new_trace()
    router = LLMRouter(
        tiers={
            "fast": [
                lambda: FakeProvider("groq", "g1", fail="start"),
                lambda: FakeProvider("gemini", "g2", chunks=("ok",)),
            ],
            "smart": [],
        },
        recorder=ListRecorder(),
        record_in_background=False,
    )
    assert run_router(router, tier="fast") == "ok"
    first, second = sorted(trace.spans, key=lambda s: s.start_ms)
    assert (first.name, first.status, first.attrs["provider"]) == (
        "llm.chat",
        "error",
        "groq",
    )
    assert "boom" in first.error
    assert (second.status, second.attrs["provider"]) == ("ok", "gemini")
    assert second.attrs["fell_back_from"] == "groq/g1"


def test_router_works_without_a_trace():
    tracing._trace.set(None)
    router = LLMRouter(
        tiers={"fast": [lambda: FakeProvider()], "smart": []},
        recorder=ListRecorder(),
        record_in_background=False,
    )
    assert run_router(router, tier="fast") == "abc"


# ---- the agent loop records its tool calls


def test_agent_tool_call_becomes_a_span():
    trace = new_trace("agent")
    router = ScriptedRouter([plan("calculator", expression="2+3"), FINAL, "It is 5."])

    async def go():
        return [
            e
            async for e in run_agent(
                [{"role": "user", "content": "2+3?"}],
                router=router,
                tools={"calculator": CalculatorTool()},
                ctx=ToolContext("u1", None, 3),
            )
        ]

    asyncio.run(go())
    (tool,) = by_name(trace, "tool.calculator")
    assert tool.kind == "tool" and tool.status == "ok"
    assert tool.attrs["input"] == {"expression": "2+3"} and tool.attrs["step"] == 1


def test_failed_tool_span_carries_the_error():
    trace = new_trace("agent")
    router = ScriptedRouter(
        [plan("calculator", expression="1/0"), FINAL, "Cannot divide."]
    )

    async def go():
        async for _ in run_agent(
            [{"role": "user", "content": "1/0"}],
            router=router,
            tools={"calculator": CalculatorTool()},
            ctx=ToolContext("u1", None, 3),
        ):
            pass

    asyncio.run(go())
    (tool,) = by_name(trace, "tool.calculator")
    assert tool.status == "error" and tool.error
