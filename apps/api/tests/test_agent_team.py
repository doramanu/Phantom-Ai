import json
from datetime import date

import pytest
from agent_helpers import CTX, DOWN, FINAL, FakeTool, plan, web_item

from app.services.agent.team import (
    parse_plan,
    parse_verdict,
    remap_citations,
    run_research,
)
from app.services.llm.router import StreamInterrupted

# ---------- pure helpers ----------


def test_parse_plan_cleans_dedupes_and_limits():
    raw = json.dumps({"questions": ["  A  ", "A", "", 5, "B", "C", "D"]})
    assert parse_plan(raw, 3) == ["A", "B", "C"]


@pytest.mark.parametrize("raw", ["nonsense", "{}", '{"questions": "A"}'])
def test_parse_plan_garbage_is_empty(raw):
    assert parse_plan(raw, 3) == []


def test_parse_verdict_revise_needs_issues():
    assert parse_verdict('{"verdict": "revise", "issues": ["x"]}') == ("revise", ["x"])
    assert parse_verdict('{"verdict": "approve"}')[0] == "approve"
    assert parse_verdict('{"verdict": "revise", "issues": []}')[0] == "unverified"
    assert parse_verdict("not json")[0] == "unverified"


def test_remap_citations_offsets_numbers():
    assert remap_citations("a [1] b [2][3]", 4) == "a [5] b [6][7]"
    assert remap_citations("no cites", 4) == "no cites"


# ---------- the team ----------


class RoleRouter:
    """Routes each call to a per-role script, so parallel researchers are
    deterministic. Roles are told apart by the prompt each agent receives."""

    def __init__(self, planner, decisions, notes, writer, critic=(), revise=()):
        self.q = {
            "planner": list(planner),
            "notes": dict(notes),
            "writer": list(writer),
            "critic": list(critic),
            "revise": list(revise),
        }
        self.decisions = {k: list(v) for k, v in decisions.items()}
        self.roles = []

    def role(self, messages):
        system = messages[0]["content"]
        if system.startswith("You are the planner"):
            return "planner", None
        if system.startswith("You are a researcher"):
            return "notes", messages[-1]["content"]
        if system.startswith("You are the writer"):
            revising = messages[-1]["content"].startswith("A reviewer found")
            return ("revise" if revising else "writer"), None
        if system.startswith("You are a strict reviewer"):
            return "critic", None
        return "decision", None

    async def stream_chat(self, messages, **kwargs):
        role, key = self.role(messages)
        if role == "decision":
            question = next(m["content"] for m in messages if m["role"] == "user")
            key = next(k for k in self.decisions if question.startswith(k))
        self.roles.append(role)
        if role in ("notes", "decision"):
            queue = self.q["notes"] if role == "notes" else self.decisions
            item = queue[next(k for k in queue if (key or "").startswith(k))]
            item = item.pop(0) if isinstance(item, list) else item
        else:
            item = self.q[role].pop(0)
        if isinstance(item, Exception):
            raise item
        if isinstance(item, tuple):
            yield item[1]
            raise StreamInterrupted("fake")
        yield item


async def run(router, tools=None, **kwargs):
    tools = tools or [FakeTool("web_search", items=[web_item()], text="found it")]
    events = [
        e
        async for e in run_research(
            [{"role": "user", "content": "Compare X and Y"}],
            router=router,
            tools={t.name: t for t in tools},
            ctx=CTX,
            today=date(2026, 12, 21),
            **kwargs,
        )
    ]
    return events


def types(events):
    return [e["type"] for e in events]


def answer(events):
    return "".join(e["text"] for e in events if e["type"] == "token")


def two_question_router(**overrides):
    args = {
        "planner": ['{"questions": ["About X", "About Y"]}'],
        "decisions": {
            "About X": [plan("web_search", query="x"), FINAL],
            "About Y": [plan("web_search", query="y"), FINAL],
        },
        "notes": {"About X": ["X notes [1]"], "About Y": ["Y notes [1]"]},
        "writer": ["Draft: X [1], Y [2]."],
        "critic": ['{"verdict": "approve", "issues": []}'],
    }
    args.update(overrides)
    return RoleRouter(**args)


