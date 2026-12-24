import time
from unittest.mock import AsyncMock

import pytest
from agent_helpers import CTX

from app.services.agent import tools as tools_module
from app.services.agent.tools import (
    CalculatorTool,
    SearchDocumentsTool,
    ToolError,
    WebSearchTool,
    default_tools,
    safe_eval,
)
from app.services.rag.retrieval import Hit


@pytest.mark.parametrize(
    ("expression", "expected"),
    [
        ("1 + 2", 3),
        ("2 + 3 * 4", 14),
        ("(2 + 3) * 4", 20),
        ("2 ** 10", 1024),
        ("-5 + 2", -3),
        ("7 // 2", 3),
        ("7 % 4", 3),
        ("10 / 4", 2.5),
        ("12.5 * 8", 100.0),
    ],
)
def test_calculator_evaluates_arithmetic(expression, expected):
    assert safe_eval(expression) == expected


@pytest.mark.parametrize(
    "expression",
    [
        "__import__('os').system('echo hi')",  # calls
        "open('secret.txt')",
        "().__class__",  # attribute access
        "abs(-1)",  # even harmless function calls are refused
        "x + 1",  # names
        "'a' * 3",  # strings
        "True + 1",  # booleans
        "[1, 2]",
        "lambda: 1",
        "1 +",  # syntax error
        "9 ** 9 ** 9",  # would hang a naive eval
        "2 ** 1000",
        "1 / 0",
        "(" * 50 + "1" + ")" * 50 if False else "1" + " + 1" * 200,  # too long
    ],
)
def test_calculator_rejects_anything_but_safe_arithmetic(expression):
    with pytest.raises(ToolError):
        safe_eval(expression)


async def test_calculator_tool_output_and_missing_argument():
    tool = CalculatorTool()

    result = await tool.run({"expression": "6 * 7"}, CTX)
    assert result.text == "6 * 7 = 42"

    with pytest.raises(ToolError, match="expression"):
        await tool.run({}, CTX)


async def test_web_search_formats_items_and_limits_results():
    async def backend(query, max_results):
        assert query == "python release" and max_results == 2
        return [
            {"title": f"T{i}", "href": f"https://e.com/{i}", "body": "b" * 900}
            for i in range(5)
        ]

    result = await WebSearchTool(backend=backend, max_results=2).run(
        {"query": " python release "}, CTX
    )

    assert [i.title for i in result.items] == ["T0", "T1"]
    assert result.items[0].kind == "web" and result.items[0].url == "https://e.com/0"
    assert len(result.items[0].snippet) == 500


async def test_web_search_no_results_and_bad_input():
    async def backend(query, max_results):
        return []

    tool = WebSearchTool(backend=backend)

    assert "no results" in (await tool.run({"query": "zzz"}, CTX)).text
    with pytest.raises(ToolError):
        await tool.run({"query": "   "}, CTX)
    with pytest.raises(ToolError):
        await tool.run({"query": 123}, CTX)


async def test_search_documents_is_scoped_to_server_side_user(monkeypatch):
    hit = Hit("c1", "doc-1", "policy.pdf", 0, 4, "Staff get 20 days.")
    retrieve = AsyncMock(return_value=[hit])
    monkeypatch.setattr(tools_module.retrieval, "retrieve", retrieve)

    # a malicious/confused model tries to search as someone else
    result = await SearchDocumentsTool().run(
        {"query": "leave", "user_id": "someone-else", "document_ids": ["x"]}, CTX
    )

    assert retrieve.call_args.args[0] == "user-1"  # from ctx, never from args
    assert retrieve.call_args.args[1] == "leave"
    item = result.items[0]
    assert (item.kind, item.title, item.page, item.document_id) == (
        "document",
        "policy.pdf",
        4,
        "doc-1",
    )


async def test_search_documents_without_hits(monkeypatch):
    monkeypatch.setattr(tools_module.retrieval, "retrieve", AsyncMock(return_value=[]))

    result = await SearchDocumentsTool().run({"query": "x"}, CTX)

    assert "No relevant passages" in result.text and result.items == []


def test_default_tools_are_the_expected_three():
    assert set(default_tools()) == {"search_documents", "web_search", "calculator"}


@pytest.mark.parametrize(
    "expression",
    [
        "(((9**99)**99)**99)**99",
        "((9**99)**9)*((9**99)**9)",
        "((2**99)**-99)*((9**99)**99)",
    ],
)
def test_a_huge_number_is_refused_before_it_is_worked_out(expression):
    start = time.perf_counter()
    with pytest.raises(ToolError, match="too large"):
        safe_eval(expression)
    assert time.perf_counter() - start < 1


async def test_a_long_result_is_rounded_openly_and_never_cut():
    result = await CalculatorTool().run({"expression": "2**100 * 2**100 * 2**60"}, CTX)
    assert result.text.endswith("= about 1.852673427797e+78 (79 digits)")
