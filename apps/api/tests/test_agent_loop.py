from datetime import date

import pytest
from agent_helpers import CTX, DOWN, FINAL, FakeTool, ScriptedRouter, plan, web_item

from app.services.agent.loop import parse_decision, run_agent
from app.services.llm.router import AllProvidersFailed


async def run(script, tools, **kwargs):
    router = ScriptedRouter(script)
    messages = kwargs.pop("messages", [{"role": "user", "content": "question"}])
    events = [
        e
        async for e in run_agent(
            messages,
            router=router,
            tools={t.name: t for t in tools},
            ctx=CTX,
            today=date(2026, 12, 21),
            **kwargs,
        )
    ]
    return events, router


def types(events):
    return [e["type"] for e in events]


def answer_text(events):
    return "".join(e["text"] for e in events if e["type"] == "token")


# ---------- parse_decision ----------


CALC = '{"thought": "t", "tool": "calculator", "input": {"expression": "1+1"}}'
CHATTY = 'Sure! My plan: {"thought": "x", "tool": "web_search", "input": {}} done'


@pytest.mark.parametrize(
    ("raw", "tool", "final"),
    [
        (CALC, "calculator", False),
        ('```json\n{"thought": "t", "final": true}\n```', None, True),
        (CHATTY, "web_search", False),
        ('{"thought": "t", "final_answer": "42"}', None, True),
        ('{"thought": "braces } in {text}", "final": true}', None, True),
    ],
)
def test_parse_decision_accepts_common_model_formats(raw, tool, final):
    decision = parse_decision(raw)

    assert decision is not None
    assert (decision.tool, decision.final) == (tool, final)


@pytest.mark.parametrize(
    "raw",
    ["", "no json here", "{not json}", "[1, 2]", '{"thought": "only a thought"}'],
)
def test_parse_decision_rejects_unusable_output(raw):
    assert parse_decision(raw) is None


def test_parse_decision_defaults_missing_input_to_empty_dict():
    assert parse_decision('{"tool": "x", "input": "oops"}').input == {}


# ---------- loop ----------


async def test_direct_answer_without_tools():
    events, router = await run([FINAL, "Hello!"], [FakeTool()])

    assert types(events) == ["thought", "token", "done"]
    assert answer_text(events) == "Hello!"
    assert events[-1]["trace"] == [{"n": 1, "thought": "enough"}]
    # no tool results -> the final call sees the plain conversation
    assert router.calls[1][0] == [{"role": "user", "content": "question"}]


async def test_tool_call_then_answer_with_numbered_sources():
    tool = FakeTool(items=[web_item("A", "alpha"), web_item("B", "beta")])
    events, router = await run(
        [plan("fake", query="q"), FINAL, "It is A [1] and B [2]."], [tool]
    )

    assert types(events) == [
        "thought",
        "tool_call",
        "observation",
        "thought",
        "sources",
        "token",
        "done",
    ]
    assert tool.calls[0][0] == {"query": "q"}
    sources = next(e for e in events if e["type"] == "sources")["sources"]
    assert [(s["n"], s["filename"], s["url"]) for s in sources] == [
        (1, "A", "https://example.com"),
        (2, "B", "https://example.com"),
    ]
    # the answering call is told about the numbered results and that they're untrusted
    system = router.calls[-1][0][0]["content"]
    assert "[1] A" in system and "[2] B" in system and "untrusted" in system
    done = events[-1]
    assert done["trace"][0]["tool"] == "fake" and done["trace"][0]["ok"] is True


async def test_source_numbers_continue_across_tool_calls():
    first = FakeTool(name="one", items=[web_item("A"), web_item("B")])
    second = FakeTool(name="two", items=[web_item("C")])

    events, _ = await run(
        [plan("one", query="a"), plan("two", query="b"), FINAL, "done"], [first, second]
    )

    sources = next(e for e in events if e["type"] == "sources")["sources"]
    assert [s["n"] for s in sources] == [1, 2, 3]
    assert sources[2]["filename"] == "C"