async def test_full_team_run_numbers_sources_globally():
    events = await run(two_question_router())

    assert types(events)[0] == "plan"
    assert events[0]["questions"] == ["About X", "About Y"]
    done = [e for e in events if e["type"] == "researcher_done"]
    assert [d["notes"] for d in done] == ["X notes [1]", "Y notes [2]"]  # Y remapped
    sources = next(e for e in events if e["type"] == "sources")["sources"]
    assert [s["n"] for s in sources] == [1, 2]
    assert answer(events) == "Draft: X [1], Y [2]."
    final = events[-1]
    assert final["type"] == "done"
    assert final["trace"]["mode"] == "research"
    assert final["trace"]["critique"]["verdict"] == "approve"
    assert [r["agent"] for r in final["trace"]["researchers"]] == [
        "researcher-1",
        "researcher-2",
    ]
    assert {e["agent"] for e in events if e["type"] == "tool_call"} == {
        "researcher-1",
        "researcher-2",
    }


async def test_critic_can_send_draft_back_for_one_revision():
    router = two_question_router(
        critic=['{"verdict": "revise", "issues": ["Claim about Y has no source"]}'],
        revise=["Revised answer [1]."],
    )
    events = await run(router)

    assert "revising" in [e["name"] for e in events if e["type"] == "stage"]
    assert answer(events) == "Revised answer [1]."
    assert events[-1]["trace"]["critique"]["issues"] == ["Claim about Y has no source"]
    assert router.roles.count("revise") == 1


async def test_failed_revision_falls_back_to_the_draft():
    router = two_question_router(
        critic=['{"verdict": "revise", "issues": ["bad"]}'], revise=[DOWN]
    )
    events = await run(router)
    assert answer(events) == "Draft: X [1], Y [2]."
    assert events[-1]["type"] == "done"


async def test_garbage_planner_output_falls_back_to_the_request():
    router = RoleRouter(
        planner=["I refuse to output JSON"],
        decisions={"Compare X and Y": [FINAL]},
        notes={"Compare X and Y": ["notes"]},
        writer=["Answer."],
        critic=['{"verdict": "approve"}'],
    )
    events = await run(router)
    assert events[0]["questions"] == ["Compare X and Y"]
    assert answer(events) == "Answer."


async def test_planner_outage_is_a_first_event_error():
    router = RoleRouter([DOWN], {}, {}, [])
    events = await run(router)
    assert events == [{"type": "error", "message": "AI providers are unavailable."}]


async def test_one_researcher_failing_does_not_sink_the_team():
    router = two_question_router(notes={"About X": [DOWN], "About Y": ["Y notes [1]"]})
    events = await run(router)
    done = {e["agent"]: e for e in events if e["type"] == "researcher_done"}
    assert done["researcher-1"]["ok"] is False
    assert done["researcher-2"]["ok"] is True
    assert answer(events)  # the writer still produced something
    assert events[-1]["type"] == "done"


async def test_reviewer_outage_yields_error():
    router = two_question_router(critic=[DOWN])
    events = await run(router)
    assert events[-1] == {"type": "error", "message": "AI providers are unavailable."}


async def test_critic_skipped_when_revisions_disabled():
    router = two_question_router(critic=[])
    events = await run(router, max_revisions=0)
    assert "critic" not in router.roles
    assert events[-1]["trace"]["critique"] is None


async def test_researchers_run_in_parallel_up_to_the_limit():
    slow = FakeTool("web_search", items=[web_item()], text="r", delay=0.2)
    import time

    start = time.perf_counter()
    await run(two_question_router(), tools=[slow], concurrency=2)
    parallel = time.perf_counter() - start

    start = time.perf_counter()
    await run(two_question_router(), tools=[slow], concurrency=1)
    serial = time.perf_counter() - start
    assert serial > parallel + 0.1
