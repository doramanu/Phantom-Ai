"""Tools the agent can call. Every tool is scoped by the server-side ToolContext
(the logged-in user), never by values the model supplies."""

import ast
import asyncio
import operator
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Literal

from app.services.rag import retrieval
from app.services.rag.embeddings import Embedder

MAX_QUERY_CHARS = 500


class ToolError(Exception):
    """A problem with the model's tool call; the message is shown to the model."""


@dataclass(frozen=True)
class SourceItem:
    kind: Literal["document", "web"]
    title: str
    snippet: str
    url: str | None = None
    document_id: str | None = None
    page: int | None = None


@dataclass
class ToolResult:
    text: str = ""
    items: list[SourceItem] = field(default_factory=list)


@dataclass(frozen=True)
class ToolContext:
    user_id: str
    embedder: Embedder
    top_k: int = 5


class Tool:
    name: str
    description: str
    args_help: str  # e.g. '{"query": "..."}'

    async def run(self, args: dict, ctx: ToolContext) -> ToolResult:
        raise NotImplementedError


def _require_str(args: dict, key: str, limit: int) -> str:
    value = args.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ToolError(f'Missing required string argument "{key}".')
    return value.strip()[:limit]


class SearchDocumentsTool(Tool):
    name = "search_documents"
    description = "Search the user's own uploaded documents (PDF, DOCX, TXT, MD)."
    args_help = '{"query": "<what to look for>"}'

    async def run(self, args: dict, ctx: ToolContext) -> ToolResult:
        query = _require_str(args, "query", MAX_QUERY_CHARS)
        # user_id comes from ctx only -- any user_id in `args` is ignored.
        hits = await retrieval.retrieve(ctx.user_id, query, ctx.embedder, ctx.top_k)
        if not hits:
            return ToolResult(
                text="No relevant passages found in the user's documents."
            )
        return ToolResult(
            items=[
                SourceItem(
                    kind="document",
                    title=hit.filename,
                    snippet=hit.content,
                    document_id=hit.document_id,
                    page=hit.page,
                )
                for hit in hits
            ]
        )


WebBackend = Callable[[str, int], Awaitable[list[dict]]]


async def _ddgs_backend(query: str, max_results: int) -> list[dict]:
    from ddgs import DDGS  # imported lazily: only needed when the tool runs

    def search() -> list[dict]:
        # "auto" picks engines itself but can come back empty or time out; fall
        # back to specific engines one at a time before giving up.
        last: Exception | None = None
        for backend in ("auto", "bing", "google", "yahoo"):
            try:
                results = list(
                    DDGS(timeout=10).text(
                        query, max_results=max_results, backend=backend
                    )
                )
                if results:
                    return results
            except Exception as exc:
                last = exc
        if last:
            raise last
        return []

    return await asyncio.to_thread(search)


class WebSearchTool(Tool):
    name = "web_search"
    description = (
        "Search the web for recent or external facts. Returns titles, snippets and "
        "URLs only (pages are not opened)."
    )
    args_help = '{"query": "<search terms>"}'

    def __init__(self, backend: WebBackend = _ddgs_backend, max_results: int = 5):
        self.backend = backend
        self.max_results = max_results

    async def run(self, args: dict, ctx: ToolContext) -> ToolResult:
        query = _require_str(args, "query", MAX_QUERY_CHARS)
        rows = await self.backend(query, self.max_results)
        items = [
            SourceItem(
                kind="web",
                title=str(row.get("title") or row.get("href") or "Result")[:200],
                snippet=str(row.get("body") or "")[:500],
                url=row.get("href"),
            )
            for row in rows[: self.max_results]
        ]
        if not items:
            return ToolResult(text="The web search returned no results.")
        return ToolResult(items=items)


_BINARY = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_UNARY = {ast.UAdd: operator.pos, ast.USub: operator.neg}
MAX_EXPRESSION_CHARS = 200
MAX_EXPONENT = 100
MAX_DEPTH = 20
MAX_BITS = 4000  # about 1,200 digits; larger numbers could block the whole app
MAX_DIGITS_SHOWN = 60


def _bits(value: int | float) -> int:
    return value.bit_length() if isinstance(value, int) else 0


def _too_large(op: ast.operator, left: int | float, right: int | float) -> bool:
    """If a whole-number result could get huge, before it is worked out."""
    if isinstance(op, ast.Pow):
        return abs(right) > MAX_EXPONENT or _bits(left) * abs(right) > MAX_BITS
    return isinstance(op, ast.Mult) and _bits(left) + _bits(right) > MAX_BITS


def _shown(value: int | float) -> str:
    """A long number is rounded and says so. Cutting it would give a wrong one."""
    text = str(value)
    if len(text) <= MAX_DIGITS_SHOWN:
        return text
    return f"about {Decimal(value):.12e} ({len(text.lstrip('-'))} digits)"


def safe_eval(expression: str) -> int | float:
    """Evaluate plain arithmetic by walking the syntax tree. No names, calls,
    attributes or strings are allowed, so nothing can be executed."""
    if len(expression) > MAX_EXPRESSION_CHARS:
        raise ToolError("Expression is too long.")
    try:
        tree = ast.parse(expression.strip(), mode="eval")
    except SyntaxError:
        raise ToolError("That is not a valid arithmetic expression.") from None

    def walk(node: ast.AST, depth: int = 0) -> int | float:
        if depth > MAX_DEPTH:
            raise ToolError("Expression is nested too deeply.")
        if isinstance(node, ast.Expression):
            return walk(node.body, depth + 1)
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return node.value
        if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY:
            return _UNARY[type(node.op)](walk(node.operand, depth + 1))
        if isinstance(node, ast.BinOp) and type(node.op) in _BINARY:
            left, right = walk(node.left, depth + 1), walk(node.right, depth + 1)
            if _too_large(node.op, left, right):
                raise ToolError("The result is too large.")
            return _BINARY[type(node.op)](left, right)
        raise ToolError("Only numbers and + - * / // % ** ( ) are allowed.")

    try:
        return walk(tree)
    except ZeroDivisionError:
        raise ToolError("Division by zero.") from None
    except OverflowError:
        raise ToolError("The result is too large.") from None


class CalculatorTool(Tool):
    name = "calculator"
    description = "Exact arithmetic: + - * / // % ** and parentheses."
    args_help = '{"expression": "<e.g. (12.5 * 8) / 3>"}'

    async def run(self, args: dict, ctx: ToolContext) -> ToolResult:
        expression = _require_str(args, "expression", MAX_EXPRESSION_CHARS + 1)
        return ToolResult(text=f"{expression} = {_shown(safe_eval(expression))}")


def default_tools() -> dict[str, Tool]:
    tools = [SearchDocumentsTool(), WebSearchTool(), CalculatorTool()]
    return {tool.name: tool for tool in tools}