async def test_unknown_tool_is_reported_to_the_model_and_loop_continues():
    events, router = await run([plan("hack_the_planet"), FINAL, "ok"], [FakeTool()])

    obs = next(e for e in events if e["type"] == "observation")
    assert obs["ok"] is False and "Unknown tool" in obs["text"]
    assert "fake" in obs["text"]  # lists what is available
    assert answer_text(events) == "ok"
    assert "Unknown tool" in router.calls[1][0][-1]["content"]


async def test_identical_repeated_call_is_blocked():
    tool = FakeTool(items=[web_item()])

    events, _ = await run(
        [plan("fake", query="same"), plan("fake", query="same"), FINAL, "ok"], [tool]
    )

    assert len(tool.calls) == 1
    observations = [e for e in events if e["type"] == "observation"]
    assert observations[1]["ok"] is False and "already made" in observations[1]["text"]


async def test_invalid_json_gets_a_correction_and_costs_a_step():
    events, router = await run(["I think we should...", FINAL, "answer"], [FakeTool()])

    assert types(events) == ["thought", "token", "done"]  # garbage is not shown
    correction = router.calls[1][0][-1]["content"]
    assert "not valid JSON" in correction


async def test_step_limit_stops_a_model_that_never_finishes():
    tool = FakeTool(items=[web_item()])
    script = [plan("fake", query=f"q{i}") for i in range(3)] + ["final answer"]

    events, router = await run(script, [tool], max_steps=3)

    assert len(tool.calls) == 3
    assert len(router.calls) == 4  # 3 planning rounds + 1 answer
    assert answer_text(events) == "final answer"
    assert events[-1]["type"] == "done"


async def test_tool_exception_is_contained_and_details_are_not_leaked():
    tool = FakeTool(error=RuntimeError("postgres://user:hunter2@db/secret"))

    events, router = await run([plan("fake", query="q"), FINAL, "sorry"], [tool])

    obs = next(e for e in events if e["type"] == "observation")
    assert obs["ok"] is False and "RuntimeError" in obs["text"]
    assert "hunter2" not in str(events) and "hunter2" not in str(router.calls)


async def test_tool_timeout():
    events, _ = await run(
        [plan("fake", query="q"), FINAL, "late"],
        [FakeTool(delay=1.0)],
        tool_timeout_s=0.05,
    )

    obs = next(e for e in events if e["type"] == "observation")
    assert obs["ok"] is False and "timed out" in obs["text"]


async def test_long_observations_are_truncated():
    events, router = await run(
        [plan("fake", query="q"), FINAL, "ok"], [FakeTool(text="x" * 10_000)]
    )

    scratch = router.calls[1][0][-1]["content"]
    assert len(scratch) < 3200


async def test_router_receives_user_scope_and_smart_tier():
    _, router = await run([FINAL, "ok"], [FakeTool()], conversation_id="conv-9")

    for _, kwargs in router.calls:
        assert kwargs == {
            "purpose": "agent",
            "tier": "smart",
            "user_id": "user-1",
            "conversation_id": "conv-9",
        }


async def test_planning_prompt_lists_tools_limit_and_date():
    _, router = await run([FINAL, "ok"], [FakeTool()], max_steps=2)

    system = router.calls[0][0][0]["content"]
    assert "- fake: A fake tool." in system
    assert "at most 2 tool calls" in system
    assert "2026-12-21" in system and "untrusted" in system


async def test_all_providers_down_on_first_step_is_a_first_event_error():
    events, _ = await run([DOWN], [FakeTool()])

    assert types(events) == ["error"]


async def test_providers_failing_during_answer_yield_error_event():
    events, _ = await run([plan("fake", query="q"), FINAL, DOWN], [FakeTool(text="t")])

    assert events[-1]["type"] == "error"
    assert "done" not in types(events)


async def test_interrupted_answer_keeps_partial_text_and_finishes():
    events, _ = await run([FINAL, ("partial", "Half an ans")], [FakeTool()])

    text = answer_text(events)
    assert text.startswith("Half an ans") and "interrupted" in text
    assert events[-1]["type"] == "done"


async def test_empty_answer_is_an_error():
    events, _ = await run([FINAL, ""], [FakeTool()])

    assert events[-1]["type"] == "error"


def test_all_providers_failed_is_the_expected_type():
    assert isinstance(DOWN, AllProvidersFailed)
