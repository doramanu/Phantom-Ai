"""Shared fakes for the agent tests."""

import asyncio

from app.services.agent.tools import SourceItem, Tool, ToolContext, ToolResult
from app.services.llm.router import AllProvidersFailed, StreamInterrupted


class ScriptedRouter:
    """Stands in for LLMRouter. Each stream_chat call consumes the next script item:
    a string is returned as one chunk; an exception instance is raised;
    ("partial", text) yields text then raises StreamInterrupted."""

    def __init__(self, script):
        self.script = list(script)
        self.calls = []  # (messages, kwargs) per call

    async def stream_chat(self, messages, **kwargs):
        self.calls.append((messages, kwargs))
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        if isinstance(item, tuple) and item[0] == "partial":
            yield item[1]
            raise StreamInterrupted("fake")
        yield item


def plan(tool, **input_):
    import json

    return json.dumps({"thought": f"use {tool}", "tool": tool, "input": input_})


FINAL = '{"thought": "enough", "final": true}'
DOWN = AllProvidersFailed("down")


class FakeTool(Tool):
    name = "fake"
    description = "A fake tool."
    args_help = '{"query": "..."}'

    def __init__(self, name="fake", items=None, text="", error=None, delay=0.0):
        self.name = name
        self.items = items or []
        self.text = text
        self.error = error
        self.delay = delay
        self.calls = []

    async def run(self, args, ctx: ToolContext) -> ToolResult:
        self.calls.append((args, ctx))
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.error:
            raise self.error
        return ToolResult(text=self.text, items=self.items)


def web_item(title="Page", snippet="Some snippet", url="https://example.com"):
    return SourceItem(kind="web", title=title, snippet=snippet, url=url)


CTX = ToolContext(user_id="user-1", embedder="embedder", top_k=5)
